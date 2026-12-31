"""PostGIS 3.x spatial geometry, pgvector 0.8 embedding, ward_2025, and persistent geo_cache table."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0011_postgis_pgvector_geo_cache"
down_revision = "0010_agent_nhi_and_a2a_events"
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "geo_cache",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("query_hash", sa.String(64), nullable=False),
        sa.Column("normalized_query", sa.String(320), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("label", sa.String(320), nullable=False),
        sa.Column("province_2025", sa.String(120), nullable=True),
        sa.Column("ward_2025", sa.String(120), nullable=True),
        sa.Column("raw_payload", json_type, nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("expires_at", sa.Float(), nullable=False),
    )
    op.create_index("ix_geo_cache_query_hash", "geo_cache", ["query_hash"], unique=True)
    op.create_index("ix_geo_cache_expires_at", "geo_cache", ["expires_at"])

    op.add_column("catalog_listings", sa.Column("ward_2025", sa.String(120), nullable=True))
    op.add_column("catalog_listings", sa.Column("embedding_json", json_type, nullable=True))
    op.create_index("ix_catalog_listings_ward_2025", "catalog_listings", ["ward_2025"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # Enable PostGIS + pgvector + pg_trgm safely when installed on the PostgreSQL 17 host.
        op.execute(
            sa.text(
                """
                DO $$
                BEGIN
                    CREATE EXTENSION IF NOT EXISTS postgis;
                    ALTER TABLE catalog_listings
                        ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);
                    CREATE INDEX IF NOT EXISTS ix_catalog_listings_geom
                        ON catalog_listings USING GIST (geom);
                    UPDATE catalog_listings
                        SET geom = ST_SetSRID(ST_MakePoint(lon, lat), 4326)
                        WHERE geom IS NULL AND lat IS NOT NULL AND lon IS NOT NULL;
                EXCEPTION WHEN OTHERS THEN
                    NULL;
                END $$;
                """
            )
        )
        op.execute(
            sa.text(
                """
                DO $$
                BEGIN
                    CREATE EXTENSION IF NOT EXISTS vector;
                    ALTER TABLE catalog_listings
                        ADD COLUMN IF NOT EXISTS embedding vector(768);
                    CREATE INDEX IF NOT EXISTS ix_catalog_listings_embedding_hnsw
                        ON catalog_listings USING hnsw (embedding vector_cosine_ops);
                EXCEPTION WHEN OTHERS THEN
                    NULL;
                END $$;
                """
            )
        )
        op.execute(
            sa.text(
                """
                DO $$
                BEGIN
                    CREATE EXTENSION IF NOT EXISTS pg_trgm;
                    CREATE INDEX IF NOT EXISTS ix_catalog_listings_tsv
                        ON catalog_listings
                        USING GIN (to_tsvector('simple', coalesce(title, '') || ' ' || coalesce(address, '')));
                EXCEPTION WHEN OTHERS THEN
                    NULL;
                END $$;
                """
            )
        )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP INDEX IF EXISTS ix_catalog_listings_tsv"))
        op.execute(sa.text("DROP INDEX IF EXISTS ix_catalog_listings_embedding_hnsw"))
        op.execute(sa.text("DROP INDEX IF EXISTS ix_catalog_listings_geom"))
        op.execute(sa.text("ALTER TABLE catalog_listings DROP COLUMN IF EXISTS embedding"))
        op.execute(sa.text("ALTER TABLE catalog_listings DROP COLUMN IF EXISTS geom"))

    op.drop_index("ix_catalog_listings_ward_2025", table_name="catalog_listings")
    op.drop_column("catalog_listings", "embedding_json")
    op.drop_column("catalog_listings", "ward_2025")
    op.drop_index("ix_geo_cache_expires_at", table_name="geo_cache")
    op.drop_index("ix_geo_cache_query_hash", table_name="geo_cache")
    op.drop_table("geo_cache")
