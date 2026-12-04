"""Trade proposal and trade lifecycle state machine.

Proposal: proposed → accepted | rejected | cancelled
Trade:    accepted → awaiting_verification → verified → settlement_pending → settled
          (cancelled from accepted/awaiting_verification; failed from awaiting_verification/settlement_pending)

Rules that protect honesty:
* Verification uses imported/live meter records for BOTH parties when they
  exist for the delivery window (method 'meter_data'); otherwise it is a
  labelled simulation (method 'simulated').
* Settlement is always simulated until a payment provider flow is
  implemented; the record and the trade are labelled accordingly.
"""
from __future__ import annotations

import secrets
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ai_engine import matching as engine
from app.core.deps import ROLE_LEVELS, membership_role
from app.core.enums import TRADE_TRANSITIONS, TradeStatus
from app.models import (
    CommunityMembership,
    ConsumptionRecord,
    EnergyRequirement,
    FinancialRecord,
    GenerationRecord,
    MarketplaceOffer,
    Role,
    SettlementRecord,
    Trade,
    TradeProposal,
    TradeStatusEvent,
    TradeVerification,
    User,
)
from app.services import blockchain
from app.services.audit import audit, notify
from app.services.matching import to_offer, to_req

TRADING_ROLE = "energy_manager"
VERIFY_TOLERANCE = 0.98


def _require_trading_role(db: Session, user: User, community_id: int) -> None:
    role = membership_role(db, user, community_id)
    if role is None or ROLE_LEVELS[role] < ROLE_LEVELS[TRADING_ROLE]:
        raise HTTPException(403, "Requires energy_manager or community_admin role in the community")


def community_managers(db: Session, community_id: int) -> list[int]:
    return list(db.execute(
        select(CommunityMembership.user_id).join(Role, Role.id == CommunityMembership.role_id)
        .where(CommunityMembership.community_id == community_id,
               Role.name.in_(["community_admin", "energy_manager"]))
    ).scalars())


# --------------------------------------------------------------------------- proposals
def create_proposal(db: Session, user: User, offer_id: int, requirement_id: int | None, buyer_community_id: int | None,
                    energy_kwh: float, price_per_kwh: float | None, delivery_start, delivery_end,
                    message: str = "") -> TradeProposal:
    offer = db.get(MarketplaceOffer, offer_id)
    if offer is None or offer.status != "open":
        raise HTTPException(400, "Offer is not open")
    req = None
    if requirement_id is not None:
        req = db.get(EnergyRequirement, requirement_id)
        if req is None or req.status != "open":
            raise HTTPException(400, "Requirement is not open")
        buyer_community_id = req.community_id
    if buyer_community_id is None:
        raise HTTPException(400, "buyer_community_id or requirement_id is required")
    if buyer_community_id == offer.community_id:
        raise HTTPException(400, "A community cannot trade with itself")

    # The proposer must be a trader in one of the two communities
    seller_role = membership_role(db, user, offer.community_id)
    buyer_role = membership_role(db, user, buyer_community_id)
    def ok(r): return r is not None and ROLE_LEVELS[r] >= ROLE_LEVELS[TRADING_ROLE]
    if not (ok(seller_role) or ok(buyer_role)):
        raise HTTPException(403, "You must be an energy manager or admin of the buying or selling community")

    if energy_kwh <= 0 or energy_kwh > offer.remaining_kwh + 1e-9:
        raise HTTPException(400, f"Energy must be between 0 and the offer's remaining {offer.remaining_kwh:.2f} kWh")
    if req is not None and energy_kwh > req.remaining_kwh + 1e-9:
        raise HTTPException(400, f"Energy exceeds the requirement's remaining {req.remaining_kwh:.2f} kWh")
    delivery_start = delivery_start or (req.window_start if req else offer.window_start)
    delivery_end = delivery_end or (req.window_end if req else offer.window_end)
    delivery_start, delivery_end = max(delivery_start, offer.window_start), min(delivery_end, offer.window_end)
    if delivery_end <= delivery_start:
        raise HTTPException(400, "Delivery window must overlap the offer window")
    price = price_per_kwh or offer.price_per_kwh
    if offer.min_price_per_kwh and price < offer.min_price_per_kwh:
        raise HTTPException(400, f"Price is below the seller's minimum {offer.min_price_per_kwh:.2f}")

    score, explanation = None, {}
    if req is not None:
        cache: dict = {}
        m = engine.score_pair(to_offer(db, offer, cache), to_req(db, req, cache))
        score, explanation = m.score, m.to_dict()

    p = TradeProposal(
        offer_id=offer.id, requirement_id=req.id if req else None, seller_community_id=offer.community_id,
        buyer_community_id=buyer_community_id, proposed_by_id=user.id, energy_kwh=energy_kwh, price_per_kwh=price,
        delivery_start=delivery_start, delivery_end=delivery_end, match_score=score, match_explanation=explanation,
        message=message, status="proposed",
    )
    # Proposing counts as acceptance by the proposer's side.
    if ok(seller_role):
        p.seller_decision, p.seller_decided_by_id = "accepted", user.id
    else:
        p.buyer_decision, p.buyer_decided_by_id = "accepted", user.id
    db.add(p)
    db.flush()
    other = buyer_community_id if ok(seller_role) else offer.community_id
    audit(db, "proposal.created", "trade_proposal", p.id, user.id, offer.community_id,
          {"energy_kwh": energy_kwh, "price": price, "buyer": buyer_community_id})
    notify(db, community_managers(db, other), "proposal", "New trade proposal",
           f"{energy_kwh:.1f} kWh at {price:.2f}/kWh awaits your decision.", f"/marketplace/proposals/{p.id}", other)
    return p


