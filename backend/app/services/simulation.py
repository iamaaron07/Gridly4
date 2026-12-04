"""Writes simulated demo data for a community (labelled source='simulated')."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from ai_engine.battery import simulate_dispatch
from app.models import Battery, BatteryReading, Community, ConsumptionRecord, GenerationRecord, SolarSystem
from app.services.battery import spec
from integrations.simulator import SimulatedCommunity, generate
from integrations.timegrid import floor_to_grid


def generate_for_community(db: Session, c: Community, days: int = 120, end: datetime | None = None) -> int:
    """(Re)generate simulated hourly records for the last ``days`` up to ``end`` (default: current hour)."""
    end = floor_to_grid(end or datetime.now(UTC))
    start = end - timedelta(days=days)
    hours = int((end - start).total_seconds() // 3600)
    sim = SimulatedCommunity(c.id, c.community_type, c.num_units, c.solar_capacity_kw, c.latitude or 20.0)
    rows = list(generate(sim, start, hours))
    for model in (ConsumptionRecord, GenerationRecord):
        db.execute(delete(model).where(model.community_id == c.id, model.source == "simulated",
                                       model.ts >= start, model.ts < end))
    # Don't overwrite real data: skip hours that already have non-simulated records
    real_c = set(db.execute(select(ConsumptionRecord.ts).where(ConsumptionRecord.community_id == c.id,
                                                               ConsumptionRecord.ts >= start)).scalars())
    real_g = set(db.execute(select(GenerationRecord.ts).where(GenerationRecord.community_id == c.id,
                                                              GenerationRecord.ts >= start)).scalars())
    solar = db.execute(select(SolarSystem.id).where(SolarSystem.community_id == c.id).limit(1)).scalar_one_or_none()
    cons = [{"community_id": c.id, "ts": ts, "kwh": cv, "source": "simulated"} for ts, cv, _ in rows if ts not in real_c]
    gen = [{"community_id": c.id, "ts": ts, "kwh": gv, "source": "simulated", "solar_system_id": solar}
           for ts, _, gv in rows if ts not in real_g]
    for i in range(0, len(cons), 5000):
        db.execute(insert(ConsumptionRecord), cons[i:i + 5000])
    for i in range(0, len(gen), 5000):
        db.execute(insert(GenerationRecord), gen[i:i + 5000])

    for b in db.execute(select(Battery).where(Battery.community_id == c.id, Battery.data_source == "simulated")).scalars():
        db.execute(delete(BatteryReading).where(BatteryReading.battery_id == b.id, BatteryReading.ts >= start))
        net = [g - cv for _, cv, g in rows]
        disp = simulate_dispatch(net, spec(b), 50.0)
        brs = [{"battery_id": b.id, "ts": ts, "soc_pct": d["soc_pct"], "charge_kwh": d["charge_kwh"],
                "discharge_kwh": d["discharge_kwh"], "source": "simulated"} for (ts, _, _), d in zip(rows, disp)]
        for i in range(0, len(brs), 5000):
            db.execute(insert(BatteryReading), brs[i:i + 5000])
    return len(rows)


def coverage(db: Session, community_id: int) -> dict:
    r = db.execute(select(func.min(ConsumptionRecord.ts), func.max(ConsumptionRecord.ts), func.count(ConsumptionRecord.id))
                   .where(ConsumptionRecord.community_id == community_id)).one()
    by_src = dict(db.execute(select(ConsumptionRecord.source, func.count()).where(
        ConsumptionRecord.community_id == community_id).group_by(ConsumptionRecord.source)).all())
    return {"first": r[0].isoformat() if r[0] else None, "last": r[1].isoformat() if r[1] else None,
            "hours": r[2], "by_source": by_src}
