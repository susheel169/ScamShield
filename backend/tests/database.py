"""A disposable schema in the dedicated test DB. Credentials come from the local .env."""

from contextlib import contextmanager
import os
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.config import ROOT, Settings


@contextmanager
def isolated_schema(revision="head"):
    cfg = Settings()
    if cfg.env != "test" or cfg.db_name != "scamshield_test":
        raise RuntimeError("Verification requires the separate scamshield_test database.")
    schema = "verify_" + uuid4().hex
    admin = create_engine(cfg.database_url, hide_parameters=True)
    options = os.environ.get("PGOPTIONS")
    with admin.begin() as conn:
        if conn.scalar(text("SELECT current_database()")) != "scamshield_test":
            raise RuntimeError("Unexpected test database.")
        conn.execute(CreateSchema(schema))
    try:
        os.environ["PGOPTIONS"] = "-c search_path=" + schema
        check = create_engine(cfg.database_url, hide_parameters=True)
        try:
            with check.connect() as conn:
                assert conn.scalar(text("SELECT current_schema()")) == schema
        finally:
            check.dispose()
        command.upgrade(Config(str(ROOT / "backend/alembic.ini")), revision)
        yield schema
    finally:
        if options is None:
            os.environ.pop("PGOPTIONS", None)
        else:
            os.environ["PGOPTIONS"] = options
        with admin.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        admin.dispose()


def fixture_version(db):
    """A test-only version for exercising completed-record provenance."""
    from sqlalchemy import select
    from app.models import DetectorEngine, DetectorVersion

    existing = db.scalar(
        select(DetectorVersion.id).join(DetectorEngine).where(DetectorEngine.key == "test_fixture")
    )
    if existing:
        return existing
    engine = DetectorEngine(key="test_fixture")
    db.add(engine)
    db.flush()
    version = DetectorVersion(engine_id=engine.id, version="fixture")
    db.add(version)
    db.flush()
    return version.id
