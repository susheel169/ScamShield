from typing import Annotated, Literal
from sqlalchemy.orm import load_only
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete, func, select

from app import schemas as s
from app.api.deps import AccountUser, DB
from app.models import Preferences, Profile, Scan
from app.services import accounts, history, scans

router = APIRouter(tags=["Workspace"])


@router.patch("/profile", response_model=s.Account)
def edit_profile(data: s.NameInput, user: AccountUser, db: DB):
    db.get(Profile, user.id).display_name = data.display_name
    accounts.audit(db, "profile.updated", user.id)
    db.commit()
    return accounts.view_account(db, user)


@router.put("/preferences", response_model=s.Account)
def preferences(data: s.PreferenceInput, user: AccountUser, db: DB):
    """A shorter history window also deletes expired metadata and associated evidence."""
    prefs = db.get(Preferences, user.id)
    prefs.theme, prefs.retention_days = data.theme, data.retention_days
    db.flush()
    history.purge_expired(db, user.id)
    accounts.audit(db, "preferences.updated", user.id)
    db.commit()
    return accounts.view_account(db, user)


@router.get("/dashboard", response_model=s.Dashboard)
def dashboard(user: AccountUser, db: DB):
    scans.expire_pending(db, user.id)
    scope = history.visible(user.id, db.get(Preferences, user.id).retention_days)
    counts = dict.fromkeys(("low", "medium", "high"), 0)
    counts.update(
        dict(
            db.execute(
                select(Scan.risk, func.count())
                .where(scope, Scan.status == "completed")
                .group_by(Scan.risk)
            ).all()
        )
    )
    rows = db.scalars(
        select(Scan)
        .options(load_only(*history.SUMMARY_FIELDS))
        .where(scope)
        .order_by(Scan.created_at.desc(), Scan.id.desc())
        .limit(5)
    )
    return {
        "completed": sum(counts.values()),
        "distribution": counts,
        "recent": rows.all(),
    }


@router.get("/history", response_model=s.ScanPage)
def scan_history(
    user: AccountUser,
    db: DB,
    module: s.Module | None = None,
    risk: s.Risk | None = None,
    status: Literal["pending", "completed", "failed"] | None = None,
    order: Literal["newest", "oldest"] = "newest",
    record_id: UUID | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
):
    scans.expire_pending(db, user.id)
    scope = history.visible(user.id, db.get(Preferences, user.id).retention_days)
    if module:
        scope &= Scan.module == module
    if risk:
        scope &= Scan.risk == risk
    if status:
        scope &= Scan.status == status
    if record_id:
        scope &= Scan.id == record_id
    return history.page(db, scope, offset, limit, oldest=order == "oldest")


@router.delete("/history/{scan_id}", status_code=204)
def delete_scan(scan_id: UUID, user: AccountUser, db: DB):
    result = db.execute(delete(Scan).where(Scan.id == scan_id, Scan.user_id == user.id))
    if not result.rowcount:
        raise HTTPException(404, "Scan record was not found.")
    accounts.audit(db, "history.record_deleted", user.id)
    db.commit()
