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
    ResearchJob,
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


def test_conditional_strength_survives_receipt_replay_and_a2a_snapshot(live_store):
    from app.chat_research import ChatResearch
    from app.db import Snapshot
    from app.gemini_wire import GeminiTurnPatch

    service, sessions, owner, _, search = live_store
    versions = {"current_search": 0, "persistent": 0}
    patch = GeminiTurnPatch.model_validate(
        {
            "criteria": [
                {
                    "field": "CONDITIONAL_RELATION",
                    "basis": "STATED",
                    "evidence_text": "Prefer a terrace if covered",
                    "scope": "PERSISTENT",
                    "strength": "SOFT",
                },
                {
                    "field": "CONDITIONAL_RELATION",
                    "basis": "STATED",
                    "evidence_text": "Use the lift only with backup power",
                    "strength": "HARD",
                },
            ]
        }
    )
    actual = {}
    for batch in patch.stated_batches():
        command = Mutation.model_validate(
            dict(batch, operation_id=uuid4(), expected_versions=versions)
        )
        receipt = service.update(owner, search, command)
        assert receipt.status == "SUCCESS"
        assert service.update(owner, search, command) == receipt
        (note,) = receipt.committed_changes[0]["new"]
        actual[batch["scope"]] = note["strength"]
        versions = receipt.versions
    assert actual == {"CURRENT_SEARCH": "HARD", "PERSISTENT": "SOFT"}
    research = ChatResearch(sessions, service)
    with sessions.begin() as db:
        snapshot = Snapshot(
            owner_id=owner, search_id=search, document=research.profile(db, owner, search)
        )
        db.add(snapshot)
        db.flush()
        job = research.submit_snapshot(db, owner, str(uuid4()), snapshot, versions)
    claim = research.claim(job["id"])
    assert {n["scope"]: n["strength"] for n in claim[-1]["unresolved_notes"]} == actual
    assert versions == {"current_search": 1, "persistent": 1}
    research.get(owner, job["id"], cancel=True)


def test_concurrent_research_budget_and_cancel_fence(live_store, monkeypatch):
    import httpx

    from app.chat_research import ChatResearch
    from app.research_runtime import JobResearchHooks, ResearchStopped

    preferences, sessions, owner, _, search = live_store
    monkeypatch.setenv("F02_RESEARCH_ENGINE", "adaptive")
    service = ChatResearch(sessions, preferences)
    job = service.submit(
        owner, str(uuid4()), {"current_search": 0, "persistent": 0}, search_id=search
    )
    job_id = job["id"]
    claim = service.claim(job_id)
    hooks = JobResearchHooks(service, job_id, owner, claim[2])

    def reserve(i):
        try:
            return hooks.reserve(
                {"kind": "discovery", "operation": "GET", "url": f"https://example.org/{i}"}
            )
        except httpx.RequestError:
            return None

    with ThreadPoolExecutor(4) as pool:
        tokens = list(pool.map(reserve, range(12)))
    assert sorted(t for t in tokens if t is not None) == list(range(1, 9))
    hooks.checkpoint("source-page", {"rows": [], "count": 0})
    with sessions.begin() as db:
        db.get(ResearchJob, job_id).lease_until = 0
    next_claim = service.claim(job_id)
    resumed = JobResearchHooks(service, job_id, owner, next_claim[2])
    assert resumed.cached("source-page") == {"rows": [], "count": 0}
    with pytest.raises(ResearchStopped):
        hooks.partial({"late": True})
    with pytest.raises(httpx.RequestError):
        resumed.reserve({"kind": "discovery"})
    assert service.get(owner, job_id, cancel=True)["status"] == "CANCELLED"
    with pytest.raises(ResearchStopped):
        resumed.reserve({"kind": "detail"})
    with sessions() as db:
        assert db.get(ResearchJob, job_id).report["activity"]["attempted"] == 8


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
            return Envelope(
                reply_text="Mình hiểu.",
                user_directive=decision,
                handoff_requested=self.kind == "HANDOFF",
            )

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
        jobs = db.scalars(
            select(ResearchJob)
            .join(Run, ResearchJob.run_id == Run.id)
            .where(Run.thread_id == thread)
        )
        return {job.run_id: {"status": job.status, **job.report} for job in jobs}


