"""Privacy-preserving, structured reports. Publication changes aggregate counts only."""

import json
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from app.api.deps import AccountUser, DB, admin_permission
from app.core.config import ROOT
from app.models import (
    CommunityReport as Row,
    Finding,
    ModerationEvent,
    Preferences,
    Scan,
    User,
)
from app.models.base import now
from app.schemas import Input, Module
from app.services import accounts, history

router = APIRouter(tags=["Community reports"])
Moderator = Annotated[User, Depends(admin_permission("community.moderate"))]
State = Literal["submitted", "in_review", "closed"]
Reason = Literal[
    "pattern_consistent",
    "insufficient_evidence",
    "duplicate",
    "outside_scope",
    "needs_review",
]
Offset = Annotated[int, Query(ge=0, le=100000)]
Limit = Annotated[int, Query(ge=1, le=50)]
PATTERNS = json.loads(
    (ROOT / "shared/report-patterns.json").read_text(encoding="utf-8")
)


class NewReport(Input):
    channel: Module
    category: str = Field(min_length=1, max_length=32)
    request_key: UUID
    scan_id: UUID | None = None

    @field_validator("category")
    @classmethod
    def known_pattern(cls, value):
        if value not in PATTERNS:
            raise ValueError("Choose a listed pattern.")
        return value


class Version(Input):
    revision: int = Field(ge=0, strict=True)


class Decision(Version):
    action: Literal["review", "publish", "dismiss", "reopen"]
    reason: Reason | None = None


class ReportRow(BaseModel):
    id: UUID
    category: str
    channel: str | None
    state: State
    disposition: str | None
    revision: int
    created_at: datetime
    updated_at: datetime | None


class ReportPage(BaseModel):
    items: list[ReportRow]
    total: int


class EventRow(BaseModel):
    decision: str
    reason: str | None
    created_at: datetime


class ReviewDetail(BaseModel):
    report: ReportRow
    finding_codes: list[str]
    events: list[EventRow]
    has_scan: bool
    own_report: bool


class Group(BaseModel):
    channel: str
    category: str
    count: int


class CommunityTotals(BaseModel):
    items: list[Group]
    total: int


def report_page(db, conditions, state, category, order, offset, limit):
    if state:
        conditions.append(Row.state == state)
    if category:
        conditions.append(Row.category == category)
    direction = (
        (Row.created_at.asc(), Row.id.asc())
        if order == "oldest"
        else (Row.created_at.desc(), Row.id.desc())
    )
    rows = db.scalars(
        select(Row).where(*conditions).order_by(*direction).offset(offset).limit(limit)
    ).all()
    return {
        "items": rows,
        "total": db.scalar(select(func.count()).select_from(Row).where(*conditions)),
    }


def quota_and_recheck(db, req, user, action):
    accounts.rate_limit(db, action, accounts.peer(req), str(user.id))
    return accounts.current_user(db, req, lock=True)


def current_row(db, rid, revision, owner=None):
    stmt = select(Row).where(Row.id == rid)
    if owner is not None:
        stmt = stmt.where(Row.reporter_id == owner)
    row = db.scalar(stmt.with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, "Report was not found.")
    if row.revision != revision:
        raise HTTPException(409, "This report changed. Refresh it before continuing.")
    return row


def record_decision(db, row, actor, decision, reason, state, disposition):
    row.state = state
    row.disposition = disposition
    row.revision += 1
    row.updated_at = now()
    db.add(
        ModerationEvent(
            report_id=row.id, reviewer_id=actor.id, decision=decision, reason=reason
        )
    )
    accounts.audit(db, "community." + decision, actor.id)
    db.commit()
    return row


@router.post("/community/reports", response_model=ReportRow, status_code=201)
def submit(data: NewReport, req: Request, user: AccountUser, db: DB):
    user = quota_and_recheck(db, req, user, "community")
    prior = db.scalar(
        select(Row).where(
            Row.reporter_id == user.id, Row.request_key == data.request_key
        )
    )
    if prior:
        if (
            prior.channel != data.channel
            or prior.category != data.category
            or prior.scan_id != data.scan_id
        ):
            raise HTTPException(
                409, "This submission ID already belongs to a different report."
            )
        return prior
    if data.scan_id:
        scope = history.visible(user.id, db.get(Preferences, user.id).retention_days)
        scan = db.scalar(
            select(Scan.id).where(
                Scan.id == data.scan_id,
                scope,
                Scan.status == "completed",
                Scan.module == data.channel,
            )
        )
        if scan is None:
            raise HTTPException(404, "A matching retained scan was not found.")
    row = Row(
        reporter_id=user.id,
        channel=data.channel,
        category=data.category,
        request_key=data.request_key,
        scan_id=data.scan_id,
    )
    db.add(row)
    accounts.audit(db, "community.submitted", user.id)
    db.commit()
    return row


