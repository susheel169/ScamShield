from functools import lru_cache

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import DB
from app.core.config import ROOT, settings
from app.schemas import Health

router = APIRouter(prefix="/health", tags=["Health"])


@lru_cache
def head() -> str:
    return ScriptDirectory.from_config(
        Config(str(ROOT / "backend/alembic.ini"))
    ).get_current_head()


def database_ready(db: Session) -> bool:
    try:
        if settings().secure:
            return bool(
                db.scalar(
                    text("""SELECT version_num=:head AND current_user='scamshield_runtime'
                AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolbypassrls OR r.rolreplication)
                AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid)
                AND NOT has_schema_privilege(current_user,'public','CREATE')
                AND NOT has_table_privilege(current_user,'threat_indicators','INSERT')
                AND has_table_privilege(current_user,'community_reports','INSERT')
                FROM alembic_version CROSS JOIN pg_roles r WHERE r.rolname=current_user"""),
                    {"head": head()},
                )
            )
        return db.scalar(text("SELECT version_num FROM alembic_version")) == head()
    except SQLAlchemyError:
        db.rollback()
        return False


@router.get("/live", response_model=Health)
def live():
    return {"status": "live"}


@router.get(
    "/ready",
    response_model=Health,
    responses={503: {"description": "Database or schema unavailable"}},
)
def ready(db: DB):
    if not database_ready(db):
        raise HTTPException(503, "Database is unavailable or migrations are pending.")
    return {"status": "ready"}
