from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from app.api.deps import AccountUser, DB
from app.core.config import settings
from app.detection.contracts import Report
from app.detection.indicators import SOURCE
from app.models import Finding, Preferences, Scan, ThreatIndicator, ThreatSource
from app.models.base import now
from app.schemas import Input, ScanRow
from app.services import history, scans

router = APIRouter(tags=["Scan analysis"])


class Submission(Input):
    module: Literal["url", "message", "upi", "email", "job"]
    content: str = Field(min_length=1, max_length=12000)
    request_key: UUID
    lookup: bool = Field(default=False, strict=True)


@router.post("/scans", response_model=Report)
def submit(body: Submission, req: Request, user: AccountUser, db: DB):
    content = body.content.strip()
    if (
        not content
        or "\x00" in content
        or (body.module == "url" and len(content) > 4096)
    ):
        raise HTTPException(
            422, "Enter a valid excerpt within the module's length limit."
        )
    if body.lookup and body.module != "url":
        raise HTTPException(
            422, "External lookup applies only to direct URL submissions."
        )
    return scans.execute(
        db, req, user, body.module, body.request_key, text=content, external=body.lookup
    )


async def uploaded(req: Request) -> bytes:
    return await req.body()


@router.post(
    "/scans/{module}/file",
    response_model=Report,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ("image/jpeg", "image/png", "message/rfc822")
            },
        }
    },
)
def upload(
    module: Literal["email", "qr", "screenshot"],
    req: Request,
    user: AccountUser,
    db: DB,
    key: Annotated[UUID, Header(alias="X-Submission-ID")],
    data: Annotated[bytes, Depends(uploaded)],
):
    mime = req.headers.get("content-type", "").split(";")[0].strip().lower()
    if not data:
        raise HTTPException(422, "Choose a non-empty file.")
    if module == "email" and (
        b"\0" in data
        or not any(
            line.lower().startswith(
                (b"from:", b"to:", b"subject:", b"mime-version:", b"content-type:")
            )
            for line in data[:16384].splitlines()
        )
    ):
        raise HTTPException(
            422, "Choose an email message with RFC 5322 headers or paste the excerpt."
        )
    return scans.execute(db, req, user, module, key, data=data, mime=mime)


class ScanDetail(BaseModel):
    record: ScanRow
    analysis: Report | None
    finding_count: int


class FeedState(BaseModel):
    installed: bool
    indicators: int
    fresh_indicators: int
    updated: datetime | None
    fresh: bool
    rdap: bool
    web_risk: bool


@router.get("/scans/{scan_id}", response_model=ScanDetail)
def detail(scan_id: UUID, user: AccountUser, db: DB):
    scans.expire_pending(db, user.id)
    row = db.scalar(
        select(Scan).where(
            Scan.id == scan_id,
            history.visible(user.id, db.get(Preferences, user.id).retention_days),
        )
    )
    if row is None:
        raise HTTPException(404, "Scan record was not found.")
    return {
        "record": ScanRow.model_validate(row),
        "analysis": scans.persisted(db, row),
        "finding_count": db.scalar(
            select(func.count()).select_from(Finding).where(Finding.scan_id == row.id)
        ),
    }


@router.get("/intelligence/status", response_model=FeedState)
def intelligence_status(user: AccountUser, db: DB):
    cfg = settings()
    source = db.scalar(select(ThreatSource.id).where(ThreatSource.name == SOURCE))
    count, latest, fresh_count = db.execute(
        select(
            func.count(),
            func.max(ThreatIndicator.created_at),
            func.count().filter(
                ThreatIndicator.created_at >= now() - timedelta(hours=24)
            ),
        ).where(
            ThreatIndicator.source_id == source,
            ThreatIndicator.kind == "url",
            ThreatIndicator.verification == "verified",
        )
    ).one()
    return {
        "installed": source is not None,
        "indicators": count,
        "fresh_indicators": fresh_count,
        "updated": latest,
        "fresh": bool(latest and latest >= now() - timedelta(hours=24)),
        "rdap": cfg.rdap_enabled,
        "web_risk": bool(cfg.webrisk_key and cfg.webrisk_key.get_secret_value()),
    }
