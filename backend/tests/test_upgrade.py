"""Run the original revision, seed it, then prove the same account and cookie still work."""

from datetime import timedelta
from secrets import token_urlsafe
from uuid import uuid4
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text, select
from sqlalchemy.orm import Session
from app.core import security
from app.core.config import ROOT, Settings
from app.db import get_db
from app.main import app
from app.models import Preferences, User, Scan, Finding, Evidence, AuditEvent
from app.models.base import now
from app.schemas import Registration
from app.services import accounts
from tests.conftest import API, ORIGIN
from tests.database import isolated_schema, fixture_version


def test_populated_phase1_forward_upgrade():
    with isolated_schema("20261204_0001"):
        engine = create_engine(Settings().database_url, hide_parameters=True)
        try:
            with Session(engine, expire_on_commit=False) as db:
                users = []
                for role in ("user", "admin"):
                    u = accounts.create_account(
                        db,
                        Registration(
                            email=role + "@example.org",
                            display_name=role,
                            password=token_urlsafe(24),
                        ),
                        role,
                    )
                    users.append((u.id, u.password_hash))
                owner = users[0][0]
                pref = db.get(Preferences, owner)
                pref.theme = "light"
                pref.retention_days = 7
                cookie = token_urlsafe(38)
                from app.models import AuthSession

                session = AuthSession(
                    user_id=owner,
                    token_hash=security.digest(cookie),
                    expires_at=now() + timedelta(days=2),
                )
                db.add(session)
                db.flush()
                record, finding, evidence = uuid4(), uuid4(), uuid4()
                db.execute(
                    text(
                        "INSERT INTO scan_records (id,user_id,module,status,risk,completed_at,detector_version_id) VALUES (:id,:uid,'url','completed','medium',now(),:version)"
                    ),
                    {"id": record, "uid": owner, "version": fixture_version(db)},
                )
                db.execute(
                    text(
                        "INSERT INTO scan_findings (id,scan_id,rule_code,explanation_key) VALUES (:id,:scan,'fixture','existing')"
                    ),
                    {"id": finding, "scan": record},
                )
                db.add(
                    Evidence(id=evidence, finding_id=finding, feature_code="existing")
                )
                accounts.audit(db, "test.upgrade", owner)
                db.commit()
                session_id = session.id
            cfg = Config(str(ROOT / "backend/alembic.ini"))
            command.upgrade(cfg, "head")
            command.upgrade(cfg, "head")
            command.check(cfg)
            with Session(engine) as db:
                for uid, h in users:
                    assert db.get(User, uid).password_hash == h
                assert db.get(AuthSession, session_id).revoked_at is None
                assert (
                    db.get(Evidence, evidence)
                    and db.get(Finding, finding)
                    and db.get(Scan, record).risk == "medium"
                )
                assert db.scalar(
                    select(AuditEvent).where(AuditEvent.action == "test.upgrade")
                )
                assert accounts.has_permission(
                    db, db.get(User, users[1][0]), "accounts.manage"
                )
                previous = dict(app.dependency_overrides)
                app.dependency_overrides[get_db] = lambda: db
                try:
                    with TestClient(app, base_url=ORIGIN) as client:
                        client.cookies.set(security.cookie_name("session"), cookie)
                        response = client.get(API + "/auth/me")
                        assert response.status_code == 200
                        assert response.json()["preferences"] == {
                            "theme": "light",
                            "retention_days": 7,
                        }
                        r = client.get(API + "/scans/" + str(record)).json()
                        assert (
                            r["finding_count"] == 1
                            and r["analysis"] is None
                            and r["record"]["risk"] == "medium"
                        )
                finally:
                    app.dependency_overrides.clear()
                    app.dependency_overrides.update(previous)
        finally:
            engine.dispose()
