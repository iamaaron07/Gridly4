from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import accessible_community_ids, check_community_access, get_current_user, require_platform_admin
from app.models import (
    AuditLog,
    BlockchainTransaction,
    Community,
    EnergyRequirement,
    ForecastEvaluation,
    IntegrationConfig,
    MarketplaceOffer,
    Notification,
    Role,
    Trade,
    User,
)
from app.schemas import AdminUserUpdate
from app.services import integrations as integ
from app.services.audit import audit
from app.services.blockchain import ChainClient

router = APIRouter(tags=["system"])


# ----------------------------------------------------------------------------- blockchain
def tx_out(t: BlockchainTransaction, explorer: str | None) -> dict:
    return {"id": t.id, "trade_id": t.trade_id, "trade_reference": t.payload.get("trade_reference"),
            "event_type": t.event_type, "mode": t.mode, "network": t.network, "chain_id": t.chain_id,
            "contract_address": t.contract_address, "tx_hash": t.tx_hash, "block_number": t.block_number,
            "gas_used": t.gas_used, "payload_hash": t.payload_hash, "payload": t.payload, "status": t.status,
            "error": t.error, "created_at": t.created_at.isoformat(),
            "confirmed_at": t.confirmed_at.isoformat() if t.confirmed_at else None,
            "explorer_url": f"{explorer}/tx/{t.tx_hash}" if (explorer and t.tx_hash and t.mode == "sepolia") else None}


@router.get("/blockchain/status")
def chain_status(user: User = Depends(get_current_user)):
    return ChainClient().status()


