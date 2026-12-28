import asyncio
import json
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.chat import ChatError, ChatRuntime
from app.db import (
    Account,
    Base,
    Message,
    Search,
    Snapshot,
    Thread,
    build_engine,
    make_session_factory,
)
from app.preferences import PreferenceService
from app.settings import Settings


class Memory:
    async def retrieve(self, owner, thread, text, **kwargs):
        return []

    def enqueue_turn(self, db, owner, thread, user, assistant, **kwargs):
        assert user.role == "user"


@pytest.fixture
async def runtime(tmp_path, monkeypatch):
    from datetime import UTC, datetime

    async def empty_source(ceiling, area, *, document, on_source=None, **options):
        return {
            "area": area,
            "checked_at": datetime.now(UTC),
            "sources": [{"name": "offline", "status": "OK", "read": 0}],
            "leads": [],
        }

    monkeypatch.setattr("app.chat_research.discover", empty_source)
    url = f"sqlite:///{tmp_path / 'chat.sqlite'}"
    engine = build_engine(url)
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    with sessions.begin() as db:
        db.add(Account(id="alice", password_hash="fixture"))
        db.flush()
        db.add(Search(id="search", owner_id="alice"))
        db.flush()
        db.add(Thread(id="thread", search_id="search", owner_id="alice"))
    app = ChatRuntime(
        sessions,
        PreferenceService(sessions),
        Memory(),
        Settings(database_url=url, model_mode="fixture", memory_provider="none"),
    )
    ready, stop = asyncio.Event(), asyncio.Event()

    async def serve():
        async with app.lifespan():
            ready.set()
            await stop.wait()

    task = asyncio.create_task(serve())
    startup = asyncio.create_task(ready.wait())
    try:
        done, _ = await asyncio.wait(
            {task, startup}, timeout=5, return_when=asyncio.FIRST_COMPLETED
        )
        if task in done:
            await task
            pytest.fail("Chat service exited before startup")
        if startup not in done:
            raise TimeoutError("Chat service startup exceeded five seconds")
        yield app
    finally:
        stop.set()
        startup.cancel()
        if not ready.is_set():
            task.cancel()
        try:
            await asyncio.gather(startup, task, return_exceptions=True)
            if ready.is_set():
                await task
        finally:
            engine.dispose()


async def turn(runtime, text, request=None):
    run = await runtime.start("alice", "thread", request or str(uuid4()), text)
    events = [json.loads(line.split("data: ", 1)[1]) async for line in runtime.stream(run)]
    return await runtime.status("alice", run), events


async def test_update_receipt_event_replay_and_snapshot(runtime):
    request = str(uuid4())
    text = "Tôi muốn dưới 4 triệu, studio là gì?"
    run, events = await turn(runtime, text, request)
    assert run["status"] == "COMPLETED"
    assert run["counters"]["logical_tool_calls"] == 1
    assert run["counters"]["model_decisions"] == 2
    assert run["result"]["receipts"][0]["committed_changes"][0]["field"] == "budget.max"
    assert "studio" in run["result"]["text"].lower()
    kinds = [e["type"] for e in events]
    assert (
        kinds.index("profile.updated")
        < kinds.index("message.delta")
        < kinds.index("message.completed")
    )
    replay, same_events = await turn(runtime, text, request)
    assert replay == run and same_events == events
    with pytest.raises(ChatError):
        await runtime.start("alice", "thread", request, text + "!")
    with pytest.raises(ChatError):
        await runtime.status("bob", run["run_id"])
    with runtime.sessions() as db:
        assert len(db.scalars(select(Message)).all()) == 2
        assert (
            db.get(Snapshot, run["result"]["profile_snapshot_ref"]).document["versions"][
                "current_search"
            ]
            == 1
        )


async def test_stop_persists_and_handoff_contains_only_profile(runtime):
    await turn(runtime, "Đừng hỏi nữa")
    updated, _ = await turn(runtime, "Tôi cần chỗ để xe")
    assert updated["result"]["receipts"] and "?" not in updated["result"]["text"]
    assert (await runtime.conversation("alice", "thread"))["state"]["mode"] == "PAUSED"
    done, _ = await turn(runtime, "Tìm ngay cho tôi")
    assert done["result"]["handoff_requested"]
    assert "messages" not in done["result"]
    assert done["result"]["unresolved_fields"]


