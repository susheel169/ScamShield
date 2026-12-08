"""Verify the previous installation and write a validated custom-format backup before migration."""

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile
from uuid import uuid4
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from app.core.config import ROOT, Settings


def make_backup(previous_root, directory, tools_dir):
    cfg = Settings()
    if cfg.env == "test" or cfg.db_name != "scamshield":
        raise ValueError(
            "Upgrade expects the existing scamshield application database."
        )
    old = dotenv_values(previous_root / ".env", interpolate=False)
    new = dotenv_values(ROOT / ".env", interpolate=False)
    identity = (
        "SCAMSHIELD_DB_NAME",
        "SCAMSHIELD_DB_HOST",
        "SCAMSHIELD_DB_PORT",
        "SCAMSHIELD_DB_USER",
        "SCAMSHIELD_SECRET",
    )
    if not old.get("SCAMSHIELD_SECRET") or any(
        old.get(k) != new.get(k) for k in identity
    ):
        raise ValueError(
            "Check the source folder and the database/session settings in the new private configuration."
        )
    actual = (
        cfg.db_name,
        cfg.db_host,
        str(cfg.db_port),
        cfg.db_user,
        cfg.secret.get_secret_value(),
    )
    defaults = {
        "SCAMSHIELD_DB_NAME": "scamshield",
        "SCAMSHIELD_DB_HOST": "localhost",
        "SCAMSHIELD_DB_PORT": "5432",
        "SCAMSHIELD_DB_USER": "scamshield_app",
    }
    if any(old.get(k, defaults.get(k)) != v for k, v in zip(identity, actual)):
        raise ValueError("Effective settings differ from the previous installation.")
    engine = create_engine(cfg.database_url, hide_parameters=True)
    try:
        with engine.connect() as conn:
            if conn.scalar(
                text("SELECT current_database()")
            ) != "scamshield" or conn.scalar(
                text("SELECT version_num FROM alembic_version")
            ) not in {"20261204_0001", "20261205_0002", "20261206_0003"}:
                raise ValueError(
                    "Expected an existing, recognised ScamShield database revision."
                )
    finally:
        engine.dispose()
    return archive(cfg, directory, tools_dir)


def archive(cfg, directory, tools_dir):
    directory.mkdir(parents=True, exist_ok=True)
    suffix = ".exe" if os.name == "nt" else ""
    dump = tools_dir / ("pg_dump" + suffix)
    restore = tools_dir / ("pg_restore" + suffix)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("PG", "SCAMSHIELD_"))
    }
    env.update(
        PGPASSWORD=cfg.db_password.get_secret_value(),
        PGSSLMODE=cfg.db_sslmode,
        PGCONNECT_TIMEOUT="5",
    )
    if cfg.db_ca or cfg.secure:
        env["PGSSLROOTCERT"] = cfg.db_ca or "system"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    result = directory / (
        "scamshield-before-upgrade-" + stamp + "-" + uuid4().hex[:8] + ".dump"
    )
    with NamedTemporaryFile(dir=directory, prefix=".backup-", delete=False) as f:
        temporary = Path(f.name)
    try:
        subprocess.run(
            [
                str(dump),
                "--no-password",
                "--format=custom",
                "--host",
                cfg.db_host,
                "--port",
                str(cfg.db_port),
                "--username",
                cfg.db_user,
                "--dbname",
                cfg.db_name,
                "--file",
                str(temporary),
            ],
            check=True,
            env=env,
        )
        subprocess.run(
            [str(restore), "--list", str(temporary)],
            check=True,
            env=env,
            stdout=subprocess.DEVNULL,
        )
        temporary.rename(result)
    finally:
        temporary.unlink(missing_ok=True)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("previous-root", "directory", "tools-dir"):
        p.add_argument("--" + k, type=Path, required=True)
    args = p.parse_args()
    try:
        result = make_backup(args.previous_root, args.directory, args.tools_dir)
    except Exception:
        raise SystemExit(
            "Backup failed. Check the source folder, PostgreSQL tools, private configuration and free disk space. Migration has not started."
        ) from None
    print("Verified database backup:", result)


if __name__ == "__main__":
    main()
