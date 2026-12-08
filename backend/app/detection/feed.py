"""Import a trusted operator-downloaded PhishTank online-valid CSV. No URL is contacted."""

import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path
from sqlalchemy import delete, func, insert, select, text
from app.db import SessionLocal
from app.models import ThreatIndicator, ThreatSource
from app.models.base import now
from .indicators import SOURCE
from .urls import digest_url


def load_snapshot(db, path: Path, captured: datetime):
    if captured.tzinfo is None or not timedelta(0) <= now() - captured < timedelta(
        hours=24
    ):
        raise ValueError(
            "Supply the timezone-aware snapshot time from the last 24 hours."
        )
    if path.stat().st_size > 64 * 1024**2:
        raise ValueError("Snapshot exceeds 64 MiB.")
    values = set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        if not {"url", "verified", "online"}.issubset(rows.fieldnames or []):
            raise ValueError("Missing feed columns.")
        for i, row in enumerate(rows):
            if i >= 250000:
                raise ValueError("Snapshot exceeds the row limit.")
            if row["verified"].lower() == "yes" and row["online"].lower() == "yes":
                try:
                    values.add(digest_url(row["url"]))
                except (ValueError, UnicodeError):
                    continue
    if not values:
        raise ValueError("No usable, verified online indicators.")
    db.execute(text("SELECT pg_advisory_xact_lock(27108013)"))
    source = db.scalar(select(ThreatSource).where(ThreatSource.name == SOURCE))
    if not source:
        source = ThreatSource(name=SOURCE)
        db.add(source)
        db.flush()
    latest = db.scalar(select(func.max(ThreatIndicator.created_at)).where(ThreatIndicator.source_id == source.id))
    if latest and captured < latest:
        raise ValueError("A newer snapshot is already installed.")
    db.execute(delete(ThreatIndicator).where(ThreatIndicator.source_id == source.id))
    ordered = sorted(values)
    for i in range(0, len(ordered), 500):
        db.execute(
            insert(ThreatIndicator),
            [
                {
                    "source_id": source.id,
                    "kind": "url",
                    "value_digest": v,
                    "verification": "verified",
                    "created_at": captured,
                }
                for v in ordered[i : i + 500]
            ],
        )
    db.commit()
    return len(values)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--as-of", required=True, type=datetime.fromisoformat)
    args = parser.parse_args()
    with SessionLocal() as db:
        print("Verified URL digests imported:", load_snapshot(db, args.csv, args.as_of))