@pytest.mark.parametrize(
    "second_action, reject_write",
    [("DEFER_SEARCH", False), ("CONTINUE_SEARCH", False), (None, False), ("CONTINUE_SEARCH", True)],
)
async def test_pending_search_consumed_once_or_deferred(
    runtime, monkeypatch, second_action, reject_write
):
    from datetime import UTC, datetime

    from app.elicitation import Envelope, UserDirective

    calls = []
    defer = second_action == "DEFER_SEARCH"
    starts = second_action == "CONTINUE_SEARCH" and not reject_write

    async def discover(ceiling, area, *, document, on_source=None, **options):
        calls.append((ceiling, area))
        return {
            "area": area,
            "checked_at": datetime.now(UTC),
            "sources": [{"name": "test", "status": "OK", "read": 0}],
            "leads": [],
        }

    monkeypatch.setattr("app.chat_research.discover", discover)

    replies = iter(
        [
            ("REQUEST_SEARCH", "location.area", "Long Biên"),
            (second_action, "budget.max", 3650000),
            (None, None, None),
        ]
    )

    class Model:
        async def invoke(self, current, memory):
            action, field, value = next(replies)
            if field:
                result = await current.tool(
                    "update_preferences",
                    {
                        "scope": "CURRENT_SEARCH",
                        "expected_versions": current.profile["versions"],
                        "operations": [
                            {
                                "op": "SET",
                                "field": field,
                                "value": value,
                                "evidence_text": "missing evidence"
                                if reject_write and action == second_action
                                else current.message.text,
                            }
                        ],
                    },
                )
                assert (result["status"] != "SUCCESS") is (reject_write and action == second_action)
            directive = (
                UserDirective(kind=action, evidence_text=current.message.text) if action else None
            )
            if action == "REQUEST_SEARCH":
                from app.elicitation import Question

                return Envelope(
                    reply_text="Bạn muốn chi tối đa bao nhiêu?",
                    user_directive=directive,
                    questions=[Question(kind="CLARIFY", field="budget.max")],
                    question_fields=["budget.max"],
                )
            return Envelope(reply_text="Đã hiểu.", user_directive=directive)

    runtime.model = Model()
    original = str(uuid4())
    first, _ = await turn(runtime, "Mình muốn xem vài căn ở Long Biên.", original)
    assert first["result"]["handoff_requested"] is False
    stored = (await runtime.conversation("alice", "thread"))["state"]
    assert stored["pending_search"] == {"request_run_id": first["id"], "waiting_for": "budget.max"}
    assert stored["pending_questions"][0]["field"] == "budget.max"
    text = "Trần là 3,65 triệu. Hẹn dịp khác mới xem." if defer else "Tầm 3,65 triệu đổ lại."
    key = str(uuid4())
    second, _ = await turn(runtime, text, key)
    await turn(runtime, text, key)
    assert second["result"]["handoff_requested"] is starts
    if starts:
        assert second["result"]["search_request_run_id"] == first["id"]
        for request in (original, key):
            job = runtime.research.by_request("alice", "search", request)
            assert job["id"] == second["result"]["research_job_id"]
        assert "Long Biên" in second["result"]["text"] and "3.650.000" in second["result"]["text"]
    third, _ = await turn(runtime, "Ừ, mình hiểu rồi.")
    assert not third["result"]["handoff_requested"]
    await runtime.research.process_one()
    history = await runtime.conversation("alice", "thread")
    assert ("pending_search" in history["state"]) is (second_action is None or reject_write)
    if reject_write:
        assert history["state"]["pending_search"]["interrupted"] is True
    assert sum("research" in m for m in history["messages"]) == int(starts)
    assert calls == ([(3650000, "Long Biên")] if starts else [])