def decide_proposal(db: Session, user: User, p: TradeProposal, accept: bool) -> TradeProposal:
    if p.status != "proposed":
        raise HTTPException(400, f"Proposal is already {p.status}")
    sides = []
    for side, cid in (("seller", p.seller_community_id), ("buyer", p.buyer_community_id)):
        r = membership_role(db, user, cid)
        if r is not None and ROLE_LEVELS[r] >= ROLE_LEVELS[TRADING_ROLE] and getattr(p, f"{side}_decision") is None:
            sides.append(side)
    if not sides:
        raise HTTPException(403, "No pending decision for you on this proposal")
    side = sides[0]
    setattr(p, f"{side}_decision", "accepted" if accept else "rejected")
    setattr(p, f"{side}_decided_by_id", user.id)
    if not accept:
        p.status = "rejected"
        audit(db, "proposal.rejected", "trade_proposal", p.id, user.id, None, {"side": side})
        notify(db, community_managers(db, p.seller_community_id) + community_managers(db, p.buyer_community_id),
               "proposal", "Trade proposal rejected", f"Proposal #{p.id} was rejected by the {side}.",
               f"/marketplace/proposals/{p.id}")
        return p
    if p.seller_decision == "accepted" and p.buyer_decision == "accepted":
        _create_trade(db, user, p)
    return p


