from datetime import timedelta
import json
from secrets import token_urlsafe

import pytest
from fastapi import Response
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import inspect, select
from sqlalchemy.exc import OperationalError

from app.core import security as sec
from app.core.config import Settings
from app.db import engine
from app.main import app
from app.models import AuditEvent
from app.services.detectors import parse_web_host
from tests.conftest import API, ORIGIN, mutation


def test_preauth_token_required_for_login_and_registration(client, credentials):
    for path in ["/auth/login", "/auth/register"]:
        assert (
            client.post(API + path, json=credentials, headers={"Origin": ORIGIN}).status_code == 403
        )
    response = client.get(API + "/auth/csrf")
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "no-store" in response.headers["cache-control"]
    token = response.json()["token"]
    with TestClient(app, base_url=ORIGIN) as other:
        denied = other.post(
            API + "/auth/register",
            headers={"Origin": ORIGIN, "X-CSRF-Token": token},
            json=credentials,
        )
        assert denied.status_code == 403


@pytest.mark.parametrize(
    "origin,token",
    [(None, "valid"), ("https://untrusted.example", "valid"), (ORIGIN, "bad"), (ORIGIN, "")],
)
def test_writes_require_both_origin_and_token(client, signed_in, origin, token):
    csrf = client.get(API + "/auth/csrf").json()["token"] if token == "valid" else token
    headers = {"X-CSRF-Token": csrf}
    if origin:
        headers["Origin"] = origin
    assert (
        client.patch(
            API + "/profile", headers=headers, json={"display_name": "Changed"}
        ).status_code
        == 403
    )
    assert client.get(API + "/auth/me").json()["display_name"] == signed_in["display_name"]


def test_token_bound_to_rotated_session(client, credentials):
    token = client.get(API + "/auth/csrf").json()["token"]
    assert mutation(client, "POST", "/auth/register", credentials).status_code == 201
    assert (
        client.post(
            API + "/auth/logout", headers={"Origin": ORIGIN, "X-CSRF-Token": token}
        ).status_code
        == 403
    )


def test_hosts_cors_headers_and_production_cookies(client, monkeypatch):
    res = client.get(API + "/health/live")
    assert res.status_code == 200 and "object-src 'none'" in res.headers["content-security-policy"]
    assert "'unsafe-inline'" not in res.headers["content-security-policy"]
    assert (
        res.headers["referrer-policy"] == "no-referrer"
        and res.headers["x-content-type-options"] == "nosniff"
    )
    assert res.headers["x-frame-options"] == "DENY" and len(res.headers["x-request-id"]) == 32
    assert client.get(API + "/health/live", headers={"Host": "unknown.example"}).status_code == 400
    headers = {
        "Access-Control-Request-Method": "PATCH",
        "Access-Control-Request-Headers": "X-CSRF-Token",
        "Origin": ORIGIN,
    }
    assert (
        client.options(API + "/profile", headers=headers).headers["access-control-allow-origin"]
        == ORIGIN
    )
    denied = client.options(
        API + "/profile", headers={**headers, "Origin": "https://foreign.example"}
    )
    assert denied.status_code == 400 and "access-control-allow-origin" not in denied.headers
    cfg = Settings(
        env="production",
        db_name="scamshield",
        hosts="app.example.org",
        origins="https://app.example.org",
        db_sslmode="verify-full",
    )
    monkeypatch.setattr(sec, "settings", lambda: cfg)
    from app.core import boundary

    monkeypatch.setattr(boundary, "settings", lambda: cfg)
    cookie = Response()
    sec.set_cookie(cookie, "session", token_urlsafe(32), 300)
    assert (
        "__Host-scamshield_session=" in cookie.headers["set-cookie"]
        and "Secure" in cookie.headers["set-cookie"]
    )
    assert "max-age=" in client.get(API + "/health/live").headers["strict-transport-security"]


@pytest.mark.parametrize(
    "options",
    [
        {"db_name": "skillion"},
        {"env": "production", "db_name": "scamshield", "origins": "http://localhost:5173"},
        {
            "env": "production",
            "db_name": "scamshield",
            "origins": "https://localhost",
            "db_sslmode": "prefer",
        },
        {"hosts": "*"},
        {"origins": "https://localhost:5173/path"},
        {"secret": "too-short"},
    ],
)
def test_config_rejects_unsafe_values(options):
    with pytest.raises(ValidationError):
        Settings(**options)


def test_request_limits_including_streams(client):
    res = client.post(
        API + "/auth/login", content=b"x" * 65537, headers={"Content-Type": "application/json"}
    )
    assert res.status_code == 413

    def chunks():
        yield b"x" * 40000
        yield b"x" * 35000

    assert (
        client.post(
            API + "/auth/login", content=chunks(), headers={"Content-Type": "application/json"}
        ).status_code
        == 413
    )
    assert (
        client.post(
            API + "/auth/login", content=b"body", headers={"Content-Type": "text/plain"}
        ).status_code
        == 415
    )


def test_redacted_errors_logs_and_audit(client, db, caplog, credentials):
    import logging

    caplog.set_level(logging.INFO, logger="scamshield.requests")
    secret = token_urlsafe(26)
    res = mutation(client, "POST", "/auth/register", {**credentials, secret: secret})
    assert res.status_code == 422
    assert mutation(client, "POST", "/auth/register", credentials).status_code == 201
    client.get(
        API + "/health/live?private=" + secret, headers={"Authorization": "Bearer " + secret}
    )
    logs = " ".join(r.message for r in caplog.records if r.name == "scamshield.requests")
    assert "request_id" in logs
    for sensitive in [
        secret,
        credentials["email"],
        credentials["password"],
        client.cookies[sec.cookie_name("session")],
    ]:
        assert sensitive not in logs + res.text
    audit = db.scalars(select(AuditEvent)).all()
    assert audit and all(e.action == "account.registered" for e in audit)
    assert set(
        json.loads(next(r.message for r in caplog.records if r.name == "scamshield.requests"))
    ) == {"request_id", "route", "method", "status", "duration_ms"}


