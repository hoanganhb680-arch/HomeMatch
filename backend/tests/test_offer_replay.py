"""A lease can be lost between a publisher read and verification, or after verification."""

import time
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.orm import Session
from test_api import create_conversation
from test_offer_integrity import apartment
from test_research_jobs import create_job

from app.db import ResearchJob
from app.research_helprent import LISTINGS, SOURCE
from app.research_plan import form_search_document
from app.research_reads import PublisherReads
from app.research_runtime import JobResearchHooks
from app.research_scheduler import Action, Search

pytest_plugins = ["test_api", "test_postgres"]
RENT = "Unit S1 rent 3,400,000 VND monthly"
BODY = RENT + ". Do not store this entire document."


class Cut(Exception):
    pass


class Only(Search):
    def seed(self):
        self.enqueue(Action("helprent", "hr", "city", SOURCE))


def serve(req):
    card = apartment("s", 3400000)
    if str(req.url).partition("?")[0] == LISTINGS:
        return httpx.Response(200, json={"results": [card]})
    return httpx.Response(200, json=dict(card, title="Unit S1", description=BODY))


async def local(task, data, schema):
    if task == "local_offers":
        return {
            "offers": [
                {
                    "unit": "Unit S1",
                    "state": "OPEN",
                    "exception": None,
                    "monthly_vnd": 3400000,
                    "period": "monthly",
                    "rent_quote": RENT,
                }
            ],
            "coverage": "",
            "charges": "UNKNOWN",
            "per_unit": None,
            "per_person": None,
        }, {}
    assert task == "local_statement"
    return {
        "mode": "FIXED",
        "unit": "Unit S1",
        "rent_quote": RENT,
        "amount_vnd": 3400000,
        "months": 1,
        "fees": [],
        "coverage": "",
    }, {}


@pytest.mark.parametrize(
    "storage", ["sqlite", pytest.param("postgres", marks=pytest.mark.postgres)]
)
@pytest.mark.parametrize("after", ["pending", "inventory", "statement", "resolved"])
async def test_replay_keeps_evidence_and_remaining_budget(request, monkeypatch, after, storage):
    monkeypatch.setenv("F02_RESEARCH_ENGINE", "normalized")
    if storage == "postgres":
        from app.chat_research import ChatResearch

        prefs, sessions, owner, _, sid = request.getfixturevalue("live_store")
        svc = ChatResearch(sessions, prefs)
        engine = sessions.kw["bind"]
        jid = svc.submit(
            owner,
            str(uuid4()),
            {"current_search": 0, "persistent": 0},
            search_id=sid,
            inputs={"max_rent_vnd": 4000000},
        )["id"]
    else:
        alice, _, engine = request.getfixturevalue("clients")
        svc = alice.app.state.chat.research
        sid = create_conversation(alice, "recover")["search_id"]
        jid = create_job(alice, sid, max_rent_vnd=4000000).json()["id"]
    doc = form_search_document({"items": {}}, max_rent_vnd=4000000)

    async def run(interrupt):
        _, owner, lease, *_ = svc.claim(jid)
        hooks = JobResearchHooks(svc, jid, owner, lease)
        s = Only(4000000, "", doc, "normalized", hooks, None)
        s.model.local = local
        if interrupt:
            save = hooks.partial

            complete = hooks.complete_model

            def cut_model(event, *args, **kwargs):
                complete(event, *args, **kwargs)
                if {"local_offers": "inventory", "local_statement": "statement"}.get(
                    event["task"]
                ) == after:
                    raise Cut()

            hooks.complete_model = cut_model

            def partial(report):
                save(report)
                if ("resolved" if report["summary"]["matched"] else "pending") == after:
                    raise Cut()

            hooks.partial = partial
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            return await s.run(
                PublisherReads(client, discovery_budget=4, detail_budget=4, hooks=hooks), None
            )

    with pytest.raises(Cut):
        await run(True)
    with Session(engine) as db, db.begin():
        job = db.get(ResearchJob, jid)
        assert BODY not in str(job.report)
        job.lease_until = time.time() - 1
    result = await run(False)
    assert result["summary"]["matched"] == 1
    assert result["scheduler"]["steps"][0]["replay"]
    with Session(engine) as db, db.begin():
        finished = db.get(ResearchJob, jid)
        journal = finished.report
        svc.finish(finished, "COMPLETED", journal, time.time() + 30)
        assert len(journal["model_actions"]) == 2
        assert len(journal["publisher_actions"]) == (2 if after == "resolved" else 4)
        assert BODY not in str(journal)


def test_interrupted_job_preserves_model_cost(clients):
    alice, _, engine = clients
    svc = alice.app.state.chat.research
    sid = create_conversation(alice, "cut")["search_id"]
    jid = create_job(alice, sid, max_rent_vnd=4000000).json()["id"]
    _, owner, lease, *_ = svc.claim(jid)
    hooks = JobResearchHooks(svc, jid, owner, lease)
    assert hooks.reserve_model("local_offers", "probe")
    with Session(engine) as db, db.begin():
        job = db.get(ResearchJob, jid)
        svc.finish_interrupted(job, reason="DEADLINE")
        assert job.report["model_actions"][0]["key"] == "probe"


@pytest.mark.parametrize("schedule,expected", [(None, 1), ("schedule", 0)])
async def test_only_adaptive_scheduler_replans_with_newly_verified_evidence(schedule, expected):
    seen = []

    class Watch(Only):
        async def replan(self, report, remaining):
            seen.append(report["summary"]["matched"])
            await super().replan(report, remaining)

    doc = form_search_document({"items": {}}, max_rent_vnd=4000000)
    s = Watch(4000000, "", doc, "normalized", None, schedule)
    s.model.local = local
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
        report = await s.run(PublisherReads(client, discovery_budget=1, detail_budget=1), None)
    assert seen == [expected]
    assert report["summary"]["matched"] == 1
    assert len(report["model_actions"]) == 2
    assert len(report["publisher_actions"]) == 2


async def test_residual_call_checks_unread_high_ranked_offers_without_making_a_match():
    from test_evidence_engine import lead

    from app.research_queue import EvidenceQueue

    doc = form_search_document({"items": {}}, max_rent_vnd=4000000)
    s = Search(4000000, "", doc, "normalized", None, None)
    q = EvidenceQueue()
    calls = []

    async def reader(task, data, schema):
        calls.append(task)
        if task == "local_screen":
            return {
                i: {"kind": "NON_RESIDENTIAL", "quote": "industrial premises"}
                if "industrial premises" in t
                else {"kind": "UNIT", "quote": "Flat"}
                for i, t in data.items()
            }, {}
        return {
            "offers": [],
            "charges": "UNKNOWN",
            "coverage": "",
            "per_unit": None,
            "per_person": None,
        }, {}

    s.model.local = reader
    for i, extra in enumerate(
        [".", ". Near park.", ". Solely for industrial premises and equipment."]
    ):
        row = lead(url=f"https://trohanoi.com/ha-noi/area/unit.{i}")
        s.rows[row.key] = row
        assert q.offer(row, "Flat 3.5 million monthly" + extra, None)
        # The first two actions complete separately. Only one call remains for the last batch.
        if i < 2:
            await q.resolve(s, s.model)
    await q.resolve(s, s.model)
    assert calls == ["local_offers", "local_offers", "local_screen"]
    assert s.rows[row.key].review_reason == "NON_RESIDENTIAL"
    assert s.snapshot()[0]["summary"]["matched"] == 0