def _create_trade(db: Session, user: User, p: TradeProposal) -> Trade:
    # Lock only the listing rows (the eager-joined community is on the nullable side of an
    # outer join, which Postgres refuses to lock).
    offer = db.execute(select(MarketplaceOffer).where(MarketplaceOffer.id == p.offer_id)
                       .with_for_update(of=MarketplaceOffer)).scalar_one()
    if offer.status != "open" or offer.remaining_kwh + 1e-9 < p.energy_kwh:
        raise HTTPException(409, "Offer no longer has enough remaining energy")
    req = db.execute(select(EnergyRequirement).where(EnergyRequirement.id == p.requirement_id)
                     .with_for_update(of=EnergyRequirement)).scalar_one() if p.requirement_id else None
    if req is not None and (req.status != "open" or req.remaining_kwh + 1e-9 < p.energy_kwh):
        raise HTTPException(409, "Requirement no longer has enough remaining need")
    offer.remaining_kwh = round(offer.remaining_kwh - p.energy_kwh, 6)
    if offer.remaining_kwh <= 1e-6:
        offer.remaining_kwh, offer.status = 0.0, "matched"
    if req is not None:
        req.remaining_kwh = round(req.remaining_kwh - p.energy_kwh, 6)
        if req.remaining_kwh <= 1e-6:
            req.remaining_kwh, req.status = 0.0, "matched"
    p.status = "accepted"

    terms = {
        "proposal_id": p.id, "seller": p.seller.code, "buyer": p.buyer.code,
        "energy_kwh": round(p.energy_kwh, 6), "price_per_kwh": round(p.price_per_kwh, 6),
        "delivery_start": p.delivery_start.isoformat(), "delivery_end": p.delivery_end.isoformat(),
        "currency": p.seller.currency,
    }
    trade = Trade(
        reference=f"TRD-{datetime.now(UTC):%Y%m%d}-{secrets.token_hex(3).upper()}",
        proposal_id=p.id, seller_community_id=p.seller_community_id, buyer_community_id=p.buyer_community_id,
        energy_kwh=p.energy_kwh, price_per_kwh=p.price_per_kwh, total_value=round(p.energy_kwh * p.price_per_kwh, 2),
        currency=p.seller.currency, delivery_start=p.delivery_start, delivery_end=p.delivery_end,
        status="accepted", is_simulated=bool(p.seller.is_demo or p.buyer.is_demo),
        terms_hash=blockchain.canonical_hash(terms),
    )
    db.add(trade)
    db.flush()
    db.add(TradeStatusEvent(trade_id=trade.id, from_status=None, to_status="accepted", actor_id=user.id,
                            note="Both parties accepted the proposal; terms recorded."))
    db.refresh(trade)
    blockchain.record_event(db, trade, "trade_registered", {"terms": terms, "terms_hash": trade.terms_hash})
    audit(db, "trade.created", "trade", trade.id, user.id, p.seller_community_id,
          {"reference": trade.reference, "terms_hash": trade.terms_hash})
    notify(db, community_managers(db, p.seller_community_id) + community_managers(db, p.buyer_community_id),
           "trade", f"Trade {trade.reference} agreed", f"{trade.energy_kwh:.1f} kWh at {trade.price_per_kwh:.2f}/kWh.",
           f"/marketplace/trades/{trade.id}")
    return trade


def cancel_proposal(db: Session, user: User, p: TradeProposal) -> TradeProposal:
    if p.status != "proposed":
        raise HTTPException(400, f"Proposal is already {p.status}")
    if p.proposed_by_id != user.id and not user.is_platform_admin:
        raise HTTPException(403, "Only the proposer can withdraw a proposal")
    p.status = "cancelled"
    audit(db, "proposal.cancelled", "trade_proposal", p.id, user.id)
    return p


# --------------------------------------------------------------------------- trade transitions
def _transition(db: Session, user: User, trade: Trade, to: TradeStatus, note: str, simulated: bool = False,
                chain_payload: dict | None = None) -> None:
    current = TradeStatus(trade.status)
    if to not in TRADE_TRANSITIONS[current]:
        raise HTTPException(400, f"Cannot move trade from '{current.value}' to '{to.value}'")
    trade.status = to.value
    if simulated:
        trade.is_simulated = True
    db.add(TradeStatusEvent(trade_id=trade.id, from_status=current.value, to_status=to.value, actor_id=user.id,
                            note=note, is_simulated=simulated))
    blockchain.record_event(db, trade, "status_updated", {"status": to.value, **(chain_payload or {})})
    audit(db, f"trade.{to.value}", "trade", trade.id, user.id, trade.seller_community_id, {"note": note})
    notify(db, community_managers(db, trade.seller_community_id) + community_managers(db, trade.buyer_community_id),
           "trade", f"Trade {trade.reference}: {to.value.replace('_', ' ')}", note, f"/marketplace/trades/{trade.id}")


