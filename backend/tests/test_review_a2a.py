"""M0 protocol black-box probes against Decision-7, without the production database."""

import asyncio
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from statistics import quantiles
from threading import Barrier, Event
from time import perf_counter
from uuid import uuid4

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from test_research_a2a import URL, rpc, send, snapshot_for

from app.auth import COOKIE_NAME, seed
from app.db import Base, Receipt, ResearchJob, Revision
from app.main import create_app
from app.settings import Settings

pytest_plugins = ["test_api"]


@pytest.fixture
async def interrupted_connection(clients):
    """Hold the response before the first byte, until the real TCP client disconnects."""
    alice, _, _ = clients
    ready, disconnected = asyncio.Event(), asyncio.Event()

    async def drop_first_response(scope, receive, send_event):
        async def intercept(event):
            if event["type"] == "http.response.start" and not ready.is_set():
                assert event["status"] == 200
                ready.set()
                while (await receive())["type"] != "http.disconnect":
                    pass
                disconnected.set()
            await send_event(event)

        await alice.app(scope, receive, intercept)

    config = uvicorn.Config(
        drop_first_response, lifespan="off", access_log=False, log_config=None, ws="none"
    )
    server = uvicorn.Server(config)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if serving.done():
                        await serving
                        pytest.fail("Loopback server stopped before startup")
                    await asyncio.sleep(0.01)
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{port}",
                cookies={COOKIE_NAME: alice.cookies[COOKIE_NAME]},
                headers={"A2A-Version": "1.0"},
                trust_env=False,
            ) as client:
                yield client, ready, disconnected
        finally:
            server.should_exit = True
            await asyncio.wait_for(serving, timeout=5)


@pytest.mark.parametrize("resource", ["profile", "task"])
async def test_disconnect_after_commit_then_replay(clients, interrupted_connection, resource):
    alice, bob, _ = clients
    search, snapshot = snapshot_for(alice)
    operation = str(uuid4())
    if resource == "task":
        params = send(snapshot, operation)
        method, path = "POST", URL
        body = {"id": 1, "jsonrpc": "2.0", "method": "SendMessage", "params": params}
    else:
        method, path = "PATCH", f"/v1/preferences?search_id={search}"
        body = {
            "operation_id": operation,
            "expected_versions": {"persistent": 0, "current_search": 0},
            "scope": "CURRENT_SEARCH",
            "operations": [{"op": "SET", "field": "floor_area.min", "value": 32}],
        }

    client, ready, disconnected = interrupted_connection
    first = asyncio.create_task(client.request(method, path, json=body))
    try:
        await asyncio.wait_for(ready.wait(), timeout=5)
        with alice.app.state.sessions() as db:
            if resource == "task":
                query = select(ResearchJob.id).where(ResearchJob.snapshot_id == snapshot)
                task_id = db.scalars(query).one()
            else:
                query = select(Revision.id).where(Revision.operation_id == operation)
                revision = db.scalars(query).one()
                receipt = db.get(Receipt, ("an", operation)).result
    finally:
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
    await asyncio.wait_for(disconnected.wait(), timeout=5)
    if resource == "task":
        body["id"] = 2
    reply = await client.request(method, path, json=body)
    assert reply.status_code == 200
    result = reply.json()
    with alice.app.state.sessions() as db:
        if resource == "task":
            assert result["id"] == 2
            assert result["result"]["task"]["id"] == db.scalars(query).one() == task_id
            assert rpc(bob, "GetTask", {"id": task_id})["error"]["code"] == -32001
        else:
            assert db.scalars(query).one() == revision
            assert result["operation_id"] == operation
            assert (
                result["versions"] == receipt["versions"] == {"current_search": 1, "persistent": 0}
            )
            assert not db.scalar(select(func.count()).select_from(ResearchJob))


@pytest.mark.parametrize(
    "method,expected",
    [
        ("ListTasks", -32004),
        # HomeMatch 2.0 (Task 10 / E13) implements SubscribeToTask & SendStreamingMessage:
        # empty params {} fail schema validation (-32602) cleanly without creating any jobs.
        ("SubscribeToTask", -32602),
        ("SendStreamingMessage", -32602),
        ("CreateTaskPushNotificationConfig", -32003),
    ],
)
def test_unsupported_without_effects(clients, method, expected):
    alice, _, _ = clients
    assert rpc(alice, method, {})["error"]["code"] == expected
    with alice.app.state.sessions() as db:
        assert not db.scalar(select(func.count()).select_from(ResearchJob))


def test_unsupported_input_and_mismatched_context(clients):
    alice, _, _ = clients
    _, snapshot = snapshot_for(alice)
    for changes in (
        {"contextId": str(uuid4())},
        {"messageId": "external-id"},
        {"taskId": str(uuid4())},
    ):
        params = send(snapshot)
        params["message"].update(changes)
        assert rpc(alice, "SendMessage", params)["error"]["code"] == -32602
    params = send(snapshot)
    params["configuration"]["acceptedOutputModes"] = ["image/png"]
    assert rpc(alice, "SendMessage", params)["error"]["code"] == -32005
    with alice.app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(ResearchJob)) == 0


