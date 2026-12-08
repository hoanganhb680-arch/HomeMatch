"""Pin memory consent to the revision accepted at run start."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "privacy_settings",
        sa.Column("consent_revision", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("agent_runs", sa.Column("memory_consent_revision", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("agent_runs", "memory_consent_revision")
    op.drop_column("privacy_settings", "consent_revision")