def _restore_listings(db: Session, trade: Trade) -> None:
    p = db.get(TradeProposal, trade.proposal_id)
    offer = db.get(MarketplaceOffer, p.offer_id)
    offer.remaining_kwh = min(offer.energy_kwh, offer.remaining_kwh + trade.energy_kwh)
    if offer.status == "matched" and offer.window_end > datetime.now(UTC):
        offer.status = "open"
    if p.requirement_id:
        req = db.get(EnergyRequirement, p.requirement_id)
        req.remaining_kwh = min(req.energy_kwh, req.remaining_kwh + trade.energy_kwh)
        if req.status == "matched" and req.window_end > datetime.now(UTC):
            req.status = "open"


def start_verification(db: Session, user: User, trade: Trade) -> Trade:
    _require_party(db, user, trade)
    _transition(db, user, trade, TradeStatus.AWAITING_VERIFICATION, "Awaiting delivery verification.")
    return trade


def _real_records_available(db: Session, community_id: int, start, end) -> bool:
    n_c = db.execute(select(func.count()).select_from(ConsumptionRecord).where(
        ConsumptionRecord.community_id == community_id, ConsumptionRecord.ts >= start, ConsumptionRecord.ts < end,
        ConsumptionRecord.source.in_(["csv_import", "live"]))).scalar_one()
    n_g = db.execute(select(func.count()).select_from(GenerationRecord).where(
        GenerationRecord.community_id == community_id, GenerationRecord.ts >= start, GenerationRecord.ts < end,
        GenerationRecord.source.in_(["csv_import", "live"]))).scalar_one()
    return n_c > 0 or n_g > 0


def _window_net(db: Session, community_id: int, start, end) -> float:
    c = db.execute(select(func.coalesce(func.sum(ConsumptionRecord.kwh), 0)).where(
        ConsumptionRecord.community_id == community_id, ConsumptionRecord.ts >= start,
        ConsumptionRecord.ts < end)).scalar_one()
    g = db.execute(select(func.coalesce(func.sum(GenerationRecord.kwh), 0)).where(
        GenerationRecord.community_id == community_id, GenerationRecord.ts >= start,
        GenerationRecord.ts < end)).scalar_one()
    return float(g) - float(c)


def verify(db: Session, user: User, trade: Trade, delivered_kwh: float | None = None) -> TradeVerification:
    _require_party(db, user, trade)
    if trade.status != "awaiting_verification":
        raise HTTPException(400, "Trade must be awaiting verification")
    s, e = trade.delivery_start, trade.delivery_end
    real = _real_records_available(db, trade.seller_community_id, s, e) and \
        _real_records_available(db, trade.buyer_community_id, s, e)
    if real:
        seller_export = max(_window_net(db, trade.seller_community_id, s, e), 0.0)
        buyer_import = max(-_window_net(db, trade.buyer_community_id, s, e), 0.0)
        delivered = min(seller_export, buyer_import, trade.energy_kwh)
        method, simulated = "meter_data", False
        evidence = {
            "seller_net_export_kwh": round(seller_export, 3), "buyer_net_import_kwh": round(buyer_import, 3),
            "note": "Consistency check of imported meter records in the delivery window. This is not a "
                    "settlement-grade measurement by the distribution utility.",
        }
    else:
        delivered = trade.energy_kwh if delivered_kwh is None else delivered_kwh
        method, simulated = "simulated", True
        evidence = {"note": "SIMULATED verification: no imported or live meter data exists for both parties in "
                            "the delivery window. No physical delivery was measured.",
                    "entered_delivered_kwh": delivered}
    passed = delivered >= trade.energy_kwh * VERIFY_TOLERANCE
    v = TradeVerification(trade_id=trade.id, method=method, delivered_kwh=round(delivered, 3), passed=passed,
                          is_simulated=simulated, evidence=evidence,
                          evidence_hash=blockchain.canonical_hash({"trade": trade.reference, **evidence,
                                                                   "delivered": delivered}),
                          verified_by_id=user.id)
    db.add(v)
    db.flush()
    label = "Simulated verification" if simulated else "Meter-data verification"
    if passed:
        _transition(db, user, trade, TradeStatus.VERIFIED, f"{label}: {delivered:.1f} kWh delivered.",
                    simulated, {"evidence_hash": v.evidence_hash})
    else:
        _transition(db, user, trade, TradeStatus.FAILED,
                    f"{label} failed: {delivered:.1f} of {trade.energy_kwh:.1f} kWh.", simulated,
                    {"evidence_hash": v.evidence_hash})
        _restore_listings(db, trade)
    return v


