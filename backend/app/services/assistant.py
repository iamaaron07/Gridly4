"""Gridly4 energy assistant.

Intent routing is deterministic (keyword rules). Each intent calls real
backend services and returns an answer composed from the computed data plus
the data itself. If an Anthropic API key is configured AND the integration
test has passed, the answer text is rephrased by the LLM using ONLY the
computed facts; on any LLM error the deterministic answer is returned.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import timedelta

import httpx
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ai_engine.forecasting import summarise_net
from app.core.config import get_settings
from app.models import Community, EnergyRequirement, MarketplaceOffer, User
from app.services import battery as battery_svc
from app.services import carbon as carbon_svc
from app.services import finance as finance_svc
from app.services import forecasting as fc_svc
from app.services.energy_data import resolve_range
from app.services.integrations import is_connected
from app.services.matching import matches_for_community

log = logging.getLogger("gridly4.assistant")
TZ = "Asia/Kolkata"

INTENTS = [
    ("surplus_communities", [r"surplus", r"excess", r"spare energy", r"who (has|is) (selling|offering)"]),
    ("trade_match", [r"benefit from (a )?trad", r"trade with", r"match", r"partner", r"buy from", r"sell to"]),
    ("peak_demand", [r"peak"]),
    ("store_solar", [r"store", r"battery", r"charge"]),
    ("deficit", [r"deficit", r"shortage", r"short of", r"tomorrow"]),
    ("savings", [r"sav(e|ing)", r"cost", r"spend", r"expenditure", r"bill"]),
    ("carbon", [r"carbon", r"co2", r"co₂", r"emission"]),
]

SUGGESTIONS = [
    "Which communities have energy surplus?",
    "Which community could benefit from a trade with us?",
    "When is our expected peak demand?",
    "How much could our community save?",
    "Should we store excess solar energy?",
    "What is our predicted energy deficit tomorrow?",
]


def detect_intent(q: str) -> str:
    ql = q.lower()
    for name, pats in INTENTS:
        if any(re.search(p, ql) for p in pats):
            return name
    return "help"


def _ensure_forecasts(db: Session, c: Community, horizon: int = 48):
    out = {}
    for target in ("demand", "solar"):
        fc = fc_svc.latest_forecast(db, c.id, target)
        if fc is None or fc.horizon_hours < horizon:
            fc, _, _ = fc_svc.run_forecast(db, c, target, horizon)
        out[target] = fc
    return out


def _local(ts: str) -> pd.Timestamp:
    return pd.Timestamp(ts).tz_convert(TZ)


def _fmt(ts: str) -> str:
    return _local(ts).strftime("%a %d %b, %H:%M")


def answer(db: Session, user: User, question: str, community: Community | None) -> dict:
    intent = detect_intent(question)
    try:
        res = _HANDLERS[intent](db, user, community)
    except NeedCommunity:
        res = {"text": "Select one of your communities first so I can use its data.", "data": {}, "sources": []}
    res.update({"intent": intent, "engine": "deterministic-rules", "suggestions": SUGGESTIONS})
    s = get_settings()
    if s.anthropic_api_key and intent != "help" and is_connected(db, "llm_anthropic"):
        try:
            res["text"] = _rephrase(question, res)
            res["engine"] = f"deterministic-rules + {s.anthropic_model} phrasing"
        except Exception as e:  # noqa: BLE001
            log.warning("LLM phrasing failed, returning deterministic answer: %s", e)
            res["llm_error"] = str(e)[:300]
    return res


class NeedCommunity(Exception):
    pass


def _need(c):
    if c is None:
        raise NeedCommunity
    return c


def h_surplus(db, user, c):
    rows = db.execute(
        select(Community.id, Community.name, Community.community_type, func.sum(MarketplaceOffer.remaining_kwh),
               func.min(MarketplaceOffer.price_per_kwh), func.count(MarketplaceOffer.id))
        .join(MarketplaceOffer, MarketplaceOffer.community_id == Community.id)
        .where(MarketplaceOffer.status == "open", MarketplaceOffer.remaining_kwh > 0)
        .group_by(Community.id).order_by(func.sum(MarketplaceOffer.remaining_kwh).desc())
    ).all()
    if not rows:
        return {"text": "No community currently has an open surplus offer on the marketplace.", "data": {"rows": []},
                "sources": ["marketplace_offers"]}
    lines = [f"• {r[1]} ({r[2]}): {r[3]:.0f} kWh across {r[5]} open offer(s), from {r[4]:.2f}/kWh" for r in rows[:6]]
    return {"text": "Communities with open surplus offers right now:\n" + "\n".join(lines),
            "data": {"rows": [{"community_id": r[0], "name": r[1], "kwh": round(r[3], 1), "min_price": r[4],
                               "offers": r[5]} for r in rows]}, "sources": ["marketplace_offers (open)"],
            "link": "/marketplace"}


def h_match(db, user, c):
    c = _need(c)
    ms = matches_for_community(db, c.id, limit=5)
    if not ms:
        has = db.execute(select(func.count()).select_from(EnergyRequirement).where(
            EnergyRequirement.community_id == c.id, EnergyRequirement.status == "open")).scalar_one()
        hint = "" if has else " Publish an energy requirement or offer so the matching engine has something to match."
        return {"text": f"No eligible matches found for {c.name} at the moment.{hint}", "data": {"matches": []},
                "sources": ["matching engine"]}
    lines = []
    for m in ms:
        role = "buy from" if m.buyer_id == c.id else "sell to"
        other = m.seller_name if m.buyer_id == c.id else m.buyer_name
        benefit = m.buyer_benefit if m.buyer_id == c.id else m.seller_benefit
        lines.append(f"• {role} {other}: score {m.score:.0f}/100, {m.matched_kwh:.0f} kWh at "
                     f"{m.proposed_price_per_kwh:.2f}/kWh, est. benefit {benefit:,.0f} {c.currency}")
    best = ms[0]
    return {"text": f"Best trading opportunities for {c.name}:\n" + "\n".join(lines) +
                    f"\n\nWhy the top match: {best.summary}",
            "data": {"matches": [m.to_dict() for m in ms]}, "sources": ["matching engine (weighted rules)"],
            "link": "/marketplace"}


def h_peak(db, user, c):
    c = _need(c)
    f = _ensure_forecasts(db, c)
    pts = sorted(f["demand"].points, key=lambda p: p["value"], reverse=True)[:3]
    text = (f"Forecast peak demand for {c.name} (model {f['demand'].model_name}, generated "
            f"{_fmt(f['demand'].created_at.isoformat())}):\n" +
            "\n".join(f"• {_fmt(p['ts'])}: {p['value']:.1f} kWh (range {p['lower']:.1f}–{p['upper']:.1f})" for p in pts))
    if f["demand"].data_basis != "historical":
        text += "\n\nNote: this forecast was trained on simulated demo data."
    return {"text": text, "data": {"peaks": pts}, "sources": [f"forecast #{f['demand'].id}"], "link": "/forecasting"}


def h_deficit(db, user, c):
    c = _need(c)
    f = _ensure_forecasts(db, c, 48)
    start_local = _local(f["demand"].points[0]["ts"]).normalize() + timedelta(days=1)
    end_local = start_local + timedelta(days=1)
    d = [p for p in f["demand"].points if start_local <= _local(p["ts"]) < end_local]
    s = [p for p in f["solar"].points if start_local <= _local(p["ts"]) < end_local]
    net = summarise_net(d, s)
    if not net["rows"]:
        return {"text": "The current forecast doesn't cover the next calendar day yet.", "data": {}, "sources": []}
    text = (f"For {start_local:%a %d %b} (the day after the latest data), {c.name} is forecast to have a "
            f"deficit of {net['deficit_kwh']:.0f} kWh and a surplus of {net['surplus_kwh']:.0f} kWh. "
            f"Energy needed after the solar window (storage opportunity): {net['battery_need_kwh']:.0f} kWh.")
    if net["deficit_kwh"] > 0:
        text += " You could publish an energy requirement on the marketplace for the deficit hours."
    return {"text": text, "data": {k: v for k, v in net.items() if k != "rows"},
            "sources": [f"forecast #{f['demand'].id}", f"forecast #{f['solar'].id}"], "link": "/forecasting"}


def h_savings(db, user, c):
    c = _need(c)
    start, end = resolve_range(db, c.id, None, None, 30)
    fin = finance_svc.compute(db, c, start, end, "monthly")
    if fin["empty"]:
        return {"text": "No energy data in the last 30 days to calculate savings.", "data": {}, "sources": []}
    k = {x["key"]: x for x in fin["kpis"]}
    text = (f"Over the last 30 days of data, {c.name}'s estimated savings versus the no-solar baseline are "
            f"{k['savings']['value']:,.0f} {c.currency} (baseline {k['baseline_cost']['value']:,.0f}, net cost "
            f"{k['optimised_cost']['value']:,.0f}). Projected next-30-day net cost: "
            f"{fin['projection']['next_30_days_cost']:,.0f} {c.currency}.")
    ms = matches_for_community(db, c.id, limit=1)
    if ms:
        m = ms[0]
        ben = m.buyer_benefit if m.buyer_id == c.id else m.seller_benefit
        text += f" The best open marketplace match could add about {ben:,.0f} {c.currency}."
    if "simulated" in fin["data_sources"]:
        text += " (Based on simulated demo data.)"
    return {"text": text, "data": {"kpis": fin["kpis"], "projection": fin["projection"]},
            "sources": ["financial analytics"], "link": "/finance"}


def h_store(db, user, c):
    c = _need(c)
    if battery_svc.count(db, c.id) == 0:
        f = _ensure_forecasts(db, c)
        net = summarise_net(f["demand"].points, f["solar"].points)
        return {"text": f"{c.name} has no battery configured. Forecast surplus over the next "
                        f"{f['demand'].horizon_hours} h is {net['surplus_kwh']:.0f} kWh — consider offering it on "
                        f"the marketplace instead.", "data": {"surplus_kwh": net["surplus_kwh"]},
                "sources": ["forecasts"], "link": "/marketplace"}
    _ensure_forecasts(db, c)
    sch = battery_svc.schedule(db, c)
    if not sch.get("available"):
        return {"text": sch["reason"], "data": {}, "sources": []}
    verdict = "Yes" if sch["should_store_surplus"] else "Not much benefit right now"
    text = (f"{verdict}. Recommended plan for {sch['battery']} (current SoC {sch['current_soc_pct']:.0f}%): store "
            f"{sch['energy_to_store_kwh']:.0f} kWh in {len(sch['charge_windows'])} surplus hour(s) and discharge "
            f"{sch['energy_to_discharge_kwh']:.0f} kWh in {len(sch['discharge_windows'])} deficit hour(s)")
    if sch["deficit_covered_pct"] is not None:
        text += f", covering {sch['deficit_covered_pct']:.0f}% of the forecast deficit"
    text += ". This is a recommendation only; Gridly4 does not control the battery."
    return {"text": text, "data": sch, "sources": ["battery schedule (greedy rules)", "forecasts"], "link": "/battery"}


def h_carbon(db, user, c):
    c = _need(c)
    start, end = resolve_range(db, c.id, None, None, 30)
    r = carbon_svc.compute(db, c, start, end)
    if r["empty"]:
        return {"text": "No data for carbon estimates.", "data": {}, "sources": []}
    return {"text": f"Last 30 days: {c.name} generated {r['renewable_kwh']:,.0f} kWh of solar, avoiding an "
                    f"estimated {r['avoided_kg_co2']/1000:,.1f} t CO₂ at {r['emission_factor']} kg/kWh. Renewable "
                    f"share of consumption: {r['renewable_share_pct']}%. These are estimates, not certified credits.",
            "data": {k: v for k, v in r.items() if k != "series"}, "sources": ["carbon intelligence"], "link": "/carbon"}


def h_help(db, user, c):
    return {"text": "I answer questions using Gridly4's own data: marketplace offers, matching, forecasts, "
                    "financial analytics, battery schedules and carbon estimates. Try one of the suggestions.",
            "data": {}, "sources": []}


_HANDLERS = {"surplus_communities": h_surplus, "trade_match": h_match, "peak_demand": h_peak,
             "store_solar": h_store, "deficit": h_deficit, "savings": h_savings, "carbon": h_carbon, "help": h_help}


def _rephrase(question: str, res: dict) -> str:
    s = get_settings()
    facts = json.dumps({"draft_answer": res["text"], "data": res.get("data", {})}, default=str)[:12000]
    body = {
        "model": s.anthropic_model, "max_tokens": 600,
        "system": "You are Gridly4's energy assistant. Rewrite the draft answer clearly and concisely for a "
                  "community energy manager. Use ONLY facts present in the provided JSON. Do not invent numbers, "
                  "integrations or confirmations. Keep any statement that data is simulated.",
        "messages": [{"role": "user", "content": f"Question: {question}\n\nFacts JSON: {facts}"}],
    }
    r = httpx.post("https://api.anthropic.com/v1/messages", json=body, timeout=30,
                   headers={"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01"})
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json()["content"])