@pytest.mark.parametrize("edit_during_read", [False, True])
async def test_chat_handoff_searches_once_and_attaches_result_to_original_message(
    runtime, monkeypatch, edit_during_read
):
    from datetime import UTC, datetime

    from app.domain import Mutation
    from app.elicitation import Envelope, UserDirective

    calls = []
    arrived, release = asyncio.Event(), asyncio.Event()

    async def read(ceiling, area, *, document, on_source=None, **options):
        from app.listing_evidence import hard_floor_area

        calls.append((ceiling, area, hard_floor_area(document)))
        arrived.set()
        await release.wait()
        return {
            "area": area,
            "checked_at": datetime.now(UTC),
            "sources": [{"name": "source", "status": "OK", "read": 0}],
            "leads": [],
        }

    monkeypatch.setattr("app.chat_research.discover", read)

    class Model:
        directive = False

        async def invoke(self, turn, facts):
            text = turn.message.text
            return Envelope(
                reply_text="Đã hiểu.",
                user_directive=UserDirective(kind="HANDOFF", evidence_text=text)
                if self.directive
                else None,
                handoff_requested=self.directive,
            )

    runtime.model = Model()
    text = "Mình chỉ nghe bạn kể chuyện xem phòng."
    await turn(runtime, text)

    def edit(area):
        profile = runtime.preferences.read("alice", "search")
        patch = Mutation.model_validate(
            {
                "scope": "CURRENT_SEARCH",
                "expected_versions": profile["versions"],
                "operation_id": str(uuid4()),
                "operations": [
                    {"op": "SET", "field": "location.area", "value": area},
                    {"op": "SET", "field": "floor_area.min", "value": 23.5, "strength": "HARD"},
                ],
            }
        )
        assert runtime.preferences.update("alice", "search", patch).status == "SUCCESS"

    edit("Đống Đa")
    runtime.model.directive = True
    request = str(uuid4())
    message = "Có lựa chọn thực tế nào cho mình xem luôn nhỉ?"
    await turn(runtime, message, request)
    await asyncio.wait_for(arrived.wait(), 4)
    await turn(runtime, message, request)
    if edit_during_read:
        edit("Tây Hồ")
    release.set()
    async with asyncio.timeout(5):
        while True:
            thread = await runtime.conversation("alice", "thread")
            report = thread["messages"][-1].get("research", {})
            if report.get("status") not in ("QUEUED", "READING"):
                break
            await asyncio.sleep(0.04)
    assert calls == [(None, "Đống Đa", 23.5)]
    assert all("research" not in m for m in thread["messages"][:-1])
    assert report["status"] == ("STALE" if edit_during_read else "COMPLETED")
    if not edit_during_read:
        edit("Ba Đình")
        reopened = await runtime.conversation("alice", "thread")
        assert reopened["messages"][-1]["research"] == {"status": "STALE"}
        recovered = await runtime.by_request("alice", "thread", request)
        assert recovered["result"]["research"] == {"status": "STALE"}
    with pytest.raises(ChatError):
        await runtime.conversation("bob", "thread")


@pytest.mark.parametrize("decision,waits", [("REQUEST_LISTINGS", True), ("POSTPONE", False)])
async def test_search_and_stopping_questions_are_independent(runtime, decision, waits):
    from app.gemini_wire import GeminiReply

    class Model:
        async def invoke(self, current, memory):
            return GeminiReply(
                search_decision=decision,
                search_evidence_segment=1,
                listing_request_quote="Show me available rooms" if waits else None,
                directive="STOP_QUESTIONS",
                evidence_segment=2,
                reply_text="OK.",
            )

    runtime.model = Model()
    action = "Show me available rooms." if waits else "Let's look later."
    run, _ = await turn(runtime, action + " Please stop asking questions.")
    state = (await runtime.conversation("alice", "thread"))["state"]
    assert not run["counters"]["fallback"] and not run["result"]["handoff_requested"]
    assert state["stop_reason"] == "USER_REQUESTED_STOP" and not state["pending_questions"]
    assert bool(state.get("pending_search")) is waits


def test_flexible_maximum_does_not_exclude_listings_or_trigger_a_repeated_question():
    from app.chat_research import resolve_search_turn, search_inputs
    from app.elicitation import Envelope, UserDirective, fresh_state

    profile = {
        "profile": {
            "items": {
                "location.area": {"state": "KNOWN", "value": "Ba Đình"},
                "budget.max": {"state": "KNOWN", "strength": "SOFT", "value": 3_750_000},
            }
        }
    }
    request = Envelope(
        reply_text="OK",
        user_directive=UserDirective(kind="HANDOFF", evidence_text="Go"),
        handoff_requested=True,
    )
    assert search_inputs(profile) == ("Ba Đình", None)
    answer, pending, dispatch = resolve_search_turn(fresh_state(), request, profile, "origin")
    assert not answer.questions and pending is None and dispatch == "origin"


async def test_reopened_conversation_projects_pending_and_core_after_form_edit(runtime):
    from app.domain import Mutation

    await turn(runtime, "Xin chào")
    before = (await runtime.conversation("alice", "thread"))["state"]
    assert before["pending_questions"][0]["field"] == "location.area"
    saved = runtime.preferences.update(
        "alice",
        "search",
        Mutation.model_validate(
            {
                "scope": "CURRENT_SEARCH",
                "expected_versions": {"persistent": 0, "current_search": 0},
                "operation_id": str(uuid4()),
                "operations": [
                    {"op": "SET", "field": "location.area", "value": "Hà Đông"},
                    {"op": "SET", "field": "budget.max", "value": 4_250_000},
                    {"op": "SET", "field": "property_type", "value": ["ROOM"]},
                ],
            }
        ),
    )
    assert saved.status == "SUCCESS"
    reopened = (await runtime.conversation("alice", "thread"))["state"]
    assert reopened["pending_questions"] == []
    assert reopened["core_resolved"] is True
    assert reopened["last_applied_turn_id"] == before["last_applied_turn_id"]


