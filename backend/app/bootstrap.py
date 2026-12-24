from pathlib import Path

from alembic import command
from alembic.config import Config
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy.engine import make_url

from .auth import seed
from .db import build_engine, make_session_factory
from .settings import Settings


def main():
    settings = Settings()
    root = Path(__file__).resolve().parent.parent
    command.upgrade(Config(str(root / "alembic.ini")), "head")
    engine = build_engine(settings.database_url)
    try:
        checkpoint_url = make_url(settings.checkpoint_database_url or settings.database_url)
        if checkpoint_url.get_backend_name() == "postgresql":
            url = checkpoint_url.set(drivername="postgresql")
            with PostgresSaver.from_conn_string(url.render_as_string(hide_password=False)) as saver:
                saver.setup()
        seed(
            make_session_factory(engine),
            settings.demo_password,
            rotate_primary=settings.demo_username is not None,
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
