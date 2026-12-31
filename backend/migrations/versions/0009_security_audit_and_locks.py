"""Immutable security audit logs table (OWASP ASVS 5.0 V16)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009_security_audit_and_locks"
down_revision = "0008_catalog_listings"
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "security_audit_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("actor_id", sa.String(64), nullable=True),
        sa.Column("ip_hash", sa.String(64), nullable=True),
        sa.Column("detail", json_type, nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
    )
    op.create_index("ix_security_audit_logs_event_type", "security_audit_logs", ["event_type"])
    op.create_index("ix_security_audit_logs_actor_id", "security_audit_logs", ["actor_id"])
    op.create_index("ix_security_audit_logs_created_at", "security_audit_logs", ["created_at"])
    op.create_index(
        "ix_security_audit_event_time", "security_audit_logs", ["event_type", "created_at"]
    )


def downgrade():
    op.drop_index("ix_security_audit_event_time", table_name="security_audit_logs")
    op.drop_index("ix_security_audit_logs_created_at", table_name="security_audit_logs")
    op.drop_index("ix_security_audit_logs_actor_id", table_name="security_audit_logs")
    op.drop_index("ix_security_audit_logs_event_type", table_name="security_audit_logs")
    op.drop_table("security_audit_logs")