def test_health_and_unavailable_database(client, db, monkeypatch):
    assert client.get(API + "/health/live").json() == {"status": "live"}
    assert client.get(API + "/health/ready").json() == {"status": "ready"}

    def unavailable(*args, **kwargs):
        raise OperationalError("", {}, Exception("private connection info"))

    monkeypatch.setattr(db, "scalar", unavailable)
    res = client.get(API + "/health/ready")
    assert res.status_code == 503 and "private connection info" not in res.text


def test_api_docs_and_executable_catalogue(client):
    assert client.get(API + "/docs").status_code == 200
    spec = client.get(API + "/openapi.json").json()
    assert "/api/v1/auth/register" in spec["paths"] and spec["components"]["schemas"]["Account"]
    caps = client.get(API + "/capabilities").json()
    assert len(caps) == 7 and all(c["executable"] for c in caps)
    assert len({c["id"] for c in caps}) == 7
    assert client.post(API + "/scan").status_code in (404, 405)
    assert client.get(API + "/missing").status_code == 404


@pytest.mark.parametrize(
    "value",
    [
        "file:///local",
        "https://127.0.0.1",
        "http://[::1]/",
        "https://private.local",
        "https://name:pw@example.org",
        "https://example.org:99999",
        "http://2130706433",
        "https://a.example\n",
        "https://an..example",
        "https://bad\\name.example",
    ],
)
def test_url_parser_rejects_invalid_or_internal_literals(value):
    with pytest.raises(ValueError):
        parse_web_host(value)


def test_url_parser_is_lexical(monkeypatch):
    import socket

    def offline(*args, **kwargs):
        pytest.fail("Unexpected network resolution")

    monkeypatch.setattr(socket, "getaddrinfo", offline)
    assert parse_web_host("https://Bücher.example/a") == "xn--bcher-kva.example"


def test_schema_privacy_and_migration_repeatability(database):
    from alembic import command
    from alembic.config import Config
    from app.core.config import ROOT
    from app.models import Base

    cfg = Config(str(ROOT / "backend/alembic.ini"))
    command.upgrade(cfg, "head")
    command.check(cfg)
    inspector = inspect(engine)
    assert set(inspector.get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
    for table in (
        "scan_records",
        "scan_findings",
        "detection_evidence",
        "audit_events",
        "community_reports",
    ):
        names = {c["name"] for c in inspector.get_columns(table)}
        assert not names & {
            "raw",
            "content",
            "url",
            "body",
            "password",
            "ip_address",
            "token",
            "file_bytes",
            "headers",
        }
    assert "token_hash" in {c["name"] for c in inspector.get_columns("auth_sessions")}


def test_cli_create_admin_and_maintenance(monkeypatch, db, client, credentials):
    import sys
    from contextlib import nullcontext
    from app import cli
    from app.models import User, Role, RateBucket
    from app.models.base import now

    monkeypatch.setattr(cli, "SessionLocal", lambda: nullcontext(db))
    monkeypatch.setattr(cli, "getpass", lambda prompt: credentials["password"])
    monkeypatch.setattr(
        sys,
        "argv",
        ["operator", "create-admin", "--email", credentials["email"], "--name", "Operator"],
    )
    cli.main()
    user = db.scalar(select(User).where(User.email == credentials["email"]))
    assert db.get(Role, user.role_id).name == "admin"
    with pytest.raises(SystemExit):
        cli.main()
    db.add(RateBucket(key="x" * 64, count=1, expires_at=now() - timedelta(minutes=1)))
    db.commit()
    monkeypatch.setattr(sys, "argv", ["operator", "purge-expired"])
    cli.main()
    cli.main()
    assert db.scalar(select(RateBucket.key)) is None


def test_fresh_migration_reverses_and_reapplies_without_touching_other_schemas():
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from app.core.config import ROOT, settings
    from tests.database import isolated_schema

    cfg = Config(str(ROOT / "backend/alembic.ini"))
    with isolated_schema():
        command.downgrade(cfg, "base")
        isolated = create_engine(settings().database_url)
        try:
            assert set(inspect(isolated).get_table_names()) == {"alembic_version"}
            command.upgrade(cfg, "head")
            with isolated.connect() as conn:
                assert conn.scalar(text("SELECT count(*) FROM users")) == 0
                assert conn.scalar(text("SELECT count(*) FROM threat_indicators")) == 0
                assert conn.scalar(text("SELECT count(*) FROM role_permissions")) == 4
        finally:
            isolated.dispose()


def test_local_configuration_preserves_literal_password_and_existing_file(tmp_path, monkeypatch):
    from app import configure
    from app.core import config

    template = (config.ROOT / ".env.example").read_text(encoding="utf-8")
    (tmp_path / ".env.example").write_text(template, encoding="utf-8")
    monkeypatch.setattr(configure, "ROOT", tmp_path)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.delenv("SCAMSHIELD_DB_PASSWORD", raising=False)
    password = token_urlsafe(20) + chr(39) + chr(92) * 2 + chr(36) + "{TEMP}" + chr(92)
    monkeypatch.setattr(configure, "getpass", lambda _: password)
    configure.main()
    original = (tmp_path / ".env").read_bytes()
    assert Settings().db_password.get_secret_value() == password
    with pytest.raises(SystemExit):
        configure.main()
    assert (tmp_path / ".env").read_bytes() == original
