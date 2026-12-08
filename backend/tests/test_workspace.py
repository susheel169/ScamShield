from datetime import timedelta
from secrets import token_urlsafe
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import AuditEvent, Evidence, Finding, Scan
from app.models.base import now
from app.schemas import Registration
from app.services.accounts import create_account
from app.services.history import purge_expired
from tests.conftest import API, mutation
from tests.database import fixture_version


def other_user(db):
    row = create_account(
        db,
        Registration(
            email=f"other-{uuid4().hex[:8]}@example.org",
            display_name="Other",
            password=token_urlsafe(22),
        ),
    )
    db.commit()
    return row


def add_scan(db, owner, risk=None, days=0):
    instant = now() - timedelta(days=days)
    row = Scan(
        user_id=owner,
        module="url",
        status="completed" if risk else "failed",
        risk=risk,
        created_at=instant,
        completed_at=instant if risk else None,
        detector_version_id=fixture_version(db) if risk else None,
    )
    db.add(row)
    db.flush()
    return row


def test_fresh_dashboard_has_no_data(client, signed_in):
    assert client.get(API + "/dashboard").json() == {
        "completed": 0,
        "distribution": {"low": 0, "medium": 0, "high": 0},
        "recent": [],
    }
    assert client.get(API + "/history").json() == {"items": [], "total": 0}


def test_aggregate_recent_scope_retention_and_pages(client, signed_in, db):
    own = UUID(signed_in["id"])
    for risk in ("low", "high", "high", None):
        add_scan(db, own, risk)
    add_scan(db, own, "medium", 40)
    add_scan(db, other_user(db).id, "medium")
    db.commit()
    data = client.get(API + "/dashboard").json()
    assert data["completed"] == 3 and data["distribution"] == {"low": 1, "medium": 0, "high": 2}
    assert len(data["recent"]) == 4
    page = client.get(API + "/history?limit=2&offset=2").json()
    assert page["total"] == 4 and len(page["items"]) == 2
    assert client.get(API + "/history?limit=999").status_code == 422


def test_history_deletion_is_owned_and_cascades(client, db, signed_in):
    row = add_scan(db, UUID(signed_in["id"]), "high")
    finding = Finding(scan_id=row.id, rule_code="TEST", explanation_key="fixture")
    db.add(finding)
    db.flush()
    db.add(Evidence(finding_id=finding.id, feature_code="fixture"))
    foreign = add_scan(db, other_user(db).id, "low")
    db.commit()
    assert mutation(client, "DELETE", "/history/" + str(foreign.id)).status_code == 404
    assert mutation(client, "DELETE", "/history/" + str(row.id)).status_code == 204
    assert db.scalar(select(func.count()).select_from(Evidence)) == 0
    assert db.scalar(select(func.count()).select_from(Finding)) == 0
    assert db.scalar(select(func.count()).select_from(Scan)) == 1


def test_profile_and_settings(client, db, signed_in):
    original = UUID(signed_in["id"])
    assert (
        mutation(client, "PATCH", "/profile", {"display_name": "  Renamed  "}).json()[
            "display_name"
        ]
        == "Renamed"
    )
    assert (
        mutation(client, "PATCH", "/profile", {"display_name": "ok", "role": "admin"}).status_code
        == 422
    )
    add_scan(db, original, "low", 20)
    add_scan(db, original, "medium", 1)
    db.commit()
    prefs = {"theme": "system", "retention_days": 7}
    assert mutation(client, "PUT", "/preferences", prefs).json()["preferences"] == prefs
    assert client.get(API + "/auth/me").json()["display_name"] == "Renamed"
    assert client.get(API + "/history").json()["total"] == 1
    assert (
        mutation(client, "PUT", "/preferences", {**prefs, "retention_days": 0}).status_code == 200
    )
    assert db.scalar(select(func.count()).select_from(Scan)) == 0
    assert mutation(client, "PUT", "/preferences", {**prefs, "theme": "other"}).status_code == 422


def test_operator_retention_is_repeatable(db, client, signed_in):
    uid = UUID(signed_in["id"])
    add_scan(db, uid, "high", 31)
    add_scan(db, uid, "low", 5)
    db.commit()
    assert purge_expired(db) == 1
    assert purge_expired(db) == 0


def test_completed_scan_requires_result(db, signed_in):
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.add(Scan(user_id=UUID(signed_in["id"]), module="url", status="completed"))
            db.flush()


@pytest.mark.parametrize("path", ["/overview", "/users", "/audit"])
def test_user_cannot_access_admin(client, signed_in, path):
    assert client.get(API + "/admin" + path).status_code == 403


def test_standard_member_cannot_change_status(client, signed_in):
    assert (
        mutation(
            client, "PATCH", "/admin/users/" + signed_in["id"] + "/status", {"active": False}
        ).status_code
        == 403
    )


def test_admin_statistics_audit_and_disable(admin_client, client, signed_in, credentials, db):
    initial = admin_client.get(API + "/admin/overview").json()
    assert initial == {
        "registered": 2,
        "active": 2,
        "disabled": 0,
        "administrators": 1,
        "database_ready": True,
    }
    assert admin_client.get(API + "/admin/users?limit=1").json()["total"] == 2
    path = "/admin/users/" + signed_in["id"] + "/status"
    assert mutation(admin_client, "PATCH", path, {"active": False}).status_code == 204
    assert mutation(admin_client, "PATCH", path, {"active": False}).status_code == 204
    assert client.get(API + "/auth/me").status_code == 401
    assert admin_client.get(API + "/admin/overview").json()["disabled"] == 1
    assert mutation(admin_client, "PATCH", path, {"active": True}).status_code == 204
    assert client.get(API + "/auth/me").status_code == 401
    assert (
        mutation(
            client,
            "POST",
            "/auth/login",
            {"email": credentials["email"], "password": credentials["password"]},
        ).status_code
        == 200
    )
    items = admin_client.get(API + "/admin/audit").json()["items"]
    assert sum(e["action"] == "account.disabled" for e in items) == 1
    assert items[0]["action"] == "account.signed_in"
    assert db.scalar(select(func.count()).select_from(AuditEvent)) == len(items)


def test_admin_accounts_protected(admin_client):
    admin = admin_client.get(API + "/auth/me").json()
    assert (
        mutation(
            admin_client, "PATCH", "/admin/users/" + admin["id"] + "/status", {"active": False}
        ).status_code
        == 409
    )
    assert (
        mutation(
            admin_client, "PATCH", "/admin/users/" + str(uuid4()) + "/status", {"active": False}
        ).status_code
        == 404
    )
