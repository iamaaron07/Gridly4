from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_engine.forecasting import MAX_HORIZON_HOURS, summarise_net
from app.core.database import get_db
from app.core.deps import accessible_community_ids, check_community_access, get_current_user
from app.models import CarbonCalculation, Community, ForecastEvaluation, PricingConfiguration, User
from app.schemas import AskIn, ForecastRunIn, PricingConfigIn
from app.services import assistant as assistant_svc
from app.services import battery as battery_svc
from app.services import carbon as carbon_svc
from app.services import finance as finance_svc
from app.services import forecasting as fc_svc
from app.services.audit import audit
from app.services.energy_data import aggregate, hourly_frame, resolve_range
from app.services.pricing import get_config

router = APIRouter(tags=["analytics"])
GRAN = "^(daily|weekly|monthly)$"


# ----------------------------------------------------------------------------- forecasting
@router.post("/forecasts/run")
def run_forecast(body: ForecastRunIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, body.community_id, "member")
    fc, ev, extra = fc_svc.run_forecast(db, c, body.target, body.horizon_hours)
    audit(db, "forecast.generated", "forecast", fc.id, user.id, c.id,
          {"target": body.target, "model": fc.model_name, "mae": ev.mae})
    db.commit()
    return fc_svc.serialize(fc, ev, extra)


@router.get("/forecasts/latest")
def latest(community_id: int, target: str = Query(..., pattern="^(demand|solar)$"),
           history_days: int = Query(7, ge=1, le=60), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id)
    fc = fc_svc.latest_forecast(db, c.id, target)
    if fc is None:
        return {"forecast": None, "max_horizon_hours": MAX_HORIZON_HOURS}
    ev = db.get(ForecastEvaluation, fc.evaluation_id) if fc.evaluation_id else None
    # actuals: recent history before the forecast, plus any actuals that have since arrived within the horizon
    end = fc.start_ts + timedelta(hours=fc.horizon_hours)
    df = hourly_frame(db, c.id, fc.start_ts - timedelta(days=history_days), end)
    col = "consumption" if target == "demand" else "generation"
    actual = [{"ts": ts.isoformat(), "value": round(float(v), 3)} for ts, v in df[col].items()] if not df.empty else []
    return {"forecast": fc_svc.serialize(fc, ev), "actual": actual, "max_horizon_hours": MAX_HORIZON_HOURS}


@router.get("/forecasts/net")
def net(community_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id)
    d, s = fc_svc.latest_forecast(db, c.id, "demand"), fc_svc.latest_forecast(db, c.id, "solar")
    if not d or not s:
        return {"available": False}
    return {"available": True, "demand_forecast_id": d.id, "solar_forecast_id": s.id, **summarise_net(d.points, s.points)}


