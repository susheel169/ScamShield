"""Shared evidence contract. Only detector-authored, privacy-safe descriptions enter history."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas import Module, Risk

VERSION = "4.0.0"
Severity = Literal["info", "caution", "strong", "critical"]
Origin = Literal["rule", "model", "reputation", "verified_indicator", "extraction"]
Verdict = Literal[
    "no_significant_signs", "suspicious", "high", "verified", "insufficient"
]
Quality = Literal["complete", "partial", "unavailable"]


FINDING_LIMITS = {
    "url": "Address features alone have limited ability to establish who controls a website.",
    "message": "Coverage depends on wording, language and context, including forwarded warnings.",
    "job": "Only an independent employer check can confirm the vacancy and recruiter.",
    "upi": "The payment provider is the authoritative source for recipient and settlement details.",
    "email": "Headers supplied by the sender can be forged or rewritten by a forwarder.",
    "sms-linear": "Training labels distinguish English SMS spam and ordinary messages.",
    "url-linear": "The model uses lexical features from one historical URL dataset.",
    "tesseract": "Text recognition quality varies with fonts, contrast and language packs.",
    "webrisk": "Provider listings reflect the requested threat lists at the time of the lookup.",
    "phishtank": "An exact match reflects the operator-supplied snapshot and its recorded time.",
}


class Signal(BaseModel):
    code: str
    detector: str
    version: str
    category: str
    family: str
    severity: Severity
    source_kind: Origin
    source: str
    title: str
    explanation: str
    evidence: str
    action: str
    confidence: float | None = None
    limitations: list[str] = Field(default_factory=list)


class Check(BaseModel):
    name: str
    status: Literal["checked", "unavailable", "off", "limited"]
    detail: str


class Report(BaseModel):
    module: Module
    verdict: Verdict
    risk: Risk | None
    quality: Quality
    summary: str
    next_step: str
    version: str = VERSION
    findings: list[Signal]
    checks: list[Check]
    limitations: list[str]
    scan_id: UUID | None = None
    created_at: datetime | None = None
    finished_at: datetime | None = None
    # Immediate response only. These values are excluded from persisted metadata.
    display: list[str] = Field(default_factory=list)
    preview: str | None = None


class Analysis:
    def __init__(self, module: Module):
        self.module = module
        self.signals: dict[str, Signal] = {}
        self.checks: dict[str, Check] = {}
        self.limits: list[str] = []
        self.display: list[str] = []
        self.preview: str | None = None
        self.assessable = False

    def add(
        self,
        code,
        category,
        family,
        severity,
        title,
        explanation,
        evidence,
        action,
        *,
        detector=None,
        source_kind="rule",
        source="Offline rules",
        version=VERSION,
        confidence=None,
    ):
        self.signals.setdefault(
            code,
            Signal(
                code=code,
                detector=detector or self.module,
                version=version,
                category=category,
                family=family,
                severity=severity,
                source_kind=source_kind,
                source=source,
                title=title,
                explanation=explanation,
                evidence=evidence,
                action=action,
                confidence=confidence,
                limitations=[
                    FINDING_LIMITS.get(
                        detector or self.module,
                        "This finding covers only the supplied material.",
                    )
                ],
            ),
        )

    def check(self, name, status, detail):
        current = self.checks.get(name)
        if current and current.detail != detail:
            # Several addresses may share a check. Retain limitations and mixed predictions.
            details = current.detail.split(" | ")
            if detail not in details and len(details) < 8:
                details.append(detail)
            detail = " | ".join(details)
            if current.status != status:
                status = (
                    "limited"
                    if "off" not in {current.status, status}
                    or "checked" in {current.status, status}
                    else "unavailable"
                )
        self.checks[name] = Check(name=name, status=status, detail=detail)

    def limit(self, text):
        if text not in self.limits:
            self.limits.append(text)

    def finish(self) -> Report:
        findings = sorted(
            self.signals.values(),
            key=lambda s: (
                {"critical": 0, "strong": 1, "caution": 2, "info": 3}[s.severity],
                s.code,
            ),
        )
        strong = {s.family for s in findings if s.severity == "strong"}
        if any(s.source_kind == "verified_indicator" for s in findings):
            verdict, risk = "verified", "high"
        elif any(s.severity == "critical" for s in findings) or len(strong) >= 2:
            verdict, risk = "high", "high"
        elif any(s.severity in {"strong", "caution"} for s in findings):
            verdict, risk = "suspicious", "medium"
        elif self.assessable:
            verdict, risk = "no_significant_signs", "low"
        else:
            verdict, risk = "insufficient", None
        summary, step = {
            "verified": (
                "Verified malicious indicator detected.",
                "Stop and verify through an independently obtained official channel.",
            ),
            "high": (
                "High-risk indicators detected.",
                "Pause the interaction before sharing information or authorising payment.",
            ),
            "suspicious": (
                "Suspicious indicators detected.",
                "Verify the specific warning through an independent channel.",
            ),
            "no_significant_signs": (
                "No significant warning signs detected by the completed checks.",
                "Verify the sender or destination before acting.",
            ),
            "insufficient": (
                "Insufficient information for an assessment.",
                "Review the check details or submit a clearer, redacted sample.",
            ),
        }[verdict]
        partial = any(
            c.status in {"unavailable", "limited"} for c in self.checks.values()
        )
        quality = (
            "unavailable" if risk is None else "partial" if partial else "complete"
        )
        return Report(
            module=self.module,
            verdict=verdict,
            risk=risk,
            quality=quality,
            summary=summary,
            next_step=step,
            findings=findings,
            checks=list(self.checks.values()),
            limitations=self.limits,
            display=self.display,
            preview=self.preview,
        )
