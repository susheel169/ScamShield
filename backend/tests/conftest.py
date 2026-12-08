import os
from secrets import token_urlsafe
from uuid import uuid4

import pytest

os.environ["SCAMSHIELD_ENV"] = "test"
os.environ["SCAMSHIELD_DB_NAME"] = "scamshield_test"
os.environ["SCAMSHIELD_HOSTS"] = "localhost,127.0.0.1"
os.environ["SCAMSHIELD_ORIGINS"] = "http://localhost:5173"

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.db import engine, get_db
from app.main import app
from app.schemas import Registration
from app.services.accounts import create_account
from tests.database import isolated_schema

ORIGIN = "http://localhost:5173"
API = "/api/v1"


@pytest.fixture(scope="session", autouse=True)
def database():
    engine.dispose()
    with isolated_schema() as schema:
        yield schema
        engine.dispose()


@pytest.fixture
def db(database):
    with engine.connect() as conn:
        outer = conn.begin()
        with Session(
            bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as session:
            yield session
        outer.rollback()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app, base_url=ORIGIN) as browser:
        yield browser
    app.dependency_overrides.clear()


def mutation(client, method, path, payload=None):
    challenge = client.get(API + "/auth/csrf")
    assert challenge.status_code == 200, challenge.text
    return client.request(
        method,
        API + path,
        headers={"Origin": ORIGIN, "X-CSRF-Token": challenge.json()["token"]},
        **({"json": payload} if payload is not None else {}),
    )


@pytest.fixture
def credentials():
    return {
        "email": f"case-{uuid4().hex[:12]}@example.org",
        "password": token_urlsafe(23),
        "display_name": "Test Member",
    }


@pytest.fixture
def signed_in(client, credentials):
    response = mutation(client, "POST", "/auth/register", credentials)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def admin_client(client, db):
    data = Registration(
        email="operator@example.org", display_name="Test Operator", password=token_urlsafe(22)
    )
    create_account(db, data, "admin")
    db.commit()
    with TestClient(app, base_url=ORIGIN) as operator:
        assert (
            mutation(
                operator, "POST", "/auth/login", {"email": data.email, "password": data.password}
            ).status_code
            == 200
        )
        yield operator