async def test_competing_tab_answers_consume_one_request_without_blocking_new_search(
    search_chat, monkeypatch
):
    from app.chat import ChatError

    runtime, owner, _, thread = search_chat
    first = await research_turn(
        runtime, owner, thread, "REQUEST_SEARCH", "Tìm khi mình chốt ngày dọn."
    )
    entered, release = asyncio.Event(), asyncio.Event()
    invoke = runtime.model.invoke

    async def wait_for_competing_tab(current, facts):
        entered.set()
        await release.wait()
        return await invoke(current, facts)

    monkeypatch.setattr(runtime.model, "invoke", wait_for_competing_tab)
    answering = asyncio.create_task(
        research_turn(runtime, owner, thread, "CONTINUE_SEARCH", "Đầu tháng tới.")
    )
    other_id = str(uuid4())
    try:
        await asyncio.wait_for(entered.wait(), 4)
        with pytest.raises(ChatError) as error:
            await runtime.start(owner, thread, other_id, "Ngày đầu tháng.")
        assert error.value.code == "RUN_ACTIVE"
    finally:
        release.set()
        answer = await answering
    assert answer["result"]["search_request_run_id"] == first["id"]
    other = await research_turn(
        runtime, owner, thread, "CONTINUE_SEARCH", "Ngày đầu tháng.", other_id
    )
    assert not other["result"]["handoff_requested"]
    assert set(research_jobs(runtime, thread)) == {answer["id"]}
    new = await research_turn(runtime, owner, thread, "HANDOFF", "Tìm lại giúp mình ngay.")
    assert set(research_jobs(runtime, thread)) == {answer["id"], new["id"]}


@pytest.mark.parametrize("postpone", [False, True], ids=["continue", "postpone"])
async def test_pending_search_replay_and_competing_worker(search_chat, monkeypatch, postpone):
    runtime, owner, search, thread = search_chat
    calls = []
    started, release = asyncio.Event(), asyncio.Event()

    async def read(ceiling, area, *, document, on_source=None, **options):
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

    worker = (
        asyncio.create_task(runtime.research.process_one(finished["id"])) if not postpone else None
    )
    try:
        if worker:
            await asyncio.wait_for(started.wait(), 3)
        replay = await research_turn(runtime, owner, thread, action, text, request_id)
        assert replay["id"] == finished["id"]
        repeated = await research_turn(
            runtime, owner, thread, "CONTINUE_SEARCH", "Mức đó vẫn phù hợp."
        )
        assert not repeated["result"]["handoff_requested"]
        assert await runtime.research.process_one(finished["id"]) is False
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
    finished = await research_turn(runtime, owner, thread, "HANDOFF", "Tìm phòng giúp mình.")
    assert finished["result"]["research"] == {"status": "QUEUED", "engine": "normalized"}
    calls = []
    started, release = asyncio.Event(), asyncio.Event()

    async def read(ceiling, area, *, document, on_source=None, **options):
        calls.append((ceiling, area))
        started.set()
        await release.wait()
        return research_report(area)

    monkeypatch.setattr("app.chat_research.discover", read)
    worker = (
        asyncio.create_task(runtime.research.process_one(finished["id"])) if during_read else None
    )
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
    assert await runtime.research.process_one(finished["id"]) is False
    assert calls == ([(5_000_000, "Long Biên")] if during_read else [])
    assert research_jobs(runtime, thread) == {finished["id"]: {"status": "STALE"}}
    history = await runtime.conversation(owner, thread)
    assert history["messages"][-1]["research"] == {"status": "STALE"}


@pytest.mark.parametrize("first", ["dispatcher", "targeted"])
async def test_competing_readers_observe_one_lease(live_store, monkeypatch, first):
    from app.chat_research import ChatResearch

    service, sessions, owner, _, search = live_store
    worker = ChatResearch(sessions, service)
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def read(_limit, area, *, hooks, **kwargs):
        calls.append((hooks.job_id, hooks.lease))
        entered.set()
        await release.wait()
        return research_report(area)

    monkeypatch.setattr("app.chat_research.discover", read)
    versions = service.read(owner, search)["versions"]
    job = worker.submit(owner, str(uuid4()), versions, search_id=search)
    job_id = job["id"]
    targeted = ChatResearch(sessions, service)
    winner, loser = (worker, targeted) if first == "dispatcher" else (targeted, worker)
    task = asyncio.create_task(winner.process_one(job_id))
    try:
        await asyncio.wait_for(entered.wait(), 3)
        assert await loser.process_one(job_id) is False
        with sessions() as db:
            row = db.get(ResearchJob, job_id)
            assert row.status == "READING" and row.attempts == 1
            assert calls == [(row.id, row.lease)]
    finally:
        release.set()
        assert await task
    assert worker.get(owner, job_id)["status"] == "COMPLETED"
    assert await loser.process_one(job_id) is False
    assert len(calls) == 1


