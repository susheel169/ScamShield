"""Add nullable, owner-scoped report fields and additive detector catalogue entries."""

from uuid import NAMESPACE_URL, uuid5
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261205_0002"
down_revision = "20261204_0001"
branch_labels = None
depends_on = None


def upgrade():
    for column in [
        sa.Column("request_key", sa.Uuid()),
        sa.Column("verdict", sa.String(24)),
        sa.Column("quality", sa.String(16)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("report_meta", JSONB()),
    ]:
        op.add_column("scan_records", column)
    op.create_unique_constraint(
        "uq_scan_owner_request", "scan_records", ["user_id", "request_key"]
    )
    op.create_check_constraint(
        "verdict",
        "scan_records",
        "verdict IS NULL OR verdict IN ('no_significant_signs','suspicious','high','verified','insufficient')",
    )
    op.create_check_constraint(
        "quality",
        "scan_records",
        "quality IS NULL OR quality IN ('complete','partial','unavailable')",
    )
    op.add_column("scan_findings", sa.Column("details", JSONB()))
    for key in ("url", "message", "email", "job", "upi", "screenshot", "qr"):
        identity = "scamshield-pipeline-" + key
        engine = (
            op.get_bind()
            .execute(
                sa.text(
                    "INSERT INTO detector_engines (id,key) VALUES (:id,:key) ON CONFLICT (key) DO UPDATE SET key=EXCLUDED.key RETURNING id"
                ),
                {"id": uuid5(NAMESPACE_URL, identity), "key": identity},
            )
            .scalar_one()
        )
        op.get_bind().execute(
            sa.text(
                "INSERT INTO detector_versions (id,engine_id,version) VALUES (:id,:engine,'2.3.0') ON CONFLICT (engine_id,version) DO NOTHING"
            ),
            {"id": uuid5(NAMESPACE_URL, identity + "/2.3.0"), "engine": engine},
        )


def downgrade():
    conn = op.get_bind()
    if conn.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM scan_records WHERE request_key IS NOT NULL OR report_meta IS NOT NULL OR verdict IS NOT NULL)"
        )
    ):
        raise RuntimeError(
            "Retained reports require this revision. Recover from the pre-upgrade backup instead."
        )
    for key in ("url", "message", "email", "job", "upi", "screenshot", "qr"):
        identity = "scamshield-pipeline-" + key
        conn.execute(
            sa.text("DELETE FROM detector_versions WHERE id=:id"),
            {"id": uuid5(NAMESPACE_URL, identity + "/2.3.0")},
        )
        conn.execute(
            sa.text(
                "DELETE FROM detector_engines WHERE id=:id AND NOT EXISTS (SELECT 1 FROM detector_versions WHERE engine_id=:id)"
            ),
            {"id": uuid5(NAMESPACE_URL, identity)},
        )
    op.drop_column("scan_findings", "details")
    op.drop_constraint(op.f("ck_scan_records_quality"), "scan_records", type_="check")
    op.drop_constraint(op.f("ck_scan_records_verdict"), "scan_records", type_="check")
    op.drop_constraint("uq_scan_owner_request", "scan_records", type_="unique")
    for name in ("request_key", "verdict", "quality", "finished_at", "report_meta"):
        op.drop_column("scan_records", name)
