"""Serve the built SPA and API in an isolated test schema for Playwright."""

import os

from app.core.config import ROOT
from tests.database import isolated_schema, fixture_version


def main():
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise SystemExit("Build the frontend with npm run build before running browser tests.")
    secret = os.environ["SCAMSHIELD_E2E_PASSWORD"]
    with isolated_schema():
        from app.db import SessionLocal, engine
        from app.models import Scan
        from app.models.base import now
        from app.run import main as serve
        from app.schemas import Registration
        from app.services.accounts import create_account

        with SessionLocal() as db:
            create_account(
                db,
                Registration(
                    email="operator@example.org", display_name="Test Operator", password=secret
                ),
                "admin",
            )
            member = create_account(
                db,
                Registration(
                    email="fixture@example.org", display_name="Fixture Member", password=secret
                ),
            )
            db.add(
                Scan(
                    user_id=member.id,
                    module="url",
                    status="completed",
                    risk="medium",
                    completed_at=now(),
                    detector_version_id=fixture_version(db),
                )
            )
            db.commit()
        try:
            serve()
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