async def test_negative_persistent_directive_keeps_preference_in_current_search(runtime):
    run, _ = await turn(runtime, "Tôi muốn thuê studio, đừng đặt làm mặc định.")
    assert run["result"]["versions"] == {"persistent": 0, "current_search": 1}
    run, _ = await turn(runtime, "Ngân sách tối đa 4 triệu, hãy lưu cho những lần sau.")
    assert run["result"]["versions"] == {"persistent": 1, "current_search": 1}


async def test_cancel_and_immediate_replay(runtime):
    from dataclasses import replace

    entered, release = asyncio.Event(), asyncio.Event()

    async def stalled(*args, **kwargs):
        entered.set()
        await release.wait()
        return []

    runtime.memory.retrieve = stalled
    runtime.settings = replace(runtime.settings, benchmark_profile_tool=True)
    request = str(uuid4())
    run = await runtime.start("alice", "thread", request, "Tầm 3 triệu")
    await asyncio.wait_for(entered.wait(), 5)
    with pytest.raises(ChatError) as conflict:
        await runtime.start("alice", "thread", str(uuid4()), "Khác")
    assert conflict.value.http_status == 409
    assert (await runtime.cancel("alice", run))["status"] == "CANCELLED"
    release.set()
    assert (await runtime.by_request("alice", "thread", request))["result"]["receipts"] == []


async def test_receipt_grounding_invalid_envelope_and_passive_update_after_handoff(runtime):
    from app.elicitation import Envelope

    class UnsupportedClaim:
        async def invoke(self, turn, memory):
            return Envelope(reply_text="Đã lưu ngân sách 20 triệu.", claims_profile_write=True)

    runtime.model = UnsupportedClaim()
    run, _ = await turn(runtime, "Xin chào")
    assert run["result"]["text"] != "Đã lưu ngân sách 20 triệu."
    assert run["counters"]["fallback"] and run["result"]["receipts"] == []
    runtime.model = None
    handed, _ = await turn(runtime, "Tìm ngay")
    assert handed["result"]["handoff_requested"]
    updated, _ = await turn(runtime, "Tầm 3 triệu")
    assert updated["result"]["receipts"] and not updated["result"]["handoff_requested"]


async def test_baseline_forces_authorized_retrieval_after_mcp(runtime):
    from dataclasses import replace

    runtime.settings = replace(runtime.settings, benchmark_profile_tool=True)
    seen = []

    async def retrieve(owner, thread, text, **kwargs):
        with runtime.sessions() as db:
            from app.db import RunEvent

            seen.append(db.scalar(select(RunEvent.kind).where(RunEvent.kind == "tool.finished")))
        return []

    runtime.memory.retrieve = retrieve
    done, _ = await turn(runtime, "Xin chào")
    assert done["status"] == "COMPLETED"
    assert seen == ["tool.finished"] and done["counters"]["get_preferences"] == 1


async def test_coordinator_retains_budget_deadline_and_owner(runtime):
    run, _ = await turn(runtime, "Tìm ngay")
    info = runtime.coordinator_handoff(
        "alice", run["id"], expected_versions=run["result"]["versions"]
    )
    assert info["remaining_model_decisions"] == 2
    assert info["remaining_tool_calls"] == 3
    assert not {"receipts", "messages", "text"}.intersection(info)
    with pytest.raises(ChatError):
        runtime.coordinator_handoff("bob", run["id"], expected_versions=run["result"]["versions"])
    with pytest.raises(ChatError):
        runtime.coordinator_handoff("alice", run["id"], expected_versions={})


async def test_receipt_after_transport_timeout_and_cancellation(runtime):
    original = runtime.mcp.call

    async def lost_reply(*args):
        await original(*args)
        raise TimeoutError

    runtime.mcp.call = lost_reply
    done, _ = await turn(runtime, "Tầm 3 triệu")
    assert done["status"] == "COMPLETED" and len(done["result"]["receipts"]) == 1
    assert done["counters"]["tool_http_attempts"] == 1
    written = asyncio.Event()

    async def committed_then_wait(*args):
        await original(*args)
        written.set()
        await asyncio.Event().wait()

    runtime.mcp.call = committed_then_wait
    run = await runtime.start("alice", "thread", str(uuid4()), "Tối đa 4 triệu")
    await asyncio.wait_for(written.wait(), 5)
    stopped = await runtime.cancel("alice", run)
    assert len(stopped["result"]["receipts"]) == 1 and stopped["status"] == "CANCELLED"
    assert "Đã lưu" in stopped["result"]["text"]
    events = [json.loads(s.split("data: ", 1)[1]) async for s in runtime.stream(run)]
    assert [e["type"] for e in events][-2:] == ["profile.updated", "run.cancelled"]


