from uuid import uuid4, UUID
from datetime import timedelta
from secrets import token_urlsafe
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app
from app.models import Scan
from app.models.base import now
from app.production import configure, proxy_networks
from app.detection.contracts import Analysis
from app.detection.indicators import local_lookup
from app.detection.messages import inspect_text
from tests.conftest import API, ORIGIN, mutation


def new_report(**fields):
    return {
        "category": "credential_request",
        "channel": "message",
        "request_key": str(uuid4()),
        **fields,
    }


def post(client, path, data):
    return mutation(client, "POST", path, data)


def test_report_lifecycle_and_official_boundary(client, signed_in, admin_client):
    inc = new_report()
    created = post(client, "/community/reports", inc)
    assert created.status_code == 201
    row = created.json()
    assert post(client, "/community/reports", inc).json()["id"] == row["id"]
    assert (
        post(
            client, "/community/reports", {**inc, "category": "fake_reward"}
        ).status_code
        == 409
    )
    decision = "/admin/community/" + row["id"] + "/decision"
    assert (
        post(client, decision, {"action": "review", "revision": 0}).status_code == 403
    )

    def act(action, version, reason=None):
        return post(
            admin_client,
            decision,
            {"action": action, "reason": reason, "revision": version},
        )

    assert act("publish", 0, "pattern_consistent").status_code == 409
    assert act("review", 0).json()["state"] == "in_review"
    assert act("publish", 0, "pattern_consistent").status_code == 409
    assert act("publish", 1, "duplicate").status_code == 422
    assert act("publish", 1, "pattern_consistent").json()["disposition"] == "published"
    assert client.get(API + "/community/summary").json() == {
        "total": 1,
        "items": [{"category": "credential_request", "channel": "message", "count": 1}],
    }
    assert not client.get(API + "/intelligence/status").json()["installed"]
    assert act("reopen", 2, "needs_review").json()["state"] == "in_review"
    assert client.get(API + "/community/summary").json()["total"] == 0
    assert act("dismiss", 3, "duplicate").json()["disposition"] == "dismissed"
    assert act("reopen", 4, "needs_review").status_code == 200
    assert act("publish", 5, "pattern_consistent").status_code == 200
    assert (
        post(
            client, "/community/reports/" + row["id"] + "/withdraw", {"revision": 6}
        ).json()["disposition"]
        == "withdrawn"
    )
    assert client.get(API + "/community/summary").json()["total"] == 0
    assert act("reopen", 7, "needs_review").status_code == 409
    assert (
        len(admin_client.get(API + "/admin/community/" + row["id"]).json()["events"])
        == 7
    )
    assert (
        admin_client.get(
            API
            + "/admin/community?state=closed&category=credential_request&order=oldest"
        ).json()["total"]
        == 1
    )


def test_evidence_access_minimisation_and_expiry(client, signed_in, admin_client, db):
    private = token_urlsafe(22)
    data = post(
        client,
        "/scans",
        {
            "module": "message",
            "content": "Please share your OTP. " + private,
            "request_key": str(uuid4()),
        },
    ).json()
    sid = data["scan_id"]
    assert sid and data["findings"]
    assert (
        post(
            client, "/community/reports", new_report(channel="job", scan_id=sid)
        ).status_code
        == 404
    )
    assert (
        post(admin_client, "/community/reports", new_report(scan_id=sid)).status_code
        == 404
    )
    r = post(client, "/community/reports", new_report(scan_id=sid)).json()
    path = API + "/admin/community/" + r["id"]
    detail = admin_client.get(path).json()
    assert detail["has_scan"] and "text.secret" in detail["finding_codes"]
    assert not any(
        x in str(detail) for x in [private, signed_in["email"], sid, signed_in["id"]]
    )
    assert client.get(path).status_code == 403
    db.get(Scan, UUID(sid)).created_at = now() - timedelta(days=100)
    db.commit()
    assert admin_client.get(path).json()["finding_codes"] == []
    assert client.get(API + "/scans/" + sid).status_code == 404
    assert mutation(client, "DELETE", "/history/" + sid).status_code == 204
    assert not admin_client.get(path).json()["has_scan"]


def test_community_scope_and_validation(client, signed_in, admin_client):
    assert (
        post(client, "/community/reports", new_report(content="private")).status_code
        == 422
    )
    assert (
        post(client, "/community/reports", new_report(category="unknown")).status_code
        == 422
    )
    row = post(admin_client, "/community/reports", new_report()).json()
    assert (
        post(
            admin_client,
            "/admin/community/" + row["id"] + "/decision",
            {"action": "review", "revision": 0},
        ).status_code
        == 403
    )
    assert client.get(API + "/community/reports").json()["total"] == 0
    assert (
        post(
            client, "/community/reports/" + row["id"] + "/withdraw", {"revision": 0}
        ).status_code
        == 404
    )
    assert client.post(API + "/community/reports", json=new_report()).status_code == 403
    with TestClient(app, base_url=ORIGIN) as anonymous:
        assert anonymous.get(API + "/community/summary").status_code == 401
    assert client.get(API + "/community/reports?order=unexpected").status_code == 422


def test_community_rate_limit(client, signed_in):
    for _ in range(8):
        assert post(client, "/community/reports", new_report()).status_code == 201
    last = post(client, "/community/reports", new_report())
    assert last.status_code == 429 and last.headers["retry-after"] == "600"


