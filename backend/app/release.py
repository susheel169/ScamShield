"""Operator-only Neon commands. The owner password is read from the terminal."""

import argparse
import certifi
from getpass import getpass
from pathlib import Path
import os
import re
import secrets
import subprocess
import sys
from app.core.config import ROOT, Settings
from app.backup import archive


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", required=True)
    p.add_argument("--owner", required=True)
    p.add_argument("--pg-bin", type=Path, required=True)
    p.add_argument("--ca", default=certifi.where())
    subs = p.add_subparsers(dest="action", required=True)
    migrate = subs.add_parser("migrate")
    migrate.add_argument("--backup-dir", type=Path, required=True)
    subs.add_parser("set-runtime-password")
    admin = subs.add_parser("create-admin")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    subs.add_parser("purge-expired")
    feed = subs.add_parser("import-feed")
    feed.add_argument("file", type=Path)
    feed.add_argument("--as-of", required=True)
    args = p.parse_args()
    if (
        not re.fullmatch(r"[a-zA-Z0-9.-]+", args.host)
        or "-pooler." in args.host
        or args.owner == "scamshield_runtime"
    ):
        p.error("Use the direct database hostname and a separate operator login.")
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("SCAMSHIELD_", "PG"))
    }
    secret = secrets.token_urlsafe(40)
    password = getpass("Database owner password: ")
    cfg = Settings(
        env="production",
        db_name="scamshield",
        db_host=args.host,
        db_port=5432,
        db_user=args.owner,
        db_password=password,
        db_sslmode="verify-full",
        db_ca=args.ca,
        hosts="operator.invalid",
        origins="https://operator.invalid",
        secret=secret,
    )
    env.update(
        SCAMSHIELD_ENV="production",
        SCAMSHIELD_DB_NAME="scamshield",
        SCAMSHIELD_DB_HOST=args.host,
        SCAMSHIELD_DB_PORT="5432",
        SCAMSHIELD_DB_USER=args.owner,
        SCAMSHIELD_DB_PASSWORD=password,
        SCAMSHIELD_DB_SSLMODE="verify-full",
        SCAMSHIELD_DB_CA=args.ca,
        SCAMSHIELD_HOSTS="operator.invalid",
        SCAMSHIELD_ORIGINS="https://operator.invalid",
        SCAMSHIELD_SECRET=secret,
    )

    def run(cmd, runenv=env):
        subprocess.run(cmd, cwd=ROOT / "backend", env=runenv, check=True)

    pg = [
        str(args.pg_bin / ("psql.exe" if os.name == "nt" else "psql")),
        "-X",
        "--no-password",
        "-v",
        "ON_ERROR_STOP=1",
        "-h",
        args.host,
        "-p",
        "5432",
        "-U",
        args.owner,
        "-d",
        "scamshield",
    ]
    pg_env = {
        **env,
        "PGSSLMODE": "verify-full",
        "PGSSLROOTCERT": args.ca,
        "PGPASSWORD": password,
    }
    try:
        if args.action == "migrate":
            print(
                "Verified backup:",
                archive(cfg, args.backup_dir, args.pg_bin),
                flush=True,
            )
            run([sys.executable, "-m", "alembic", "upgrade", "head"])
            run([sys.executable, "-m", "alembic", "check"])
            run(pg + ["-f", str(ROOT / "deploy/neon-runtime.sql")], pg_env)
        elif args.action == "set-runtime-password":
            run(pg + ["-c", r"\password scamshield_runtime"], pg_env)
        elif args.action == "import-feed":
            run(
                [
                    sys.executable,
                    "-m",
                    "app.detection.feed",
                    str(args.file.resolve()),
                    "--as-of",
                    args.as_of,
                ]
            )
        else:
            cmd = [sys.executable, "-m", "app.cli", args.action]
            if args.action == "create-admin":
                cmd += ["--email", args.email, "--name", args.name]
            run(cmd)
    except (OSError, subprocess.CalledProcessError):
        raise SystemExit(
            "Operator command stopped. Check the last completed step before retrying."
        ) from None


if __name__ == "__main__":
    main()
