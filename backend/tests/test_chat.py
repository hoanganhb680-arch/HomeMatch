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
async def runtime(tmp_path):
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
    app = ChatRuntime(sessions, PreferenceService(sessions), Memory(), Settings(database_url=url))
    ready, stop = asyncio.Event(), asyncio.Event()

    async def serve():
        async with app.lifespan():
            ready.set()
            await stop.wait()

    task = asyncio.create_task(serve())
    await asyncio.wait_for(ready.wait(), 5)
    yield app
    stop.set()
    await task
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