def test_history_and_account_search_scopes(client, signed_in, admin_client):
    row = post(
        client,
        "/scans",
        {
            "module": "message",
            "content": "Please send your password now.",
            "request_key": str(uuid4()),
        },
    ).json()
    sid = row["scan_id"]
    assert (
        client.get(
            API + "/history",
            params={
                "record_id": sid,
                "status": "completed",
                "risk": "high",
                "order": "oldest",
            },
        ).json()["total"]
        == 1
    )
    assert (
        client.get(API + "/history", params={"record_id": sid, "module": "job"}).json()[
            "total"
        ]
        == 0
    )
    assert (
        admin_client.get(API + "/history", params={"record_id": sid}).json()["total"]
        == 0
    )
    for q, total in [(signed_in["email"], 1), ("%", 0), ("_", 0)]:
        assert (
            admin_client.get(
                API + "/admin/users",
                params={"q": q, "order": "oldest", "status": "active"},
            ).json()["total"]
            == total
        )
    assert client.get(API + "/history?record_id=bad").status_code == 422


@pytest.mark.parametrize(
    ("phrase", "present"),
    [
        ("Don’t share your OTP with anyone.", False),
        ("Do not ever send your password.", False),
        ("Please share your one-time passcode.", True),
        ("Never share your OTP, but send your PIN now.", True),
        ("हम ओटीपी नहीं मांगते।", False),
        ("మీ ఓటీపీ పంపండి", True),
        ("Please share the meeting agenda.", False),
    ],
)
def test_disclosure_context(phrase, present):
    result = Analysis("message")
    inspect_text(phrase, result)
    assert ("text.secret" in result.signals) == present


def test_text_scan_performs_no_feed_queries():
    from app.detection.pipeline import analyze
    from app.core.config import settings

    class NoFeedQueries:
        def scalar(self, *args):
            pytest.fail("A text-only scan queried the feed")

    report = analyze(
        "message",
        settings(),
        text="Please send your one-time passcode.",
        indicator=local_lookup(NoFeedQueries()),
    )
    assert report.verdict == "high"


@pytest.mark.parametrize("value", ["*", "0.0.0.0/0", "::/0", "unknown.example"])
def test_proxy_wildcards_and_names_rejected(value):
    with pytest.raises(ValueError):
        proxy_networks(value)


def test_production_origin_and_listener():
    env = {
        "SCAMSHIELD_ENV": "production",
        "SCAMSHIELD_DB_USER": "scamshield_runtime",
        "RENDER_EXTERNAL_HOSTNAME": "demo.onrender.com",
        "PORT": "3131",
    }
    assert configure(env) == (3131, [])
    assert env["SCAMSHIELD_ORIGINS"] == "https://demo.onrender.com"
    env.update(
        SCAMSHIELD_PUBLIC_HOSTS="app.example.org",
        SCAMSHIELD_TRUSTED_PROXY_IPS="192.0.2.4,2001:db8::5",
    )
    assert configure(env) == (3131, ["192.0.2.4", "2001:db8::5"])
    assert env["SCAMSHIELD_HOSTS"] == "demo.onrender.com,app.example.org"
    for overrides in [
        {"SCAMSHIELD_PUBLIC_HOSTS": "https://bad.example/"},
        {"PORT": "65536"},
        {"SCAMSHIELD_DB_USER": "owner"},
    ]:
        with pytest.raises(ValueError):
            configure({**env, **overrides})


def test_cached_assets_only_on_success(client):
    from app.core.boundary import ASSET
    from app.core.config import ROOT

    files = list((ROOT / "frontend/dist/assets").glob("index-*.js"))
    if files:
        res = client.get("/assets/" + files[0].name)
        assert res.status_code == 200 and "immutable" in res.headers["cache-control"]
    assert ASSET.fullmatch("/assets/index-Aa123456.js")
    assert not ASSET.fullmatch("/assets/../api/auth/me")
    assert (
        client.get("/assets/absent-Aa123456.js").headers["cache-control"] == "no-store"
    )
    assert client.get(API + "/health/live").headers["cache-control"] == "no-store"


def test_body_deadline_applies_before_reading_another_chunk(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from app.core import boundary
    from starlette.types import Scope

    ticks = iter([0.0, 16.0, 16.1])
    monkeypatch.setattr(
        boundary, "time", SimpleNamespace(monotonic=lambda: next(ticks))
    )
    events = []

    async def receive():
        pytest.fail("Deadline must be enforced before receiving more data")

    async def send(message):
        events.append(message)

    async def downstream(*args):
        pytest.fail("Expired request reached the application")

    scope: Scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/scans",
        "headers": [],
    }
    asyncio.run(boundary.SecurityBoundary(downstream)(scope, receive, send))
    assert events[0]["status"] == 408


def test_older_indicator_snapshot_cannot_replace_newer_one(tmp_path, db):
    from app.detection.feed import load_snapshot
    from app.models import ThreatIndicator

    csv = tmp_path / "test.csv"
    csv.write_text(
        "url,verified,online\nhttps://example.org/training-input,yes,yes\n"
    )
    timestamp = now() - timedelta(minutes=5)
    assert load_snapshot(db, csv, timestamp) == 1
    stored = db.scalar(select(ThreatIndicator.value_digest))
    with pytest.raises(ValueError, match="newer snapshot"):
        load_snapshot(db, csv, timestamp - timedelta(minutes=1))
    db.rollback()
    assert db.scalar(select(ThreatIndicator.value_digest)) == stored
