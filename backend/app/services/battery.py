from __future__ import annotations

import math
from datetime import datetime

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ai_engine import battery as be
from ai_engine.forecasting import summarise_net
from app.models import Battery, BatteryReading, Community
from app.services.forecasting import latest_forecast
from app.services.pricing import get_config


def spec(b: Battery) -> be.BatterySpec:
    return be.BatterySpec(b.capacity_kwh, b.max_charge_kw, b.max_discharge_kw, b.round_trip_efficiency, b.min_soc_pct)


def overview(db: Session, c: Community, start: datetime, end: datetime) -> dict:
    batteries = list(db.execute(select(Battery).where(Battery.community_id == c.id)).scalars())
    out = []
    for b in batteries:
        latest = db.execute(select(BatteryReading).where(BatteryReading.battery_id == b.id)
                            .order_by(BatteryReading.ts.desc()).limit(1)).scalar_one_or_none()
        hist = db.execute(select(BatteryReading).where(BatteryReading.battery_id == b.id, BatteryReading.ts >= start,
                                                       BatteryReading.ts < end).order_by(BatteryReading.ts)).scalars().all()
        ch = sum(h.charge_kwh for h in hist)
        dis = sum(h.discharge_kwh for h in hist)
        soc = latest.soc_pct if latest else None
        avail = None if soc is None else max(0.0, (soc - b.min_soc_pct) / 100 * b.capacity_kwh) * math.sqrt(b.round_trip_efficiency)
        cycles = dis / b.capacity_kwh if b.capacity_kwh else 0
        out.append({
            "id": b.id, "name": b.name, "capacity_kwh": b.capacity_kwh, "max_charge_kw": b.max_charge_kw,
            "max_discharge_kw": b.max_discharge_kw, "round_trip_efficiency": b.round_trip_efficiency,
            "min_soc_pct": b.min_soc_pct, "data_source": b.data_source,
            "hardware_control_enabled": b.hardware_control_enabled,
            "current_soc_pct": soc, "as_of": latest.ts.isoformat() if latest else None,
            "estimated_available_kwh": None if avail is None else round(avail, 2),
            "period_charge_kwh": round(ch, 2), "period_discharge_kwh": round(dis, 2),
            "observed_efficiency": round(dis / ch, 3) if ch > 1 else None,
            "equivalent_full_cycles": round(cycles, 2),
            "history": [{"ts": h.ts.isoformat(), "soc_pct": h.soc_pct, "charge_kwh": h.charge_kwh,
                         "discharge_kwh": -h.discharge_kwh} for h in hist],
        })
    return {"batteries": out, "is_simulated": all(b["data_source"] == "simulated" for b in out) if out else None,
            "control_note": "Gridly4 does not control physical batteries. Charge/discharge values shown are from a "
                            "simulation model; schedules are recommendations only."}


def schedule(db: Session, c: Community) -> dict:
    b = db.execute(select(Battery).where(Battery.community_id == c.id).limit(1)).scalar_one_or_none()
    if b is None:
        return {"available": False, "reason": "This community has no battery configured."}
    d, s = latest_forecast(db, c.id, "demand"), latest_forecast(db, c.id, "solar")
    if d is None or s is None:
        return {"available": False, "reason": "Run demand and solar forecasts first (AI Forecasting page)."}
    net = summarise_net(d.points, s.points)
    latest = db.execute(select(BatteryReading).where(BatteryReading.battery_id == b.id)
                        .order_by(BatteryReading.ts.desc()).limit(1)).scalar_one_or_none()
    soc = latest.soc_pct if latest else 50.0
    cfg = get_config(db, c.id)
    # Peak hours are configured in local time (IST); convert forecast timestamps before applying the rule.
    rows = [{**r, "ts": pd.Timestamp(r["ts"]).tz_convert("Asia/Kolkata").isoformat()} for r in net["rows"]]
    res = be.suggest_schedule(rows, spec(b), soc, list(cfg.peak_hours))
    res.update({"available": True, "battery": b.name, "current_soc_pct": soc,
                "forecast_ids": {"demand": d.id, "solar": s.id},
                "forecast_generated_at": max(d.created_at, s.created_at).isoformat(),
                "forecast_summary": {k: v for k, v in net.items() if k != "rows"}})
    return res


def count(db: Session, community_id: int) -> int:
    return db.execute(select(func.count(Battery.id)).where(Battery.community_id == community_id)).scalar_one()
