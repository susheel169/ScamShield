from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings().database_url, pool_pre_ping=True, hide_parameters=True, pool_size=2 if settings().secure else 5, max_overflow=2 if settings().secure else 5, pool_timeout=5
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db
