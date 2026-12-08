from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Created, Identified


class DetectorEngine(Identified, Base):
    __tablename__ = "detector_engines"
    key: Mapped[str] = mapped_column(String(48), unique=True)


class DetectorVersion(Identified, Created, Base):
    __tablename__ = "detector_versions"
    __table_args__ = (UniqueConstraint("engine_id", "version"),)
    engine_id: Mapped[UUID] = mapped_column(ForeignKey("detector_engines.id"))
    version: Mapped[str] = mapped_column(String(64))


class Scan(Identified, Created, Base):
    __tablename__ = "scan_records"
    __table_args__ = (
        CheckConstraint(
            "module IN ('url','message','email','job','upi','screenshot','qr')",
            name="module",
        ),
        CheckConstraint("status IN ('pending','completed','failed')", name="status"),
        CheckConstraint("risk IS NULL OR risk IN ('low','medium','high')", name="risk"),
        CheckConstraint(
            "(status='completed' AND completed_at IS NOT NULL AND risk IS NOT NULL AND detector_version_id IS NOT NULL) OR "
            "(status<>'completed' AND completed_at IS NULL AND risk IS NULL)",
            name="completion",
        ),
        UniqueConstraint("user_id", "request_key", name="uq_scan_owner_request"),
        CheckConstraint(
            "verdict IS NULL OR verdict IN ('no_significant_signs','suspicious','high','verified','insufficient')",
            name="verdict",
        ),
        CheckConstraint(
            "quality IS NULL OR quality IN ('complete','partial','unavailable')",
            name="quality",
        ),
        Index("ix_scan_owner_timeline", "user_id", "created_at", "id"),
        Index("ix_scan_owner_result", "user_id", "status", "risk"),
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    module: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    risk: Mapped[str | None] = mapped_column(String(8))
    request_key: Mapped[UUID | None] = mapped_column()
    verdict: Mapped[str | None] = mapped_column(String(24))
    quality: Mapped[str | None] = mapped_column(String(16))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    report_meta: Mapped[dict | None] = mapped_column(JSONB())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    detector_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("detector_versions.id")
    )


class Finding(Identified, Base):
    __tablename__ = "scan_findings"
    scan_id: Mapped[UUID] = mapped_column(
        ForeignKey("scan_records.id", ondelete="CASCADE"), index=True
    )
    details: Mapped[dict | None] = mapped_column(JSONB())
    rule_code: Mapped[str] = mapped_column(String(64))
    explanation_key: Mapped[str] = mapped_column(String(96))


class Evidence(Identified, Base):
    __tablename__ = "detection_evidence"
    __table_args__ = (
        CheckConstraint("position IS NULL OR position >= 0", name="position"),
    )
    finding_id: Mapped[UUID] = mapped_column(
        ForeignKey("scan_findings.id", ondelete="CASCADE"), index=True
    )
    feature_code: Mapped[str] = mapped_column(String(64))
    position: Mapped[int | None] = mapped_column(Integer)


class ThreatSource(Identified, Base):
    __tablename__ = "threat_sources"
    name: Mapped[str] = mapped_column(String(100), unique=True)


class ThreatIndicator(Identified, Created, Base):
    __tablename__ = "threat_indicators"
    __table_args__ = (
        CheckConstraint(
            "verification IN ('pending','verified','withdrawn')", name="verification"
        ),
        UniqueConstraint("source_id", "kind", "value_digest"),
        Index("ix_threat_snapshot", "source_id", "kind", "verification", "created_at"),
    )
    source_id: Mapped[UUID] = mapped_column(ForeignKey("threat_sources.id"))
    kind: Mapped[str] = mapped_column(String(32))
    value_digest: Mapped[str] = mapped_column(String(64))
    verification: Mapped[str] = mapped_column(String(16), server_default="pending")


class CommunityReport(Identified, Created, Base):
    __tablename__ = "community_reports"
    __table_args__ = (
        CheckConstraint("state IN ('submitted','in_review','closed')", name="state"),
        CheckConstraint(
            "disposition IS NULL OR (state='closed' AND disposition IN ('published','dismissed','withdrawn'))",
            name="disposition",
        ),
        Index("ix_community_review_queue", "state", "created_at", "id"),
        Index("ix_community_report_scan", "scan_id"),
        UniqueConstraint(
            "reporter_id", "request_key", name="uq_community_report_request"
        ),
    )
    reporter_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    channel: Mapped[str | None] = mapped_column(String(16))
    request_key: Mapped[UUID | None]
    scan_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("scan_records.id", ondelete="SET NULL")
    )
    disposition: Mapped[str | None] = mapped_column(String(16))
    revision: Mapped[int] = mapped_column(Integer, server_default="0")
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    category: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(16), server_default="submitted")


class ModerationEvent(Identified, Created, Base):
    __tablename__ = "moderation_events"
    report_id: Mapped[UUID] = mapped_column(
        ForeignKey("community_reports.id", ondelete="CASCADE"), index=True
    )
    reviewer_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reason: Mapped[str | None] = mapped_column(String(32))
    decision: Mapped[str] = mapped_column(String(32))
