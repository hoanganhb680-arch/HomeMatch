"""A2A 1.0 task event log table for SubscribeToTask replay and streaming."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010_agent_nhi_and_a2a_events"
down_revision = "0009_security_audit_and_locks"
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "a2a_task_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("task_id", sa.String(36), nullable=False),
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("payload", json_type, nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.UniqueConstraint("task_id", "sequence", name="uq_a2a_task_event_seq"),
    )
    op.create_index("ix_a2a_task_events_task_id", "a2a_task_events", ["task_id"])
    op.create_index("ix_a2a_task_events_owner_id", "a2a_task_events", ["owner_id"])
    op.create_index("ix_a2a_task_events_created_at", "a2a_task_events", ["created_at"])


def downgrade():
    op.drop_index("ix_a2a_task_events_created_at", table_name="a2a_task_events")
    op.drop_index("ix_a2a_task_events_owner_id", table_name="a2a_task_events")
    op.drop_index("ix_a2a_task_events_task_id", table_name="a2a_task_events")
    op.drop_table("a2a_task_events")
