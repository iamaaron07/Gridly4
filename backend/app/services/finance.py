"""Financial analytics. Every KPI returns its value, formula, inputs and nature.

Natures:
* estimated – calculated from energy records × configured tariffs
* simulated – from simulated trades/settlements
* actual    – confirmed by an external payment/billing source (none yet)
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Community, Trade
from app.services.energy_data import battery_series, data_sources, hourly_frame

ACTIVE_TRADE = ("accepted", "awaiting_verification", "verified", "settlement_pending", "settled")


def _kpi(key, label, value, formula, inputs, nature, unit):
    return {"key": key, "label": label, "value": round(float(value), 2), "formula": formula, "inputs": inputs,
            "nature": nature, "unit": unit}


def _trades(db: Session, community_id: int, start: datetime, end: datetime) -> list[Trade]:
    return list(db.execute(select(Trade).where(
        (Trade.seller_community_id == community_id) | (Trade.buyer_community_id == community_id),
        Trade.delivery_start >= start, Trade.delivery_start < end, Trade.status.in_(ACTIVE_TRADE),
    )).scalars())


def _with_battery(db: Session, df: pd.DataFrame, community_id: int, start, end) -> tuple[pd.DataFrame, bool]:
    bat = battery_series(db, community_id, start, end)
    if not bat:
        df = df.assign(charge=0.0, discharge=0.0)
        return df, False
    b = pd.DataFrame(bat)
    b["ts"] = pd.to_datetime(b["ts"], utc=True)
    b = b.groupby("ts")[["charge_kwh", "discharge_kwh"]].sum()
    df = df.join(b, how="left").fillna({"charge_kwh": 0.0, "discharge_kwh": 0.0})
    return df.rename(columns={"charge_kwh": "charge", "discharge_kwh": "discharge"}), True


def compute(db: Session, c: Community, start: datetime, end: datetime, granularity: str = "monthly") -> dict:
    df = hourly_frame(db, c.id, start, end)
    sources = data_sources(df)
    if df.empty:
        return {"empty": True, "kpis": [], "series": [], "assumptions": [], "data_sources": [],
                "range": {"start": start.isoformat(), "end": end.isoformat()}}
    df, has_battery = _with_battery(db, df, c.id, start, end)
    # Net position after battery: positive = export to grid, negative = import from grid
    df["net_after"] = df["generation"] - df["consumption"] - df["charge"] + df["discharge"]
    df["imp"] = (-df["net_after"]).clip(lower=0)
    df["exp"] = df["net_after"].clip(lower=0)

    trades = _trades(db, c.id, start, end)
    bought = [t for t in trades if t.buyer_community_id == c.id]
    sold = [t for t in trades if t.seller_community_id == c.id]
    r, x = c.retail_tariff_per_kwh, c.export_tariff_per_kwh

    cons = float(df["consumption"].sum())
    gen = float(df["generation"].sum())
    imp, exp = float(df["imp"].sum()), float(df["exp"].sum())
    b_kwh, b_val = sum(t.energy_kwh for t in bought), sum(t.total_value for t in bought)
    s_kwh, s_val = sum(t.energy_kwh for t in sold), sum(t.total_value for t in sold)
    imp_net = max(imp - b_kwh, 0.0)
    exp_net = max(exp - s_kwh, 0.0)
    baseline = cons * r
    grid_cost = imp_net * r
    export_rev = exp_net * x
    optimised = grid_cost + b_val - export_rev - s_val
    savings = baseline - optimised
    trade_nature = "simulated" if any(t.is_simulated for t in trades) or not trades else "estimated"
    data_nature = "simulated" if sources == ["simulated"] else "estimated"

    kpis = [
        _kpi("baseline_cost", "Baseline cost (no solar, no trading)", baseline,
             "total consumption × retail tariff", {"consumption_kwh": round(cons, 2), "retail_tariff": r},
             data_nature, c.currency),
        _kpi("grid_cost", "Estimated grid electricity expenditure", grid_cost,
             "max(grid import − energy bought via trades, 0) × retail tariff",
             {"grid_import_kwh": round(imp, 2), "traded_in_kwh": round(b_kwh, 2), "retail_tariff": r},
             data_nature, c.currency),
        _kpi("trade_expenditure", "Community trading expenditure", b_val, "Σ value of trades bought (active)",
             {"trades": len(bought), "kwh": round(b_kwh, 2)}, trade_nature, c.currency),
        _kpi("trade_revenue", "Energy sales revenue (trades)", s_val, "Σ value of trades sold (active)",
             {"trades": len(sold), "kwh": round(s_kwh, 2)}, trade_nature, c.currency),
        _kpi("export_revenue", "Grid export credit", export_rev,
             "max(grid export − energy sold via trades, 0) × export tariff",
             {"grid_export_kwh": round(exp, 2), "traded_out_kwh": round(s_kwh, 2), "export_tariff": x},
             data_nature, c.currency),
        _kpi("optimised_cost", "Net energy cost (optimised)", optimised,
             "grid cost + trade expenditure − export credit − trade revenue", {}, data_nature, c.currency),
        _kpi("savings", "Estimated savings vs baseline", savings, "baseline cost − net energy cost", {},
             data_nature, c.currency),
        _kpi("cost_per_kwh", "Net cost per kWh consumed", optimised / cons if cons else 0,
             "net energy cost ÷ total consumption", {"consumption_kwh": round(cons, 2)}, data_nature,
             f"{c.currency}/kWh"),
    ]

    # Time series
    rule = {"daily": "D", "weekly": "W-MON", "monthly": "MS"}.get(granularity, "D")
    local = df.copy()
    local.index = local.index.tz_convert("Asia/Kolkata")
    g = local.resample(rule, label="left", closed="left").agg({"consumption": "sum", "imp": "sum", "exp": "sum"})
    tb = pd.Series(0.0, index=g.index)
    tbk = pd.Series(0.0, index=g.index)
    ts_ = pd.Series(0.0, index=g.index)
    tsk = pd.Series(0.0, index=g.index)
    for t in trades:
        bucket = pd.Timestamp(t.delivery_start).tz_convert("Asia/Kolkata")
        idx = g.index[g.index <= bucket]
        if len(idx) == 0:
            continue
        k = idx[-1]
        if t.buyer_community_id == c.id:
            tb[k] += t.total_value
            tbk[k] += t.energy_kwh
        else:
            ts_[k] += t.total_value
            tsk[k] += t.energy_kwh
    series = []
    for k, row in g.iterrows():
        bl = row.consumption * r
        gc = max(row.imp - tbk[k], 0) * r
        er = max(row.exp - tsk[k], 0) * x
        opt = gc + tb[k] - er - ts_[k]
        series.append({"period": k.isoformat(), "baseline_cost": round(bl, 2), "grid_cost": round(gc, 2),
                       "trade_expenditure": round(tb[k], 2), "trade_revenue": round(ts_[k], 2),
                       "export_revenue": round(er, 2), "net_cost": round(opt, 2), "savings": round(bl - opt, 2),
                       "consumption_kwh": round(row.consumption, 2)})

    # Projection: trailing 28-day average daily net cost × 30
    tail_start = df.index.max() - pd.Timedelta(days=28)
    tail = df[df.index > tail_start]
    days = max((tail.index.max() - tail.index.min()).total_seconds() / 86400, 1)
    tail_cost = (tail["imp"].sum() * r - tail["exp"].sum() * x) / days
    projection = {
        "next_30_days_cost": round(tail_cost * 30, 2),
        "method": "Trailing 28-day average daily (grid import × retail − export × export tariff) × 30. "
                  "Excludes future trades.",
        "nature": data_nature,
    }
    assumptions = [
        f"Retail tariff {r:.2f} {c.currency}/kWh and export tariff {x:.2f} {c.currency}/kWh are configured values "
        "for this community, not fetched from a utility.",
        "Grid import/export is computed hourly from net consumption minus generation"
        + (", after simulated battery charge/discharge." if has_battery else "."),
        "Energy traded with other communities is assumed to displace grid import (buyer) and grid export (seller).",
        "Fixed charges, demand charges, taxes and wheeling fees are not modelled.",
    ]
    if sources == ["simulated"]:
        assumptions.insert(0, "All energy data in this range is SIMULATED demo data.")
    return {
        "empty": False, "currency": c.currency, "kpis": kpis, "series": series, "projection": projection,
        "assumptions": assumptions, "data_sources": sources, "has_battery": has_battery,
        "trades": [{"id": t.id, "reference": t.reference, "side": "buy" if t.buyer_community_id == c.id else "sell",
                    "energy_kwh": t.energy_kwh, "value": t.total_value, "status": t.status,
                    "is_simulated": t.is_simulated, "delivery_start": t.delivery_start.isoformat()} for t in trades],
        "range": {"start": start.isoformat(), "end": end.isoformat()},
        "totals": {"consumption_kwh": round(cons, 2), "generation_kwh": round(gen, 2), "grid_import_kwh": round(imp, 2),
                   "grid_export_kwh": round(exp, 2)},
    }


def default_window(end: datetime, days: int) -> tuple[datetime, datetime]:
    return end - timedelta(days=days), end
