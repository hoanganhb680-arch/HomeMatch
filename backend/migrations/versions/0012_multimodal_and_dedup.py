"""Add visual pHash and dedup cluster columns to catalog_listings and saved_offers."""

import sqlalchemy as sa
from alembic import op

revision = "0012_multimodal_and_dedup"
down_revision = "0011_postgis_pgvector_geo_cache"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("catalog_listings", sa.Column("image_phash", sa.String(16), nullable=True))
    op.add_column("catalog_listings", sa.Column("dedup_cluster_id", sa.String(36), nullable=True))
    op.create_index("ix_catalog_listings_image_phash", "catalog_listings", ["image_phash"])
    op.create_index(
        "ix_catalog_listings_dedup_cluster_id", "catalog_listings", ["dedup_cluster_id"]
    )

    op.add_column("saved_offers", sa.Column("image_phash", sa.String(16), nullable=True))
    op.add_column("saved_offers", sa.Column("dedup_cluster_id", sa.String(36), nullable=True))
    op.create_index("ix_saved_offers_image_phash", "saved_offers", ["image_phash"])


def downgrade():
    op.drop_index("ix_saved_offers_image_phash", table_name="saved_offers")
    op.drop_column("saved_offers", "dedup_cluster_id")
    op.drop_column("saved_offers", "image_phash")

    op.drop_index("ix_catalog_listings_dedup_cluster_id", table_name="catalog_listings")
    op.drop_index("ix_catalog_listings_image_phash", table_name="catalog_listings")
    op.drop_column("catalog_listings", "dedup_cluster_id")
    op.drop_column("catalog_listings", "image_phash")
