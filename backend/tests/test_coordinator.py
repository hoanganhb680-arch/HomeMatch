"""M1a: one durable research effect across UI and model-driven requests."""

import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_api import create_conversation
from test_research_a2a import rpc, send, snapshot_for
from test_research_jobs import VERSIONS, create_job

from app.db import ResearchJob, Snapshot
from app.research_runtime import JobResearchHooks, ResearchStopped

pytest_plugins = ["test_api"]


@pytest.mark.parametrize("chat_first", [True, False])
def test_chat_form_share_one_effect_in_either_order(clients, monkeypatch, chat_first):
    alice, _, _ = clients
    flow = create_conversation(alice, "Root")
    search = flow["search_id"]
    key = str(uuid4())

    async def discover(*args, **kwargs):
        return {"sources": [{"name": "fixture", "status": "OK", "read": 1}], "leads": []}

    monkeypatch.setattr("app.chat_research.discover", discover)
    with TestClient(alice.app) as client:
        client.cookies.update(alice.cookies)
        if not chat_first:
            initial = create_job(client, search, request_id=key).json()
            assert (
                client.post("/v1/research/jobs/" + initial["id"] + "/cancel").json()["status"]
                == "CANCELLED"
            )
        path = "/v1/conversations/" + flow["id"]
        response = client.post(
            path + "/messages:stream", json={"request_id": key, "content": "Tìm ngay cho tôi"}
        )
        assert response.status_code == 200
        run = client.get(path + "/runs/by-request/" + key).json()
        result = client.get("/v1/runs/" + run["run_id"]).json()["result"]
        task = create_job(client, search, request_id=key).json()
        assert result["research_job_id"] == task["id"]
        if not chat_first:
            assert initial["id"] == task["id"]
        replay = rpc(client, "SendMessage", send(result["profile_snapshot_ref"], run["run_id"]))
        assert replay["result"]["task"]["id"] == task["id"]
        again = send(result["profile_snapshot_ref"])
        again["message"]["parts"][0]["data"]["operation_id"] = key
        assert rpc(client, "SendMessage", again)["result"]["task"]["id"] == task["id"]
        if not chat_first:
            assert task["status"] == "CANCELLED"
            assert "đã hủy" in result["text"].lower()
        assert create_job(client, search, request_id=key, area="Ba Đình").status_code == 409
        with client.app.state.sessions() as db:
            assert db.scalar(select(func.count()).select_from(ResearchJob)) == 1
        assert create_job(client, search).json()["id"] != task["id"]


def test_distinct_messages_share_operation_but_cannot_rebind(clients):
    alice, bob, _ = clients
    search, snapshot = snapshot_for(alice)
    root = str(uuid4())
    params = send(snapshot)
    params["message"]["parts"][0]["data"]["operation_id"] = root
    assert rpc(bob, "SendMessage", params)["error"]["code"] == -32001
    first = rpc(alice, "SendMessage", params)["result"]["task"]
    params["message"]["messageId"] = str(uuid4())
    assert rpc(alice, "SendMessage", params)["result"]["task"] == first
    assert create_job(alice, search, request_id=root).json()["id"] == first["id"]
    params["message"]["parts"][0]["data"]["operation_id"] = str(uuid4())
    assert rpc(alice, "SendMessage", params)["error"]["code"] == -32602
    assert len(alice.get("/v1/research/jobs", params={"search_id": search}).json()["jobs"]) == 1


def test_form_refresh_and_replay_route_through_one_acceptance(clients, monkeypatch):
    alice, _, _ = clients
    runtime = alice.app.state.chat
    search = create_conversation(alice, "Route")["search_id"]
    calls = []
    accept = runtime.research_a2a.accept

    def observe(db, owner, params, **trusted):
        calls.append(params.message.contextId)
        return accept(db, owner, params, **trusted)

    monkeypatch.setattr(runtime.research_a2a, "accept", observe)
    key = str(uuid4())
    first = create_job(alice, search, request_id=key).json()
    assert create_job(alice, search, request_id=key).json()["id"] == first["id"]
    path = "/v1/research/jobs/" + first["id"] + "/refresh"
    body = {"request_id": str(uuid4()), "expected_versions": VERSIONS}
    refresh = alice.post(path, json=body).json()
    assert alice.post(path, json=body).json() == refresh
    assert first["id"] != refresh["id"]
    assert calls == [search, search]
    with alice.app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Snapshot)) == 2


