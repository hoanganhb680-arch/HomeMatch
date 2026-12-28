"""Account-scoped saved rental offers for F03 multi-device storage and comparison."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_saved_offers"
down_revision = "0006_personal_access"
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "saved_offers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(60), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("search_id", sa.String(36), sa.ForeignKey("search_contexts.id"), nullable=False),
        sa.Column("origin", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "source_job_id",
            sa.String(36),
            sa.ForeignKey("research_jobs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("offer_key", sa.String(512), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("url", sa.String(2083), nullable=True),
        sa.Column("source", sa.String(120), nullable=False),
        sa.Column("address", sa.String(300), nullable=True),
        sa.Column("floor_area_m2", sa.Float(), nullable=True),
        sa.Column("rent_vnd", sa.Integer(), nullable=True),
        sa.Column("room_fee_vnd", sa.Integer(), nullable=False),
        sa.Column("person_fee_vnd", sa.Integer(), nullable=False),
        sa.Column("property_type", sa.String(32), nullable=True),
        sa.Column("lead_snapshot", json_type, nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.Float(), nullable=True),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.Float(), nullable=False),
        sa.UniqueConstraint("owner_id", "search_id", "offer_key"),
        sa.UniqueConstraint("owner_id", "request_id"),
    )
    op.create_index("ix_saved_offers_owner_id", "saved_offers", ["owner_id"])
    op.create_index("ix_saved_offers_search_id", "saved_offers", ["search_id"])
    op.create_index(
        "ix_saved_offers_owner_search",
        "saved_offers",
        ["owner_id", "search_id", "created_at"],
    )


def downgrade():
    op.drop_index("ix_saved_offers_owner_search", table_name="saved_offers")
    op.drop_index("ix_saved_offers_search_id", table_name="saved_offers")
    op.drop_index("ix_saved_offers_owner_id", table_name="saved_offers")
    op.drop_table("saved_offers")
