"""Fresh Windows setup or idempotent repeat. Back up before applying migrations."""

import argparse
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from app.backup import archive
from app.core.config import ROOT, Settings


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pg-bin", required=True, type=Path)
    p.add_argument("--backup-dir", required=True, type=Path)
    args = p.parse_args()
    cfg = Settings()
    if cfg.env != "development" or cfg.db_name != "scamshield":
        p.error("Use the local development database.")
    engine = create_engine(cfg.database_url, hide_parameters=True)
    try:
        with engine.connect() as conn:
            managed = conn.scalar(
                text("SELECT to_regclass('public.alembic_version') IS NOT NULL")
            )
            if not managed and conn.scalar(
                text("SELECT EXISTS(SELECT FROM pg_tables WHERE schemaname='public')")
            ):
                raise SystemExit(
                    "The database contains unrelated tables. Review the selected database."
                )
    finally:
        engine.dispose()
    print(
        "Verified database backup:",
        archive(cfg, args.backup_dir, args.pg_bin),
        flush=True,
    )
    config = Config(str(ROOT / "backend/alembic.ini"))
    command.upgrade(config, "head")
    command.check(config)


if __name__ == "__main__":
    main()