async def test_lost_cancellation_response_reconciles_without_resurrection(
    clients, interrupted_connection
):
    alice, _, _ = clients
    _, snapshot = snapshot_for(alice)
    params = send(snapshot)
    task = rpc(alice, "SendMessage", params)["result"]["task"]
    ref = {"id": task["id"]}
    client, ready, disconnected = interrupted_connection
    body = {"id": 1, "jsonrpc": "2.0", "method": "CancelTask", "params": ref}
    request = asyncio.create_task(client.post(URL, json=body))
    try:
        await asyncio.wait_for(ready.wait(), timeout=5)
        terminal = rpc(alice, "GetTask", ref)["result"]
        assert terminal["status"]["state"] == "TASK_STATE_CANCELED"
    finally:
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            await request
    await asyncio.wait_for(disconnected.wait(), timeout=5)
    assert rpc(alice, "CancelTask", ref)["error"]["code"] == -32002
    assert rpc(alice, "SendMessage", params)["result"]["task"] == terminal
    assert rpc(alice, "GetTask", ref)["result"] == terminal


@pytest.mark.postgres
@pytest.mark.parametrize("edit_profile", [False, True])
def test_concurrent_wire_replay_and_cancel(edit_profile, monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("dedicated PostgreSQL required")
    assert url.startswith("postgresql") and url.endswith("/homematch_test")
    app = create_app(Settings(database_url=url, model_mode="fixture", secure_cookie=False))
    sessions = app.state.sessions
    engine = sessions.kw["bind"]
    Base.metadata.create_all(engine)
    seed(sessions, "test-password")
    client = TestClient(app)
    try:
        assert client.post(
            "/v1/auth/login", json={"account": "an", "password": "test-password"}
        ).is_success
        search, snap = snapshot_for(client)
        params = send(snap)

        def request(i):
            started = perf_counter()
            with_id = {"id": i, "jsonrpc": "2.0", "method": "SendMessage", "params": params}
            reply = client.post(URL, headers={"A2A-Version": "1.0"}, json=with_id).json()
            assert reply["id"] == i
            return reply["result"]["task"]["id"], (perf_counter() - started) * 1000

        statements = []
        locks = []

        @event.listens_for(engine, "before_cursor_execute")
        def start_sql(_conn, _cursor, statement, _params, ctx, _many):
            ctx.probe_start = perf_counter()

        @event.listens_for(engine, "after_cursor_execute")
        def record_sql(_conn, _cursor, statement, _params, ctx, _many):
            statements.append(ctx.probe_start)
            if "FOR UPDATE" in statement:
                locks.append((perf_counter() - ctx.probe_start) * 1000)

        with ThreadPoolExecutor(max_workers=5) as pool:
            samples = list(pool.map(request, range(10)))
        ids = {v for v, _ in samples}
        assert len(ids) == 1
        task = ids.pop()
        with sessions() as db:
            assert (
                db.scalar(
                    select(func.count())
                    .select_from(ResearchJob)
                    .where(ResearchJob.snapshot_id == snap)
                )
                == 1
            )
        statements.clear()
        locks.clear()
        blocking = {"message": params["message"]}
        # Observe one real poll per caller, after the DB session has been released.
        research = app.state.chat.research
        poll = research.waiting
        online = Event()
        readers = 5
        first_polls = Barrier(readers + 1, action=online.set, timeout=5)

        def observe_poll(owner, job_id):
            active = poll(owner, job_id)
            if not online.is_set():
                assert active and job_id == task
                first_polls.wait()
            return active

        monkeypatch.setattr(research, "waiting", observe_poll)
        with ThreadPoolExecutor(max_workers=10) as pool:
            waiting = [pool.submit(rpc, client, "SendMessage", blocking) for _ in range(readers)]
            first_polls.wait()
            assert all(not f.done() for f in waiting)
            if edit_profile:
                edit = client.patch(
                    f"/v1/preferences?search_id={search}",
                    json={
                        "operation_id": str(uuid4()),
                        "expected_versions": {"persistent": 0, "current_search": 0},
                        "scope": "CURRENT_SEARCH",
                        "operations": [{"op": "SET", "field": "floor_area.min", "value": 32}],
                    },
                )
                assert edit.status_code == 200
                assert edit.json()["versions"] == {"persistent": 0, "current_search": 1}
            futures = [
                pool.submit(rpc, client, method, {"id": task})
                for method in ["GetTask", "CancelTask", "GetTask", "CancelTask", "GetTask"]
            ]
            responses = [f.result() for f in futures]
            replies = [f.result(timeout=5) for f in waiting]
            if edit_profile:
                assert all(r["error"]["code"] == -32001 for r in replies + responses)
                with sessions() as db:
                    assert db.get(ResearchJob, task).status == "STALE"
            else:
                assert all(
                    r["result"]["task"]["status"]["state"] == "TASK_STATE_CANCELED" for r in replies
                )
        print(
            "wait + cancel: SQL",
            len(statements),
            "FOR UPDATE",
            len(locks),
            "p95 SQL lock statement ms",
            round(quantiles(locks, n=20, method="inclusive")[-1], 2) if len(locks) > 1 else None,
        )
        if not edit_profile:
            assert sum("result" in responses[i] for i in (1, 3)) == 1
            assert (
                rpc(client, "GetTask", {"id": task})["result"]["status"]["state"]
                == "TASK_STATE_CANCELED"
            )
            assert request(11)[0] == task
        print(
            "Replay p95 ms",
            round(quantiles([ms for _, ms in samples], n=20, method="inclusive")[-1]),
        )
    finally:
        client.close()
        engine.dispose()
