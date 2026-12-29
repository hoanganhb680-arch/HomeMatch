"""Deduplicated periodic rental catalog table for F05 Browse & Map Discovery."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008_catalog_listings"
down_revision = "0007_saved_offers"
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "catalog_listings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("unit_fingerprint", sa.String(64), nullable=False, unique=True),
        sa.Column("source", sa.String(120), nullable=False),
        sa.Column("offer_key", sa.String(512), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("url", sa.String(2083), nullable=False),
        sa.Column("address", sa.String(300), nullable=True),
        sa.Column("region", sa.String(120), nullable=True),
        sa.Column("district", sa.String(120), nullable=True),
        sa.Column("ward", sa.String(120), nullable=True),
        sa.Column("property_type", sa.String(32), nullable=True),
        sa.Column("rent_vnd", sa.Integer(), nullable=True),
        sa.Column("room_fee_vnd", sa.Integer(), nullable=False),
        sa.Column("person_fee_vnd", sa.Integer(), nullable=False),
        sa.Column("floor_area_m2", sa.Float(), nullable=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lon", sa.Float(), nullable=True),
        sa.Column("availability", sa.String(24), nullable=False),
        sa.Column("lead_snapshot", json_type, nullable=False),
        sa.Column("observed_at", sa.Float(), nullable=False),
        sa.Column("expires_at", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.Float(), nullable=False),
    )
    op.create_index("ix_catalog_listings_source", "catalog_listings", ["source"])
    op.create_index("ix_catalog_listings_region", "catalog_listings", ["region"])
    op.create_index("ix_catalog_listings_district", "catalog_listings", ["district"])
    op.create_index("ix_catalog_listings_property_type", "catalog_listings", ["property_type"])
    op.create_index("ix_catalog_listings_rent_vnd", "catalog_listings", ["rent_vnd"])
    op.create_index("ix_catalog_listings_observed_at", "catalog_listings", ["observed_at"])
    op.create_index("ix_catalog_listings_expires_at", "catalog_listings", ["expires_at"])
    op.create_index("ix_catalog_region_expires", "catalog_listings", ["region", "expires_at"])
    op.create_index("ix_catalog_source_observed", "catalog_listings", ["source", "observed_at"])


def downgrade():
    op.drop_index("ix_catalog_source_observed", table_name="catalog_listings")
    op.drop_index("ix_catalog_region_expires", table_name="catalog_listings")
    op.drop_index("ix_catalog_listings_expires_at", table_name="catalog_listings")
    op.drop_index("ix_catalog_listings_observed_at", table_name="catalog_listings")
    op.drop_index("ix_catalog_listings_rent_vnd", table_name="catalog_listings")
    op.drop_index("ix_catalog_listings_property_type", table_name="catalog_listings")
    op.drop_index("ix_catalog_listings_district", table_name="catalog_listings")
    op.drop_index("ix_catalog_listings_region", table_name="catalog_listings")
    op.drop_index("ix_catalog_listings_source", table_name="catalog_listings")
    op.drop_table("catalog_listings")
