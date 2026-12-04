from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models import AuditLog, Notification


def audit(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: object | None = None,
    user_id: int | None = None,
    community_id: int | None = None,
    details: dict | None = None,
    ip: str | None = None,
) -> None:
    """Append an audit entry. Never include secrets in ``details``."""
    db.add(
        AuditLog(
            user_id=user_id,
            community_id=community_id,
            action=action,
            entity_type=entity_type,
            entity_id=None if entity_id is None else str(entity_id),
            details=details or {},
            ip_address=ip,
            created_at=datetime.now(UTC),
        )
    )


def notify(db: Session, user_ids: list[int], kind: str, title: str, body: str = "", link: str | None = None,
           community_id: int | None = None) -> None:
    for uid in set(user_ids):
        db.add(Notification(user_id=uid, kind=kind, title=title, body=body, link=link, community_id=community_id))
