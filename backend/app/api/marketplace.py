from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import accessible_community_ids, check_community_access, get_current_user, membership_role
from app.models import (
    BlockchainTransaction,
    Community,
    EnergyRequirement,
    MarketplaceOffer,
    SettlementRecord,
    Trade,
    TradeProposal,
    TradeVerification,
    User,
)
from app.schemas import (
    CancelIn,
    ListingStatusUpdate,
    OfferCreate,
    PriceSuggestIn,
    ProposalCreate,
    RequirementCreate,
    VerifyIn,
)
from app.services import matching as match_svc
from app.services import pricing as pricing_svc
from app.services import trade_lifecycle as tl
from app.services.audit import audit

router = APIRouter(tags=["marketplace"])


def _expire(db: Session) -> None:
    """Close listings whose window has ended."""
    now = datetime.now(UTC)
    for m in (MarketplaceOffer, EnergyRequirement):
        for row in db.execute(select(m).where(m.status == "open", m.window_end < now)).scalars():
            row.status = "closed"


def offer_out(o: MarketplaceOffer, my_ids: set[int]) -> dict:
    return {"id": o.id, "community_id": o.community_id, "community_name": o.community.name,
            "community_type": o.community.community_type, "city": o.community.city, "grid_zone": o.community.grid_zone,
            "energy_kwh": o.energy_kwh, "remaining_kwh": o.remaining_kwh, "price_per_kwh": o.price_per_kwh,
            "min_price_per_kwh": o.min_price_per_kwh, "window_start": o.window_start.isoformat(),
            "window_end": o.window_end.isoformat(), "renewable": o.renewable, "status": o.status, "notes": o.notes,
            "is_demo": o.is_demo, "is_mine": o.community_id in my_ids, "created_at": o.created_at.isoformat()}


def req_out(r: EnergyRequirement, my_ids: set[int]) -> dict:
    return {"id": r.id, "community_id": r.community_id, "community_name": r.community.name,
            "community_type": r.community.community_type, "city": r.community.city, "grid_zone": r.community.grid_zone,
            "energy_kwh": r.energy_kwh, "remaining_kwh": r.remaining_kwh, "max_price_per_kwh": r.max_price_per_kwh,
            "window_start": r.window_start.isoformat(), "window_end": r.window_end.isoformat(),
            "renewable_only": r.renewable_only, "status": r.status, "notes": r.notes, "is_demo": r.is_demo,
            "is_mine": r.community_id in my_ids, "created_at": r.created_at.isoformat()}


def _filters(q, model, status, community_id, min_kwh, start, end, mine, my_ids):
    if status:
        q = q.where(model.status == status)
    if community_id:
        q = q.where(model.community_id == community_id)
    if min_kwh:
        q = q.where(model.remaining_kwh >= min_kwh)
    if start:
        q = q.where(model.window_end > start)
    if end:
        q = q.where(model.window_start < end)
    if mine:
        q = q.where(model.community_id.in_(my_ids))
    return q


