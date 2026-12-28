import asyncio
import time
from datetime import UTC, datetime
from uuid import uuid4

from test_api import create_conversation, patch_profile

pytest_plugins = ["test_api"]

VERSIONS = {"current_search": 0, "persistent": 0}


def create_job(client, search, **values):
    data = {"request_id": str(uuid4()), "expected_versions": VERSIONS, **values}
    return client.post("/v1/research/jobs", params={"search_id": search}, json=data)


def test_job_replay_cancel_ownership_refresh_and_versions(clients):
    alice, bob, _ = clients
    search = create_conversation(alice, "Research")["search_id"]
    key = str(uuid4())
    created = create_job(alice, search, request_id=key, area="Ba Đình")
    assert created.status_code == 202, created.text
    job = created.json()
    path = "/v1/research/jobs/" + job["id"]
    assert create_job(alice, search, request_id=key, area="Ba Đình").json() == job
    assert create_job(alice, search, request_id=key, area="Tây Hồ").status_code == 409
    assert bob.get(path).status_code == bob.post(path + "/cancel").status_code == 403
    assert bob.get("/v1/research/jobs", params={"search_id": search}).status_code == 403
    assert alice.post(path + "/cancel").json()["status"] == "CANCELLED"
    assert alice.post(path + "/cancel").json()["status"] == "CANCELLED"
    assert create_job(alice, search, request_id=key, area="Ba Đình").json()["status"] == "CANCELLED"
    patch_profile(
        alice,
        search,
        0,
        0,
        "CURRENT_SEARCH",
        {"op": "SET", "field": "budget.max", "value": 3100000, "strength": "HARD"},
    )
    refresh = {"request_id": str(uuid4()), "expected_versions": VERSIONS}
    assert alice.post(path + "/refresh", json=refresh).status_code == 409
    refresh["expected_versions"] = {"current_search": 1, "persistent": 0}
    new = alice.post(path + "/refresh", json=refresh)
    assert new.status_code == 202 and new.json()["id"] != job["id"]
    assert alice.post(path + "/refresh", json=refresh).json() == new.json()
    assert [
        j["id"] for j in alice.get("/v1/research/jobs", params={"search_id": search}).json()["jobs"]
    ] == [new.json()["id"], job["id"]]


async def test_cancelling_inflight_worker_stops_source_and_keeps_terminal_state(
    clients, monkeypatch
):
    alice, _, _ = clients
    search = create_conversation(alice, "Cancel")["search_id"]
    job = create_job(alice, search)
    assert job.status_code == 202
    path = "/v1/research/jobs/" + job.json()["id"]
    started, stopped = asyncio.Event(), asyncio.Event()

    finished_source = {"name": "fixture", "status": "OK", "read": 3}

    async def blocked(*args, on_source, **kwargs):
        on_source(finished_source)
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr("app.chat_research.discover", blocked)
    worker = asyncio.create_task(alice.app.state.chat.research.process_one())
    await asyncio.wait_for(started.wait(), 2)
    partial = alice.get(path).json()
    assert partial["status"] == "READING" and partial["progress"] == [finished_source]
    assert "report" not in partial
    assert alice.post(path + "/cancel").json()["status"] == "CANCELLED"
    await asyncio.wait_for(worker, 3)
    assert stopped.is_set() and alice.get(path).json()["status"] == "CANCELLED"
    assert "report" not in alice.get(path).json()


async def test_expired_report_removed_from_storage_and_history(clients, monkeypatch):
    from sqlalchemy.orm import Session

    from app.db import ResearchJob

    alice, _, engine = clients
    search = create_conversation(alice, "Expire")["search_id"]
    job = create_job(alice, search).json()

    async def found(*args, **kwargs):
        return {
            "area": "",
            "leads": [],
            "checked_at": datetime.now(UTC),
            "sources": [{"name": "fixture", "status": "OK", "read": 1}],
        }

    monkeypatch.setattr("app.chat_research.discover", found)
    service = alice.app.state.chat.research
    assert await service.process_one()
    path = "/v1/research/jobs/" + job["id"]
    assert alice.get(path).json()["report"]["sources"][0]["name"] == "fixture"
    with Session(engine) as db, db.begin():
        db.get(ResearchJob, job["id"]).expires_at = time.time() - 1
    reopened = alice.get(path).json()
    assert reopened["status"] == "EXPIRED" and "report" not in reopened
    await service.process_one()
    with Session(engine) as db:
        assert db.get(ResearchJob, job["id"]).report == {}