def test_reclaimed_budget_and_completion_cannot_be_rewritten(clients):
    alice, _, _ = clients
    search = create_conversation(alice, "Budget")["search_id"]
    service = alice.app.state.chat.research
    task = create_job(alice, search).json()["id"]
    first = service.claim(task)
    hooks = JobResearchHooks(service, task, "an", first[2])
    action = {"kind": "detail", "url": "https://example.org/item", "operation": "GET"}
    token = hooks.reserve(action)
    assert hooks.reserve_model("read", "offer-a")
    with service.sessions.begin() as db:
        row = db.get(ResearchJob, task)
        row.lease_until = time.time() - 1
        deadline = row.deadline
    second = service.claim(task)
    assert second[3] == first[3]
    new = JobResearchHooks(service, task, "an", second[2])
    with pytest.raises(ResearchStopped):
        new.complete({**action, "status": 200}, token)
    with pytest.raises(ResearchStopped):
        new.complete_model({"task": "read", "key": "offer-a", "status": "OK"}, {"fake": True})
    assert new.reserve_model("read", "offer-a") is False
    token2 = new.reserve(action)
    new.complete({**action, "status": 200}, token2)
    with pytest.raises(ResearchStopped):
        new.complete({**action, "status": 503}, token2)
    service.get("an", task, cancel=True)
    with service.sessions() as db:
        row = db.get(ResearchJob, task)
        assert row.deadline == deadline and row.attempts == 2
        assert row.execution["next"] == "CLOSED"
        assert row.execution["receipt"]["status"] == "CANCELLED"
        assert row.execution["spent"] == {"discovery": 0, "detail": 2, "model": 1}
        assert row.execution["interrupted"] == 2


def test_snapshot_content_is_bound_even_when_versions_match(clients):
    alice, _, _ = clients
    search = create_conversation(alice, "Snapshot")["search_id"]
    task = create_job(alice, search).json()["id"]
    service = alice.app.state.chat.research
    with service.sessions.begin() as db:
        snapshot = db.get(Snapshot, db.get(ResearchJob, task).snapshot_id)
        snapshot.document = dict(
            snapshot.document,
            profile={"items": {"location.area": {"state": "KNOWN", "value": "other"}}},
        )
    assert service.claim(task) is None
    assert service.get("an", task)["status"] == "FAILED"


def test_reconcile_by_request_checks_account_and_search(clients):
    alice, bob, _ = clients
    search = create_conversation(alice, "Pending")["search_id"]
    other = create_conversation(alice, "Other")["search_id"]
    key = str(uuid4())
    path = "/v1/research/jobs/by-request/" + key
    assert alice.get(path, params={"search_id": search}).status_code == 404
    receipt = create_job(alice, search, request_id=key).json()
    assert alice.get(path, params={"search_id": search}).json() == receipt
    assert bob.get(path, params={"search_id": search}).status_code == 404
    assert alice.get(path, params={"search_id": other}).status_code == 404


@pytest.mark.parametrize("abandon", [False, True])
async def test_shared_source_only_stops_when_last_waiter_leaves(abandon):
    import asyncio

    import httpx

    from app.research_reads import PublisherReads

    started, release, stopped = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def send_request(request):
        started.set()
        try:
            await release.wait()
            return httpx.Response(200, text="one")
        finally:
            stopped.set()

    async with httpx.AsyncClient(transport=httpx.MockTransport(send_request)) as client:
        reads = PublisherReads(client, discovery_budget=1, detail_budget=1)
        first = asyncio.create_task(reads.get("https://example.org/"))
        await asyncio.wait_for(started.wait(), 2)
        other = asyncio.create_task(reads.get("https://example.org/"))
        await asyncio.sleep(0)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert not stopped.is_set()
        if abandon:
            other.cancel()
            with pytest.raises(asyncio.CancelledError):
                await other
            await asyncio.wait_for(stopped.wait(), 1)
        else:
            release.set()
            assert (await other).text == "one"
        assert len(reads.actions) == 1


@pytest.mark.parametrize(
    "path",
    [
        ["F02"],
        ["F01", "SNAPSHOT", "F02", "F01"],
        ["SNAPSHOT", "F02", "F02"],
        ["UNKNOWN", "SNAPSHOT", "F02"],
    ],
)
def test_invalid_persisted_path_is_never_dispatched(clients, path):
    alice, _, _ = clients
    search = create_conversation(alice, "Bad dependency")["search_id"]
    task = create_job(alice, search).json()["id"]
    service = alice.app.state.chat.research
    with service.sessions.begin() as db:
        job = db.get(ResearchJob, task)
        job.execution = dict(job.execution, path=path)
    assert service.claim(task) is None
    assert service.get("an", task)["status"] == "FAILED"