# ----------------------------------------------------------------------------- offers
@router.get("/marketplace/offers")
def list_offers(status: str | None = "open", community_id: int | None = None, min_kwh: float | None = None,
                start: datetime | None = None, end: datetime | None = None, mine: bool = False,
                renewable: bool | None = None, max_price: float | None = None,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _expire(db)
    db.commit()
    my = set(accessible_community_ids(db, user)) if not user.is_platform_admin else {
        m.community_id for m in user.memberships}
    q = _filters(select(MarketplaceOffer), MarketplaceOffer, status, community_id, min_kwh, start, end, mine, my)
    if renewable is not None:
        q = q.where(MarketplaceOffer.renewable.is_(renewable))
    if max_price:
        q = q.where(MarketplaceOffer.price_per_kwh <= max_price)
    # Drafts are only visible to their own community
    q = q.where(or_(MarketplaceOffer.status != "draft", MarketplaceOffer.community_id.in_(my)))
    return [offer_out(o, my) for o in db.execute(q.order_by(MarketplaceOffer.window_start)).scalars()]


@router.post("/marketplace/offers", status_code=201)
def create_offer(body: OfferCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, body.community_id, "energy_manager")
    if body.window_end <= datetime.now(UTC):
        raise HTTPException(400, "Offer window must end in the future")
    o = MarketplaceOffer(community_id=c.id, created_by_id=user.id, energy_kwh=body.energy_kwh, remaining_kwh=body.energy_kwh,
                         price_per_kwh=body.price_per_kwh, min_price_per_kwh=body.min_price_per_kwh,
                         window_start=body.window_start, window_end=body.window_end, renewable=body.renewable,
                         notes=body.notes, status=body.status, is_demo=c.is_demo)
    db.add(o)
    db.flush()
    audit(db, "offer.created", "marketplace_offer", o.id, user.id, c.id, {"kwh": body.energy_kwh, "price": body.price_per_kwh})
    db.commit()
    db.refresh(o)
    return offer_out(o, {c.id})


@router.patch("/marketplace/offers/{offer_id}")
def update_offer(offer_id: int, body: ListingStatusUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o = db.get(MarketplaceOffer, offer_id)
    if o is None:
        raise HTTPException(404, "Offer not found")
    check_community_access(db, user, o.community_id, "energy_manager")
    if o.status in ("cancelled", "closed", "matched") and body.status == "open":
        raise HTTPException(400, f"Cannot reopen a {o.status} offer")
    if body.status == "open" and o.status != "draft":
        raise HTTPException(400, "Only drafts can be published")
    o.status = body.status
    audit(db, f"offer.{body.status}", "marketplace_offer", o.id, user.id, o.community_id)
    db.commit()
    return offer_out(o, {o.community_id})


# ----------------------------------------------------------------------------- requirements
@router.get("/marketplace/requirements")
def list_requirements(status: str | None = "open", community_id: int | None = None, min_kwh: float | None = None,
                      start: datetime | None = None, end: datetime | None = None, mine: bool = False,
                      user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _expire(db)
    db.commit()
    my = {m.community_id for m in user.memberships} if user.is_platform_admin else set(accessible_community_ids(db, user))
    q = _filters(select(EnergyRequirement), EnergyRequirement, status, community_id, min_kwh, start, end, mine, my)
    q = q.where(or_(EnergyRequirement.status != "draft", EnergyRequirement.community_id.in_(my)))
    return [req_out(r, my) for r in db.execute(q.order_by(EnergyRequirement.window_start)).scalars()]


@router.post("/marketplace/requirements", status_code=201)
def create_requirement(body: RequirementCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, body.community_id, "energy_manager")
    if body.window_end <= datetime.now(UTC):
        raise HTTPException(400, "Requirement window must end in the future")
    r = EnergyRequirement(community_id=c.id, created_by_id=user.id, energy_kwh=body.energy_kwh, remaining_kwh=body.energy_kwh,
                          max_price_per_kwh=body.max_price_per_kwh, window_start=body.window_start,
                          window_end=body.window_end, renewable_only=body.renewable_only, notes=body.notes,
                          status=body.status, is_demo=c.is_demo)
    db.add(r)
    db.flush()
    audit(db, "requirement.created", "energy_requirement", r.id, user.id, c.id, {"kwh": body.energy_kwh})
    db.commit()
    db.refresh(r)
    out = req_out(r, {c.id})
    out["matches"] = [m.to_dict() for m in match_svc.matches_for_requirement(db, r)[:5]]
    return out


@router.patch("/marketplace/requirements/{req_id}")
def update_requirement(req_id: int, body: ListingStatusUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(EnergyRequirement, req_id)
    if r is None:
        raise HTTPException(404, "Requirement not found")
    check_community_access(db, user, r.community_id, "energy_manager")
    if body.status == "open" and r.status != "draft":
        raise HTTPException(400, "Only drafts can be published")
    r.status = body.status
    audit(db, f"requirement.{body.status}", "energy_requirement", r.id, user.id, r.community_id)
    db.commit()
    return req_out(r, {r.community_id})


# ----------------------------------------------------------------------------- matching
@router.get("/marketplace/matches")
def matches(requirement_id: int | None = None, offer_id: int | None = None, community_id: int | None = None,
            include_ineligible: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if requirement_id:
        r = db.get(EnergyRequirement, requirement_id)
        if r is None:
            raise HTTPException(404, "Requirement not found")
        res = match_svc.matches_for_requirement(db, r, include_ineligible)
    elif offer_id:
        o = db.get(MarketplaceOffer, offer_id)
        if o is None:
            raise HTTPException(404, "Offer not found")
        res = match_svc.matches_for_offer(db, o, include_ineligible)
    elif community_id:
        check_community_access(db, user, community_id)
        res = match_svc.matches_for_community(db, community_id)
    else:
        raise HTTPException(400, "Provide requirement_id, offer_id or community_id")
    from ai_engine.matching import ENGINE_NAME, ENGINE_VERSION, WEIGHTS
    return {"engine": f"{ENGINE_NAME}@{ENGINE_VERSION}", "weights": WEIGHTS,
            "method": "Deterministic weighted scoring with hard constraints (rule-based, not machine learning).",
            "matches": [m.to_dict() for m in res]}


@router.get("/marketplace/summary")
def summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _expire(db)
    db.commit()
    so = db.execute(select(func.count(MarketplaceOffer.id), func.coalesce(func.sum(MarketplaceOffer.remaining_kwh), 0),
                           func.avg(MarketplaceOffer.price_per_kwh)).where(MarketplaceOffer.status == "open")).one()
    sr = db.execute(select(func.count(EnergyRequirement.id), func.coalesce(func.sum(EnergyRequirement.remaining_kwh), 0),
                           func.avg(EnergyRequirement.max_price_per_kwh)).where(EnergyRequirement.status == "open")).one()
    st = db.execute(select(Trade.status, func.count(), func.sum(Trade.energy_kwh)).group_by(Trade.status)).all()
    vol = db.execute(select(func.date_trunc("day", Trade.delivery_start).label("d"), func.sum(Trade.energy_kwh),
                            func.sum(Trade.total_value), func.count())
                     .where(Trade.status.notin_(["cancelled", "failed"])).group_by("d").order_by("d")).all()
    return {
        "open_offers": so[0], "open_supply_kwh": round(float(so[1]), 1), "avg_ask": round(float(so[2] or 0), 2),
        "open_requirements": sr[0], "open_demand_kwh": round(float(sr[1]), 1), "avg_bid_max": round(float(sr[2] or 0), 2),
        "communities": db.execute(select(func.count(Community.id))).scalar_one(),
        "trades_by_status": {s: {"count": n, "kwh": round(float(k or 0), 1)} for s, n, k in st},
        "volume_by_day": [{"day": d.isoformat(), "kwh": round(float(k), 1), "value": round(float(v), 2), "trades": n}
                          for d, k, v, n in vol],
    }


# ----------------------------------------------------------------------------- pricing
@router.post("/pricing/suggest")
def suggest_price(body: PriceSuggestIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    seller = db.get(Community, body.seller_community_id)
    if seller is None:
        raise HTTPException(404, "Seller community not found")
    buyer = db.get(Community, body.buyer_community_id) if body.buyer_community_id else None
    if body.window_end <= body.window_start:
        raise HTTPException(400, "window_end must be after window_start")
    return pricing_svc.suggest(db, seller, body.window_start, body.window_end, buyer)


# ----------------------------------------------------------------------------- proposals
def proposal_out(db: Session, p: TradeProposal, user: User) -> dict:
    trade = db.execute(select(Trade.id, Trade.reference).where(Trade.proposal_id == p.id)).first()
    pending_for_me = False
    if p.status == "proposed":
        for side, cid in (("seller", p.seller_community_id), ("buyer", p.buyer_community_id)):
            r = membership_role(db, user, cid)
            if r in ("energy_manager", "community_admin", "platform_admin") and getattr(p, f"{side}_decision") is None:
                pending_for_me = True
    return {"id": p.id, "offer_id": p.offer_id, "requirement_id": p.requirement_id,
            "seller_community_id": p.seller_community_id, "seller_name": p.seller.name,
            "buyer_community_id": p.buyer_community_id, "buyer_name": p.buyer.name, "energy_kwh": p.energy_kwh,
            "price_per_kwh": p.price_per_kwh, "total_value": round(p.energy_kwh * p.price_per_kwh, 2),
            "delivery_start": p.delivery_start.isoformat(), "delivery_end": p.delivery_end.isoformat(),
            "match_score": p.match_score, "match_explanation": p.match_explanation, "seller_decision": p.seller_decision,
            "buyer_decision": p.buyer_decision, "status": p.status, "message": p.message,
            "created_at": p.created_at.isoformat(), "pending_my_decision": pending_for_me,
            "trade_id": trade[0] if trade else None, "trade_reference": trade[1] if trade else None}


@router.get("/proposals")
def list_proposals(community_id: int | None = None, status: str | None = None, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    ids = accessible_community_ids(db, user)
    q = select(TradeProposal).where(or_(TradeProposal.seller_community_id.in_(ids), TradeProposal.buyer_community_id.in_(ids)))
    if community_id:
        q = q.where(or_(TradeProposal.seller_community_id == community_id, TradeProposal.buyer_community_id == community_id))
    if status:
        q = q.where(TradeProposal.status == status)
    return [proposal_out(db, p, user) for p in db.execute(q.order_by(TradeProposal.created_at.desc())).scalars()]


@router.post("/proposals", status_code=201)
def create_proposal(body: ProposalCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = tl.create_proposal(db, user, body.offer_id, body.requirement_id, body.buyer_community_id, body.energy_kwh,
                           body.price_per_kwh, body.delivery_start, body.delivery_end, body.message)
    db.commit()
    db.refresh(p)
    return proposal_out(db, p, user)


def _get_proposal(db: Session, user: User, pid: int) -> TradeProposal:
    p = db.get(TradeProposal, pid)
    if p is None:
        raise HTTPException(404, "Proposal not found")
    ids = set(accessible_community_ids(db, user))
    if p.seller_community_id not in ids and p.buyer_community_id not in ids:
        raise HTTPException(403, "Not a party to this proposal")
    return p


@router.get("/proposals/{pid}")
def get_proposal(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return proposal_out(db, _get_proposal(db, user, pid), user)


@router.post("/proposals/{pid}/accept")
def accept_proposal(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = tl.decide_proposal(db, user, _get_proposal(db, user, pid), True)
    db.commit()
    return proposal_out(db, p, user)


@router.post("/proposals/{pid}/reject")
def reject_proposal(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = tl.decide_proposal(db, user, _get_proposal(db, user, pid), False)
    db.commit()
    return proposal_out(db, p, user)


@router.post("/proposals/{pid}/cancel")
def cancel_proposal(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = tl.cancel_proposal(db, user, _get_proposal(db, user, pid))
    db.commit()
    return proposal_out(db, p, user)


# ----------------------------------------------------------------------------- trades
def trade_out(t: Trade, detail: bool = False, db: Session | None = None) -> dict:
    d = {"id": t.id, "reference": t.reference, "proposal_id": t.proposal_id, "seller_community_id": t.seller_community_id,
         "seller_name": t.seller.name, "buyer_community_id": t.buyer_community_id, "buyer_name": t.buyer.name,
         "energy_kwh": t.energy_kwh, "price_per_kwh": t.price_per_kwh, "total_value": t.total_value,
         "currency": t.currency, "delivery_start": t.delivery_start.isoformat(), "delivery_end": t.delivery_end.isoformat(),
         "status": t.status, "is_simulated": t.is_simulated, "terms_hash": t.terms_hash,
         "created_at": t.created_at.isoformat(), "updated_at": t.updated_at.isoformat() if t.updated_at else None}
    if detail and db is not None:
        d["events"] = [{"from": e.from_status, "to": e.to_status, "note": e.note, "is_simulated": e.is_simulated,
                        "at": e.created_at.isoformat()} for e in t.events]
        d["verifications"] = [{"id": v.id, "method": v.method, "delivered_kwh": v.delivered_kwh, "passed": v.passed,
                               "is_simulated": v.is_simulated, "evidence": v.evidence, "evidence_hash": v.evidence_hash,
                               "at": v.created_at.isoformat()}
                              for v in db.execute(select(TradeVerification).where(TradeVerification.trade_id == t.id)).scalars()]
        d["settlements"] = [{"id": s.id, "amount": s.amount, "method": s.method, "status": s.status,
                             "is_simulated": s.is_simulated, "provider_reference": s.provider_reference,
                             "settled_at": s.settled_at.isoformat() if s.settled_at else None}
                            for s in db.execute(select(SettlementRecord).where(SettlementRecord.trade_id == t.id)).scalars()]
        d["chain"] = [{"id": c.id, "event_type": c.event_type, "mode": c.mode, "status": c.status, "tx_hash": c.tx_hash,
                       "block_number": c.block_number, "error": c.error, "at": c.created_at.isoformat()}
                      for c in db.execute(select(BlockchainTransaction).where(BlockchainTransaction.trade_id == t.id)
                                          .order_by(BlockchainTransaction.id)).scalars()]
    return d


@router.get("/trades")
def list_trades(community_id: int | None = None, status: str | None = None, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    ids = accessible_community_ids(db, user)
    q = select(Trade).where(or_(Trade.seller_community_id.in_(ids), Trade.buyer_community_id.in_(ids)))
    if community_id:
        q = q.where(or_(Trade.seller_community_id == community_id, Trade.buyer_community_id == community_id))
    if status:
        q = q.where(Trade.status == status)
    return [trade_out(t) for t in db.execute(q.order_by(Trade.created_at.desc())).scalars()]


def _get_trade(db: Session, user: User, tid: int) -> Trade:
    t = db.get(Trade, tid)
    if t is None:
        raise HTTPException(404, "Trade not found")
    ids = set(accessible_community_ids(db, user))
    if t.seller_community_id not in ids and t.buyer_community_id not in ids:
        raise HTTPException(403, "Not a party to this trade")
    return t


@router.get("/trades/{tid}")
def get_trade(tid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return trade_out(_get_trade(db, user, tid), True, db)


@router.post("/trades/{tid}/start-verification")
def start_verification(tid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = tl.start_verification(db, user, _get_trade(db, user, tid))
    db.commit()
    return trade_out(t, True, db)


@router.post("/trades/{tid}/verify")
def verify(tid: int, body: VerifyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _get_trade(db, user, tid)
    tl.verify(db, user, t, body.delivered_kwh)
    db.commit()
    return trade_out(t, True, db)


@router.post("/trades/{tid}/settlement/initiate")
def initiate_settlement(tid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _get_trade(db, user, tid)
    tl.initiate_settlement(db, user, t)
    db.commit()
    return trade_out(t, True, db)


@router.post("/trades/{tid}/settlement/complete")
def complete_settlement(tid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _get_trade(db, user, tid)
    tl.complete_settlement(db, user, t)
    db.commit()
    return trade_out(t, True, db)


@router.post("/trades/{tid}/cancel")
def cancel_trade(tid: int, body: CancelIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _get_trade(db, user, tid)
    tl.cancel_trade(db, user, t, body.reason)
    db.commit()
    return trade_out(t, True, db)
