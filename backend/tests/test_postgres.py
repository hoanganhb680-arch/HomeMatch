import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.db import (
    Account,
    Base,
    Receipt,
    Revision,
    Search,
    build_engine,
    make_session_factory,
    memory_gate,
)
from app.domain import Mutation
from app.preferences import PreferenceService

pytestmark = pytest.mark.postgres


@pytest.fixture
def live_store():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a dedicated PostgreSQL test database")
    if not url.split("?")[0].endswith("/homematch_test"):
        pytest.fail("TEST_DATABASE_URL must name the dedicated homematch_test database")
    engine = build_engine(url)
    assert engine.dialect.name == "postgresql"
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    owner, other, search = str(uuid4()), str(uuid4()), str(uuid4())
    with sessions.begin() as db:
        db.add_all(
            [Account(id=owner, password_hash="fixture"), Account(id=other, password_hash="fixture")]
        )
        db.flush()
        db.add(Search(id=search, owner_id=owner))
    yield PreferenceService(sessions), sessions, owner, other, search
    engine.dispose()


def mutation(value, *, operation_id=None, scope="CURRENT_SEARCH", current=0, persistent=0):
    return Mutation.model_validate(
        {
            "operation_id": operation_id or str(uuid4()),
            "scope": scope,
            "expected_versions": {"persistent": persistent, "current_search": current},
            "operations": [{"op": "SET", "field": "budget.max", "value": value}],
        }
    )


def test_memory_reads_do_not_wait_behind_the_same_owners_ingestion(live_store):
    _, sessions, owner, other, _ = live_store
    engine = sessions.kw["bind"]
    with memory_gate(engine, owner):
        with memory_gate(engine, owner, wait=False) as acquired:
            assert not acquired
        with memory_gate(engine, other, wait=False) as acquired:
            assert acquired
    with memory_gate(engine, owner, wait=False) as acquired:
        assert acquired


def test_concurrent_profile_versions_and_receipt_replay(live_store):
    service, db_session, owner, other, search = live_store
    gate = Barrier(2)
    patches = [mutation(5_000_000), mutation(6_000_000, scope="PERSISTENT")]

    def write(patch):
        gate.wait(timeout=10)
        return service.update(owner, search, patch)

    with ThreadPoolExecutor(2) as executor:
        results = list(executor.map(write, patches))
    assert sorted(reply.status for reply in results) == ["SUCCESS", "VERSION_CONFLICT"]
    winner = results[0] if results[0].status == "SUCCESS" else results[1]
    original = patches[0] if results[0].status == "SUCCESS" else patches[1]
    assert service.update(owner, search, original) == winner
    assert service.update(other, search, original).status == "FORBIDDEN"
    assert len(service.history(owner, search)) == 1
    with db_session() as db:
        assert len(list(db.scalars(select(Receipt).where(Receipt.owner_id == owner)))) == 1


def test_invalid_batch_and_stale_restore_are_atomic(live_store):
    service, db_session, owner, _, search = live_store
    bad_batch = Mutation.model_validate(
        {
            "operation_id": str(uuid4()),
            "scope": "CURRENT_SEARCH",
            "expected_versions": {"persistent": 0, "current_search": 0},
            "operations": [
                {"op": "SET", "field": "budget.target", "value": 6_000_000},
                {"op": "SET", "field": "budget.max", "value": 4_000_000},
            ],
        }
    )
    assert service.update(owner, search, bad_batch).status == "INVALID_INPUT"
    assert service.read(owner, search)["profile"]["items"] == {}
    assert service.history(owner, search) == []
    first = service.update(owner, search, mutation(6_000_000))
    revision = service.history(owner, search)[0]
    second = service.update(owner, search, mutation(7_000_000, current=1))
    assert second.status == "SUCCESS"
    assert (
        service.restore(owner, search, revision["id"], str(uuid4()), first.versions).status
        == "VERSION_CONFLICT"
    )
    restore = service.restore(owner, search, revision["id"], str(uuid4()), second.versions)
    assert restore.status == "SUCCESS"
    assert restore.versions["current_search"] == 3
    assert len(service.history(owner, search)) == 3
    with db_session() as db:
        assert (
            db.scalar(select(Revision).where(Revision.operation_id == str(bad_batch.operation_id)))
            is None
        )
