"""Personal access attached to the existing owner, including guest upgrades."""

import sqlalchemy as sa
from alembic import op

revision = "0006_personal_access"
down_revision = "0005_research_execution"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "personal_access",
        sa.Column("owner_id", sa.String(60), sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("username", sa.String(60), unique=True),
        sa.Column("recovery_hash", sa.String(64)),
    )


def downgrade():
    op.drop_table("personal_access")
