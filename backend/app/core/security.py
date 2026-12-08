"""Opaque sessions, bounded password hashing and purpose-separated browser tokens."""

import hashlib
import hmac
import secrets
import threading
import time

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from fastapi import HTTPException, Request, Response

from .config import settings

hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1, type=Type.ID)
_hash_slots = threading.BoundedSemaphore(1 if settings().secure else 2)
_dummy = hasher.hash(secrets.token_urlsafe(32))


def hash_password(raw: str) -> str:
    with _hash_slots:
        return hasher.hash(raw)


def verify_password(encoded: str | None, raw: str) -> bool:
    with _hash_slots:
        try:
            valid = hasher.verify(encoded or _dummy, raw)
            return bool(encoded and valid)
        except VerificationError:
            return False


def digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def mac(purpose: str, raw: str) -> str:
    return hmac.new(
        settings().secret.get_secret_value().encode(),
        (purpose + "|" + raw).encode(),
        hashlib.sha256,
    ).hexdigest()


def cookie_name(kind: str) -> str:
    return ("__Host-" if settings().secure else "") + "scamshield_" + kind


def set_cookie(res: Response, kind: str, value: str, age: int):
    res.set_cookie(
        cookie_name(kind),
        value,
        max_age=age,
        httponly=True,
        secure=settings().secure,
        samesite="lax",
        path="/",
    )


def clear_cookie(res: Response, kind: str):
    res.delete_cookie(
        cookie_name(kind), path="/", secure=settings().secure, httponly=True, samesite="lax"
    )


def preauth_valid(raw: str) -> bool:
    try:
        body, signature = raw.rsplit(".", 1)
        issued, nonce = body.split(".")
        return (
            0 <= int(time.time()) - int(issued) < 900
            and len(nonce) == 32
            and hmac.compare_digest(mac("gate", body), signature)
        )
    except (TypeError, ValueError):
        return False


def csrf_token(req: Request, res: Response) -> str:
    session = req.cookies.get(cookie_name("session"))
    if session:
        return mac("csrf-session", session)
    gate = req.cookies.get(cookie_name("gate"), "")
    if not preauth_valid(gate):
        body = f"{int(time.time())}.{secrets.token_hex(16)}"
        gate = body + "." + mac("gate", body)
        set_cookie(res, "gate", gate, 900)
    return mac("csrf-gate", gate)


def require_csrf(req: Request):
    if req.headers.get("origin") not in settings().allowed_origins:
        raise HTTPException(403, "This request origin is not allowed.")
    raw = req.cookies.get(cookie_name("session"))
    gate = req.cookies.get(cookie_name("gate"), "")
    if raw:
        expected = mac("csrf-session", raw)
    elif preauth_valid(gate):
        expected = mac("csrf-gate", gate)
    else:
        raise HTTPException(403, "Refresh the page and try again.")
    token = req.headers.get("x-csrf-token", "")
    if not token.isascii() or not hmac.compare_digest(expected, token):
        raise HTTPException(403, "Refresh the page and try again.")