async def test_budget_pair_edits_reset_and_snapshot(search_chat, monkeypatch):
    from app.db import Snapshot
    from app.listing_evidence import Lead
    from app.research_matching import assess_leads

    runtime, owner, search, thread = search_chat
    service = runtime.preferences

    def save(scope, *operations):
        change = Mutation.model_validate(
            {
                "operation_id": str(uuid4()),
                "scope": scope,
                "operations": list(operations),
                "expected_versions": service.read(owner, search)["versions"],
            }
        )
        result = service.update(owner, search, change)
        assert result.status == "SUCCESS"
        assert service.update(owner, search, change) == result
        assert service.read(owner, search) == result.snapshot
        return result

    def amount(value):
        return {"op": "SET", "field": "budget.max", "value": value, "strength": "HARD"}

    def basis(value):
        return {"op": "SET", "field": "budget.cost_scope", "value": value}

    default = save("PERSISTENT", amount(5_000_000), basis("TOTAL_COST"))
    local = save("CURRENT_SEARCH", amount(4_000_000), basis("RENT_ONLY"))
    assert {x["field"] for x in local.committed_changes} == {"budget.max", "budget.cost_scope"}
    edited = save("CURRENT_SEARCH", amount(4_200_000))
    assert len(edited.committed_changes) == 1
    seen = []

    async def read(limit, area, *, document, **kwargs):
        seen.append(document)
        return research_report(area)

    monkeypatch.setattr("app.chat_research.discover", read)
    for expected, price, scope in [
        (edited, 4_200_000, "RENT_ONLY"),
        (default, 5_000_000, "TOTAL_COST"),
    ]:
        if scope == "TOTAL_COST":
            reset = save("CURRENT_SEARCH", {"op": "RESET_TO_DEFAULT", "field": "budget.max"})
            assert {x["field"] for x in reset.committed_changes} == {
                "budget.max",
                "budget.cost_scope",
            }
            assert reset.versions == {"persistent": 1, "current_search": 4}
            assert service.read(owner, search, "CURRENT_SEARCH")["profile"]["items"].keys() == {
                "location.area"
            }
        run = await research_turn(runtime, owner, thread, "HANDOFF", "Tìm với hồ sơ hiện tại")
        job_id = run["result"]["research_job_id"]
        assert await runtime.research.process_one(job_id)
        assert not await runtime.research.process_one(job_id)
        with runtime.sessions() as db:
            job = db.get(ResearchJob, job_id)
            snapshot = db.get(Snapshot, job.snapshot_id)
            assert snapshot.document == service.read(owner, search)
            assert job.versions == snapshot.document["versions"]
            assert seen[-1] == snapshot.document["profile"]
        assert seen[-1] == expected.snapshot["profile"]
        assert seen[-1]["items"]["budget.cost_scope"]["value"] == scope
        assert seen[-1]["items"]["budget.max"]["value"] == price
        row = Lead(
            title="Unit",
            url="https://example.org/u",
            source="fixture",
            rent_vnd=4_100_000,
            price_quote="4.1 million VND/month",
            evidence="MONTHLY_MENTION",
            room_fee_vnd=1_000_000,
        )
        assessed = assess_leads([row], seen[-1], None)[0]
        cap = next(f for f in assessed.criteria_findings if f.field == "budget.max")
        assert cap.status == ("PASS" if scope == "RENT_ONLY" else "DIFFERS")
    assert len(seen) == 2


def test_one_off_choice_is_atomic_and_not_a_profile_revision(live_store, monkeypatch):
    import time

    from app.chat_research import ChatResearch, ResearchError
    from app.db import Snapshot
    from app.preferences import fingerprint
    from app.research_plan import compile_search
    from app.research_runtime import evidence_version

    monkeypatch.setenv("F02_DECISION_SUPPORT", "1")
    prefs, sessions, owner, other, search = live_store
    service = ChatResearch(sessions, prefs)
    versions = {"persistent": 0, "current_search": 0}
    receipt = service.submit(
        owner, str(uuid4()), versions, search_id=search, inputs={"max_rent_vnd": 3300000}
    )
    with sessions.begin() as db:
        source = service.owned(db, owner, receipt["id"])
        before = service.profile(db, owner, search)
        original = compile_search(before, source.origin, source.inputs)
        service.finish(
            source,
            "COMPLETED",
            {
                "schema_version": 2,
                "evidence_policy": evidence_version(),
                "input_digest": fingerprint(original.document),
                "decision": {"alternatives": [{"changes": {"budget.max": 3400000}}]},
            },
            time.time() + 60,
        )
    request = str(uuid4())
    barrier = Barrier(2)

    def retry():
        barrier.wait(timeout=5)
        return service.submit(owner, request, versions, trial=(receipt["id"], 0))

    with ThreadPoolExecutor(2) as pool:
        results = [pool.submit(retry) for _ in range(2)]
        first, second = [r.result(timeout=15) for r in results]
    assert first["id"] == second["id"]
    with pytest.raises(ResearchError) as error:
        service.submit(other, request, versions, trial=(receipt["id"], 0))
    assert error.value.http_status == 403
    with sessions.begin() as db:
        job = service.owned(db, owner, first["id"])
        saved = db.get(Snapshot, job.snapshot_id).document
        assert compile_search(saved, job.origin, job.inputs).ceiling == 3400000
        assert saved == before == service.profile(db, owner, search)
        source = service.owned(db, owner, receipt["id"])
        source.expires_at = time.time() - 1
    with pytest.raises(ResearchError) as expired:
        service.submit(owner, str(uuid4()), versions, trial=(receipt["id"], 0))
    assert expired.value.http_status == 409