async def test_research_dispatcher_reads_two_jobs_and_bounds_admission(clients, monkeypatch):
    alice, _, _ = clients
    search = create_conversation(alice, "Pool")["search_id"]
    jobs = [create_job(alice, search).json() for _ in range(3)]
    active = peak = 0
    both_started, release = asyncio.Event(), asyncio.Event()

    async def read(ceiling, area, *, document, on_source, **options):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        if active == 2:
            both_started.set()
        try:
            await release.wait()
            return {
                "checked_at": datetime.now(UTC),
                "sources": [{"name": "fixture", "read": 0, "status": "OK"}],
                "leads": [],
            }
        finally:
            active -= 1

    monkeypatch.setattr("app.chat_research.discover", read)
    service = alice.app.state.chat.research
    dispatcher = asyncio.create_task(service.serve())
    try:
        await asyncio.wait_for(both_started.wait(), 4)
        assert await service.process_one() is False
        release.set()
        async with asyncio.timeout(4):
            while not all(service.get("an", job["id"])["status"] == "COMPLETED" for job in jobs):
                await asyncio.sleep(0.05)
        assert peak == 2
    finally:
        release.set()
        dispatcher.cancel()
        await asyncio.gather(dispatcher, return_exceptions=True)


async def test_reassess_bound_observations_does_not_republish_or_run_again(clients, monkeypatch):
    from app.db import ResearchJob
    from app.listing_evidence import Lead

    alice, bob, _ = clients
    search = create_conversation(alice, "Observation")["search_id"]
    service = alice.app.state.chat.research
    job = create_job(alice, search).json()
    path = "/v1/research/jobs/" + job["id"]
    calls = []

    async def found(*args, **kwargs):
        calls.append(True)
        lead = Lead(
            title="Unit",
            source="eno.vn",
            publication_id="a",
            price_quote="4 triệu/tháng",
            rent_vnd=4_000_000,
            url="https://eno.vn/listings/a",
            observed_at=datetime.now(UTC),
            evidence="MONTHLY_MENTION",
            detail_price_quote="4 triệu/tháng",
            match_group="MATCHES_LISTING",
        )
        return {
            "schema_version": 2,
            "leads": [lead],
            "sources": [{"status": "OK", "name": "eno.vn", "read": 1}],
        }

    monkeypatch.setattr("app.chat_research.discover", found)
    assert await service.process_one(job["id"])
    patch_profile(
        alice,
        search,
        0,
        0,
        "CURRENT_SEARCH",
        {"op": "SET", "field": "budget.max", "value": 3_700_000, "strength": "HARD"},
        {"op": "SET", "field": "budget.cost_scope", "value": "RENT_ONLY"},
    )
    payload = {"expected_versions": {"persistent": 0, "current_search": 1}}
    route = path + "/reassess"
    old = alice.get(path).json()
    assert old["status"] == "STALE" and "report" not in old
    assert bob.post(route, json=payload).status_code == 403
    assert alice.post(route, json={"expected_versions": VERSIONS}).status_code == 409
    result = alice.post(route, json=payload)
    assert result.status_code == 200, result.text
    review = result.json()
    assert review["versions"] == payload["expected_versions"]
    assert review["source_versions"] == VERSIONS and review["source_job_id"] == job["id"]
    assert review["assessments"][0]["match_group"] == "EXCLUDED"
    assert review["expires_at"] <= old["expires_at"] and "leads" not in review
    assert alice.get(path).json() == old
    assert len(service.history("an", search)["jobs"]) == len(calls) == 1
    with service.sessions.begin() as db:
        row = db.get(ResearchJob, job["id"])
        original = row.report
        row.report = {**original, "schema_version": 1}
    assert alice.post(route, json=payload).status_code == 409
    with service.sessions.begin() as db:
        row = db.get(ResearchJob, job["id"])
        row.report, row.expires_at = original, time.time() - 1
    assert alice.post(route, json=payload).status_code == 409


