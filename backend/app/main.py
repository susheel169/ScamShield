from html import escape

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from app.api import admin, auth, capabilities, health, workspace, scans, community
from app.api.deps import browser_write
from app.core.boundary import SecurityBoundary
from app.core.config import ROOT, settings

app = FastAPI(
    title="ScamShield",
    version="4.0.0",
    description="Private fraud analysis, accounts, history and administration API. "
    "Browser writes require an allowed Origin and a token from /auth/csrf.",
    docs_url=None,
    redoc_url=None,
    openapi_url="/api/v1/openapi.json",
)
api = APIRouter(prefix="/api/v1", dependencies=[Depends(browser_write)])
for router in (auth.router, workspace.router, admin.router, health.router, capabilities.router, scans.router, community.router):
    api.include_router(router)
app.include_router(api)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings().allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "X-Submission-ID"],
)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=settings().allowed_hosts, www_redirect=False
)
app.add_middleware(SecurityBoundary)


@app.exception_handler(RequestValidationError)
async def validation_error(req: Request, exc: RequestValidationError):
    hints = {
        "email": "Enter a valid email address.",
        "display_name": "Use a name of 1–60 printable characters.",
        "password": "Check the password length.",
        "new_password": "Use 12–128 characters.",
    }
    fields = {key: hints[key] for err in exc.errors() for key in err["loc"] if key in hints}
    return JSONResponse(
        {"detail": "Check the submitted fields.", "fields": fields}, status_code=422
    )


@app.get("/api/v1/docs", response_class=HTMLResponse, include_in_schema=False)
def docs():
    spec = app.openapi()
    operations = (
        f"<li><code>{escape(method.upper())} {escape(path)}</code> — {escape(op['summary'])}</li>"
        for path, operations in spec["paths"].items()
        for method, op in operations.items()
    )
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>ScamShield API</title>'
        "<main><h1>ScamShield API v1</h1><p>Browser writes require an allowed Origin and X-CSRF-Token. "
        "Fetch /api/v1/auth/csrf with the same cookie jar before a write.</p>"
        '<p><a href="/api/v1/openapi.json">OpenAPI schema</a></p><ul>'
        + "".join(operations)
        + "</ul></main></html>"
    )


dist = ROOT / "frontend/dist"
if (dist / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    if path.startswith(("api/", "assets/")) or path in {"api", "assets"}:
        raise HTTPException(404, "Endpoint was not found.")
    if path == "shield.svg" and (dist / "shield.svg").is_file():
        return FileResponse(dist / "shield.svg")
    if not (dist / "index.html").is_file():
        raise HTTPException(404, "Open the frontend development server or build the frontend.")
    return FileResponse(dist / "index.html")
