"""Previous-version rows must not inherit the new deployment's outbound consent."""

import json
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text


def test_legacy_provider_bindings_and_ambiguous_outbox(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'upgrade.sqlite'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("ZEP_API_KEY", "new-config-only")
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "0002")
    engine = create_engine(url)
    try:
        with engine.begin() as db:
            for name, reference in [
                ("local", "hm_" + "a" * 32),
                ("cloud", "00000000-0000-0000-0000-000000000001"),
                ("queued", None),
                ("dispatched", None),
            ]:
                db.execute(
                    text("INSERT INTO accounts (id,password_hash) VALUES (:name,'fixture')"),
                    {"name": name},
                )
                db.execute(
                    text("""
                    INSERT INTO privacy_settings(owner_id,memory_enabled,memory_epoch,zep_user_id,deletion)
                    VALUES (:name,true,1,:ref,:deletion)
                """),
                    {
                        "name": name,
                        "ref": reference,
                        "deletion": json.dumps(
                            {"status": "WAITING"} if name == "dispatched" else {}
                        ),
                    },
                )
            for name, state in [("queued", "QUEUED"), ("dispatched", "DISPATCHING")]:
                db.execute(
                    text("""
                    INSERT INTO outbox_events(owner_id,epoch,kind,state,attempts,available_at,payload)
                    VALUES (:name,1,'ZEP_INGEST',:state,1,0,:payload)
                """),
                    {
                        "name": name,
                        "state": state,
                        "payload": json.dumps({"key": "synthetic-op", "messages": ["fixture"]}),
                    },
                )
        command.upgrade(config, "0003_memory_provider")
        with engine.connect() as db:
            rows = {
                n: (p, bool(e), v, json.loads(d))
                for n, p, e, v, d in db.execute(
                    text(
                        "SELECT owner_id,memory_provider,memory_enabled,consent_revision,deletion FROM privacy_settings"
                    )
                )
            }
            assert rows == {
                "local": ("graphiti", True, 0, {}),
                "cloud": ("zep", True, 0, {}),
                "queued": (None, False, 1, {}),
                "dispatched": ("unresolved", False, 1, {"status": "NEEDS_RECONCILIATION"}),
            }
            assert [
                (s, json.loads(p))
                for s, p in db.execute(text("SELECT state,payload FROM outbox_events ORDER BY id"))
            ] == [("CANCELLED", {}), ("UNKNOWN", {"key": "synthetic-op"})]
    finally:
        engine.dispose()
