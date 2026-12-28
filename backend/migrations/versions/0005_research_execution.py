"""Separate research operation identity from A2A delivery and retain the execution journal."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_research_execution"
down_revision = "0004_research_jobs"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "agent_runs",
        sa.Column(
            "execution",
            sa.JSON().with_variant(JSONB(), "postgresql"),
            nullable=False,
            server_default="{}",
        ),
    )
    op.add_column(
        "research_jobs",
        sa.Column(
            "execution",
            sa.JSON().with_variant(JSONB(), "postgresql"),
            nullable=False,
            server_default="{}",
        ),
    )
    op.create_table(
        "research_bindings",
        sa.Column("owner_id", sa.String(60), sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("message_id", sa.String(36), primary_key=True),
        sa.Column("is_root", sa.Boolean(), nullable=False),
        sa.Column(
            "job_id",
            sa.String(36),
            sa.ForeignKey("research_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "snapshot_id", sa.String(36), sa.ForeignKey("profile_snapshots.id"), nullable=False
        ),
    )
    op.create_index("ix_research_bindings_job_id", "research_bindings", ["job_id"])

    # v4 keyed chat jobs by server run ID. Expose the original client key only
    # when it identifies exactly one job for this owner and is still unclaimed.
    op.execute("""
        INSERT INTO research_bindings (owner_id, message_id, job_id, snapshot_id, is_root)
        SELECT j.owner_id, r.request_id, MIN(j.id), MIN(j.snapshot_id), TRUE
          FROM research_jobs j JOIN agent_runs r
            ON j.run_id = r.id AND j.owner_id = r.owner_id
          JOIN conversation_threads t ON t.id = r.thread_id
            AND t.search_id = j.search_id AND t.owner_id = j.owner_id
         WHERE j.origin = 'CHAT' AND NOT EXISTS (
            SELECT 1 FROM research_jobs other
            WHERE other.owner_id = j.owner_id AND other.request_id = r.request_id
         )
         GROUP BY j.owner_id, r.request_id HAVING COUNT(*) = 1
    """)


def downgrade():
    op.drop_column("agent_runs", "execution")
    op.drop_table("research_bindings")
    op.drop_column("research_jobs", "execution")
