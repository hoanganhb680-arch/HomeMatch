from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, Table
from sqlalchemy.orm import Session

from app.db import Account, ResearchJob, Run, Search, Snapshot, Thread, build_engine


def test_upgrade_moves_recent_reports_and_retires_expired_source_text(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'previous.sqlite'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "0003_memory_provider")
    engine = build_engine(url)
    versions = {"current_search": 1, "persistent": 0}
    try:
        with Session(engine) as db, db.begin():
            db.add(Account(id="an", password_hash="fixture"))
            db.flush()
            db.add(Search(id="search", owner_id="an"))
            db.flush()
            db.add(Thread(id="chat", owner_id="an", search_id="search"))
            db.add(
                Snapshot(
                    id="snapshot",
                    owner_id="an",
                    search_id="search",
                    document={"versions": versions},
                )
            )
            db.flush()
            # Insert against the old schema without fields added by later migrations.
            runs = Table("agent_runs", MetaData(), autoload_with=db.connection())
            for name, age in (("recent", 1), ("old", 25)):
                checked = datetime.now(UTC) - timedelta(hours=age)
                db.execute(
                    runs.insert().values(
                        cancelled=False,
                        memory_consent_revision=None,
                        counters={},
                        id=name,
                        owner_id="an",
                        thread_id="chat",
                        request_id="client-" + name,
                        status="COMPLETED",
                        fingerprint="fixture",
                        deadline=0,
                        created_at=checked.timestamp(),
                        result={
                            "profile_snapshot_ref": "snapshot",
                            "versions": versions,
                            "text": "fixture reply",
                            "research": {
                                "status": "COMPLETED",
                                "checked_at": checked.isoformat(),
                                "leads": [{"title": name}],
                            },
                        },
                    )
                )
        command.upgrade(config, "0004_research_jobs")
        command.upgrade(config, "head")
        with Session(engine) as db:
            from app.coordinator import HomeMatchCoordinator, SearchIntent

            coordinator = HomeMatchCoordinator(None)
            assert (
                coordinator.existing(
                    db, "an", "client-recent", "search", versions, SearchIntent("FORM", {})
                ).id
                == "recent"
            )
            assert db.get(ResearchJob, "recent").execution == {}
            assert db.get(ResearchJob, "recent").report["leads"] == [{"title": "recent"}]
            assert db.get(ResearchJob, "old").status == "EXPIRED"
            assert db.get(ResearchJob, "old").report == {}
            for name in ("recent", "old"):
                assert db.get(Run, name).result == {
                    "profile_snapshot_ref": "snapshot",
                    "versions": versions,
                    "text": "fixture reply",
                    "research_job_id": name,
                }
    finally:
        engine.dispose()
