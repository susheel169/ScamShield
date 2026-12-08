from datetime import timedelta
import secrets
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core import security as sec
from app.main import app
from app.models import AuditEvent, AuthSession, Role, User
from app.models.base import now
from tests.conftest import API, ORIGIN, mutation


def test_registration_hashes_password_and_session(client, db, credentials, signed_in):
    assert signed_in["role"] == "user"
    assert signed_in["preferences"] == {"theme": "light", "retention_days": 30}
    assert set(signed_in) == {"id", "email", "display_name", "role", "created_at", "preferences"}
    user = db.get(User, UUID(signed_in["id"]))
    assert user.password_hash.startswith("$argon2id$")
    assert sec.verify_password(user.password_hash, credentials["password"])
    cookie = client.cookies[sec.cookie_name("session")]
    assert db.scalar(select(AuthSession.token_hash)) == sec.digest(cookie)
    assert db.scalar(select(AuthSession.token_hash)) != cookie
    assert client.get(API + "/auth/me").json() == signed_in


@pytest.mark.parametrize(
    "field,bad",
    [
        ("email", "invalid"),
        ("password", "short"),
        ("display_name", " "),
        ("display_name", "bad\u202ename"),
        ("role", "admin"),
        ("active", True),
    ],
)
def test_invalid_registration(client, credentials, db, field, bad):
    response = mutation(client, "POST", "/auth/register", {**credentials, field: bad})
    assert response.status_code == 422
    assert not db.scalar(select(func.count()).select_from(User))


def test_duplicate_normalized_registration(client, credentials, signed_in, db):
    assert (
        mutation(
            client, "POST", "/auth/register", {**credentials, "email": credentials["email"].upper()}
        ).status_code
        == 409
    )
    assert db.scalar(select(func.count()).select_from(User)) == 1
    assert (
        db.scalar(select(Role.name).join(User).where(User.email == credentials["email"])) == "user"
    )


def test_login_logout_rotation_and_replay(client, signed_in, credentials, db):
    original = client.cookies[sec.cookie_name("session")]
    response = mutation(
        client,
        "POST",
        "/auth/login",
        {"email": credentials["email"].upper(), "password": credentials["password"]},
    )
    assert response.status_code == 200
    replacement = client.cookies[sec.cookie_name("session")]
    assert replacement != original
    assert db.scalar(
        select(AuthSession.revoked_at).where(AuthSession.token_hash == sec.digest(original))
    )
    assert mutation(client, "POST", "/auth/logout").status_code == 204
    assert client.get(API + "/auth/me").status_code == 401
    client.cookies.set(sec.cookie_name("session"), replacement)
    assert client.get(API + "/auth/me").status_code == 401


def test_login_failures_generic(client, credentials, signed_in, db):
    def denied(email, pw):
        response = mutation(client, "POST", "/auth/login", {"email": email, "password": pw})
        assert response.status_code == 401
        return response.json()

    expected = denied(credentials["email"], "wrong")
    assert denied("unknown@example.org", credentials["password"]) == expected
    db.get(User, UUID(signed_in["id"])).active = False
    db.commit()
    assert denied(credentials["email"], credentials["password"]) == expected


@pytest.mark.parametrize("mode", ["expired", "revoked", "disabled", "unknown"])
def test_unusable_session(client, db, signed_in, mode):
    auth = db.scalar(select(AuthSession))
    if mode == "expired":
        auth.expires_at = now() - timedelta(minutes=1)
    if mode == "revoked":
        auth.revoked_at = now()
    if mode == "disabled":
        db.get(User, auth.user_id).active = False
    if mode == "unknown":
        client.cookies.clear()
        client.cookies.set(sec.cookie_name("session"), secrets.token_urlsafe(32))
    db.commit()
    assert client.get(API + "/dashboard").status_code == 401


def test_browser_cookie_flags_and_persistence(client, credentials):
    response = mutation(client, "POST", "/auth/register", credentials)
    session = next(
        c
        for c in response.headers.get_list("set-cookie")
        if c.startswith(sec.cookie_name("session") + "=")
    )
    assert (
        "HttpOnly" in session
        and "SameSite=lax" in session
        and "Max-Age=" in session
        and "Path=/" in session
    )
    with TestClient(
        app,
        base_url=ORIGIN,
        cookies={sec.cookie_name("session"): client.cookies[sec.cookie_name("session")]},
    ) as refreshed:
        assert refreshed.get(API + "/auth/me").json()["email"] == credentials["email"]


def test_password_change_revokes_every_session(client, credentials, signed_in):
    login = {"email": credentials["email"], "password": credentials["password"]}
    with TestClient(app, base_url=ORIGIN) as second:
        assert mutation(second, "POST", "/auth/login", login).status_code == 200
        new = secrets.token_urlsafe(24)
        assert (
            mutation(
                client, "POST", "/auth/password", {"current_password": "wrong", "new_password": new}
            ).status_code
            == 400
        )
        assert (
            mutation(
                client,
                "POST",
                "/auth/password",
                {"current_password": login["password"], "new_password": login["password"]},
            ).status_code
            == 422
        )
        assert (
            mutation(
                client,
                "POST",
                "/auth/password",
                {"current_password": login["password"], "new_password": new},
            ).status_code
            == 204
        )
        assert (
            client.get(API + "/auth/me").status_code
            == second.get(API + "/auth/me").status_code
            == 401
        )
        assert mutation(second, "POST", "/auth/login", login).status_code == 401
        assert (
            mutation(second, "POST", "/auth/login", {**login, "password": new}).status_code == 200
        )


def test_shared_rate_limit(client, db, credentials):
    from app.models import RateBucket

    payload = {"email": credentials["email"], "password": "wrong"}
    for _ in range(10):
        assert mutation(client, "POST", "/auth/login", payload).status_code == 401
    with TestClient(app, base_url=ORIGIN) as other:
        denied = mutation(other, "POST", "/auth/login", payload)
        assert denied.status_code == 429 and denied.headers["retry-after"] == "600"
    buckets = db.scalars(select(RateBucket)).all()
    assert len(buckets) == 2
    for b in buckets:
        assert len(b.key) == 64 and credentials["email"] not in b.key
        b.expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert mutation(client, "POST", "/auth/login", payload).status_code == 401
    assert db.scalar(select(func.count()).select_from(AuditEvent)) == 11


def test_exhausted_peer_does_not_allocate_additional_subject_buckets(db):
    from fastapi import HTTPException
    from app.models import RateBucket
    from app.services.accounts import rate_limit

    peer = "test-peer"
    db.add(
        RateBucket(
            key=sec.mac("rate-register-ip", peer),
            count=20,
            expires_at=now() + timedelta(minutes=10),
        )
    )
    db.commit()
    with pytest.raises(HTTPException) as denied:
        rate_limit(db, "register", peer, "new-subject@example.org")
    assert denied.value.status_code == 429
    assert db.scalar(select(func.count()).select_from(RateBucket)) == 1
