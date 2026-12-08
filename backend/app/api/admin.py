from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, or_

from app import schemas as s
from app.api.deps import DB, admin_permission
from app.api.health import database_ready
from app.models import AuditEvent, Profile, Role, User
from app.services.accounts import audit, revoke_all

router = APIRouter(prefix="/admin", tags=["Administration"])
Reader = Annotated[User, Depends(admin_permission("accounts.read"))]
Manager = Annotated[User, Depends(admin_permission("accounts.manage"))]
Auditor = Annotated[User, Depends(admin_permission("audit.read"))]
Offset = Annotated[int, Query(ge=0)]
Limit = Annotated[int, Query(ge=1, le=50)]


@router.get("/overview", response_model=s.AdminOverview)
def overview(db: DB, admin: Reader):
    total, active, admins = db.execute(
        select(
            func.count(),
            func.count().filter(User.active),
            func.count().filter(Role.name == "admin"),
        )
        .select_from(User)
        .join(Role)
    ).one()
    return {
        "registered": total,
        "active": active,
        "disabled": total - active,
        "administrators": admins,
        "database_ready": database_ready(db),
    }


@router.get("/users", response_model=s.MemberPage)
def users(
    db: DB,
    admin: Reader,
    offset: Offset = 0,
    limit: Limit = 20,
    q: Annotated[str, Query(max_length=80)] = "",
    status: Literal["all", "active", "disabled"] = "all",
    order: Literal["newest", "oldest"] = "newest",
):
    conditions = []
    if q.strip():
        conditions.append(
            or_(
                User.email.icontains(q.strip(), autoescape=True),
                Profile.display_name.icontains(q.strip(), autoescape=True),
            )
        )
    if status != "all":
        conditions.append(User.active == (status == "active"))
    ordering = (
        (User.created_at.desc(), User.id.desc())
        if order == "newest"
        else (User.created_at.asc(), User.id.asc())
    )
    query = (
        select(
            User.id,
            User.email,
            Profile.display_name.label("name"),
            User.active,
            Role.name.label("role"),
            User.created_at,
        )
        .join(Profile)
        .join(Role)
        .where(*conditions)
        .order_by(*ordering)
    )
    return {
        "total": db.scalar(
            select(func.count()).select_from(User).join(Profile).where(*conditions)
        ),
        "items": db.execute(query.offset(offset).limit(limit)).mappings().all(),
    }


@router.patch("/users/{user_id}/status", status_code=204)
def change_status(user_id: UUID, data: s.AccountStatus, db: DB, admin: Manager):
    row = db.scalar(
        select(User)
        .join(Role)
        .where(User.id == user_id, Role.name == "user")
        .with_for_update(of=User)
    )
    if row is None:
        if db.get(User, user_id) is None:
            raise HTTPException(404, "Account was not found.")
        raise HTTPException(409, "Administrator accounts are managed offline.")
    if row.active != data.active:
        row.active = data.active
        if not data.active:
            revoke_all(db, row.id)
        audit(
            db,
            "account.enabled" if data.active else "account.disabled",
            admin.id,
            row.id,
        )
    db.commit()


@router.get("/audit", response_model=s.AuditPage)
def audit_log(db: DB, admin: Auditor, offset: Offset = 0, limit: Limit = 20):
    query = select(AuditEvent).order_by(
        AuditEvent.created_at.desc(), AuditEvent.id.desc()
    )
    return {
        "total": db.scalar(select(func.count()).select_from(AuditEvent)),
        "items": db.scalars(query.offset(offset).limit(limit)).all(),
    }
