"""Durable HITL approval queue table for LangGraph interrupt/resume workflows."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0013_durable_hitl_approvals"
down_revision = "0012_multimodal_and_dedup"
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "hitl_approvals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.Column("search_id", sa.String(36), nullable=False),
        sa.Column("action_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("checkpoint_thread_id", sa.String(64), nullable=False, unique=True),
        sa.Column("payload", json_type, nullable=False),
        sa.Column("edited_payload", json_type, nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("decided_at", sa.Float(), nullable=True),
        sa.Column("expires_at", sa.Float(), nullable=False),
        sa.UniqueConstraint("owner_id", "idempotency_key", name="uq_hitl_owner_idempotency"),
    )
    op.create_index("ix_hitl_approvals_owner_id", "hitl_approvals", ["owner_id"])
    op.create_index("ix_hitl_approvals_search_id", "hitl_approvals", ["search_id"])
    op.create_index("ix_hitl_approvals_status", "hitl_approvals", ["status"])
    op.create_index("ix_hitl_approvals_created_at", "hitl_approvals", ["created_at"])
    op.create_index("ix_hitl_approvals_expires_at", "hitl_approvals", ["expires_at"])
    op.create_index("ix_hitl_status_expires", "hitl_approvals", ["status", "expires_at"])


def downgrade():
    op.drop_index("ix_hitl_status_expires", table_name="hitl_approvals")
    op.drop_index("ix_hitl_approvals_expires_at", table_name="hitl_approvals")
    op.drop_index("ix_hitl_approvals_created_at", table_name="hitl_approvals")
    op.drop_index("ix_hitl_approvals_status", table_name="hitl_approvals")
    op.drop_index("ix_hitl_approvals_search_id", table_name="hitl_approvals")
    op.drop_index("ix_hitl_approvals_owner_id", table_name="hitl_approvals")
    op.drop_table("hitl_approvals")
