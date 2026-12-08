import json
import struct
import zlib
from datetime import timedelta
from uuid import UUID, uuid4
from sqlalchemy import func, select
from app.models import Scan, Finding, Evidence, Preferences
from app.models.base import now
from app.detection import feed
from app.detection.enrichment import enrich
from app.detection.contracts import Analysis
from app.detection.urls import parse
from app.services import scans
from tests.conftest import API, ORIGIN, mutation
from tests.test_workspace import other_user, add_scan
from tests.test_images import fixture_image
from tests.test_qr import qr_image


def run(client, module, value, key=None, lookup=False):
    return mutation(
        client,
        "POST",
        "/scans",
        {
            "module": module,
            "content": value,
            "request_key": str(key or uuid4()),
            "lookup": lookup,
        },
    )


def upload(client, module, blob, mime):
    csrf = client.get(API + "/auth/csrf").json()["token"]
    return client.post(
        API + "/scans/" + module + "/file",
        content=blob,
        headers={
            "Origin": ORIGIN,
            "X-CSRF-Token": csrf,
            "Content-Type": mime,
            "X-Submission-ID": str(uuid4()),
        },
    )


def test_saved_report_replay_and_deletion(client, signed_in, db):
    secret = "private-marker-jane"
    key = uuid4()
    r = run(client, "message", "Send your OTP immediately. " + secret, key)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verdict"] == "high" and body["scan_id"] and body["finished_at"]
    assert (
        run(client, "message", "Send your OTP immediately. " + secret, key).json()[
            "scan_id"
        ]
        == body["scan_id"]
    )
    assert run(client, "job", "Kindly attend your interview", key).status_code == 409
    saved = client.get(API + "/scans/" + body["scan_id"]).json()
    assert (
        saved["analysis"]["findings"] == body["findings"]
        and saved["analysis"]["display"] == []
    )
    scan = db.get(Scan, UUID(body["scan_id"]))
    assert secret not in json.dumps(scan.report_meta)
    assert all(secret not in json.dumps(f.details) for f in db.scalars(select(Finding)))
    assert client.get(API + "/history?module=message").json()["total"] == 1
    assert client.get(API + "/history?module=job").json()["total"] == 0
    assert client.get(API + "/dashboard").json()["distribution"]["high"] == 1
    assert mutation(client, "DELETE", "/history/" + body["scan_id"]).status_code == 204
    assert db.scalar(select(func.count()).select_from(Evidence)) == 0
    assert client.get(API + "/scans/" + body["scan_id"]).status_code == 404


def test_guessed_ids_off_and_expiry(client, signed_in, db):
    owner = UUID(signed_in["id"])
    for row in [
        add_scan(db, other_user(db).id, "high"),
        add_scan(db, owner, "high", 40),
    ]:
        assert client.get(API + "/scans/" + str(row.id)).status_code == 404
    mutation(client, "PUT", "/preferences", {"theme": "light", "retention_days": 0})
    r = run(client, "upi", "upi://pay?pa=superprivate@upi&cu=INR").json()
    assert r["scan_id"] is None and "s•••@u•••" in r["display"][0]
    assert (
        db.scalar(select(func.count()).select_from(Scan).where(Scan.user_id == owner))
        == 0
    )


def test_retention_changed_during_scan_does_not_recreate(
    client, signed_in, db, monkeypatch
):
    real = scans.analyze
    uid = UUID(signed_in["id"])

    def changed(*args, **kwargs):
        db.get(Preferences, uid).retention_days = 0
        from app.services.history import purge_expired

        db.flush()
        purge_expired(db, uid)
        db.commit()
        return real(*args, **kwargs)

    monkeypatch.setattr(scans, "analyze", changed)
    assert run(client, "message", "Please send your OTP").json()["scan_id"] is None
    assert client.get(API + "/history").json()["total"] == 0


def test_pending_interrupted_and_resource_slots(client, signed_in, db):
    stale = Scan(
        user_id=UUID(signed_in["id"]),
        module="url",
        status="pending",
        request_key=uuid4(),
        created_at=now() - timedelta(minutes=8),
    )
    db.add(stale)
    db.commit()
    r = client.get(API + "/scans/" + str(stale.id)).json()
    assert r["record"]["status"] == "failed" and r["record"]["quality"] == "unavailable"
    assert scans.IMAGES.acquire(False)
    try:
        assert (
            upload(client, "qr", qr_image("simple text"), "image/png").status_code
            == 429
        )
    finally:
        scans.IMAGES.release()


