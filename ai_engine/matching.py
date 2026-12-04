"""Deterministic, explainable community-to-community matching.

This is a rule-based weighted scoring model (not machine learning). Each factor
is scored 0..1, multiplied by its weight and summed to a 0..100 score. Hard
constraints (no time overlap, price far above budget, configured grid-zone
restriction, renewable-only mismatch, distance limit) make a pair ineligible
and are reported as such rather than silently hidden.

The ``WEIGHTS`` dict and ``score_pair`` signature are the extension points for
replacing this with an optimiser or learned ranking model later.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import datetime

ENGINE_NAME = "weighted-rules"
ENGINE_VERSION = "1.0.0"

WEIGHTS = {
    "quantity": 0.25,
    "time": 0.25,
    "price": 0.20,
    "location": 0.15,
    "reliability": 0.10,
    "preferences": 0.05,
}
DEFAULT_MAX_DISTANCE_KM = 250.0
PRICE_TOLERANCE = 0.05  # offers up to 5% above budget are shown as negotiable


@dataclass
class CommunityProfile:
    id: int
    name: str
    grid_zone: str
    latitude: float | None
    longitude: float | None
    retail_tariff: float
    export_tariff: float
    preferences: dict = field(default_factory=dict)
    # verified delivery history: (delivered_kwh, agreed_kwh) totals for completed trades
    verified_delivered_kwh: float = 0.0
    verified_agreed_kwh: float = 0.0
    verified_trade_count: int = 0


@dataclass
class OfferIn:
    id: int
    community: CommunityProfile
    remaining_kwh: float
    price_per_kwh: float
    min_price_per_kwh: float | None
    window_start: datetime
    window_end: datetime
    renewable: bool


@dataclass
class RequirementIn:
    id: int
    community: CommunityProfile
    remaining_kwh: float
    max_price_per_kwh: float
    window_start: datetime
    window_end: datetime
    renewable_only: bool


@dataclass
class FactorScore:
    factor: str
    weight: float
    score: float
    contribution: float
    explanation: str


@dataclass
class MatchResult:
    offer_id: int
    requirement_id: int
    seller_id: int
    seller_name: str
    buyer_id: int
    buyer_name: str
    eligible: bool
    score: float
    matched_kwh: float
    proposed_price_per_kwh: float
    overlap_start: str | None
    overlap_end: str | None
    overlap_hours: float
    distance_km: float | None
    buyer_benefit: float
    seller_benefit: float
    factors: list[FactorScore]
    summary: str
    limitations: list[str]
    engine: str = f"{ENGINE_NAME}@{ENGINE_VERSION}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["factors"] = [asdict(f) for f in self.factors]
        return d


def haversine_km(lat1, lon1, lat2, lon2) -> float | None:
    if None in (lat1, lon1, lat2, lon2):
        return None
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def score_pair(offer: OfferIn, req: RequirementIn) -> MatchResult:
    seller, buyer = offer.community, req.community
    limitations: list[str] = []
    blockers: list[str] = []
    factors: list[FactorScore] = []

    if seller.id == buyer.id:
        blockers.append("Offer and requirement belong to the same community.")

    # --- time window overlap -------------------------------------------------
    start = max(offer.window_start, req.window_start)
    end = min(offer.window_end, req.window_end)
    overlap_h = max(0.0, (end - start).total_seconds() / 3600)
    req_h = max((req.window_end - req.window_start).total_seconds() / 3600, 1e-9)
    time_score = min(1.0, overlap_h / req_h)
    if overlap_h <= 0:
        blockers.append("Time windows do not overlap.")
        time_expl = "No overlap between the offer window and the requirement window."
    else:
        time_expl = f"{overlap_h:.1f} h overlap covers {time_score*100:.0f}% of the {req_h:.1f} h requirement window."
    factors.append(FactorScore("time", WEIGHTS["time"], time_score, 0, time_expl))

    # --- quantity -------------------------------------------------------------
    matched = min(offer.remaining_kwh, req.remaining_kwh)
    qty_score = matched / req.remaining_kwh if req.remaining_kwh > 0 else 0.0
    qty_expl = (
        f"Offer can supply {matched:.1f} of the {req.remaining_kwh:.1f} kWh required "
        f"({qty_score*100:.0f}%)."
    )
    if qty_score < 1:
        limitations.append(f"Partial fill: {req.remaining_kwh - matched:.1f} kWh would remain unmet.")
    factors.append(FactorScore("quantity", WEIGHTS["quantity"], qty_score, 0, qty_expl))

    # --- price ------------------------------------------------------------------
    ask, budget = offer.price_per_kwh, req.max_price_per_kwh
    if ask <= budget:
        # 0.6 for just-within-budget, up to 1.0 when ask is 30%+ below budget
        headroom = (budget - ask) / budget
        price_score = 0.6 + 0.4 * min(1.0, headroom / 0.3)
        price_expl = f"Ask {ask:.2f} is within the buyer's maximum {budget:.2f} ({headroom*100:.0f}% headroom)."
        proposed = ask
    elif ask <= budget * (1 + PRICE_TOLERANCE):
        price_score = 0.3
        price_expl = f"Ask {ask:.2f} is {((ask/budget)-1)*100:.1f}% above budget {budget:.2f}; negotiable."
        floor = offer.min_price_per_kwh or ask
        proposed = budget if floor <= budget else ask
        limitations.append("Price exceeds the buyer's stated maximum; acceptance requires negotiation.")
    else:
        price_score = 0.0
        price_expl = f"Ask {ask:.2f} exceeds the buyer's maximum {budget:.2f} by more than {PRICE_TOLERANCE*100:.0f}%."
        proposed = ask
        blockers.append("Price is above the buyer's acceptable range.")
    factors.append(FactorScore("price", WEIGHTS["price"], price_score, 0, price_expl))

    # --- location / network -----------------------------------------------------
    dist = haversine_km(seller.latitude, seller.longitude, buyer.latitude, buyer.longitude)
    max_d = float(buyer.preferences.get("max_distance_km") or DEFAULT_MAX_DISTANCE_KM)
    same_zone = bool(seller.grid_zone) and seller.grid_zone == buyer.grid_zone
    zone_only = bool(buyer.preferences.get("same_grid_zone_only")) or bool(
        seller.preferences.get("same_grid_zone_only")
    )
    if same_zone:
        loc_score = 1.0
        loc_expl = f"Both communities are in grid zone '{seller.grid_zone}'."
    elif dist is not None:
        loc_score = max(0.0, 1 - dist / max_d)
        loc_expl = f"Different grid zones; {dist:.0f} km apart (limit {max_d:.0f} km)."
        if dist > max_d:
            blockers.append(f"Distance {dist:.0f} km exceeds the configured limit of {max_d:.0f} km.")
    else:
        loc_score = 0.5
        loc_expl = "Location unknown for one party; neutral score applied."
        limitations.append("Network compatibility could not be assessed (missing coordinates).")
    if zone_only and not same_zone:
        blockers.append("A party requires same-grid-zone trading only.")
    if not same_zone:
        limitations.append("Cross-zone trades may require wheeling arrangements with the distribution utility.")
    factors.append(FactorScore("location", WEIGHTS["location"], loc_score, 0, loc_expl))

    # --- reliability ------------------------------------------------------------
    if seller.verified_trade_count > 0 and seller.verified_agreed_kwh > 0:
        rel_score = min(1.0, seller.verified_delivered_kwh / seller.verified_agreed_kwh)
        rel_expl = (
            f"Seller delivered {rel_score*100:.0f}% of agreed energy across "
            f"{seller.verified_trade_count} verified trade(s)."
        )
    else:
        rel_score = 0.5
        rel_expl = "No verified delivery history for the seller; neutral score applied."
        limitations.append("Seller reliability is unproven (no verified trades).")
    factors.append(FactorScore("reliability", WEIGHTS["reliability"], rel_score, 0, rel_expl))

    # --- preferences -------------------------------------------------------------
    pref_score = 1.0
    pref_notes = []
    if req.renewable_only and not offer.renewable:
        blockers.append("Buyer requires renewable energy; offer is not marked renewable.")
        pref_score = 0.0
        pref_notes.append("renewable requirement not met")
    elif req.renewable_only:
        pref_notes.append("renewable requirement met")
    pmin = seller.preferences.get("min_price")
    if pmin is not None and proposed < float(pmin):
        pref_score -= 0.5
        pref_notes.append(f"below seller's preferred minimum {float(pmin):.2f}")
    pref_score = max(0.0, pref_score)
    pref_expl = "; ".join(pref_notes) or "No conflicting preferences."
    factors.append(FactorScore("preferences", WEIGHTS["preferences"], pref_score, 0, pref_expl))

    total = 0.0
    for f in factors:
        f.contribution = round(f.weight * f.score * 100, 2)
        f.score = round(f.score, 4)
        total += f.contribution
    eligible = not blockers
    score = round(total, 1) if eligible else 0.0

    buyer_benefit = round(matched * (buyer.retail_tariff - proposed), 2)
    seller_benefit = round(matched * (proposed - seller.export_tariff), 2)
    if buyer_benefit < 0:
        limitations.append("Proposed price is above the buyer's grid tariff; no saving versus grid supply.")
    if seller_benefit < 0:
        limitations.append("Proposed price is below the seller's export tariff.")

    if eligible:
        top = sorted(factors, key=lambda f: f.contribution, reverse=True)[:2]
        summary = (
            f"{seller.name} → {buyer.name}: score {score:.0f}/100. Strongest factors: "
            + ", ".join(f"{t.factor} ({t.contribution:.0f} pts)" for t in top)
            + f". Est. buyer saving {buyer_benefit:,.0f} vs grid tariff."
        )
    else:
        summary = "Not eligible: " + " ".join(blockers)

    return MatchResult(
        offer_id=offer.id,
        requirement_id=req.id,
        seller_id=seller.id,
        seller_name=seller.name,
        buyer_id=buyer.id,
        buyer_name=buyer.name,
        eligible=eligible,
        score=score,
        matched_kwh=round(matched, 3),
        proposed_price_per_kwh=round(proposed, 4),
        overlap_start=start.isoformat() if overlap_h > 0 else None,
        overlap_end=end.isoformat() if overlap_h > 0 else None,
        overlap_hours=round(overlap_h, 2),
        distance_km=None if dist is None else round(dist, 1),
        buyer_benefit=buyer_benefit,
        seller_benefit=seller_benefit,
        factors=factors,
        summary=summary,
        limitations=blockers + limitations if not eligible else limitations,
    )


def rank_matches(offers: list[OfferIn], reqs: list[RequirementIn], include_ineligible: bool = False) -> list[MatchResult]:
    results = [score_pair(o, r) for o in offers for r in reqs if o.community.id != r.community.id]
    if not include_ineligible:
        results = [r for r in results if r.eligible]
    return sorted(results, key=lambda m: (m.eligible, m.score), reverse=True)
