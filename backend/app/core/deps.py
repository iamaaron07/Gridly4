"""FastAPI dependencies: authentication and community-scoped authorisation."""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import Community, CommunityMembership, Role, User

bearer = HTTPBearer(auto_error=False)

# Role privilege levels (also stored in roles.level)
ROLE_LEVELS = {"viewer": 10, "member": 20, "energy_manager": 30, "community_admin": 40, "platform_admin": 100}


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    user_id = decode_access_token(creds.credentials)
    if user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or inactive")
    return user


def require_platform_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_platform_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Platform administrator role required")
    return user


def membership_role(db: Session, user: User, community_id: int) -> str | None:
    if user.is_platform_admin:
        return "platform_admin"
    row = db.execute(
        select(Role.name)
        .join(CommunityMembership, CommunityMembership.role_id == Role.id)
        .where(CommunityMembership.user_id == user.id, CommunityMembership.community_id == community_id)
    ).scalar_one_or_none()
    return row


def check_community_access(db: Session, user: User, community_id: int, min_role: str = "viewer") -> Community:
    community = db.get(Community, community_id)
    if community is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Community not found")
    role = membership_role(db, user, community_id)
    if role is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not a member of this community")
    if ROLE_LEVELS[role] < ROLE_LEVELS[min_role]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role '{min_role}' or higher in this community")
    return community


def accessible_community_ids(db: Session, user: User) -> list[int]:
    if user.is_platform_admin:
        return list(db.execute(select(Community.id)).scalars())
    return list(
        db.execute(select(CommunityMembership.community_id).where(CommunityMembership.user_id == user.id)).scalars()
    )