def test_rate_budget_and_csrf(client, signed_in, db):
    from app.services.accounts import rate_limit

    for _ in range(40):
        rate_limit(db, "scan", "fixture-peer", signed_in["id"])
    assert run(client, "url", "https://example.net").status_code == 429
    assert (
        client.post(
            API + "/scans/qr/file",
            content=b"raw",
            headers={"Content-Type": "image/png"},
        ).status_code
        == 403
    )


def test_email_image_size_magic_bombs_and_privacy(client, signed_in, db):
    r = upload(
        client,
        "email",
        b"From: Test <member@example.org>\r\nSubject: Hello\r\n\r\nSend your OTP immediately.",
        "message/rfc822",
    )
    assert r.status_code == 200 and r.json()["verdict"] == "high"
    assert (
        upload(client, "email", b"binary\x00payload", "message/rfc822").status_code
        == 422
    )
    assert (
        upload(client, "email", b"x" * (256 * 1024 + 1), "message/rfc822").status_code
        == 413
    )
    assert (
        upload(client, "qr", b"x" * (5 * 1024**2 + 1), "image/png").status_code == 413
    )
    assert upload(client, "qr", b"<svg/>", "image/svg+xml").status_code == 415
    original = fixture_image()
    ihdr = struct.pack(">I", 200000) + original[20:29]
    too_large = (
        original[:16]
        + ihdr
        + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
        + original[33:]
    )
    assert upload(client, "qr", too_large, "image/png").status_code == 422
    r = upload(
        client, "qr", qr_image("upi://pay?pa=privateparty@upi"), "image/png"
    ).json()
    assert (
        r["preview"] and r["display"] and "privateparty" not in json.dumps(r["display"])
    )
    saved = client.get(API + "/scans/" + r["scan_id"]).json()["analysis"]
    assert (
        not saved["preview"]
        and saved["display"] == []
        and "privateparty" not in json.dumps(saved)
    )


def test_feed_freshness_and_exactness(tmp_path, client, signed_in, db):
    path = tmp_path / "fixture.csv"
    path.write_text(
        "url,verified,online\nhttps://example.org/test,yes,yes\nhttps://example.org/old,no,yes\n"
    )
    assert feed.load_snapshot(db, path, now() - timedelta(hours=2)) == 1
    assert (
        run(client, "url", "https://example.org/test").json()["verdict"] == "verified"
    )
    assert (
        run(client, "url", "https://example.org/other").json()["verdict"] != "verified"
    )
    assert client.get(API + "/intelligence/status").json()["fresh"]
    from app.models import ThreatIndicator

    for row in db.scalars(select(ThreatIndicator)):
        row.created_at = now() - timedelta(hours=25)
    db.commit()
    r = run(client, "url", "https://example.org/test").json()
    assert r["quality"] == "partial" and r["verdict"] != "verified"


def test_reputation_positive_is_distinct_and_query_is_private():
    from types import SimpleNamespace
    from pydantic import SecretStr

    cfg = SimpleNamespace(rdap_enabled=False, webrisk_key=SecretStr("test-key"))
    case = Analysis("url")
    calls = []

    def checker(name, address, key):
        calls.append(name)
        return {"match": True}

    enrich(parse("https://example.com/path"), case, True, cfg, checker)
    assert (
        case.finish().verdict == "high"
        and case.signals["external.webrisk"].source_kind == "reputation"
    )
    enrich(parse("https://example.com/?token=redacted"), case, True, cfg, checker)
    assert calls == ["webrisk"]


def test_worker_failure_leaves_consistent_record(client, signed_in, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("sensitive marker")

    monkeypatch.setattr(scans, "analyze", broken)
    r = run(client, "job", "Private work application with an interview").json()
    assert (
        r["quality"] == "unavailable"
        and r["verdict"] == "insufficient"
        and "sensitive marker" not in json.dumps(r)
    )
    assert (
        client.get(API + "/scans/" + r["scan_id"]).json()["record"]["status"]
        == "failed"
    )