@router.get("/forecasts/evaluations")
def evaluations(community_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_community_access(db, user, community_id)
    rows = db.execute(select(ForecastEvaluation).where(ForecastEvaluation.community_id == community_id)
                      .order_by(ForecastEvaluation.created_at.desc()).limit(50)).scalars()
    return [{"id": e.id, "target": e.target, "model_name": e.model_name, "model_version": e.model_version,
             "mae": e.mae, "rmse": e.rmse, "mape": e.mape, "n_train": e.n_train, "n_test": e.n_test,
             "created_at": e.created_at.isoformat(), "candidates": e.candidates} for e in rows]


# ----------------------------------------------------------------------------- finance
@router.get("/finance")
def finance(community_id: int, start: datetime | None = None, end: datetime | None = None,
            granularity: str = Query("monthly", pattern=GRAN), user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id)
    start, end = resolve_range(db, c.id, start, end, 90)
    if end <= start:
        raise HTTPException(400, "end must be after start")
    return finance_svc.compute(db, c, start, end, granularity)


# ----------------------------------------------------------------------------- carbon
@router.get("/carbon")
def carbon(community_id: int, start: datetime | None = None, end: datetime | None = None,
           granularity: str = Query("daily", pattern=GRAN), user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id)
    start, end = resolve_range(db, c.id, start, end, 30)
    res = carbon_svc.compute(db, c, start, end, granularity)
    res["range"] = {"start": start.isoformat(), "end": end.isoformat()}
    res["snapshots"] = [{"id": s.id, "period_start": s.period_start.isoformat(), "period_end": s.period_end.isoformat(),
                         "avoided_kg_co2": s.avoided_kg_co2, "emission_factor": s.emission_factor,
                         "created_at": s.created_at.isoformat(), "verified": s.verified}
                        for s in db.execute(select(CarbonCalculation).where(CarbonCalculation.community_id == c.id)
                                            .order_by(CarbonCalculation.created_at.desc()).limit(10)).scalars()]
    return res


@router.post("/carbon/snapshot", status_code=201)
def carbon_snapshot(community_id: int, start: datetime | None = None, end: datetime | None = None,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id, "energy_manager")
    start, end = resolve_range(db, c.id, start, end, 30)
    r = carbon_svc.compute(db, c, start, end)
    if r["empty"]:
        raise HTTPException(422, "No data in range")
    snap = CarbonCalculation(community_id=c.id, period_start=start, period_end=end, renewable_kwh=r["renewable_kwh"],
                             shared_kwh=r["shared_kwh"], avoided_kg_co2=r["avoided_kg_co2"],
                             emission_factor=r["emission_factor"], factor_source=r["factor_source"],
                             assumptions={"items": r["assumptions"], "data_sources": r["data_sources"]}, verified=False)
    db.add(snap)
    audit(db, "carbon.snapshot", "carbon_calculation", None, user.id, c.id, {"avoided_kg_co2": r["avoided_kg_co2"]})
    db.commit()
    return {"id": snap.id, "avoided_kg_co2": snap.avoided_kg_co2, "verified": False}


@router.get("/carbon/compare")
def carbon_compare(days: int = Query(30, ge=1, le=365), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    out = []
    for cid in accessible_community_ids(db, user):
        c = db.get(Community, cid)
        start, end = resolve_range(db, c.id, None, None, days)
        r = carbon_svc.compute(db, c, start, end)
        if r["empty"]:
            continue
        out.append({"community_id": c.id, "name": c.name, "avoided_kg_co2": r["avoided_kg_co2"],
                    "renewable_share_pct": r["renewable_share_pct"], "shared_kwh": r["shared_kwh"],
                    "per_unit_kg": round(r["avoided_kg_co2"] / max(c.num_units, 1), 2), "is_simulated": r["is_simulated"]})
    return sorted(out, key=lambda x: x["avoided_kg_co2"], reverse=True)


# ----------------------------------------------------------------------------- battery
@router.get("/battery")
def battery(community_id: int, start: datetime | None = None, end: datetime | None = None,
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id)
    start, end = resolve_range(db, c.id, start, end, 3)
    if (end - start).days > 31:
        raise HTTPException(400, "Battery history range is limited to 31 days")
    res = battery_svc.overview(db, c, start, end)
    res["range"] = {"start": start.isoformat(), "end": end.isoformat()}
    return res


@router.get("/battery/schedule")
def battery_schedule(community_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id)
    return battery_svc.schedule(db, c)


# ----------------------------------------------------------------------------- pricing config
def _cfg_out(cfg: PricingConfiguration) -> dict:
    return {"id": cfg.id, "community_id": cfg.community_id, "name": cfg.name, "peak_hours": cfg.peak_hours,
            "offpeak_hours": cfg.offpeak_hours, "peak_multiplier": cfg.peak_multiplier,
            "offpeak_multiplier": cfg.offpeak_multiplier, "solar_hours_multiplier": cfg.solar_hours_multiplier,
            "supply_demand_sensitivity": cfg.supply_demand_sensitivity, "battery_adjustment": cfg.battery_adjustment,
            "floor_price_per_kwh": cfg.floor_price_per_kwh, "cap_price_per_kwh": cfg.cap_price_per_kwh,
            "is_platform_default": cfg.community_id is None}


@router.get("/pricing/config/{community_id}")
def pricing_config(community_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_community_access(db, user, community_id)
    return _cfg_out(get_config(db, community_id))


@router.put("/pricing/config/{community_id}")
def set_pricing_config(community_id: int, body: PricingConfigIn, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    check_community_access(db, user, community_id, "community_admin")
    cfg = db.execute(select(PricingConfiguration).where(PricingConfiguration.community_id == community_id)).scalar_one_or_none()
    if cfg is None:
        cfg = PricingConfiguration(community_id=community_id, **body.model_dump())
        db.add(cfg)
    else:
        for k, v in body.model_dump().items():
            setattr(cfg, k, v)
    audit(db, "pricing.config_updated", "pricing_configuration", None, user.id, community_id, body.model_dump())
    db.commit()
    return _cfg_out(cfg)


# ----------------------------------------------------------------------------- assistant
@router.post("/assistant/ask")
def ask(body: AskIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, body.community_id) if body.community_id else None
    res = assistant_svc.answer(db, user, body.question, c)
    db.commit()  # forecasts may have been generated
    return res


@router.get("/energy/compare-daily")
def compare_daily(community_id: int, days: int = Query(14, ge=1, le=90), user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id)
    start, end = resolve_range(db, c.id, None, None, days)
    return aggregate(hourly_frame(db, c.id, start, end), "daily")
