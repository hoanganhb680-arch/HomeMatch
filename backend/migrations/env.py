from alembic import context
from sqlalchemy import create_engine, pool

from app.db import Base
from app.settings import Settings

target_metadata = Base.metadata
url = Settings().database_url
CHECKPOINTER_TABLES = {
    "checkpoints",
    "checkpoint_blobs",
    "checkpoint_writes",
    "checkpoint_migrations",
    # PostGIS system catalog tables installed by CREATE EXTENSION postgis
    "spatial_ref_sys",
    "geometry_columns",
    "geography_columns",
}
EXTENSION_MANAGED_OBJECTS = {
    ("column", "catalog_listings", "geom"),
    ("column", "catalog_listings", "embedding"),
    ("index", "catalog_listings", "ix_catalog_listings_geom"),
    ("index", "catalog_listings", "ix_catalog_listings_tsv"),
    ("index", "catalog_listings", "ix_catalog_listings_embedding_hnsw"),
}


def include_name(name, type_, parent_names):
    return type_ != "table" or name not in CHECKPOINTER_TABLES


def include_object(obj, name, type_, reflected, compare_to):
    if type_ == "table" and name in CHECKPOINTER_TABLES:
        return False
    table_name = getattr(getattr(obj, "table", None), "name", None)
    return (type_, table_name, name) not in EXTENSION_MANAGED_OBJECTS


if context.is_offline_mode():
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_engine(url, poolclass=pool.NullPool).connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_name=include_name,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()