@router.get("/blockchain/transactions")
def chain_txs(trade_id: int | None = None, status: str | None = None, mode: str | None = None,
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ids = accessible_community_ids(db, user)
    q = (select(BlockchainTransaction).join(Trade, Trade.id == BlockchainTransaction.trade_id)
         .where(or_(Trade.seller_community_id.in_(ids), Trade.buyer_community_id.in_(ids))))
    if trade_id:
        q = q.where(BlockchainTransaction.trade_id == trade_id)
    if status:
        q = q.where(BlockchainTransaction.status == status)
    if mode:
        q = q.where(BlockchainTransaction.mode == mode)
    explorer = ChainClient().explorer_base()
    return [tx_out(t, explorer) for t in db.execute(q.order_by(BlockchainTransaction.id.desc()).limit(500)).scalars()]


@router.post("/blockchain/transactions/{tx_id}/refresh")
def refresh_tx(tx_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.get(BlockchainTransaction, tx_id)
    if t is None:
        raise HTTPException(404, "Transaction not found")
    if t.mode == "simulated" or not t.tx_hash:
        raise HTTPException(400, "Only submitted on-chain transactions can be refreshed")
    try:
        ChainClient().refresh(t)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Could not reach chain: {e}") from e
    db.commit()
    return tx_out(t, ChainClient().explorer_base())


@router.get("/blockchain/events")
def chain_events(from_block: int = 0, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    client = ChainClient()
    if client.mode == "simulated":
        return {"mode": "simulated", "events": [], "note": "Simulated mode has no chain to read events from."}
    try:
        events = client.events(from_block)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Could not read events: {type(e).__name__}: {e}") from e
    known = set(db.execute(select(BlockchainTransaction.tx_hash).where(BlockchainTransaction.tx_hash.isnot(None))).scalars())
    for e in events:
        e["matched_in_database"] = e["tx_hash"] in known
    return {"mode": client.mode, "events": events}


# ----------------------------------------------------------------------------- integrations
@router.get("/integrations")
def list_integrations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    integ.sync_registry(db)
    db.commit()
    rows = db.execute(select(IntegrationConfig).order_by(IntegrationConfig.category, IntegrationConfig.name)).scalars()
    return {"demo_mode": get_settings().demo_mode, "integrations": [integ.serialize(r) for r in rows]}


@router.post("/integrations/{key}/test")
def test_integration(key: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.is_platform_admin and not any(m.role.name == "community_admin" for m in user.memberships):
        raise HTTPException(403, "Only administrators can test integrations")
    integ.sync_registry(db)
    row = db.execute(select(IntegrationConfig).where(IntegrationConfig.key == key)).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "Unknown integration")
    res = integ.test(db, row)
    audit(db, "integration.tested", "integration", key, user.id, details={"ok": res.ok, "message": res.message[:300]})
    db.commit()
    return {"ok": res.ok, "message": res.message, "is_simulated": res.is_simulated, "sample": res.sample,
            "integration": integ.serialize(row)}


@router.get("/integrations/weather")
def weather(community_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = check_community_access(db, user, community_id)
    if not integ.is_connected(db, "weather_open_meteo"):
        return {"available": False, "reason": "Weather provider is not connected. Configure WEATHER_PROVIDER and run "
                                               "a connection test on the Integrations page."}
    if c.latitude is None or c.longitude is None:
        return {"available": False, "reason": "Community has no coordinates."}
    a = integ.adapter_for("weather_open_meteo")
    try:
        data = a.fetch(c.latitude, c.longitude)
    except Exception as e:  # noqa: BLE001
        return {"available": False, "reason": f"Weather request failed: {e}"}
    row = db.execute(select(IntegrationConfig).where(IntegrationConfig.key == "weather_open_meteo")).scalar_one()
    row.last_sync_at = datetime.now(UTC)
    db.commit()
    h = data["hourly"]
    return {"available": True, "provider": "Open-Meteo", "fetched_at": row.last_sync_at.isoformat(),
            "hours": [{"ts": t, "temperature_c": tc, "cloud_cover_pct": cc, "shortwave_radiation": sr}
                      for t, tc, cc, sr in zip(h["time"], h["temperature_2m"], h["cloud_cover"], h["shortwave_radiation"])]}


# ----------------------------------------------------------------------------- notifications
@router.get("/notifications")
def notifications(unread_only: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    rows = db.execute(q.order_by(Notification.created_at.desc()).limit(50)).scalars()
    unread = db.execute(select(func.count()).select_from(Notification).where(Notification.user_id == user.id,
                                                                             Notification.read_at.is_(None))).scalar_one()
    return {"unread": unread, "items": [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
                                         "read": n.read_at is not None, "created_at": n.created_at.isoformat()} for n in rows]}


@router.post("/notifications/{nid}/read")
def read_notification(nid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, nid)
    if n is None or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    n.read_at = datetime.now(UTC)
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for n in db.execute(select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))).scalars():
        n.read_at = datetime.now(UTC)
    db.commit()
    return {"ok": True}


# ----------------------------------------------------------------------------- admin
@router.get("/admin/stats")
def admin_stats(admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    cnt = lambda m, *w: db.execute(select(func.count()).select_from(m).where(*w)).scalar_one()  # noqa: E731
    since = datetime.now(UTC) - timedelta(days=7)
    return {
        "users": cnt(User), "active_users": cnt(User, User.is_active.is_(True)), "communities": cnt(Community),
        "demo_communities": cnt(Community, Community.is_demo.is_(True)),
        "open_offers": cnt(MarketplaceOffer, MarketplaceOffer.status == "open"),
        "open_requirements": cnt(EnergyRequirement, EnergyRequirement.status == "open"),
        "trades": cnt(Trade), "settled_trades": cnt(Trade, Trade.status == "settled"),
        "simulated_trades": cnt(Trade, Trade.is_simulated.is_(True)),
        "chain_failed": cnt(BlockchainTransaction, BlockchainTransaction.status == "failed"),
        "chain_by_status": dict(db.execute(select(BlockchainTransaction.status, func.count())
                                           .group_by(BlockchainTransaction.status)).all()),
        "logins_7d": cnt(AuditLog, AuditLog.action == "auth.login", AuditLog.created_at >= since),
        "failed_logins_7d": cnt(AuditLog, AuditLog.action == "auth.login_failed", AuditLog.created_at >= since),
        "actions_by_day": [{"day": d.isoformat(), "count": n} for d, n in db.execute(
            select(func.date_trunc("day", AuditLog.created_at).label("d"), func.count())
            .where(AuditLog.created_at >= datetime.now(UTC) - timedelta(days=30)).group_by("d").order_by("d")).all()],
    }


@router.get("/admin/users")
def admin_users(admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return [{"id": u.id, "email": u.email, "full_name": u.full_name, "is_active": u.is_active,
             "is_platform_admin": u.is_platform_admin, "is_demo": u.is_demo, "created_at": u.created_at.isoformat(),
             "memberships": [{"community": m.community.name, "role": m.role.name} for m in u.memberships]}
            for u in db.execute(select(User).order_by(User.id)).unique().scalars()]


@router.patch("/admin/users/{uid}")
def admin_update_user(uid: int, body: AdminUserUpdate, admin: User = Depends(require_platform_admin),
                      db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if u is None:
        raise HTTPException(404, "User not found")
    if u.id == admin.id and (body.is_active is False or body.is_platform_admin is False):
        raise HTTPException(400, "You cannot deactivate or demote yourself")
    if body.is_active is not None:
        u.is_active = body.is_active
    if body.is_platform_admin is not None:
        u.platform_role_id = db.execute(select(Role.id).where(Role.name == "platform_admin")).scalar_one() \
            if body.is_platform_admin else None
    audit(db, "admin.user_updated", "user", u.id, admin.id, details=body.model_dump(exclude_none=True))
    db.commit()
    return {"ok": True}


@router.get("/admin/audit-logs")
def audit_logs(action: str | None = None, limit: int = Query(100, le=500), offset: int = 0,
               admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    q = select(AuditLog)
    if action:
        q = q.where(AuditLog.action.ilike(f"%{action}%"))
    total = db.execute(select(func.count()).select_from(q.subquery())).scalar_one()
    rows = db.execute(q.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)).scalars()
    return {"total": total, "items": [{"id": a.id, "user_id": a.user_id, "community_id": a.community_id,
                                       "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id,
                                       "details": a.details, "ip": a.ip_address, "at": a.created_at.isoformat()} for a in rows]}


@router.get("/admin/model-performance")
def model_performance(admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(ForecastEvaluation, Community.name).join(Community, Community.id == ForecastEvaluation.community_id)
                      .order_by(ForecastEvaluation.created_at.desc()).limit(100)).all()
    return [{"id": e.id, "community": n, "target": e.target, "model_name": e.model_name, "mae": e.mae, "rmse": e.rmse,
             "mape": e.mape, "n_test": e.n_test, "created_at": e.created_at.isoformat(), "candidates": e.candidates}
            for e, n in rows]


@router.get("/admin/errors")
def errors(admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    sys_errors = db.execute(select(AuditLog).where(AuditLog.action == "system.error").order_by(AuditLog.created_at.desc())
                            .limit(50)).scalars()
    chain = db.execute(select(BlockchainTransaction).where(BlockchainTransaction.status == "failed")
                       .order_by(BlockchainTransaction.id.desc()).limit(50)).scalars()
    ints = db.execute(select(IntegrationConfig).where(IntegrationConfig.status == "error")).scalars()
    return {
        "system": [{"at": a.created_at.isoformat(), "details": a.details} for a in sys_errors],
        "blockchain": [{"id": t.id, "trade_id": t.trade_id, "event_type": t.event_type, "error": t.error,
                        "at": t.created_at.isoformat()} for t in chain],
        "integrations": [{"key": r.key, "name": r.name, "error": r.last_error,
                          "at": r.last_tested_at.isoformat() if r.last_tested_at else None} for r in ints],
    }
