"""Community review workflow, scoped permission, and coverage indexes."""

from uuid import NAMESPACE_URL, uuid5
from alembic import op
import sqlalchemy as sa

revision = "20261206_0003"
down_revision = "20261205_0002"
branch_labels = None
depends_on = None


def version_ids():
    for module in ("url", "message", "email", "job", "upi", "screenshot", "qr"):
        engine = "scamshield-pipeline-" + module
        yield engine, uuid5(NAMESPACE_URL, engine + "/4.0.0")


def upgrade():
    for engine, identifier in version_ids():
        op.get_bind().execute(
            sa.text(
                "INSERT INTO detector_versions (id, engine_id, version) "
                "SELECT :id, id, '4.0.0' FROM detector_engines WHERE key=:engine "
                "ON CONFLICT (engine_id, version) DO NOTHING"
            ),
            {"id": identifier, "engine": engine},
        )
    for column in (
        sa.Column("channel", sa.String(16)),
        sa.Column("request_key", sa.Uuid()),
        sa.Column("scan_id", sa.Uuid()),
        sa.Column("disposition", sa.String(16)),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    ):
        op.add_column("community_reports", column)
    op.create_foreign_key(
        "fk_community_reports_scan_id_scan_records",
        "community_reports",
        "scan_records",
        ["scan_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint(
        "uq_community_report_request",
        "community_reports",
        ["reporter_id", "request_key"],
    )
    op.create_check_constraint(
        "disposition",
        "community_reports",
        "disposition IS NULL OR (state='closed' AND disposition IN ('published','dismissed','withdrawn'))",
    )
    op.create_index(
        "ix_community_review_queue", "community_reports", ["state", "created_at", "id"]
    )
    op.create_index("ix_community_report_scan", "community_reports", ["scan_id"])
    op.create_index(
        "ix_threat_snapshot",
        "threat_indicators",
        ["source_id", "kind", "verification", "created_at"],
    )
    op.add_column("moderation_events", sa.Column("reason", sa.String(32)))
    op.execute(
        "INSERT INTO permissions(id,code) VALUES ('63000000-0000-4000-8000-000000000004','community.moderate') ON CONFLICT (code) DO NOTHING"
    )
    op.execute(
        "INSERT INTO role_permissions(role_id,permission_id) SELECT r.id,p.id FROM roles r CROSS JOIN permissions p WHERE r.name='admin' AND p.code='community.moderate' ON CONFLICT DO NOTHING"
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS(SELECT 1 FROM community_reports WHERE request_key IS NOT NULL OR revision>0)"
        )
    ):
        raise RuntimeError(
            "Final release reports exist. Use a verified backup for recovery."
        )
    for _, identifier in version_ids():
        if op.get_bind().scalar(
            sa.text(
                "SELECT EXISTS(SELECT FROM scan_records WHERE detector_version_id=:id)"
            ),
            {"id": identifier},
        ):
            raise RuntimeError(
                "Saved reports use the final detector. Restore a verified backup for recovery."
            )
        op.get_bind().execute(
            sa.text("DELETE FROM detector_versions WHERE id=:id"), {"id": identifier}
        )
    op.execute(
        "DELETE FROM role_permissions WHERE permission_id=(SELECT id FROM permissions WHERE code='community.moderate')"
    )
    op.execute("DELETE FROM permissions WHERE code='community.moderate'")
    op.drop_column("moderation_events", "reason")
    op.drop_index("ix_threat_snapshot", table_name="threat_indicators")
    op.drop_index("ix_community_report_scan", table_name="community_reports")
    op.drop_index("ix_community_review_queue", table_name="community_reports")
    op.drop_constraint(
        op.f("ck_community_reports_disposition"), "community_reports", type_="check"
    )
    op.drop_constraint(
        "uq_community_report_request", "community_reports", type_="unique"
    )
    op.drop_constraint(
        "fk_community_reports_scan_id_scan_records",
        "community_reports",
        type_="foreignkey",
    )
    for name in (
        "channel",
        "request_key",
        "scan_id",
        "disposition",
        "revision",
        "updated_at",
    ):
        op.drop_column("community_reports", name)
