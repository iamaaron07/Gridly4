"""Loading and aggregating community energy time series from the database."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Battery, BatteryReading, ConsumptionRecord, GenerationRecord


def latest_ts(db: Session, community_id: int) -> datetime | None:
    return db.execute(
        select(func.max(ConsumptionRecord.ts)).where(ConsumptionRecord.community_id == community_id)
    ).scalar_one_or_none()


def resolve_range(db: Session, community_id: int, start: datetime | None, end: datetime | None,
                  default_days: int = 30) -> tuple[datetime, datetime]:
    """Default range = last ``default_days`` of available data (not wall clock), so demo data stays visible."""
    if end is None:
        end = latest_ts(db, community_id) or datetime.now(UTC)
        end = end + timedelta(hours=1)
    if start is None:
        start = end - timedelta(days=default_days)
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    if end.tzinfo is None:
        end = end.replace(tzinfo=UTC)
    return start, end


def hourly_frame(db: Session, community_id: int, start: datetime, end: datetime) -> pd.DataFrame:
    """Hourly DataFrame indexed by ts with consumption, generation, net, and data sources."""
    cons = db.execute(
        select(ConsumptionRecord.ts, ConsumptionRecord.kwh, ConsumptionRecord.source).where(
            ConsumptionRecord.community_id == community_id, ConsumptionRecord.ts >= start, ConsumptionRecord.ts < end
        )
    ).all()
    gen = db.execute(
        select(GenerationRecord.ts, GenerationRecord.kwh, GenerationRecord.source).where(
            GenerationRecord.community_id == community_id, GenerationRecord.ts >= start, GenerationRecord.ts < end
        )
    ).all()
    c = pd.DataFrame(cons, columns=["ts", "consumption", "c_source"]).set_index("ts")
    g = pd.DataFrame(gen, columns=["ts", "generation", "g_source"]).set_index("ts")
    df = c.join(g, how="outer").sort_index()
    if df.empty:
        return pd.DataFrame(columns=["consumption", "generation", "net", "sources"])
    df["consumption"] = df["consumption"].fillna(0.0)
    df["generation"] = df["generation"].fillna(0.0)
    df["net"] = df["generation"] - df["consumption"]
    df.index = pd.to_datetime(df.index, utc=True)
    return df


def data_sources(df: pd.DataFrame) -> list[str]:
    if df.empty:
        return []
    s = set(df.get("c_source", pd.Series(dtype=str)).dropna()) | set(df.get("g_source", pd.Series(dtype=str)).dropna())
    return sorted(s)


def aggregate(df: pd.DataFrame, granularity: str, tz: str = "Asia/Kolkata") -> list[dict]:
    if df.empty:
        return []
    local = df[["consumption", "generation"]].copy()
    local.index = local.index.tz_convert(tz)
    if granularity == "hourly":
        g = local
    else:
        rule = {"daily": "D", "weekly": "W-MON", "monthly": "MS"}[granularity]
        g = local.resample(rule, label="left", closed="left").sum()
    g = g.assign(net=g["generation"] - g["consumption"])
    return [
        {
            "period": ts.isoformat(),
            "consumption_kwh": round(float(r.consumption), 3),
            "generation_kwh": round(float(r.generation), 3),
            "net_kwh": round(float(r.net), 3),
            "surplus_kwh": round(max(float(r.net), 0.0), 3),
            "deficit_kwh": round(max(-float(r.net), 0.0), 3),
        }
        for ts, r in g.iterrows()
    ]


def battery_series(db: Session, community_id: int, start: datetime, end: datetime) -> list[dict]:
    rows = db.execute(
        select(BatteryReading.ts, BatteryReading.soc_pct, BatteryReading.charge_kwh, BatteryReading.discharge_kwh,
               BatteryReading.source, Battery.id)
        .join(Battery, Battery.id == BatteryReading.battery_id)
        .where(Battery.community_id == community_id, BatteryReading.ts >= start, BatteryReading.ts < end)
        .order_by(BatteryReading.ts)
    ).all()
    return [
        {"ts": r.ts.isoformat(), "soc_pct": r.soc_pct, "charge_kwh": r.charge_kwh,
         "discharge_kwh": r.discharge_kwh, "source": r.source, "battery_id": r.id}
        for r in rows
    ]
