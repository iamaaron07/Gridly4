"""Carbon intelligence. Estimates only – never verified carbon credits."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Community, EmissionFactor, Trade
from app.services.energy_data import data_sources, hourly_frame

SHARED_STATUSES = ("verified", "settlement_pending", "settled")


def emission_factor(db: Session, c: Community) -> tuple[float, str]:
    if c.emission_factor_kg_per_kwh:
        return c.emission_factor_kg_per_kwh, "Community-specific factor configured by its administrator."
    ef = db.execute(select(EmissionFactor).where(EmissionFactor.region == c.region)).scalar_one_or_none() or \
        db.execute(select(EmissionFactor).where(EmissionFactor.is_default.is_(True))).scalar_one_or_none()
    if ef:
        return ef.kg_co2_per_kwh, ef.source
    s = get_settings()
    return s.default_emission_factor_kg_per_kwh, s.default_emission_factor_source


def compute(db: Session, c: Community, start: datetime, end: datetime, granularity: str = "daily") -> dict:
    df = hourly_frame(db, c.id, start, end)
    factor, src = emission_factor(db, c)
    if df.empty:
        return {"empty": True, "series": [], "emission_factor": factor, "factor_source": src}
    df["self_consumed"] = df[["consumption", "generation"]].min(axis=1)
    gen, cons, selfc = df["generation"].sum(), df["consumption"].sum(), df["self_consumed"].sum()
    shared = list(db.execute(select(Trade).where(
        Trade.seller_community_id == c.id, Trade.status.in_(SHARED_STATUSES),
        Trade.delivery_start >= start, Trade.delivery_start < end)).scalars())
    shared_kwh = sum(t.energy_kwh for t in shared)
    rule = {"daily": "D", "weekly": "W-MON", "monthly": "MS"}.get(granularity, "D")
    local = df.copy()
    local.index = local.index.tz_convert("Asia/Kolkata")
    g = local.resample(rule).agg({"generation": "sum", "consumption": "sum", "self_consumed": "sum"})
    series = [{"period": k.isoformat(), "renewable_kwh": round(r.generation, 2),
               "avoided_kg_co2": round(r.generation * factor, 2),
               "renewable_share_pct": round(r.self_consumed / r.consumption * 100, 1) if r.consumption else 0}
              for k, r in g.iterrows()]
    cum = 0.0
    for s in series:
        cum += s["avoided_kg_co2"]
        s["cumulative_avoided_kg_co2"] = round(cum, 2)
    sources = data_sources(df)
    return {
        "empty": False,
        "avoided_kg_co2": round(gen * factor, 2),
        "renewable_kwh": round(gen, 2),
        "self_consumed_kwh": round(selfc, 2),
        "renewable_share_pct": round(selfc / cons * 100, 1) if cons else 0,
        "solar_coverage_pct": round(gen / cons * 100, 1) if cons else 0,
        "shared_kwh": round(shared_kwh, 2),
        "shared_trades": len(shared),
        "shared_avoided_kg_co2": round(shared_kwh * factor, 2),
        "emission_factor": factor,
        "factor_source": src,
        "series": series,
        "data_sources": sources,
        "is_simulated": sources == ["simulated"],
        "assumptions": [
            f"Avoided emissions = solar generation × grid emission factor ({factor} kg CO₂/kWh).",
            "Assumes every kWh of solar (self-consumed or exported) displaces one kWh of average grid electricity.",
            "Energy shared via trades is a subset of the seller's generation and is NOT added again "
            "(no double counting). Buyers do not claim it.",
            "Renewable share = hourly self-consumed solar ÷ consumption.",
            "These are estimates. They are not verified or certified carbon credits.",
        ],
        "verified": False,
    }


def series_df(rows: list[dict]) -> pd.DataFrame:  # pragma: no cover - helper for notebooks
    return pd.DataFrame(rows)
