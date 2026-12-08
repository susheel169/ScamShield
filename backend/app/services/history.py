from datetime import timedelta
from uuid import UUID

from sqlalchemy import and_, delete, false, func, or_, select
from sqlalchemy.orm import Session, load_only

from app.models import Preferences, Scan
from app.models.base import now


def visible(user_id: UUID, days: int):
    return (
        and_(Scan.user_id == user_id, Scan.created_at >= now() - timedelta(days=days))
        if days
        else false()
    )


def purge_expired(db: Session, user_id: UUID | None = None) -> int:
    cutoff = now()
    scopes = [
        and_(Preferences.retention_days == days, Scan.created_at < cutoff - timedelta(days=days))
        for days in (7, 30, 90)
    ]
    query = delete(Scan).where(
        Scan.user_id == Preferences.user_id, or_(Preferences.retention_days == 0, *scopes)
    )
    if user_id:
        query = query.where(Scan.user_id == user_id)
    return db.execute(query.execution_options(synchronize_session=False)).rowcount


SUMMARY_FIELDS=(Scan.id,Scan.module,Scan.status,Scan.risk,Scan.verdict,Scan.quality,Scan.created_at)
def page(db: Session, condition, offset: int, limit: int, oldest:bool=False):
    order=(Scan.created_at.asc(),Scan.id.asc()) if oldest else (Scan.created_at.desc(),Scan.id.desc())
    latest=select(Scan).options(load_only(*SUMMARY_FIELDS)).where(condition).order_by(*order)
    return {
        "items": db.scalars(latest.offset(offset).limit(limit)).all(),
        "total": db.scalar(select(func.count()).select_from(Scan).where(condition)),
    }
