"""Identity, privacy and intelligence foundation"""

from alembic import op
import sqlalchemy as sa


revision = "20261204_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "detector_engines",
        sa.Column("key", sa.String(length=48), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_detector_engines")),
        sa.UniqueConstraint("key", name=op.f("uq_detector_engines_key")),
    )
    op.create_table(
        "permissions",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permissions")),
        sa.UniqueConstraint("code", name=op.f("uq_permissions_code")),
    )
    op.create_table(
        "rate_buckets",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_rate_buckets")),
    )
    op.create_index(
        op.f("ix_rate_buckets_expires_at"), "rate_buckets", ["expires_at"], unique=False
    )
    op.create_table(
        "roles",
        sa.Column("name", sa.String(length=24), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("name", name=op.f("uq_roles_name")),
    )
    op.create_table(
        "threat_sources",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_threat_sources")),
        sa.UniqueConstraint("name", name=op.f("uq_threat_sources_name")),
    )
    op.create_table(
        "detector_versions",
        sa.Column("engine_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["engine_id"],
            ["detector_engines.id"],
            name=op.f("fk_detector_versions_engine_id_detector_engines"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_detector_versions")),
        sa.UniqueConstraint(
            "engine_id", "version", name=op.f("uq_detector_versions_engine_id_version")
        ),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permissions.id"],
            name=op.f("fk_role_permissions_permission_id_permissions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name=op.f("fk_role_permissions_role_id_roles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name=op.f("pk_role_permissions")),
    )
    op.create_table(
        "threat_indicators",
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("value_digest", sa.String(length=64), nullable=False),
        sa.Column("verification", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "verification IN ('pending','verified','withdrawn')",
            name=op.f("ck_threat_indicators_verification"),
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["threat_sources.id"],
            name=op.f("fk_threat_indicators_source_id_threat_sources"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_threat_indicators")),
        sa.UniqueConstraint(
            "source_id",
            "kind",
            "value_digest",
            name=op.f("uq_threat_indicators_source_id_kind_value_digest"),
        ),
    )
    op.create_table(
        "users",
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_normalized_email")),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name=op.f("fk_users_role_id_roles")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_index(op.f("ix_users_role_id"), "users", ["role_id"], unique=False)
    op.create_table(
        "audit_events",
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=48), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_audit_events_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["users.id"],
            name=op.f("fk_audit_events_target_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(op.f("ix_audit_events_actor_id"), "audit_events", ["actor_id"], unique=False)
    op.create_index("ix_audit_timeline", "audit_events", ["created_at", "id"], unique=False)
    op.create_table(
        "auth_sessions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_auth_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_auth_sessions_token_hash")),
    )
    op.create_index(
        op.f("ix_auth_sessions_expires_at"), "auth_sessions", ["expires_at"], unique=False
    )
    op.create_index(op.f("ix_auth_sessions_user_id"), "auth_sessions", ["user_id"], unique=False)
    op.create_table(
        "community_reports",
        sa.Column("reporter_id", sa.Uuid(), nullable=True),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("state", sa.String(length=16), server_default="submitted", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "state IN ('submitted','in_review','closed')", name=op.f("ck_community_reports_state")
        ),
        sa.ForeignKeyConstraint(
            ["reporter_id"],
            ["users.id"],
            name=op.f("fk_community_reports_reporter_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_reports")),
    )
    op.create_index(
        op.f("ix_community_reports_reporter_id"), "community_reports", ["reporter_id"], unique=False
    )
    op.create_table(
        "scan_records",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("module", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("risk", sa.String(length=8), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("detector_version_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status='completed' AND completed_at IS NOT NULL AND risk IS NOT NULL AND detector_version_id IS NOT NULL) OR (status<>'completed' AND completed_at IS NULL AND risk IS NULL)",
            name=op.f("ck_scan_records_completion"),
        ),
        sa.CheckConstraint(
            "module IN ('url','message','email','job','upi','screenshot','qr')",
            name=op.f("ck_scan_records_module"),
        ),
        sa.CheckConstraint(
            "risk IS NULL OR risk IN ('low','medium','high')", name=op.f("ck_scan_records_risk")
        ),
        sa.CheckConstraint(
            "status IN ('pending','completed','failed')", name=op.f("ck_scan_records_status")
        ),
        sa.ForeignKeyConstraint(
            ["detector_version_id"],
            ["detector_versions.id"],
            name=op.f("fk_scan_records_detector_version_id_detector_versions"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_scan_records_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scan_records")),
    )
    op.create_index(
        "ix_scan_owner_result", "scan_records", ["user_id", "status", "risk"], unique=False
    )
    op.create_index(
        "ix_scan_owner_timeline", "scan_records", ["user_id", "created_at", "id"], unique=False
    )
    op.create_table(
        "user_preferences",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("theme", sa.String(length=8), server_default="dark", nullable=False),
        sa.Column("retention_days", sa.Integer(), server_default="30", nullable=False),
        sa.CheckConstraint(
            "theme IN ('dark','light','system')", name=op.f("ck_user_preferences_theme")
        ),
        sa.CheckConstraint(
            "retention_days IN (0,7,30,90)", name=op.f("ck_user_preferences_retention")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_preferences_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_preferences")),
    )
    op.create_table(
        "user_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=60), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_profiles_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_profiles")),
    )
    op.create_table(
        "moderation_events",
        sa.Column("report_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=True),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["community_reports.id"],
            name=op.f("fk_moderation_events_report_id_community_reports"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"],
            ["users.id"],
            name=op.f("fk_moderation_events_reviewer_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_moderation_events")),
    )
    op.create_index(
        op.f("ix_moderation_events_report_id"), "moderation_events", ["report_id"], unique=False
    )
    op.create_table(
        "scan_findings",
        sa.Column("scan_id", sa.Uuid(), nullable=False),
        sa.Column("rule_code", sa.String(length=64), nullable=False),
        sa.Column("explanation_key", sa.String(length=96), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["scan_id"],
            ["scan_records.id"],
            name=op.f("fk_scan_findings_scan_id_scan_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scan_findings")),
    )
    op.create_index(op.f("ix_scan_findings_scan_id"), "scan_findings", ["scan_id"], unique=False)
    op.create_table(
        "detection_evidence",
        sa.Column("finding_id", sa.Uuid(), nullable=False),
        sa.Column("feature_code", sa.String(length=64), nullable=False),
        sa.Column("position", sa.Integer(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "position IS NULL OR position >= 0", name=op.f("ck_detection_evidence_position")
        ),
        sa.ForeignKeyConstraint(
            ["finding_id"],
            ["scan_findings.id"],
            name=op.f("fk_detection_evidence_finding_id_scan_findings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_detection_evidence")),
    )
    op.create_index(
        op.f("ix_detection_evidence_finding_id"), "detection_evidence", ["finding_id"], unique=False
    )

    # Stable IDs make the bootstrap deterministic on every fresh database.
    op.execute("""INSERT INTO roles (id, name) VALUES
        ('62000000-0000-4000-8000-000000000001', 'user'),
        ('62000000-0000-4000-8000-000000000002', 'admin')""")
    op.execute("""INSERT INTO permissions (id, code) VALUES
        ('63000000-0000-4000-8000-000000000001', 'accounts.read'),
        ('63000000-0000-4000-8000-000000000002', 'accounts.manage'),
        ('63000000-0000-4000-8000-000000000003', 'audit.read')""")
    op.execute("""INSERT INTO role_permissions (role_id, permission_id)
        SELECT roles.id, permissions.id FROM roles CROSS JOIN permissions WHERE roles.name = 'admin'""")


def downgrade():
    op.drop_index(op.f("ix_detection_evidence_finding_id"), table_name="detection_evidence")
    op.drop_table("detection_evidence")
    op.drop_index(op.f("ix_scan_findings_scan_id"), table_name="scan_findings")
    op.drop_table("scan_findings")
    op.drop_index(op.f("ix_moderation_events_report_id"), table_name="moderation_events")
    op.drop_table("moderation_events")
    op.drop_table("user_profiles")
    op.drop_table("user_preferences")
    op.drop_index("ix_scan_owner_timeline", table_name="scan_records")
    op.drop_index("ix_scan_owner_result", table_name="scan_records")
    op.drop_table("scan_records")
    op.drop_index(op.f("ix_community_reports_reporter_id"), table_name="community_reports")
    op.drop_table("community_reports")
    op.drop_index(op.f("ix_auth_sessions_user_id"), table_name="auth_sessions")
    op.drop_index(op.f("ix_auth_sessions_expires_at"), table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_index("ix_audit_timeline", table_name="audit_events")
    op.drop_index(op.f("ix_audit_events_actor_id"), table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index(op.f("ix_users_role_id"), table_name="users")
    op.drop_table("users")
    op.drop_table("threat_indicators")
    op.drop_table("role_permissions")
    op.drop_table("detector_versions")
    op.drop_table("threat_sources")
    op.drop_table("roles")
    op.drop_index(op.f("ix_rate_buckets_expires_at"), table_name="rate_buckets")
    op.drop_table("rate_buckets")
    op.drop_table("permissions")
    op.drop_table("detector_engines")
