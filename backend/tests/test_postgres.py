import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_chat import Memory

from app.chat import ChatRuntime
from app.db import (
    Account,
    Base,
    Receipt,
    Revision,
    Run,
    Search,
    Thread,
    build_engine,
    make_session_factory,
    memory_gate,
)
from app.domain import Mutation
from app.elicitation import Envelope, UserDirective
from app.preferences import PreferenceService
from app.settings import Settings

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


@pytest.fixture
def search_chat(live_store):
    service, sessions, owner, _, search = live_store
    thread = str(uuid4())
    with sessions.begin() as db:
        db.add(Thread(id=thread, search_id=search, owner_id=owner))
    runtime = ChatRuntime(sessions, service, Memory(), Settings(model_mode="fixture"))

    # Inject the semantic decision. The finalizer and worker use PostgreSQL.
    class Decisions:
        async def invoke(self, current, facts):
            decision = UserDirective(kind=self.kind, evidence_text=current.message.text)
            return Envelope(reply_text="Mình hiểu.", user_directive=decision)

    runtime.model = Decisions()
    initial = Mutation.model_validate(
        {
            "operation_id": str(uuid4()),
            "scope": "CURRENT_SEARCH",
            "expected_versions": {"current_search": 0, "persistent": 0},
            "operations": [{"op": "SET", "field": "location.area", "value": "Long Biên"}],
        }
    )
    assert service.update(owner, search, initial).status == "SUCCESS"
    return runtime, owner, search, thread


async def research_turn(runtime, owner, thread, kind, text, request_id=None):
    runtime.model.kind = kind
    run_id = await runtime.start(owner, thread, request_id or str(uuid4()), text)
    async for _ in runtime.stream(run_id):
        pass
    run = await runtime.status(owner, run_id)
    assert run["status"] == "COMPLETED" and not run["counters"]["fallback"]
    return run


def research_report(area):
    return {
        "area": area,
        "checked_at": datetime.now(UTC),
        "sources": [{"name": "publisher fixture", "status": "OK", "read": 0}],
        "leads": [],
    }


def research_jobs(runtime, thread):
    with runtime.sessions() as db:
        runs = db.scalars(select(Run).where(Run.thread_id == thread))
        return {run.id: run.result["research"] for run in runs if "research" in run.result}


@pytest.mark.parametrize("postpone", [False, True], ids=["continue", "postpone"])
async def test_pending_search_replay_and_competing_worker(search_chat, monkeypatch, postpone):
    runtime, owner, search, thread = search_chat
    calls = []
    started, release = asyncio.Event(), asyncio.Event()

    async def read(ceiling, area, *, document):
        calls.append((ceiling, area))
        started.set()
        await release.wait()
        return research_report(area)

    monkeypatch.setattr("app.chat_research.discover", read)
    first = await research_turn(runtime, owner, thread, "REQUEST_SEARCH", "Cho mình xem phòng.")
    history = await runtime.conversation(owner, thread)
    assert history["state"]["pending_search"]["request_run_id"] == first["id"]
    assert not research_jobs(runtime, thread)

    assert (
        runtime.preferences.update(owner, search, mutation(3_650_000, current=1)).status
        == "SUCCESS"
    )
    request_id = str(uuid4())
    action = "DEFER_SEARCH" if postpone else "CONTINUE_SEARCH"
    text = "Để dịp khác xem tiếp." if postpone else "Với mức đó thì xem giúp mình."
    finished = await research_turn(runtime, owner, thread, action, text, request_id)
    assert ("search_request_run_id" in finished["result"]) is not postpone
    history = await runtime.conversation(owner, thread)
    assert "pending_search" not in history["state"]

    worker = asyncio.create_task(runtime.research.process_one()) if not postpone else None
    try:
        if worker:
            await asyncio.wait_for(started.wait(), 3)
        replay = await research_turn(runtime, owner, thread, action, text, request_id)
        assert replay["id"] == finished["id"]
        repeated = await research_turn(
            runtime, owner, thread, "CONTINUE_SEARCH", "Mức đó vẫn phù hợp."
        )
        assert not repeated["result"]["handoff_requested"]
        assert await runtime.research.process_one() is False
    finally:
        release.set()
        if worker:
            assert await asyncio.wait_for(worker, 3) is True

    jobs = research_jobs(runtime, thread)
    if postpone:
        assert not jobs and not calls
    else:
        assert finished["result"]["search_request_run_id"] == first["id"]
        assert list(jobs) == [finished["id"]]
        assert jobs[finished["id"]]["status"] == "COMPLETED"
        assert calls == [(3_650_000, "Long Biên")]
    history = await runtime.conversation(owner, thread)
    assert sum("research" in message for message in history["messages"]) == int(not postpone)


@pytest.mark.parametrize("scope", ["CURRENT_SEARCH", "PERSISTENT"])
@pytest.mark.parametrize("during_read", [False, True], ids=["before-claim", "during-read"])
async def test_search_discards_stale_profile_across_both_scopes(
    search_chat, monkeypatch, scope, during_read
):
    runtime, owner, search, thread = search_chat
    assert (
        runtime.preferences.update(owner, search, mutation(5_000_000, current=1)).status
        == "SUCCESS"
    )
    finished = await research_turn(runtime, owner, thread, "REQUEST_SEARCH", "Tìm phòng giúp mình.")
    assert finished["result"]["research"] == {"status": "QUEUED"}
    calls = []
    started, release = asyncio.Event(), asyncio.Event()

    async def read(ceiling, area, *, document):
        calls.append((ceiling, area))
        started.set()
        await release.wait()
        return research_report(area)

    monkeypatch.setattr("app.chat_research.discover", read)
    worker = asyncio.create_task(runtime.research.process_one()) if during_read else None
    try:
        if worker:
            await asyncio.wait_for(started.wait(), 3)
        saved = runtime.preferences.update(
            owner, search, mutation(2_800_000, scope=scope, current=2)
        )
        assert saved.status == "SUCCESS"
    finally:
        release.set()
        if worker:
            assert await asyncio.wait_for(worker, 3) is True
    assert await runtime.research.process_one() is False
    assert calls == ([(5_000_000, "Long Biên")] if during_read else [])
    assert research_jobs(runtime, thread) == {finished["id"]: {"status": "STALE"}}
    history = await runtime.conversation(owner, thread)
    assert history["messages"][-1]["research"] == {"status": "STALE"}
