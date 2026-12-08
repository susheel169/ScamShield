from datetime import timedelta
from hashlib import sha256
from sqlalchemy import select
from app.models import ThreatIndicator, ThreatSource
from app.models.base import now

SOURCE = "PhishTank verified online"


def local_lookup(db):
    # Text-only inputs do no feed I/O. All URLs in one scan share its snapshot status.
    from functools import lru_cache

    @lru_cache(maxsize=1)
    def snapshot():
        source = db.scalar(select(ThreatSource.id).where(ThreatSource.name == SOURCE))
        if source is None:
            return None, False
        base = select(ThreatIndicator.id).where(
            ThreatIndicator.source_id == source,
            ThreatIndicator.kind == "url",
            ThreatIndicator.verification == "verified",
            ThreatIndicator.created_at >= now() - timedelta(hours=24),
        )
        return base, db.scalar(base.limit(1)) is not None

    def check(address, result):
        base, fresh = snapshot()
        if base is None:
            result.check(
                "Verified indicators",
                "off",
                "No operator-supplied verified feed is installed.",
            )
            return
        if not fresh:
            result.check(
                "Verified indicators",
                "unavailable",
                "The local feed is empty or more than 24 hours old.",
            )
            return
        digest = sha256(address.canonical.encode()).hexdigest()
        if db.scalar(base.where(ThreatIndicator.value_digest == digest)):
            result.add(
                "feed.exact",
                "Verified indicator",
                "verified",
                "critical",
                "Verified feed match",
                "The exact canonical URL matches an online, verified PhishTank entry in the local snapshot.",
                "Exact SHA-256 match in a snapshot under 24 hours old.",
                "Avoid the destination and use the official service.",
                detector="phishtank",
                source_kind="verified_indicator",
                source=SOURCE,
                version="snapshot-v1",
            )
        result.check(
            "Verified indicators",
            "checked",
            "Compared exact URL digests with the current local snapshot.",
        )

    return check
