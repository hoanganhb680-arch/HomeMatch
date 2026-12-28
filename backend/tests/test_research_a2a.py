from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_api import create_conversation

from app.db import ResearchJob, Snapshot

pytest_plugins = ["test_api"]

URL = "/v1/a2a/research"
VERSIONS = {"persistent": 0, "current_search": 0}


def rpc(client, method, params, *, version="1.0"):
    response = client.post(
        URL,
        headers={"A2A-Version": version},
        json={"jsonrpc": "2.0", "id": 42, "method": method, "params": params},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["id"] == 42 and result["jsonrpc"] == "2.0"
    return result


def send(snapshot, message_id=None):
    return {
        "message": {
            "messageId": message_id or str(uuid4()),
            "role": "ROLE_USER",
            "parts": [
                {
                    "mediaType": "application/json",
                    "data": {
                        "profile_snapshot_ref": snapshot,
                        "versions": VERSIONS,
                    },
                }
            ],
        },
        "configuration": {"returnImmediately": True},
    }


def snapshot_for(client):
    search = create_conversation(client, "Fixture research")["search_id"]
    with client.app.state.sessions.begin() as db:
        profile = client.app.state.chat.research.profile(db, "an", search)
        snapshot = Snapshot(owner_id="an", search_id=search, document=profile)
        db.add(snapshot)
        db.flush()
        return search, snapshot.id


def test_agent_card_auth_and_wire_errors(clients):
    alice, _, _ = clients
    with TestClient(alice.app, raise_server_exceptions=False) as anonymous:
        card = anonymous.get("/.well-known/agent-card.json")
        assert card.status_code == 200
        assert card.json()["supportedInterfaces"] == [
            {
                "url": alice.app.state.chat.settings.auth_origin.rstrip("/") + "/api" + URL,
                "protocolBinding": "JSONRPC",
                "protocolVersion": "1.0",
            }
        ]
        assert anonymous.post(URL, json={}).status_code == 401
    assert rpc(alice, "GetTask", {}, version="0.3")["error"]["code"] == -32009
    assert rpc(alice, "FakeMethod", {})["error"]["code"] == -32601
    assert rpc(alice, "GetTask", {})["error"]["code"] == -32602
    assert rpc(alice, "CreateTaskPushNotificationConfig", {})["error"]["code"] == -32003


def test_task_replay_ownership_cancel_and_real_job(clients):
    alice, bob, _ = clients
    search, snapshot = snapshot_for(alice)
    params = send(snapshot)
    assert rpc(bob, "SendMessage", params)["error"]["code"] == -32001
    task = rpc(alice, "SendMessage", params)["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_SUBMITTED" and task["contextId"] == search
    assert rpc(alice, "SendMessage", params)["result"]["task"] == task
    _, other_snapshot = snapshot_for(alice)
    collision = send(other_snapshot, params["message"]["messageId"])
    assert rpc(alice, "SendMessage", collision)["error"]["code"] == -32602
    args = {"id": task["id"]}
    assert rpc(bob, "GetTask", args)["error"]["code"] == -32001
    assert rpc(bob, "CancelTask", args)["error"]["code"] == -32001
    assert rpc(alice, "GetTask", args)["result"] == task
    assert rpc(alice, "CancelTask", args)["result"]["status"]["state"] == "TASK_STATE_CANCELED"
    assert rpc(alice, "CancelTask", args)["error"]["code"] == -32002
    assert alice.get("/v1/research/jobs/" + task["id"]).json()["status"] == "CANCELLED"
    with alice.app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(ResearchJob)) == 1


def test_blocking_replay_observes_deadline_without_a_worker(clients):
    alice, _, _ = clients
    _, snapshot = snapshot_for(alice)
    params = send(snapshot)
    task_id = rpc(alice, "SendMessage", params)["result"]["task"]["id"]
    with alice.app.state.sessions.begin() as db:
        db.get(ResearchJob, task_id).deadline = 0
    params.pop("configuration")
    replay = rpc(alice, "SendMessage", params)["result"]["task"]
    assert replay["id"] == task_id and replay["status"]["state"] == "TASK_STATE_FAILED"


def test_p01_commits_same_task_replayed_by_a2a_and_worker_returns_artifact(clients, monkeypatch):
    alice, _, _ = clients
    conversation = create_conversation(alice, "Handoff")
    observed = []

    async def discover(ceiling, area, *, document, on_source, **options):
        observed.append(document)
        return {"sources": [{"name": "fixture", "status": "OK", "read": 0}], "leads": []}

    monkeypatch.setattr("app.chat_research.discover", discover)
    with TestClient(alice.app) as chat:
        chat.cookies.update(alice.cookies)
        key = str(uuid4())
        response = chat.post(
            "/v1/conversations/" + conversation["id"] + "/messages:stream",
            json={"request_id": key, "content": "Tìm ngay cho tôi"},
        )
        assert response.status_code == 200
        run_id = chat.get(
            "/v1/conversations/" + conversation["id"] + "/runs/by-request/" + key
        ).json()["run_id"]
        result = chat.get("/v1/runs/" + run_id).json()["result"]
        args = send(result["profile_snapshot_ref"], run_id)
        args.pop("configuration")  # Blocking is the protocol default.
        task = rpc(chat, "SendMessage", args)["result"]["task"]
        assert task["id"] == run_id == result["research_job_id"]
        assert task["status"]["state"] == "TASK_STATE_COMPLETED"
        assert task["artifacts"][0]["parts"][0]["data"]["sources"][0]["name"] == "fixture"
        ref = {"id": run_id}
        assert rpc(chat, "CancelTask", ref)["error"]["code"] == -32002
        assert rpc(chat, "GetTask", ref)["result"] == task
        assert rpc(chat, "SendMessage", args)["result"]["task"] == task
        assert len(observed) == 1
        with alice.app.state.sessions() as db:
            assert db.scalar(select(func.count()).select_from(ResearchJob)) == 1
