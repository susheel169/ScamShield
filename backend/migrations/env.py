from alembic import context
from sqlalchemy import create_engine, pool, text

from app.core.config import settings
from app.models import Base


def migrate():
    engine = create_engine(settings().database_url, poolclass=pool.NullPool, hide_parameters=True)
    with engine.connect() as conn:
        context.configure(
            connection=conn,
            target_metadata=Base.metadata,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            conn.execute(text("SELECT pg_advisory_xact_lock(724769213541)"))
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Migrations require a connection to the dedicated ScamShield database.")
migrate()