async def test_dispatch_skips_obsolete_queue_head_without_processing_an_unrelated_target(
    clients, monkeypatch
):
    from app.db import ResearchJob

    alice, bob, _ = clients
    worker = alice.app.state.chat.research
    search = create_conversation(alice, "Previous")["search_id"]
    old = create_job(alice, search).json()["id"]
    next_search = create_conversation(bob, "Next")["search_id"]
    fresh = create_job(bob, next_search).json()["id"]
    with worker.sessions.begin() as db:
        db.get(ResearchJob, old).deadline = time.time() - 1
    calls = []

    async def read(*args, hooks, **kwargs):
        calls.append((hooks.owner, hooks.job_id))
        return {"sources": [{"name": "source", "status": "OK", "read": 0}], "leads": []}

    monkeypatch.setattr("app.chat_research.discover", read)
    assert await worker.process_one(str(uuid4())) is False
    assert not calls
    assert await worker.process_one()
    assert calls == [("binh", fresh)]
    assert worker.get("an", old)["status"] == "FAILED"
    assert worker.get("binh", fresh)["status"] == "COMPLETED"


def test_reassessment_fails_closed_on_missing_origin_or_expired_evidence():
    from types import SimpleNamespace

    from app.preferences import blank, fingerprint
    from app.research_reassessment import evidence_version, reassess

    owner = "account"
    snapshot = SimpleNamespace(
        owner_id=owner, search_id="s", document={"profile": blank(), "versions": VERSIONS}
    )
    latest = {"profile": blank(), "versions": {**VERSIONS, "persistent": 1}}
    expired = datetime.fromtimestamp(time.time() - 120, UTC)
    row = {
        "title": "Unit",
        "source": "eno.vn",
        "publication_id": "unit",
        "price_quote": "3 million VND/month",
        "rent_vnd": 3000000,
        "url": "https://eno.vn/listings/abc",
        "observed_at": datetime.now(UTC),
    }
    report = {
        "schema_version": 2,
        "evidence_policy": evidence_version(),
        "input_digest": fingerprint(blank()),
        "leads": [row],
    }
    job = SimpleNamespace(
        id="job",
        owner_id=owner,
        search_id="s",
        versions=VERSIONS,
        status="COMPLETED",
        origin="CHAT",
        inputs={},
        report=report,
        expires_at=time.time() + 90,
    )

    result = reassess(job, snapshot, latest, 60)
    assert result["same_inputs"] and result["versions"] == latest["versions"]
    assert result["expires_at"] < job.expires_at
    for override in [
        {"input_digest": "other"},
        {"evidence_policy": None},
        {"leads": [row, row]},
        {"leads": [{**row, "observed_at": expired}]},
        {"leads": [{**row, "publication_id": None}]},
        {"leads": [{**row, "url": "https://example.org"}]},
        {"leads": [{**row, "source": "private"}]},
        {"leads": [{}]},
    ]:
        job.report = {**report, **override}
        assert reassess(job, snapshot, latest, 60) is None
    job.report = report
    snapshot.owner_id = "other"
    assert reassess(job, snapshot, latest, 60) is None


async def test_trial_uses_only_authorized_scenario_and_replays_once(clients, monkeypatch):
    from test_decision_support import unit

    from app.research_matching import assess_leads
    from app.research_options import diagnose

    monkeypatch.setenv("F02_DECISION_SUPPORT", "1")
    alice, bob, _ = clients
    search = create_conversation(alice, "trial")["search_id"]
    service = alice.app.state.chat.research
    observed = []

    async def found(ceiling, area, *, document, **kwargs):
        observed.append(ceiling)
        checked = assess_leads([unit()], document, area)
        report = {
            "schema_version": 2,
            "summary": {"matched": int(ceiling >= 3500000)},
            "leads": [],
            "sources": [{"name": "inventory", "status": "OK", "read": 1}],
        }
        report["decision"] = diagnose(checked, report, document, area, [])
        return report

    monkeypatch.setattr("app.chat_research.discover", found)
    original = create_job(alice, search, max_rent_vnd=3000000).json()
    assert await service.process_one(original["id"])
    path = f"/v1/research/jobs/{original['id']}/alternatives/0/try"
    body = {"request_id": str(uuid4()), "expected_versions": VERSIONS}
    assert bob.post(path, json=body).status_code == 403
    assert alice.post(path.replace("/0/", "/-1/"), json=body).status_code == 409
    trial = alice.post(path, json=body)
    assert trial.status_code == 202, trial.text
    assert trial.json()["origin"] == "TRIAL"
    assert trial.json()["id"] == alice.post(path, json=body).json()["id"]
    assert await service.process_one(trial.json()["id"])
    assert observed == [3000000, 3500000]
    assert alice.get("/v1/research/jobs/" + original["id"]).json()["versions"] == VERSIONS
    patch_profile(
        alice,
        search,
        0,
        0,
        "CURRENT_SEARCH",
        {"op": "SET", "field": "budget.max", "value": 3100000, "strength": "HARD"},
    )
    assert alice.post(path, json={**body, "request_id": str(uuid4())}).status_code == 409

    # A refresh means returning to the saved profile, never reusing a one-off override.
    refreshed = alice.post(
        f"/v1/research/jobs/{trial.json()['id']}/refresh",
        json={"request_id": str(uuid4()), "expected_versions": dict(VERSIONS, current_search=1)},
    )
    assert refreshed.status_code == 202, refreshed.text
    assert refreshed.json()["inputs"] == {}
    assert await service.process_one(refreshed.json()["id"])
    assert observed[-1] == 3100000


