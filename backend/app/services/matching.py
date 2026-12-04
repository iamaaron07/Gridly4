"""Bridges database rows to the pure ai_engine matching module."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ai_engine import matching as engine
from app.models import Community, EnergyRequirement, MarketplaceOffer, Trade, TradeVerification


def profile(db: Session, c: Community) -> engine.CommunityProfile:
    # Reliability counts ONLY non-simulated verifications (real evidence).
    row = db.execute(
        select(func.count(TradeVerification.id), func.coalesce(func.sum(TradeVerification.delivered_kwh), 0),
               func.coalesce(func.sum(Trade.energy_kwh), 0))
        .join(Trade, Trade.id == TradeVerification.trade_id)
        .where(Trade.seller_community_id == c.id, TradeVerification.is_simulated.is_(False))
    ).one()
    return engine.CommunityProfile(
        id=c.id, name=c.name, grid_zone=c.grid_zone or "", latitude=c.latitude, longitude=c.longitude,
        retail_tariff=c.retail_tariff_per_kwh, export_tariff=c.export_tariff_per_kwh,
        preferences=c.preferences or {}, verified_trade_count=int(row[0]),
        verified_delivered_kwh=float(row[1]), verified_agreed_kwh=float(row[2]),
    )


def to_offer(db: Session, o: MarketplaceOffer, cache: dict) -> engine.OfferIn:
    p = cache.setdefault(o.community_id, profile(db, o.community))
    return engine.OfferIn(o.id, p, o.remaining_kwh, o.price_per_kwh, o.min_price_per_kwh,
                          o.window_start, o.window_end, o.renewable)


def to_req(db: Session, r: EnergyRequirement, cache: dict) -> engine.RequirementIn:
    p = cache.setdefault(r.community_id, profile(db, r.community))
    return engine.RequirementIn(r.id, p, r.remaining_kwh, r.max_price_per_kwh, r.window_start, r.window_end,
                                r.renewable_only)


def matches_for_requirement(db: Session, req: EnergyRequirement, include_ineligible: bool = False):
    offers = db.execute(
        select(MarketplaceOffer).where(MarketplaceOffer.status == "open", MarketplaceOffer.remaining_kwh > 0,
                                       MarketplaceOffer.community_id != req.community_id)
    ).scalars().all()
    cache: dict = {}
    r = to_req(db, req, cache)
    return engine.rank_matches([to_offer(db, o, cache) for o in offers], [r], include_ineligible)


def matches_for_offer(db: Session, offer: MarketplaceOffer, include_ineligible: bool = False):
    reqs = db.execute(
        select(EnergyRequirement).where(EnergyRequirement.status == "open", EnergyRequirement.remaining_kwh > 0,
                                        EnergyRequirement.community_id != offer.community_id)
    ).scalars().all()
    cache: dict = {}
    o = to_offer(db, offer, cache)
    return engine.rank_matches([o], [to_req(db, r, cache) for r in reqs], include_ineligible)


def matches_for_community(db: Session, community_id: int, limit: int = 50):
    """All eligible matches where the community is buyer or seller."""
    offers = db.execute(select(MarketplaceOffer).where(MarketplaceOffer.status == "open",
                                                       MarketplaceOffer.remaining_kwh > 0)).scalars().all()
    reqs = db.execute(select(EnergyRequirement).where(EnergyRequirement.status == "open",
                                                      EnergyRequirement.remaining_kwh > 0)).scalars().all()
    cache: dict = {}
    my_offers = [to_offer(db, o, cache) for o in offers if o.community_id == community_id]
    my_reqs = [to_req(db, r, cache) for r in reqs if r.community_id == community_id]
    other_offers = [to_offer(db, o, cache) for o in offers if o.community_id != community_id]
    other_reqs = [to_req(db, r, cache) for r in reqs if r.community_id != community_id]
    res = engine.rank_matches(my_offers, other_reqs) + engine.rank_matches(other_offers, my_reqs)
    return sorted(res, key=lambda m: m.score, reverse=True)[:limit]
