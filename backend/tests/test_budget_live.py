"""Opt-in two-turn smoke on isolated PostgreSQL. At most four Gemini HTTP attempts."""

import asyncio
import json
import os
import sys
from uuid import uuid4

import httpx
import pytest
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy import select
from sqlalchemy.engine import make_url
from test_chat import Memory
from test_mixed_holdout import CappedTransport

from app.chat import ChatRuntime
from app.chat_model import LiveAgent
from app.db import (
    Account,
    Base,
    ResearchJob,
    Search,
    Snapshot,
    Thread,
    build_engine,
    make_session_factory,
)
from app.preferences import PreferenceService
from app.settings import Settings


@pytest.mark.live
def test_cost_scope_handoff_live():
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=factory) as runner:
        runner.run(cost_scope_handoff())


async def cost_scope_handoff():
    if os.getenv("F01_LIVE_COST") != "1":
        pytest.skip("explicit opt-in required")
    url = make_url(os.environ["TEST_DATABASE_URL"])
    assert url.database == "homematch_test" and url.get_backend_name() == "postgresql"
    settings = Settings(database_url=os.environ["TEST_DATABASE_URL"], model_provider="gemini")
    engine = build_engine(settings.database_url)
    sessions = make_session_factory(engine)
    owner, search, thread = (str(uuid4()) for _ in range(3))
    transport = CappedTransport(httpx.AsyncHTTPTransport(retries=0), request_cap=4)
    service = PreferenceService(sessions)
    runtime = ChatRuntime(sessions, service, Memory(), settings)
    try:
        Base.metadata.create_all(engine)
        with sessions.begin() as db:
            db.add(Account(id=owner, password_hash="synthetic"))
            db.flush()
            db.add(Search(id=search, owner_id=owner))
            db.flush()
            db.add(Thread(id=thread, owner_id=owner, search_id=search))
        dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
        async with runtime.mcp.lifespan(), AsyncPostgresSaver.from_conn_string(dsn) as saver:
            await saver.setup()
            agent = LiveAgent(
                settings, saver, api_key=os.environ["GEMINI_API_KEY"], gemini_transport=transport
            )
            runtime.model = agent
            try:
                for i, (text, scope, amount, basis) in enumerate(
                    [
                        (
                            "Lưu mặc định cho mọi lần sau: tổng chi mỗi tháng kể cả điện nước và mọi phí tối đa 5,6 triệu. Chưa tìm nhé.",
                            "PERSISTENT",
                            5600000,
                            "TOTAL_COST",
                        ),
                        (
                            "Riêng lần này mình cần ở Hà Đông, tiền thuê phòng chưa tính các phí tối đa 4,3 triệu. Tìm ngay với thông tin này.",
                            "CURRENT_SEARCH",
                            4300000,
                            "RENT_ONLY",
                        ),
                    ]
                ):
                    transport.limit = 2 * (i + 1)
                    request_id = str(uuid4())
                    run_id = await runtime.start(
                        owner, thread, request_id, text, parent_usage={"model_transport_retries": 1}
                    )
                    events = [
                        json.loads(s.split("data: ", 1)[1]) async for s in runtime.stream(run_id)
                    ]
                    run = await runtime.status(owner, run_id)
                    assert await runtime.start(owner, thread, request_id, text) == run_id
                    assert not run["counters"]["fallback"]
                    receipts = run["result"]["receipts"]
                    assert [
                        e["receipt"] for e in events if e["type"] == "profile.updated"
                    ] == receipts
                    changes = {
                        (c["scope"], c["field"]): c["new"]["value"]
                        for r in receipts
                        for c in r["committed_changes"]
                    }
                    assert changes.get((scope, "budget.max")) == amount
                    assert changes.get((scope, "budget.cost_scope")) == basis
                    effective = service.read(owner, search)
                    assert effective["versions"] == {"current_search": i, "persistent": 1}
                    assert effective["profile"]["items"]["budget.cost_scope"]["value"] == basis
                    with sessions() as db:
                        jobs = list(
                            db.scalars(select(ResearchJob).where(ResearchJob.owner_id == owner))
                        )
                        assert len(jobs) == i
                        if i:
                            assert jobs[0].id == run["result"]["research_job_id"]
                            assert db.get(Snapshot, jobs[0].snapshot_id).document == effective
                            assert (
                                service.read(owner, search, "PERSISTENT")["profile"]["items"][
                                    "budget.cost_scope"
                                ]["value"]
                                == "TOTAL_COST"
                            )
            finally:
                await agent.model.aclose()
                # The smoke covers handoff only. Never leave a synthetic job
                # for the next test or an unrelated publisher worker to claim.
                with sessions() as db:
                    pending = list(
                        db.scalars(
                            select(ResearchJob.id).where(
                                ResearchJob.owner_id == owner,
                                ResearchJob.status.in_(["QUEUED", "READING"]),
                            )
                        )
                    )
                for job_id in pending:
                    runtime.research.get(owner, job_id, cancel=True)
    finally:
        print("HTTP attempts", [req["http_status"] for req in transport.requests])
        engine.dispose()