def test_worker_does_not_mix_readers_after_reclaim(clients, monkeypatch):
    from app.db import ResearchJob

    monkeypatch.setenv("F02_DECISION_SUPPORT", "1")
    alice, _, _ = clients
    worker = alice.app.state.chat.research
    search = create_conversation(alice, "interruption")["search_id"]
    job = create_job(alice, search).json()["id"]
    assert worker.claim(job)
    with worker.sessions.begin() as db:
        row = db.get(ResearchJob, job)
        row.lease_until = time.time() - 1
        row.report = {
            **row.report,
            "publisher_actions": [{"kind": "discovery", "status": "STARTED"}],
            "partial": {"leads": [{"title": "obsolete"}], "sources": [{"status": "OK", "read": 1}]},
        }
    monkeypatch.setenv("F02_DECISION_SUPPORT", "0")
    assert worker.claim(job) is None
    with worker.sessions.begin() as db:
        row = db.get(ResearchJob, job)
        assert row.status == "FAILED" and row.attempts == 1
        assert row.report["activity"]["attempted"] == 1 and "obsolete" not in str(row.report)


def test_waking_after_retention_never_renews_a_partial_result(clients):
    from app.chat_research import REPORT_TTL
    from app.db import ResearchJob

    alice, _, _ = clients
    worker = alice.app.state.chat.research
    search = create_conversation(alice, "late wake")["search_id"]
    job_id = create_job(alice, search).json()["id"]
    assert worker.claim(job_id)
    with worker.sessions.begin() as db:
        job = db.get(ResearchJob, job_id)
        job.created_at = time.time() - REPORT_TTL - 60
        job.deadline = job.created_at + 30
        job.report = dict(
            job.report,
            partial={"sources": [{"status": "OK", "read": 1}], "leads": [{"title": "old"}]},
        )
    assert worker.get("an", job_id)["status"] == "EXPIRED"
    with worker.sessions() as db:
        assert not db.get(ResearchJob, job_id).report


def test_interrupted_reads_are_charged_but_never_shown_as_finished(clients):
    from app.chat_research import REPORT_TTL
    from app.db import ResearchJob

    alice, _, _ = clients
    worker = alice.app.state.chat.research
    search = create_conversation(alice, "deadline")["search_id"]
    job_id = create_job(alice, search).json()["id"]
    assert worker.claim(job_id)
    with worker.sessions.begin() as db:
        job = db.get(ResearchJob, job_id)
        job.created_at = time.time() - 150
        job.deadline = time.time() - 1
        job.report = dict(
            job.report,
            publisher_actions=[{"kind": "detail", "status": "STARTED"}],
            model_actions=[{"task": "local_offer_state", "status": "STARTED", "key": "x"}],
            partial={"sources": [{"status": "OK", "read": 1}]},
        )
    assert worker.get("an", job_id)["status"] == "COMPLETED"
    with worker.sessions() as db:
        job = db.get(ResearchJob, job_id)
        assert job.report["incomplete"] and job.expires_at <= job.created_at + REPORT_TTL
        for name in ("model_actions", "publisher_actions"):
            assert [a["status"] for a in job.report[name]] == ["INTERRUPTED"]
        assert job.report["activity"]["attempted"] == 1
        assert job.report["activity"]["completed"] == 0


def test_region_options_dont_guess_or_create_work(clients):
    alice, _, _ = clients
    search = create_conversation(alice, "Region")["search_id"]
    path = "/v1/localities/regions"
    regions = alice.post(path, json={"area": "Tây Hồ"}).json()["regions"]
    assert "Hà Nội" in regions and len(regions) > 1 and regions == sorted(set(regions))
    assert alice.post(path, json={"area": "Tây Hồ, Hà Nội"}).json() == {"regions": []}
    assert alice.post(path, json={"area": "x" * 161}).status_code == 422
    assert not alice.get("/v1/research/jobs", params={"search_id": search}).json()["jobs"]