@router.get("/community/reports", response_model=ReportPage)
def mine(
    user: AccountUser,
    db: DB,
    state: State | None = None,
    category: str | None = Query(None, max_length=32),
    order: Literal["oldest", "newest"] = "newest",
    offset: Offset = 0,
    limit: Limit = 20,
):
    return report_page(
        db, [Row.reporter_id == user.id], state, category, order, offset, limit
    )


@router.post("/community/reports/{rid}/withdraw", response_model=ReportRow)
def withdraw(rid: UUID, data: Version, user: AccountUser, db: DB):
    row = current_row(db, rid, data.revision, user.id)
    if row.disposition == "withdrawn":
        return row
    row.scan_id = None
    return record_decision(db, row, user, "withdraw", None, "closed", "withdrawn")


@router.get("/community/summary", response_model=CommunityTotals)
def summary(user: AccountUser, db: DB):
    rows = (
        db.execute(
            select(Row.channel, Row.category, func.count().label("count"))
            .where(Row.disposition == "published", Row.channel.is_not(None))
            .group_by(Row.channel, Row.category)
            .order_by(func.count().desc(), Row.channel, Row.category)
        )
        .mappings()
        .all()
    )
    return {"items": rows, "total": sum(row["count"] for row in rows)}


@router.get("/admin/community", response_model=ReportPage)
def queue(
    user: Moderator,
    db: DB,
    state: State | None = None,
    category: str | None = Query(None, max_length=32),
    order: Literal["oldest", "newest"] = "oldest",
    offset: Offset = 0,
    limit: Limit = 20,
):
    return report_page(db, [], state, category, order, offset, limit)


@router.get("/admin/community/{rid}", response_model=ReviewDetail)
def review_detail(rid: UUID, user: Moderator, db: DB):
    row = db.get(Row, rid)
    if row is None:
        raise HTTPException(404, "Report was not found.")
    visible_scan = False
    if row.scan_id and row.reporter_id and row.disposition != "withdrawn":
        pref = db.get(Preferences, row.reporter_id)
        visible_scan = bool(
            pref
            and db.scalar(
                select(Scan.id).where(
                    Scan.id == row.scan_id,
                    history.visible(row.reporter_id, pref.retention_days),
                )
            )
        )
    codes = (
        db.scalars(
            select(Finding.rule_code)
            .where(Finding.scan_id == row.scan_id)
            .order_by(Finding.rule_code)
            .limit(60)
        ).all()
        if visible_scan
        else []
    )
    events = db.scalars(
        select(ModerationEvent)
        .where(ModerationEvent.report_id == rid)
        .order_by(ModerationEvent.created_at.desc(), ModerationEvent.id.desc())
        .limit(30)
    ).all()
    return {
        "report": row,
        "has_scan": visible_scan,
        "finding_codes": codes,
        "events": events,
        "own_report": row.reporter_id == user.id,
    }


@router.post("/admin/community/{rid}/decision", response_model=ReportRow)
def decide(rid: UUID, data: Decision, user: Moderator, db: DB):
    row = current_row(db, rid, data.revision)
    if row.reporter_id == user.id:
        raise HTTPException(403, "Another moderator must review your report.")
    if row.disposition == "withdrawn":
        raise HTTPException(409, "The reporter withdrew this report.")
    action = data.action
    valid = {
        "review": ("submitted", "in_review", None, {None}),
        "publish": ("in_review", "closed", "published", {"pattern_consistent"}),
        "dismiss": (
            "in_review",
            "closed",
            "dismissed",
            {"insufficient_evidence", "duplicate", "outside_scope"},
        ),
        "reopen": ("closed", "in_review", None, {"needs_review"}),
    }
    start, end, outcome, reasons = valid[action]
    if row.state != start:
        raise HTTPException(409, "That action is unavailable in the current state.")
    if data.reason not in reasons:
        raise HTTPException(422, "Choose a reason appropriate to the decision.")
    if action == "publish" and (row.channel is None or row.category not in PATTERNS):
        raise HTTPException(
            409, "This legacy report has no publishable classification."
        )
    return record_decision(db, row, user, action, data.reason, end, outcome)