def initiate_settlement(db: Session, user: User, trade: Trade) -> SettlementRecord:
    _require_party(db, user, trade)
    if trade.status != "verified":
        raise HTTPException(400, "Trade must be verified before settlement")
    rec = SettlementRecord(trade_id=trade.id, amount=trade.total_value, currency=trade.currency,
                           method="simulated", status="pending", is_simulated=True)
    db.add(rec)
    _transition(db, user, trade, TradeStatus.SETTLEMENT_PENDING,
                "Simulated settlement initiated (no payment provider flow is implemented; no money moves).", True)
    return rec


def complete_settlement(db: Session, user: User, trade: Trade) -> SettlementRecord:
    _require_party(db, user, trade)
    if trade.status != "settlement_pending":
        raise HTTPException(400, "Trade has no pending settlement")
    rec = db.execute(select(SettlementRecord).where(SettlementRecord.trade_id == trade.id,
                                                    SettlementRecord.status == "pending")).scalar_one()
    rec.status, rec.settled_at = "settled", datetime.now(UTC)
    now = datetime.now(UTC)
    db.add(FinancialRecord(community_id=trade.buyer_community_id, trade_id=trade.id, record_type="trade_purchase",
                           nature="simulated", amount=trade.total_value, energy_kwh=trade.energy_kwh,
                           currency=trade.currency, occurred_at=trade.delivery_start,
                           description=f"Simulated settlement of {trade.reference} (purchase)"))
    db.add(FinancialRecord(community_id=trade.seller_community_id, trade_id=trade.id, record_type="trade_sale",
                           nature="simulated", amount=trade.total_value, energy_kwh=trade.energy_kwh,
                           currency=trade.currency, occurred_at=trade.delivery_start,
                           description=f"Simulated settlement of {trade.reference} (sale)"))
    _transition(db, user, trade, TradeStatus.SETTLED, "Simulated settlement completed. No real payment was made.",
                True, {})
    blockchain.record_event(db, trade, "settlement_recorded",
                            {"amount": trade.total_value, "simulated": True,
                             "settlement_hash": blockchain.canonical_hash({"trade": trade.reference,
                                                                          "amount": trade.total_value,
                                                                          "at": now.isoformat()})})
    return rec


def cancel_trade(db: Session, user: User, trade: Trade, reason: str) -> Trade:
    _require_party(db, user, trade)
    _transition(db, user, trade, TradeStatus.CANCELLED, f"Cancelled: {reason or 'no reason given'}")
    _restore_listings(db, trade)
    return trade


def _require_party(db: Session, user: User, trade: Trade) -> None:
    for cid in (trade.seller_community_id, trade.buyer_community_id):
        r = membership_role(db, user, cid)
        if r is not None and ROLE_LEVELS[r] >= ROLE_LEVELS[TRADING_ROLE]:
            return
    raise HTTPException(403, "Only energy managers/admins of the trading communities can do this")
