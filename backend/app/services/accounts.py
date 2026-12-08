from datetime import timedelta
import secrets
from uuid import UUID

from fastapi import HTTPException, Request, Response
from sqlalchemy import case, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import schemas
from app.core import security as sec
from app.core.config import settings
from app.models import (
    AuditEvent,
    AuthSession,
    Permission,
    Preferences,
    Profile,
    RateBucket,
    Role,
    RolePermission,
    User,
)
from app.models.base import now


def audit(db: Session, action: str, actor: UUID | None = None, target: UUID | None = None):
    db.add(AuditEvent(action=action, actor_id=actor, target_id=target))


def rate_limit(db: Session, action: str, peer: str, subject: str):
    """Atomic shared counters. Commit before credential checking so failures also count."""
    limits = {"login": (45, 10), "register": (20, 5), "password": (30, 8), "scan": (140, 40), "enrichment": (30, 8), "community": (40, 8)}
    ip_max, subject_max = limits[action]
    instant = now()
    end = instant + timedelta(minutes=10)
    for scope, value, maximum in (("ip", peer, ip_max), ("subject", subject, subject_max)):
        key = sec.mac("rate-" + action + "-" + scope, value)
        expired = RateBucket.expires_at <= instant
        stmt = insert(RateBucket).values(key=key, count=1, expires_at=end)
        stmt = stmt.on_conflict_do_update(
            index_elements=[RateBucket.key],
            set_={
                "count": case((expired, 1), else_=func.least(RateBucket.count + 1, maximum + 1)),
                "expires_at": case((expired, end), else_=RateBucket.expires_at),
            },
        ).returning(RateBucket.count)
        if db.scalar(stmt) > maximum:
            db.commit()
            raise HTTPException(
                429, "Too many attempts. Try again in ten minutes.", headers={"Retry-After": "600"}
            )
    db.commit()


def create_account(db: Session, data: schemas.Registration, role_name: str = "user") -> User:
    role_id = db.execute(select(Role.id).where(Role.name == role_name)).scalar_one()
    user = User(email=data.email, role_id=role_id, password_hash=sec.hash_password(data.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unable to create an account with these details.") from None
    db.add_all(
        [
            Profile(user_id=user.id, display_name=data.display_name),
            Preferences(user_id=user.id, theme="light"),
        ]
    )
    audit(
        db, "admin.provisioned" if role_name == "admin" else "account.registered", user.id, user.id
    )
    db.flush()
    return user


def view_account(db: Session, user: User) -> schemas.Account:
    profile = db.get(Profile, user.id)
    prefs = db.get(Preferences, user.id)
    return schemas.Account(
        id=user.id,
        email=user.email,
        created_at=user.created_at,
        role=db.get(Role, user.role_id).name,
        display_name=profile.display_name,
        preferences=schemas.PreferenceInput(theme=prefs.theme, retention_days=prefs.retention_days),
    )


def has_permission(db: Session, user: User, code: str) -> bool:
    return (
        db.scalar(
            select(Permission.id)
            .join(RolePermission)
            .where(RolePermission.role_id == user.role_id, Permission.code == code)
        )
        is not None
    )


def revoke_all(db: Session, user_id: UUID):
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now())
    )


def revoke_cookie_session(db: Session, req: Request):
    raw = req.cookies.get(sec.cookie_name("session"))
    if raw:
        db.execute(
            update(AuthSession)
            .where(AuthSession.token_hash == sec.digest(raw), AuthSession.revoked_at.is_(None))
            .values(revoked_at=now())
        )


def issue_session(db: Session, user: User, req: Request, res: Response):
    revoke_cookie_session(db, req)
    raw = secrets.token_urlsafe(32)
    age = settings().session_hours * 3600
    db.add(
        AuthSession(
            user_id=user.id, token_hash=sec.digest(raw), expires_at=now() + timedelta(seconds=age)
        )
    )
    db.commit()
    sec.set_cookie(res, "session", raw, age)
    sec.clear_cookie(res, "gate")


def current_user(db: Session, req: Request, *, lock: bool = False) -> User:
    raw = req.cookies.get(sec.cookie_name("session"), "")
    query = (
        select(User)
        .join(AuthSession)
        .where(
            AuthSession.token_hash == sec.digest(raw),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > func.clock_timestamp(),
            User.active.is_(True),
        )
    )
    if lock:
        query = query.with_for_update(of=User)
    user = db.scalar(query) if raw else None
    if user is None:
        raise HTTPException(401, "Sign in to access your workspace.")
    if lock:
        # Recheck after any concurrent password change or administrator action has committed.
        if (
            db.scalar(
                select(AuthSession.id).where(
                    AuthSession.token_hash == sec.digest(raw),
                    AuthSession.revoked_at.is_(None),
                    AuthSession.expires_at > func.clock_timestamp(),
                )
            )
            is None
        ):
            raise HTTPException(401, "Sign in to access your workspace.")
    return user


def peer(req: Request) -> str:
    return req.client.host if req.client else "unknown"