@pytest.mark.parametrize("write", [False, True])
async def test_late_model_completion_cannot_trigger_search_after_deadline(runtime, write):
    from app.chat import fixture_patch
    from app.db import ResearchJob, Run
    from app.elicitation import Envelope, UserDirective

    class LateModel:
        async def invoke(self, turn, memory):
            if write:
                patch = fixture_patch(turn.message.text, turn.profile, turn.state)
                assert patch
                await turn.tool("update_preferences", patch)
            # Simulate the deadline elapsing before the final lock, without
            # racing the recovery loop or sleeping inside the event loop.
            with runtime.sessions.begin() as db:
                db.get(Run, turn.run_id).deadline = 1
            return Envelope(
                reply_text="Đang tìm.",
                user_directive=UserDirective(kind="HANDOFF", evidence_text=turn.message.text),
                handoff_requested=True,
            )

    runtime.model = LateModel()
    request = str(uuid4())
    text = "Tối đa 4 triệu" if write else "Tìm nhà cho tôi"
    first, events = await turn(runtime, text, request)
    assert first["status"] == "FAILED" and first["result"]["error"] == "DEADLINE"
    assert not first["result"]["handoff_requested"]
    assert len(first["result"]["receipts"]) == int(write)
    assert events[-1]["type"] == "run.failed"
    assert sum(e["type"] == "profile.updated" for e in events) == int(write)
    replay, repeated = await turn(runtime, text, request)
    assert replay == first and repeated == events
    with runtime.sessions() as db:
        assert db.scalar(select(ResearchJob)) is None
        snap = db.get(Snapshot, first["result"]["profile_snapshot_ref"])
        assert snap.document["versions"]["current_search"] == int(write)


async def test_stale_run_reconciles_on_restart(runtime):
    import time

    from app.chat import initial_counters
    from app.db import Run

    run_id = str(uuid4())
    with runtime.sessions.begin() as db:
        db.add(
            Run(
                id=run_id,
                thread_id="thread",
                request_id=str(uuid4()),
                owner_id="alice",
                fingerprint="fixture",
                status="RUNNING",
                deadline=time.time() - 1,
                counters=initial_counters("fixture"),
            )
        )
        db.flush()
        db.add(Message(thread_id="thread", run_id=run_id, role="user", text="Xin chào"))
    async with asyncio.timeout(2):
        while (await runtime.status("alice", run_id))["status"] == "RUNNING":
            await asyncio.sleep(0.05)
    status = await runtime.status("alice", run_id)
    assert status["status"] == "FAILED" and status["result"]["error"] == "DEADLINE"


async def test_cannot_rebase_relative_write_after_conflict(runtime):
    from app.chat import BudgetExceeded
    from app.domain import Mutation
    from app.elicitation import Envelope

    first, _ = await turn(runtime, "Tầm 3 triệu")

    class Rebase:
        async def invoke(self, current, memory):
            def patch(base, version):
                return {
                    "scope": "CURRENT_SEARCH",
                    "expected_versions": {"persistent": 0, "current_search": version},
                    "operations": [
                        {
                            "op": "SET",
                            "field": "budget.target",
                            "expected_base": base,
                            "relative_delta": 500000,
                            "evidence_text": "Tăng thêm 500 nghìn",
                        }
                    ],
                }

            mutation = Mutation.model_validate(
                {
                    "operation_id": str(uuid4()),
                    "scope": "CURRENT_SEARCH",
                    "expected_versions": first["result"]["versions"],
                    "operations": [{"op": "SET", "field": "budget.target", "value": 4000000}],
                }
            )
            runtime.preferences.update("alice", "search", mutation)
            stale = await current.tool("update_preferences", patch(3000000, 1))
            assert stale["status"] == "VERSION_CONFLICT"
            with pytest.raises(BudgetExceeded):
                await current.tool("update_preferences", patch(4000000, 2))
            return Envelope(reply_text="Hồ sơ đã thay đổi.")

    runtime.model = Rebase()
    done, _ = await turn(runtime, "Tăng thêm 500 nghìn")
    assert done["result"]["receipts"] == []
    assert (
        runtime.preferences.read("alice", "search")["profile"]["items"]["budget.target"]["value"]
        == 4000000
    )


