"""Only authored explanations are retained. The row and its evidence commit together."""

from contextlib import contextmanager
from datetime import timedelta
from threading import BoundedSemaphore
from fastapi import HTTPException
from sqlalchemy import select, update
from app.core.config import settings
from app.detection.contracts import Analysis, Report, VERSION
from app.detection.images import InvalidImage
from app.detection.indicators import local_lookup
from app.detection.pipeline import analyze
from app.models import (
    DetectorEngine,
    DetectorVersion,
    Evidence,
    Finding,
    Preferences,
    Scan,
)
from app.models.base import now
from . import accounts, history

GENERAL = BoundedSemaphore(2 if settings().secure else 3)
IMAGES = BoundedSemaphore(1)


@contextmanager
def capacity(module):
    if not GENERAL.acquire(blocking=False):
        raise HTTPException(429, "Scan capacity is busy. Try again shortly.")
    image = module in {"screenshot", "qr"}
    acquired = False
    try:
        if image:
            acquired = IMAGES.acquire(blocking=False)
            if not acquired:
                raise HTTPException(
                    429, "The image decoder is busy. Try again shortly."
                )
        yield
    finally:
        if acquired:
            IMAGES.release()
        GENERAL.release()


def expire_pending(db, owner):
    # The global image/lookup deadlines are well below five minutes.
    changed = db.execute(
        update(Scan)
        .where(
            Scan.user_id == owner,
            Scan.status == "pending",
            Scan.request_key.is_not(None),
            Scan.created_at < now() - timedelta(minutes=5),
        )
        .values(
            status="failed",
            verdict="insufficient",
            quality="unavailable",
            finished_at=now(),
        )
    )
    if changed.rowcount:
        db.commit()


def persisted(db, scan):
    if not scan.report_meta:
        return None
    findings = db.scalars(
        select(Finding)
        .where(Finding.scan_id == scan.id)
        .order_by(Finding.explanation_key, Finding.rule_code)
    )
    return Report(
        **scan.report_meta,
        scan_id=scan.id,
        created_at=scan.created_at,
        finished_at=scan.finished_at,
        findings=[row.details for row in findings if row.details],
    )


def failure(module, reason):
    case = Analysis(module)
    case.check("Analysis", "unavailable", reason)
    return case.finish()


def execute(db, req, user, module, key, **inputs):
    owner = user.id
    accounts.rate_limit(db, "scan", accounts.peer(req), str(owner))
    if inputs.get("external"):
        accounts.rate_limit(db, "enrichment", accounts.peer(req), str(owner))
    with capacity(module):
        expire_pending(db, owner)
        accounts.current_user(db, req, lock=True)
        days = db.get(Preferences, owner, populate_existing=True).retention_days
        history.purge_expired(db, owner)
        scan = None
        if days:
            prior = db.scalar(
                select(Scan).where(Scan.user_id == owner, Scan.request_key == key)
            )
            if prior:
                if prior.module != module:
                    raise HTTPException(
                        409, "This submission ID belongs to a different module."
                    )
                report = persisted(db, prior)
                if report:
                    return report
                if prior.status == "pending":
                    raise HTTPException(409, "This scan is already processing.")
                raise HTTPException(
                    409, "The previous attempt ended. Start a new scan."
                )
            scan = Scan(user_id=owner, module=module, status="pending", request_key=key)
            db.add(scan)
            db.flush()
        record_id = scan.id if scan else None
        created = scan.created_at if scan else now()
        db.commit()
        rejected = None
        try:
            report = analyze(module, settings(), indicator=local_lookup(db), **inputs)
        except InvalidImage as exc:
            rejected = HTTPException(422, str(exc))
            report = failure(module, "The image failed file validation.")
        except Exception:
            db.rollback()
            report = failure(module, "A processing component could not finish.")
        accounts.current_user(db, req, lock=True)
        report.created_at = created
        report.finished_at = now()
        if (
            record_id
            and db.get(Preferences, owner, populate_existing=True).retention_days
        ):
            row = db.scalar(
                select(Scan)
                .where(
                    Scan.id == record_id,
                    Scan.user_id == owner,
                    Scan.status == "pending",
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if row:
                row.detector_version_id = db.execute(
                    select(DetectorVersion.id)
                    .join(DetectorEngine)
                    .where(
                        DetectorEngine.key == "scamshield-pipeline-" + module,
                        DetectorVersion.version == VERSION,
                    )
                ).scalar_one()
                row.status = "completed" if report.risk else "failed"
                row.risk = report.risk
                row.verdict = report.verdict
                row.quality = report.quality
                row.completed_at = report.finished_at if report.risk else None
                row.finished_at = report.finished_at
                row.report_meta = report.model_dump(
                    mode="json",
                    exclude={
                        "findings",
                        "preview",
                        "display",
                        "scan_id",
                        "created_at",
                        "finished_at",
                    },
                )
                report.scan_id = row.id
                for index, signal in enumerate(report.findings):
                    finding = Finding(
                        scan_id=row.id,
                        rule_code=signal.code,
                        explanation_key=f"{index:03d}.{signal.code}",
                        details=signal.model_dump(mode="json"),
                    )
                    db.add(finding)
                    db.flush()
                    db.add(
                        Evidence(
                            finding_id=finding.id,
                            feature_code=signal.code,
                            position=None,
                        )
                    )
        db.commit()
        if rejected:
            raise rejected
        return report
