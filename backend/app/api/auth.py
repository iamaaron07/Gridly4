from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rate_limit import limiter
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models import CommunityMembership, User
from app.schemas import LoginIn, MeOut, MembershipOut, RegisterIn, TokenOut
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["auth"])


def me_out(db: Session, user: User) -> MeOut:
    rows = db.execute(select(CommunityMembership).where(CommunityMembership.user_id == user.id)).scalars().all()
    ms = [MembershipOut(community_id=m.community_id, community_name=m.community.name, community_code=m.community.code,
                        role=m.role.name, is_demo=m.community.is_demo) for m in rows]
    return MeOut(id=user.id, email=user.email, full_name=user.full_name, is_active=user.is_active,
                 is_platform_admin=user.is_platform_admin, is_demo=user.is_demo, created_at=user.created_at,
                 memberships=sorted(ms, key=lambda m: m.community_name))


@router.post("/register", response_model=TokenOut, status_code=201)
@limiter.limit(lambda: get_settings().rate_limit_auth)
def register(request: Request, body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.execute(select(func.count()).select_from(User).where(User.email == email)).scalar_one():
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=email, full_name=body.full_name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    audit(db, "user.registered", "user", user.id, user.id, ip=request.client.host if request.client else None)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id), user=me_out(db, user))


@router.post("/login", response_model=TokenOut)
@limiter.limit(lambda: get_settings().rate_limit_auth)
def login(request: Request, body: LoginIn, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    ip = request.client.host if request.client else None
    if user is None or not verify_password(body.password, user.password_hash):
        audit(db, "auth.login_failed", "user", None, None, details={"email": body.email.lower()}, ip=ip)
        db.commit()
        raise HTTPException(401, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(403, "Account is deactivated")
    audit(db, "auth.login", "user", user.id, user.id, ip=ip)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id), user=me_out(db, user))


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return me_out(db, user)


@router.post("/logout", status_code=204)
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Stateless JWT: the client discards the token. The event is audited.
    audit(db, "auth.logout", "user", user.id, user.id)
    db.commit()