async def test_parent_budget_and_deadline_are_never_reset(runtime):
    import time

    deadline = time.time() + 1.8
    run_id = await runtime.start(
        "alice",
        "thread",
        str(uuid4()),
        "Xin chào",
        parent_deadline=deadline,
        parent_usage={"model_decisions": 3},
    )
    async for _ in runtime.stream(run_id):
        pass
    run = await runtime.status("alice", run_id)
    assert run["status"] == "FAILED" and run["counters"]["model_decisions"] == 3
    from app.db import Run

    with runtime.sessions() as db:
        assert db.get(Run, run_id).deadline <= deadline


@pytest.mark.parametrize("provider", ["openai", "gemini"])
@pytest.mark.parametrize("same_write", [False, True])
async def test_handoff_waits_for_all_write_outcomes(runtime, provider, same_write):
    from app.elicitation import Envelope, UserDirective
    from app.gemini_wire import GeminiReply

    source = "Đặt trần 3,4 triệu và muốn ban công, rồi tìm giúp mình."

    class UpdateThenHandoff:
        async def invoke(self, current, memory):
            versions = current.profile["versions"]
            budget = {
                "op": "SET",
                "field": "budget.max",
                "value": 3_400_000,
                "evidence_text": "Đặt trần 3,4 triệu",
            }
            balcony = {
                "op": "SET",
                "field": "amenities.balcony",
                "value": True,
                "evidence_text": "muốn ban công",
            }
            failed = await current.tool(
                "update_preferences",
                {
                    "scope": "CURRENT_SEARCH",
                    "expected_versions": {**versions, "current_search": 1},
                    "operations": [budget],
                },
            )
            assert failed["status"] == "VERSION_CONFLICT"
            saved = await current.tool(
                "update_preferences",
                {
                    "scope": "CURRENT_SEARCH",
                    "expected_versions": versions,
                    "operations": [budget if same_write else balcony],
                },
            )
            assert saved["status"] == "SUCCESS"
            if provider == "gemini":
                return GeminiReply(
                    reply_text="Mình đã nhận yêu cầu.",
                    search_decision="SEARCH_NOW",
                    listing_request_quote="tìm giúp mình",
                    search_evidence_segment=1,
                )
            return Envelope(
                reply_text="Mình đã nhận yêu cầu.",
                handoff_requested=True,
                user_directive=UserDirective(kind="HANDOFF", evidence_text=source),
            )

    runtime.model = UpdateThenHandoff()
    run, _ = await turn(runtime, source)
    assert run["status"] == "COMPLETED"
    assert run["result"]["handoff_requested"] is same_write
    assert ("research" in run["result"]) is same_write
    assert len(run["result"]["committed_operation_ids"]) == 1
    state = (await runtime.conversation("alice", "thread"))["state"]
    if same_write:
        assert state["stop_reason"] == "HANDOFF_REQUESTED"
    else:
        assert run["result"]["handoff_blocked_reason"] == "UNCONFIRMED_PROFILE_WRITE"
        assert state["stop_reason"] is None
        with pytest.raises(ChatError) as failure:
            runtime.coordinator_handoff(
                "alice", run["id"], expected_versions=run["result"]["versions"]
            )
        assert failure.value.code == "UNCONFIRMED_PROFILE_WRITE"


@pytest.mark.parametrize("scope", ["PERSISTENT", "CURRENT_SEARCH"])
async def test_coordinator_rejects_handoff_if_either_profile_version_advanced(runtime, scope):
    from app.domain import Mutation

    run, _ = await turn(runtime, "Tìm ngay")
    versions = run["result"]["versions"]
    saved = runtime.preferences.update(
        "alice",
        "search",
        Mutation.model_validate(
            {
                "scope": scope,
                "operation_id": str(uuid4()),
                "expected_versions": versions,
                "operations": [{"op": "SET", "field": "budget.max", "value": 4_170_000}],
            }
        ),
    )
    assert saved.status == "SUCCESS"
    with pytest.raises(ChatError) as failure:
        runtime.coordinator_handoff("alice", run["id"], expected_versions=versions)
    assert failure.value.code == "VERSION_CONFLICT"


@pytest.mark.parametrize(
    ("ops", "needs_scope"),
    [
        (
            [
                {"op": "SET", "field": "budget.max", "value": 4_250_000},
                {"op": "CLEAR", "field": "budget.cost_scope"},
            ],
            True,
        ),
        ([{"op": "CLEAR", "field": "budget.target"}], False),
    ],
)
async def test_handoff_budget_scope_follows_effective_state(runtime, ops, needs_scope):
    from app.domain import Mutation

    saved = runtime.preferences.update(
        "alice",
        "search",
        Mutation.model_validate(
            {
                "scope": "CURRENT_SEARCH",
                "expected_versions": {"persistent": 0, "current_search": 0},
                "operation_id": str(uuid4()),
                "operations": ops,
            }
        ),
    )
    assert saved.status == "SUCCESS"
    run, _ = await turn(runtime, "Tìm ngay")
    handoff = runtime.coordinator_handoff(
        "alice", run["id"], expected_versions=run["result"]["versions"]
    )
    assert ("budget.cost_scope" in handoff["unresolved_fields"]) is needs_scope


