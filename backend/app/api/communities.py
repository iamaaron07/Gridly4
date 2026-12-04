import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from ai_engine.forecasting import summarise_net
from app.core.database import get_db
from app.core.deps import accessible_community_ids, check_community_access, get_current_user, membership_role
from app.models import (
    AuditLog,
    Battery,
    Building,
    Community,
    CommunityMembership,
    ConsumptionRecord,
    EnergyMeter,
    EnergyReading,
    GenerationRecord,
    IntegrationConfig,
    MarketplaceOffer,
    EnergyRequirement,
    Role,
    SolarSystem,
    Trade,
    User,
)
from app.schemas import (
    BatteryCreate,
    BuildingCreate,
    CommunityCreate,
    CommunityOut,
    CommunityUpdate,
    MemberAdd,
    MemberRoleUpdate,
)
from app.services import battery as battery_svc
from app.services import carbon as carbon_svc
from app.services import finance as finance_svc
from app.services.audit import audit
from app.services.energy_data import aggregate, data_sources, hourly_frame, resolve_range
from app.services.forecasting import latest_forecast
from app.services.matching import matches_for_community
from app.services.simulation import coverage, generate_for_community
from integrations.csv_import import parse_energy_csv

router = APIRouter(prefix="/communities", tags=["communities"])


def _role_id(db: Session, name: str) -> int:
    return db.execute(select(Role.id).where(Role.name == name)).scalar_one()


