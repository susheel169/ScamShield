import argparse
from datetime import timedelta
from getpass import getpass

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, or_

from app.db import SessionLocal
from app.models import AuditEvent, AuthSession, RateBucket
from app.models.base import now
from app.schemas import Registration
from app.services.accounts import create_account
from app.services.history import purge_expired


def main():
    parser = argparse.ArgumentParser(description="ScamShield local operator commands")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin", help="Provision a new administrator")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    sub.add_parser(
        "purge-expired", help="Remove expired metadata, sessions, counters and old audit events"
    )
    args = parser.parse_args()
    with SessionLocal() as db:
        if args.command == "create-admin":
            password = getpass("New administrator password (12–128 characters): ")
            if password != getpass("Confirm password: "):
                raise SystemExit("Passwords do not match.")
            try:
                data = Registration(email=args.email, display_name=args.name, password=password)
                create_account(db, data, "admin")
            except (ValidationError, HTTPException):
                raise SystemExit(
                    "Unable to create administrator. Check the details and use a new email."
                ) from None
            db.commit()
            print("Administrator created.")
        else:
            instant = now()
            scans = purge_expired(db)
            db.execute(delete(RateBucket).where(RateBucket.expires_at <= instant))
            db.execute(
                delete(AuthSession).where(
                    or_(AuthSession.expires_at <= instant, AuthSession.revoked_at.is_not(None))
                )
            )
            db.execute(
                delete(AuditEvent).where(AuditEvent.created_at < instant - timedelta(days=90))
            )
            db.commit()
            print(f"Maintenance complete. Expired scan records removed: {scans}.")


if __name__ == "__main__":
    main()