def test_recap_reports_both_field_and_note_from_confirmed_changes():
    from app.elicitation import recap

    receipts = [
        {"status": "SUCCESS", "committed_changes": [{"field": "floor_area.min"}]},
        {"status": "SUCCESS", "committed_changes": [{"field": "unresolved_notes"}]},
    ]
    text = recap(receipts)
    assert "diện tích" in text and "ghi chú" in text
    assert "ghi chú" not in recap(receipts[:1])


async def test_trial_binds_last_chat_job_and_never_commits_selection(runtime, monkeypatch):
    from app.db import ResearchJob
    from app.domain import Mutation
    from app.gemini_wire import GeminiReply

    monkeypatch.setenv("F02_DECISION_SUPPORT", "1")
    # A sealed receipt cannot be overwritten to stage the trial. Seed the cap and
    # let the actual worker publish its first report via a controlled source.
    update = runtime.preferences.update(
        "alice",
        "search",
        Mutation.model_validate(
            {
                "operation_id": str(uuid4()),
                "scope": "CURRENT_SEARCH",
                "expected_versions": {"persistent": 0, "current_search": 0},
                "operations": [
                    {"op": "SET", "field": "budget.max", "value": 3300000, "strength": "HARD"}
                ],
            }
        ),
    )
    assert update.status == "SUCCESS"

    async def discover(*args, **kwargs):
        return {
            "schema_version": 2,
            "sources": [{"name": "test", "status": "OK", "read": 1}],
            "leads": [],
            "decision": {
                "alternatives": [{"changes": {"budget.max": 3400000}, "units": 1, "offers": 0}]
            },
        }

    monkeypatch.setattr("app.chat_research.discover", discover)
    prior = None

    class Model:
        async def invoke(self, current, memory):
            text = current.message.text
            reply = GeminiReply(
                search_decision="REQUEST_LISTINGS_NOW",
                reply_text="",
                preference_patch=None,
                listing_request_quote=text,
                try_alternative=1 if prior else None,
            )
            if prior:
                with runtime.sessions() as db:
                    ref, options = runtime.research.latest_trials(
                        db, "alice", current.thread, current.profile
                    )
                assert ref == prior
                reply.authorize_trial(ref, options, text)
            return reply

    runtime.model = Model()
    original, _ = await turn(runtime, "Tìm giúp mình vài căn")
    prior = original["result"]["research_job_id"]
    for _ in range(50):
        with runtime.sessions() as db:
            if db.get(ResearchJob, prior).status == "COMPLETED":
                break
        await asyncio.sleep(0.1)
    with runtime.sessions.begin() as db:
        job = db.get(ResearchJob, prior)
        profile = runtime.research.profile(db, "alice", "search")
        assert job.execution["receipt"]["status"] == "COMPLETED"
    request = str(uuid4())
    text = "Thử cách đầu tiên lần này nhé"
    selected, _ = await turn(runtime, text, request)
    repeated, _ = await turn(runtime, text, request)
    assert selected["result"]["receipts"] == []
    assert selected["result"]["research_job_id"] == repeated["result"]["research_job_id"]
    with runtime.sessions() as db:
        trial = db.get(ResearchJob, selected["result"]["research_job_id"])
        assert trial.inputs["trial_changes"] == {"budget.max": 3400000}
        assert trial.versions == job.versions
        assert runtime.research.profile(db, "alice", "search") == profile


async def test_local_target_does_not_resolve_an_unscoped_inherited_ceiling(runtime):
    from app.domain import Mutation

    for scope, before, values in [
        ("PERSISTENT", 0, {"budget.max": 5100000}),
        ("CURRENT_SEARCH", 1, {"budget.target": 4200000, "budget.cost_scope": "RENT_ONLY"}),
    ]:
        result = runtime.preferences.update(
            "alice",
            "search",
            Mutation.model_validate(
                {
                    "operation_id": str(uuid4()),
                    "scope": scope,
                    "expected_versions": {"persistent": before, "current_search": 0},
                    "operations": [
                        {"op": "SET", "field": field, "value": value}
                        for field, value in values.items()
                    ],
                }
            ),
        )
        assert result.status == "SUCCESS"
    run, _ = await turn(runtime, "Tìm ngay")
    handoff = runtime.coordinator_handoff(
        "alice", run["id"], expected_versions=run["result"]["versions"]
    )
    assert "budget.cost_scope" in handoff["unresolved_fields"]