def test_chat_cannot_bypass_full_queue_or_claim_dispatch(clients, monkeypatch):
    import asyncio

    alice, _, _ = clients
    flow = create_conversation(alice, "Capacity")

    async def busy(*args, **kwargs):
        await asyncio.Event().wait()

    monkeypatch.setattr("app.chat_research.discover", busy)
    for _ in range(4):
        assert create_job(alice, flow["search_id"]).status_code == 202
    assert create_job(alice, flow["search_id"]).status_code == 429
    with TestClient(alice.app) as chat:
        chat.cookies.update(alice.cookies)
        key = str(uuid4())
        path = "/v1/conversations/" + flow["id"]
        chat.post(
            path + "/messages:stream", json={"request_id": key, "content": "Tìm ngay cho tôi"}
        )
        result = chat.get(path + "/runs/by-request/" + key).json()["result"]
        assert result["handoff_blocked_reason"] == "QUEUE_FULL"
        assert not result["handoff_requested"] and "research_job_id" not in result
        assert (
            len(
                chat.get("/v1/research/jobs", params={"search_id": flow["search_id"]}).json()[
                    "jobs"
                ]
            )
            == 4
        )


def test_pre_upgrade_trial_replay_is_bound_to_the_original_option(clients):
    from app.preferences import fingerprint

    alice, _, _ = clients
    search = create_conversation(alice, "Upgrade")["search_id"]
    source = create_job(alice, search).json()
    key = str(uuid4())
    task = create_job(alice, search, request_id=key).json()
    with alice.app.state.sessions.begin() as db:
        row = db.get(ResearchJob, task["id"])
        row.execution = {}
        row.origin = "TRIAL"
        row.inputs = {"trial_changes": {"budget.max": 4100000}}
        row.fingerprint = fingerprint([search, "TRIAL", None, VERSIONS, (source["id"], 0)])
    path = "/v1/research/jobs/" + source["id"] + "/alternatives/"
    body = {"request_id": key, "expected_versions": VERSIONS}
    assert alice.post(path + "0/try", json=body).json()["id"] == task["id"]
    assert alice.post(path + "1/try", json=body).status_code == 409


@pytest.mark.parametrize("channel", ["FORM", "A2A", "CANCEL"])
def test_overdue_replay_reconciles_before_returning(clients, channel):
    alice, _, _ = clients
    search, snapshot = snapshot_for(alice)
    key = str(uuid4())
    params = send(snapshot, key)
    tid = rpc(alice, "SendMessage", params)["result"]["task"]["id"]
    with alice.app.state.sessions.begin() as db:
        db.get(ResearchJob, tid).deadline = time.time() - 1
    if channel == "FORM":
        assert create_job(alice, search, request_id=key).json()["status"] == "FAILED"
    elif channel == "A2A":
        task = rpc(alice, "SendMessage", params)["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_FAILED"
    else:
        assert "error" in rpc(alice, "CancelTask", {"id": tid})
    with alice.app.state.sessions() as db:
        job = db.get(ResearchJob, tid)
        assert job.status == "FAILED" and job.execution["next"] == "CLOSED"


def test_replayed_legacy_delivery_cannot_be_redirected(clients):
    alice, _, _ = clients
    _, snapshot = snapshot_for(alice)
    root = str(uuid4())
    tid = rpc(alice, "SendMessage", send(snapshot, root))["result"]["task"]["id"]
    with alice.app.state.sessions.begin() as db:
        from app.db import ResearchBinding

        db.delete(db.get(ResearchBinding, ("an", root)))
        db.get(ResearchJob, tid).execution = {}
    params = send(snapshot)
    params["message"]["parts"][0]["data"]["operation_id"] = root
    assert rpc(alice, "SendMessage", params)["result"]["task"]["id"] == tid
    params["message"]["parts"][0]["data"]["operation_id"] = str(uuid4())
    assert rpc(alice, "SendMessage", params)["error"]["code"] == -32602
    with alice.app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(ResearchJob)) == 1


def test_replay_checks_snapshot_content_even_when_reference_is_unchanged(clients):
    alice, _, _ = clients
    _, snapshot = snapshot_for(alice)
    params = send(snapshot)
    tid = rpc(alice, "SendMessage", params)["result"]["task"]["id"]
    with alice.app.state.sessions.begin() as db:
        snap = db.get(Snapshot, snapshot)
        snap.document = dict(
            snap.document, profile={"items": {"location.area": {"value": "other"}}}
        )
    assert "error" in rpc(alice, "SendMessage", params)
    assert alice.app.state.chat.research.claim(tid) is None
