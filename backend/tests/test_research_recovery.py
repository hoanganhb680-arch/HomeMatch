import time

import httpx
import pytest
from sqlalchemy.orm import Session
from test_api import create_conversation, patch_profile
from test_research_jobs import create_job

from app.db import ResearchJob
from app.research_reads import PublisherReads

pytest_plugins = ["test_api"]


def test_cost_survives_crash_and_old_lease_cannot_publish(clients, monkeypatch):
    from app.research_runtime import JobResearchHooks, ResearchStopped

    monkeypatch.setenv("F02_RESEARCH_ENGINE", "round_robin")
    alice, bob, engine = clients
    service = alice.app.state.chat.research
    search = create_conversation(alice, "budget")["search_id"]
    job = create_job(alice, search).json()
    assert job["engine"] == "round_robin"
    claim = service.claim(job["id"])
    old = JobResearchHooks(service, job["id"], "an", claim[2])
    action = {"kind": "discovery", "url": "https://example.org/index", "operation": "GET"}
    for _ in range(8):
        token = old.reserve(action)
    old.complete({**action, "status": 429}, token)
    old.partial({"sources": [], "leads": [], "uncertain": []})
    path = "/v1/research/jobs/" + job["id"]
    visible = alice.get(path).json()
    assert visible["activity"] == {"attempted": 8, "completed": 1, "discovery": 8, "detail": 0}
    assert "partial" in visible and "report" not in visible and bob.get(path).status_code == 403
    with Session(engine) as db, db.begin():
        db.get(ResearchJob, job["id"]).lease_until = time.time() - 1
    monkeypatch.setenv("F02_RESEARCH_ENGINE", "adaptive")
    newer = service.claim(job["id"])
    current = JobResearchHooks(service, job["id"], "an", newer[2])
    assert newer[-2] == "round_robin"
    with pytest.raises(ResearchStopped):
        old.partial({"leads": ["late"]})
    with pytest.raises(httpx.RequestError, match="budget"):
        current.reserve(action)
    current.reserve({**action, "kind": "detail"})
    patch_profile(
        alice,
        search,
        0,
        0,
        "CURRENT_SEARCH",
        {"op": "SET", "field": "budget.max", "value": 7000000},
    )
    assert alice.get(path).json()["status"] == "STALE"
    assert "partial" not in alice.get(path).json()
    with pytest.raises(ResearchStopped):
        current.reserve(action)


@pytest.mark.parametrize("schedule", ["baseline", "round_robin", "adaptive"])
def test_crashed_worker_publishes_saved_partial_at_read_deadline(clients, monkeypatch, schedule):
    from app.research_runtime import JobResearchHooks

    monkeypatch.setenv("F02_RESEARCH_ENGINE", schedule)
    alice, _, engine = clients
    service = alice.app.state.chat.research
    search = create_conversation(alice, "deadline")["search_id"]
    job_id = create_job(alice, search).json()["id"]
    claim = service.claim(job_id)
    hooks = JobResearchHooks(service, job_id, "an", claim[2])
    hooks.partial(
        {"sources": [{"name": "source", "status": "OK", "read": 0}], "leads": [], "uncertain": []}
    )
    with Session(engine) as db, db.begin():
        job = db.get(ResearchJob, job_id)
        job.lease_until = time.time() - 1
        job.report = dict(job.report, read_until=time.time() - 1)
    assert service.claim(job_id) is None
    receipt = alice.get("/v1/research/jobs/" + job_id).json()
    assert receipt["status"] == "COMPLETED" and receipt["report"]["incomplete"]
    assert "observations" not in receipt["report"]


async def test_transport_reserves_before_wire_and_redacts_credentials():
    events = []

    class Hooks:
        def reserve(self, action):
            events.append(("reserve", dict(action)))
            return 9

        def complete(self, action, token):
            events.append(("complete", dict(action), token))

    async def send(request):
        assert events[-1][0] == "reserve"
        assert request.headers["authorization"] == "Bearer private"
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(send)) as http:
        reads = PublisherReads(http, discovery_budget=1, detail_budget=1, hooks=Hooks())
        for _ in range(2):
            await reads.request(
                "detail",
                "GET",
                "https://example.org/unit",
                headers={"Authorization": "Bearer private"},
                branch="units",
            )
        assert len(events) == 2 and events[-1][-1] == 9 and "private" not in str(events)


def test_model_budget_is_durable_and_uses_lease(clients, monkeypatch):
    from app.research_runtime import JobResearchHooks, ResearchStopped

    monkeypatch.setenv("F02_RESEARCH_ENGINE", "verified")
    alice, _, engine = clients
    service = alice.app.state.chat.research
    search = create_conversation(alice, "research model budget")["search_id"]
    job = create_job(alice, search).json()
    token = service.claim(job["id"])[2]
    hooks = JobResearchHooks(service, job["id"], "an", token)
    assert hooks.reserve_model("read", "first")
    assert not hooks.reserve_model("read", "first")
    assert hooks.reserve_model("plan", "new")
    assert hooks.reserve_model("read", "last")
    new_hooks = JobResearchHooks(service, job["id"], "an", token)
    assert not new_hooks.reserve_model("plan", "over")
    with Session(engine) as db:
        assert len(db.get(ResearchJob, job["id"]).report["model_actions"]) == 3
    with pytest.raises(ResearchStopped):
        JobResearchHooks(service, job["id"], "an", "stale").reserve_model("read", "other")