@router.get("")
def list_communities(scope: str = Query("mine", pattern="^(mine|all)$"), user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """scope=mine: full details for communities you belong to. scope=all: public directory info."""
    ids = set(accessible_community_ids(db, user))
    q = select(Community).order_by(Community.name)
    if scope == "mine":
        q = q.where(Community.id.in_(ids))
    out = []
    for c in db.execute(q).scalars():
        base = {"id": c.id, "code": c.code, "name": c.name, "community_type": c.community_type, "city": c.city,
                "region": c.region, "num_units": c.num_units, "solar_capacity_kw": c.solar_capacity_kw,
                "grid_zone": c.grid_zone, "is_demo": c.is_demo, "is_member": c.id in ids,
                "my_role": membership_role(db, user, c.id)}
        base["battery_capacity_kwh"] = db.execute(select(func.coalesce(func.sum(Battery.capacity_kwh), 0))
                                                  .where(Battery.community_id == c.id)).scalar_one()
        base["open_offers_kwh"] = db.execute(select(func.coalesce(func.sum(MarketplaceOffer.remaining_kwh), 0)).where(
            MarketplaceOffer.community_id == c.id, MarketplaceOffer.status == "open")).scalar_one()
        base["open_requirements_kwh"] = db.execute(select(func.coalesce(func.sum(EnergyRequirement.remaining_kwh), 0))
                                                   .where(EnergyRequirement.community_id == c.id,
                                                          EnergyRequirement.status == "open")).scalar_one()
        base["members"] = db.execute(select(func.count()).select_from(CommunityMembership)
                                     .where(CommunityMembership.community_id == c.id)).scalar_one()
        out.append(base)
    return out


@router.post("", response_model=CommunityOut, status_code=201)
def create_community(body: CommunityCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude={"battery_capacity_kwh", "generate_demo_data"})
    data["preferences"] = body.preferences.model_dump(exclude_none=True)
    c = Community(**data, code=f"GRD-{secrets.token_hex(3).upper()}", created_by_id=user.id,
                  is_demo=body.generate_demo_data)
    db.add(c)
    db.flush()
    db.add(CommunityMembership(user_id=user.id, community_id=c.id, role_id=_role_id(db, "community_admin")))
    if body.solar_capacity_kw > 0:
        db.add(SolarSystem(community_id=c.id, name="Rooftop solar", capacity_kw=body.solar_capacity_kw,
                           data_source="simulated" if body.generate_demo_data else "manual"))
    if body.battery_capacity_kwh:
        cap = body.battery_capacity_kwh
        db.add(Battery(community_id=c.id, name="Community battery", capacity_kwh=cap, max_charge_kw=cap / 2,
                       max_discharge_kw=cap / 2, data_source="simulated"))
    db.flush()
    if body.generate_demo_data:
        generate_for_community(db, c, days=120)
    audit(db, "community.created", "community", c.id, user.id, c.id, {"name": c.name, "demo_data": body.generate_demo_data})
    db.commit()
    db.refresh(c)
    return c


@router.get("/compare")
def compare(ids: str = Query(..., description="comma-separated community ids"), days: int = Query(30, ge=1, le=365),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        id_list = [int(x) for x in ids.split(",") if x.strip()][:6]
    except ValueError as e:
        raise HTTPException(400, "ids must be integers") from e
    out = []
    for cid in id_list:
        c = check_community_access(db, user, cid)
        start, end = resolve_range(db, c.id, None, None, days)
        df = hourly_frame(db, c.id, start, end)
        fin = finance_svc.compute(db, c, start, end, "monthly")
        carb = carbon_svc.compute(db, c, start, end)
        trades = db.execute(select(func.count(Trade.id), func.coalesce(func.sum(Trade.energy_kwh), 0)).where(
            (Trade.seller_community_id == c.id) | (Trade.buyer_community_id == c.id),
            Trade.status.notin_(["cancelled", "failed"]))).one()
        bat = db.execute(select(func.coalesce(func.sum(Battery.capacity_kwh), 0)).where(Battery.community_id == c.id)).scalar_one()
        kp = {k["key"]: k["value"] for k in fin.get("kpis", [])}
        out.append({
            "id": c.id, "name": c.name, "community_type": c.community_type, "is_demo": c.is_demo,
            "solar_capacity_kw": c.solar_capacity_kw, "battery_capacity_kwh": bat,
            "consumption_kwh": round(float(df["consumption"].sum()), 1) if not df.empty else 0,
            "generation_kwh": round(float(df["generation"].sum()), 1) if not df.empty else 0,
            "surplus_kwh": round(float(df["net"].clip(lower=0).sum()), 1) if not df.empty else 0,
            "deficit_kwh": round(float((-df["net"]).clip(lower=0).sum()), 1) if not df.empty else 0,
            "estimated_savings": kp.get("savings"), "cost_per_kwh": kp.get("cost_per_kwh"),
            "avoided_kg_co2": carb.get("avoided_kg_co2"), "renewable_share_pct": carb.get("renewable_share_pct"),
            "trades": trades[0], "traded_kwh": round(float(trades[1]), 1), "currency": c.currency,
            "data_sources": data_sources(df),
            "daily": aggregate(df, "daily"),
        })
    return {"days": days, "communities": out}


@router.get("/{community_id}", response_model=CommunityOut)
def get_community(community_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return check_community_access(db, user, community_id)


@router.patch("/{community_id}", response_model=CommunityOut)
def update_community(community_id: int, body: CommunityUpdate, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id, "community_admin")
    changes = body.model_dump(exclude_unset=True)
    if "preferences" in changes and body.preferences is not None:
        changes["preferences"] = body.preferences.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(c, k, v)
    audit(db, "community.updated", "community", c.id, user.id, c.id, {"fields": sorted(changes)})
    db.commit()
    db.refresh(c)
    return c


@router.get("/{community_id}/members")
def members(community_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_community_access(db, user, community_id)
    rows = db.execute(select(CommunityMembership).where(CommunityMembership.community_id == community_id)).scalars()
    return [{"user_id": m.user_id, "full_name": m.user.full_name, "email": m.user.email, "role": m.role.name,
             "joined_at": m.created_at.isoformat()} for m in rows]


@router.post("/{community_id}/members", status_code=201)
def add_member(community_id: int, body: MemberAdd, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_community_access(db, user, community_id, "community_admin")
    target = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if target is None:
        raise HTTPException(404, "No registered user with that email. Ask them to register first.")
    exists = db.execute(select(CommunityMembership).where(CommunityMembership.user_id == target.id,
                                                          CommunityMembership.community_id == community_id)).scalar_one_or_none()
    if exists:
        raise HTTPException(409, "User is already a member")
    db.add(CommunityMembership(user_id=target.id, community_id=community_id, role_id=_role_id(db, body.role)))
    audit(db, "member.added", "community", community_id, user.id, community_id, {"user_id": target.id, "role": body.role})
    db.commit()
    return {"ok": True}


@router.patch("/{community_id}/members/{user_id}")
def update_member(community_id: int, user_id: int, body: MemberRoleUpdate, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    check_community_access(db, user, community_id, "community_admin")
    m = db.execute(select(CommunityMembership).where(CommunityMembership.user_id == user_id,
                                                     CommunityMembership.community_id == community_id)).scalar_one_or_none()
    if m is None:
        raise HTTPException(404, "Membership not found")
    if m.role.name == "community_admin" and body.role != "community_admin":
        n_admins = db.execute(select(func.count()).select_from(CommunityMembership).join(Role).where(
            CommunityMembership.community_id == community_id, Role.name == "community_admin")).scalar_one()
        if n_admins <= 1:
            raise HTTPException(400, "A community must keep at least one administrator")
    m.role_id = _role_id(db, body.role)
    audit(db, "member.role_changed", "community", community_id, user.id, community_id, {"user_id": user_id, "role": body.role})
    db.commit()
    return {"ok": True}


@router.delete("/{community_id}/members/{user_id}", status_code=204)
def remove_member(community_id: int, user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_community_access(db, user, community_id, "community_admin")
    m = db.execute(select(CommunityMembership).where(CommunityMembership.user_id == user_id,
                                                     CommunityMembership.community_id == community_id)).scalar_one_or_none()
    if m is None:
        raise HTTPException(404, "Membership not found")
    if m.role.name == "community_admin":
        n_admins = db.execute(select(func.count()).select_from(CommunityMembership).join(Role).where(
            CommunityMembership.community_id == community_id, Role.name == "community_admin")).scalar_one()
        if n_admins <= 1:
            raise HTTPException(400, "Cannot remove the last administrator")
    db.delete(m)
    audit(db, "member.removed", "community", community_id, user.id, community_id, {"user_id": user_id})
    db.commit()


@router.get("/{community_id}/assets")
def assets(community_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_community_access(db, user, community_id)
    q = lambda m: db.execute(select(m).where(m.community_id == community_id)).scalars().all()  # noqa: E731
    return {
        "buildings": [{"id": b.id, "name": b.name, "building_type": b.building_type, "units": b.units} for b in q(Building)],
        "solar_systems": [{"id": s.id, "name": s.name, "capacity_kw": s.capacity_kw, "data_source": s.data_source} for s in q(SolarSystem)],
        "batteries": [{"id": b.id, "name": b.name, "capacity_kwh": b.capacity_kwh, "data_source": b.data_source,
                       "hardware_control_enabled": b.hardware_control_enabled} for b in q(Battery)],
        "meters": [{"id": m.id, "serial": m.serial, "meter_type": m.meter_type, "data_source": m.data_source} for m in q(EnergyMeter)],
        "data_coverage": coverage(db, community_id),
    }


@router.post("/{community_id}/buildings", status_code=201)
def add_building(community_id: int, body: BuildingCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_community_access(db, user, community_id, "community_admin")
    b = Building(community_id=community_id, **body.model_dump())
    db.add(b)
    audit(db, "building.created", "community", community_id, user.id, community_id, {"name": body.name})
    db.commit()
    return {"id": b.id}


@router.post("/{community_id}/batteries", status_code=201)
def add_battery(community_id: int, body: BatteryCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_community_access(db, user, community_id, "community_admin")
    b = Battery(community_id=community_id, data_source="simulated", **body.model_dump())
    db.add(b)
    audit(db, "battery.created", "community", community_id, user.id, community_id, {"capacity_kwh": body.capacity_kwh})
    db.commit()
    return {"id": b.id, "note": "Battery behaviour is simulated. Gridly4 does not control hardware."}


@router.post("/{community_id}/simulate")
def simulate(community_id: int, days: int = Query(120, ge=30, le=365), user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id, "community_admin")
    n = generate_for_community(db, c, days=days)
    audit(db, "data.simulated", "community", c.id, user.id, c.id, {"hours": n})
    db.commit()
    return {"hours_generated": n, "source": "simulated", "coverage": coverage(db, c.id)}


@router.post("/{community_id}/import-csv")
async def import_csv(community_id: int, file: UploadFile = File(...), user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id, "energy_manager")
    content = await file.read()
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(413, "File too large (max 15 MB)")
    res = parse_energy_csv(content)
    if res.errors:
        raise HTTPException(422, {"errors": res.errors, "warnings": res.warnings})
    meters = {}
    for col, mtype in (("consumption_kwh", "consumption"), ("generation_kwh", "generation")):
        if col in res.hourly.columns:
            m = db.execute(select(EnergyMeter).where(EnergyMeter.community_id == c.id, EnergyMeter.meter_type == mtype,
                                                     EnergyMeter.data_source == "csv_import")).scalar_one_or_none()
            if m is None:
                m = EnergyMeter(community_id=c.id, serial=f"CSV-{mtype[:3].upper()}-{c.code}", meter_type=mtype,
                                data_source="csv_import", integration_key="smart_meter_csv")
                db.add(m)
                db.flush()
            meters[col] = m
    ts_list = [t.to_pydatetime() for t in res.hourly.index]
    for col, model in (("consumption_kwh", ConsumptionRecord), ("generation_kwh", GenerationRecord)):
        if col not in res.hourly.columns:
            continue
        # Imported data replaces any record (simulated or older import) for the same hours.
        db.execute(model.__table__.delete().where(model.community_id == c.id, model.ts.in_(ts_list)))
        db.execute(EnergyReading.__table__.delete().where(EnergyReading.meter_id == meters[col].id,
                                                          EnergyReading.ts.in_(ts_list)))
        vals = res.hourly[col].dropna()
        db.execute(insert(model), [{"community_id": c.id, "ts": t.to_pydatetime(), "kwh": float(v), "source": "csv_import"}
                                   for t, v in vals.items()])
        db.execute(insert(EnergyReading), [{"meter_id": meters[col].id, "ts": t.to_pydatetime(), "value_kwh": float(v),
                                            "source": "csv_import"} for t, v in vals.items()])
    csv_row = db.execute(select(IntegrationConfig).where(IntegrationConfig.key == "smart_meter_csv")).scalar_one_or_none()
    if csv_row is not None:
        now = datetime.now(UTC)
        csv_row.status, csv_row.last_success_at, csv_row.last_sync_at, csv_row.last_error = "connected", now, now, None
    audit(db, "data.csv_imported", "community", c.id, user.id, c.id,
          {"filename": file.filename, "rows": res.raw_rows, "hours": len(res.hourly)})
    db.commit()
    return {"rows_read": res.raw_rows, "hours_imported": len(res.hourly), "columns": list(res.hourly.columns),
            "first": ts_list[0].isoformat(), "last": ts_list[-1].isoformat(), "warnings": res.warnings,
            "source": "csv_import"}


@router.get("/{community_id}/energy")
def energy(community_id: int, start: datetime | None = None, end: datetime | None = None,
           granularity: str = Query("daily", pattern="^(hourly|daily|weekly|monthly)$"),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id)
    start, end = resolve_range(db, c.id, start, end, 30)
    if (end - start).days > 400:
        raise HTTPException(400, "Range too large (max 400 days)")
    if granularity == "hourly" and (end - start).days > 31:
        raise HTTPException(400, "Hourly view is limited to 31 days")
    df = hourly_frame(db, c.id, start, end)
    rows = aggregate(df, granularity)
    tot = {"consumption_kwh": round(float(df["consumption"].sum()), 2) if not df.empty else 0,
           "generation_kwh": round(float(df["generation"].sum()), 2) if not df.empty else 0}
    tot["net_kwh"] = round(tot["generation_kwh"] - tot["consumption_kwh"], 2)
    return {"community_id": c.id, "granularity": granularity, "start": start.isoformat(), "end": end.isoformat(),
            "rows": rows, "totals": tot, "data_sources": data_sources(df)}


@router.get("/{community_id}/dashboard")
def dashboard(community_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id)
    start30, end = resolve_range(db, c.id, None, None, 30)
    df = hourly_frame(db, c.id, end - timedelta(days=2), end)
    current = None
    if not df.empty:
        last = df.iloc[-1]
        current = {"ts": df.index[-1].isoformat(), "consumption_kwh": round(float(last.consumption), 2),
                   "generation_kwh": round(float(last.generation), 2), "net_kwh": round(float(last.net), 2),
                   "source": data_sources(df.iloc[-1:])}
    today = aggregate(hourly_frame(db, c.id, end - timedelta(hours=24), end), "hourly")
    bat = battery_svc.overview(db, c, end - timedelta(days=1), end)
    for b in bat["batteries"]:
        b.pop("history", None)
    d, s = latest_forecast(db, c.id, "demand"), latest_forecast(db, c.id, "solar")
    fc = None
    if d and s:
        net = summarise_net(d.points, s.points)
        fc = {"demand_model": d.model_name, "solar_model": s.model_name, "generated_at": max(d.created_at, s.created_at).isoformat(),
              "horizon_hours": min(d.horizon_hours, s.horizon_hours), "data_basis": d.data_basis,
              **{k: v for k, v in net.items() if k != "rows"}, "rows": net["rows"]}
    fin = finance_svc.compute(db, c, start30, end, "monthly")
    carb = carbon_svc.compute(db, c, start30, end)
    activity = db.execute(select(AuditLog).where(AuditLog.community_id == c.id).order_by(AuditLog.created_at.desc()).limit(8)).scalars()
    matches = matches_for_community(db, c.id, limit=3)
    return {
        "community": CommunityOut.model_validate(c).model_dump(mode="json"),
        "my_role": membership_role(db, user, c.id),
        "data_as_of": end.isoformat(),
        "current": current,
        "last_24h": today,
        "batteries": bat,
        "forecast": fc,
        "finance_30d": {k["key"]: k for k in fin.get("kpis", [])},
        "carbon_30d": {k: carb.get(k) for k in ("avoided_kg_co2", "renewable_kwh", "renewable_share_pct", "emission_factor")},
        "activity": [{"action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id,
                      "at": a.created_at.isoformat(), "details": a.details} for a in activity],
        "opportunities": [m.to_dict() for m in matches],
        "data_sources": data_sources(df),
        "now": datetime.now(UTC).isoformat(),
    }