async def test_coordinator_persists_mcp_intent_and_reconciles_committed_result(runtime):
    from app.db import Run

    original = runtime.mcp.call
    pending = []

    async def lose_response(run_id, op_id, name, args, remaining):
        with runtime.sessions() as db:
            checkpoint = db.get(Run, run_id).execution
            assert checkpoint["next"] == "MCP"
            assert checkpoint["tool"] == name
            assert checkpoint["operation_id"] == op_id
            pending.append(op_id)
        await original(run_id, op_id, name, args, remaining)
        raise TimeoutError

    runtime.mcp.call = lose_response
    done, _ = await turn(runtime, "Tầm 3 triệu")
    assert len(pending) == 1
    with runtime.sessions() as db:
        row = db.get(Run, done["id"])
        assert row.execution["next"] == "CLOSED"
        assert row.execution["operations"] == pending == row.result["committed_operation_ids"]
        assert row.execution["versions"] == row.result["versions"]


async def test_coordinator_resumes_only_unclaimed_turn_once(runtime):
    import time

    from app.chat import initial_counters
    from app.db import Run

    key = str(uuid4())
    with runtime.sessions.begin() as db:
        db.add(
            Run(
                id=key,
                thread_id="thread",
                owner_id="alice",
                request_id=str(uuid4()),
                fingerprint="test",
                status="RUNNING",
                deadline=time.time() + 8,
                counters=initial_counters("fixture"),
                execution={"next": "F01"},
            )
        )
        db.flush()
        db.add(Message(thread_id="thread", run_id=key, role="user", text="Tầm 3 triệu"))
    async with asyncio.timeout(4):
        while (await runtime.status("alice", key))["status"] == "RUNNING":
            await asyncio.sleep(0.1)
    result = await runtime.status("alice", key)
    assert result["status"] == "COMPLETED"
    assert len(result["result"]["receipts"]) == 1
    await runtime.execute(key)
    assert (await runtime.status("alice", key)) == result


async def test_queued_chat_keeps_recoverable_checkpoint_until_capacity(runtime):
    from app.db import Run

    runtime.capacity = asyncio.Semaphore(0)
    run_id = await runtime.start("alice", "thread", str(uuid4()), "Tối đa 4 triệu")
    await asyncio.sleep(0)
    task = runtime.tasks[run_id]
    with runtime.sessions() as db:
        assert db.get(Run, run_id).execution["next"] == "F01"
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    runtime.capacity.release()
    async with asyncio.timeout(4):
        async for _ in runtime.stream(run_id):
            pass
    run = await runtime.status("alice", run_id)
    assert run["status"] == "COMPLETED"
    assert len(run["result"]["receipts"]) == 1


@pytest.mark.parametrize(
    "transition", ["missing_live_client", "live_to_fixture", "fixture_to_live"]
)
async def test_recovery_never_switches_mode_or_writes_fixture_for_live(runtime, transition):
    from dataclasses import replace

    from app.db import Run

    runtime.capacity = asyncio.Semaphore(0)
    if transition != "fixture_to_live":
        runtime.settings = replace(runtime.settings, model_mode="live")
    key = await runtime.start("alice", "thread", str(uuid4()), "Tối đa 4 triệu")
    await asyncio.sleep(0)
    runtime.settings = replace(
        runtime.settings, model_mode="fixture" if transition == "live_to_fixture" else "live"
    )
    runtime.capacity.release()
    async with asyncio.timeout(4):
        async for _ in runtime.stream(key):
            pass
    with runtime.sessions() as db:
        row = db.get(Run, key)
        assert row.status == "FAILED" and row.result["error"] == "MODEL_UNAVAILABLE"
        assert not row.result["receipts"] and row.counters["logical_tool_calls"] == 0
        assert not row.result["handoff_requested"]
    assert runtime.preferences.read("alice", "search")["versions"] == {
        "persistent": 0,
        "current_search": 0,
    }


async def test_recovery_resumes_polling_after_transient_db_disconnect(runtime, monkeypatch, caplog):
    from sqlalchemy.exc import OperationalError

    opened = asyncio.Event()
    attempts = 0
    original = runtime.sessions

    def disconnected():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OperationalError("sensitive_query", {}, OSError("temporary"))
        opened.set()
        return original()

    monkeypatch.setattr(runtime, "sessions", disconnected)
    # Use the existing lifespan poller. A failed cycle must not kill future recovery.
    async with asyncio.timeout(3):
        await opened.wait()
    assert attempts >= 2 and "sensitive_query" not in caplog.text
