"""Redact by construction: route templates, request IDs and numeric timing only."""

import asyncio
from threading import BoundedSemaphore
from fastapi import HTTPException, Request
from .security import require_csrf, cookie_name
import json
import re
import logging
import time
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from .config import settings

log = logging.getLogger("scamshield.requests")
BODY_LIMIT = 64 * 1024
UPLOADS = BoundedSemaphore(1 if settings().secure else 2)
ASSET = re.compile(
    r"/assets/[A-Za-z0-9_.-]+-[A-Za-z0-9_-]{8,}\.(?:js|css|woff2?|svg|png)"
)
FILE_ROUTES = {
    "/api/v1/scans/" + key + "/file": key for key in ("email", "qr", "screenshot")
}
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; "
    "object-src 'none'; worker-src 'none'"
)


class SecurityBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start, identifier, status = time.monotonic(), uuid4().hex, 500
        started = False
        if settings().secure:
            # The public origin uses TLS even when trusted ingress terminates it.
            scope = {**scope, "scheme": "https"}

        async def safe_send(event):
            nonlocal status, started
            if event["type"] == "http.response.start":
                started, status = True, event["status"]
                headers = MutableHeaders(scope=event)
                headers.update(
                    {
                        "Content-Security-Policy": CSP,
                        "X-Content-Type-Options": "nosniff",
                        "Referrer-Policy": "no-referrer",
                        "X-Frame-Options": "DENY",
                        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
                        "X-Request-ID": identifier,
                        "Cache-Control": "public, max-age=31536000, immutable"
                        if status == 200 and ASSET.fullmatch(scope["path"])
                        else "no-store",
                    }
                )
                if settings().secure:
                    headers["Strict-Transport-Security"] = "max-age=31536000"
            await send(event)

        async def error(code, message):
            await JSONResponse({"detail": message}, status_code=code)(
                scope, receive, safe_send
            )

        held = False
        try:
            module = (
                FILE_ROUTES.get(scope["path"]) if scope["method"] == "POST" else None
            )
            limit = (
                (256 * 1024 if module == "email" else 5 * 1024**2)
                if module
                else BODY_LIMIT
            )
            length = Headers(scope=scope).get("content-length")
            if length and (
                not length.isascii() or not length.isdecimal() or len(length) > 12
            ):
                return await error(400, "Invalid request length.")
            if length and int(length) > limit:
                return await error(413, "Request exceeds the size limit.")
            if module:
                req = Request(scope)
                try:
                    require_csrf(req)
                except HTTPException as exc:
                    return await error(exc.status_code, exc.detail)
                if not req.cookies.get(cookie_name("session")):
                    return await error(401, "Sign in to submit a file.")
                mime = req.headers.get("content-type", "").split(";")[0].strip().lower()
                allowed = (
                    {"message/rfc822"}
                    if module == "email"
                    else {"image/jpeg", "image/png"}
                )
                if mime not in allowed:
                    return await error(
                        415, "The file type is unsupported for this module."
                    )
                held = UPLOADS.acquire(blocking=False)
                if not held:
                    return await error(
                        429, "Upload capacity is busy. Try again shortly."
                    )
            data = bytearray()
            while True:
                remaining = 15 - (time.monotonic() - start)
                if remaining <= 0:
                    return await error(408, "The request body timed out.")
                try:
                    event = await asyncio.wait_for(receive(), remaining)
                except TimeoutError:
                    return await error(408, "The request body timed out.")
                if event["type"] == "http.disconnect":
                    return
                chunk = event.get("body", b"")
                if len(data) + len(chunk) > limit:
                    return await error(413, "Request exceeds the size limit.")
                data.extend(chunk)
                if not event.get("more_body"):
                    break
            if (
                not module
                and data
                and scope["method"] in {"POST", "PUT", "PATCH", "DELETE"}
            ):
                mime = (
                    Headers(scope=scope)
                    .get("content-type", "")
                    .split(";")[0]
                    .strip()
                    .lower()
                )
                if mime != "application/json":
                    return await error(415, "This endpoint accepts JSON only.")
            replayed = False

            async def replay():
                nonlocal replayed
                if replayed:
                    return await receive()
                replayed = True
                return {"type": "http.request", "body": bytes(data), "more_body": False}

            await self.app(scope, replay, safe_send)
        except Exception:
            if started:
                raise RuntimeError("Response interrupted.") from None
            await error(500, "The request could not be completed.")
        finally:
            if held:
                UPLOADS.release()
            route = getattr(scope.get("route"), "path", None)
            method = scope["method"]
            log.info(
                json.dumps(
                    {
                        "request_id": identifier,
                        "method": method
                        if method
                        in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
                        else "OTHER",
                        "route": route or "unmatched",
                        "status": status,
                        "duration_ms": round((time.monotonic() - start) * 1000),
                    }
                )
            )
