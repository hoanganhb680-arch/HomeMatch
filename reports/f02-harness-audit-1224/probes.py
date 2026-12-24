"""Diagnostic counterexamples, not acceptance tests. No external HTTP or model."""

import asyncio
import json
import os
import time

import httpx
from app.db import ResearchJob
from app.research_intelligence import ResearchModel
from app.research_local import Loopback
from app.research_normalize import Review, Statement, bind_statement
from app.research_plan import form_search_document
from app.research_reads import PublisherReads
from app.research_runtime import JobResearchHooks
from app.research_scheduler import Action, Search
from sqlalchemy.orm import Session
from test_api import create_conversation
from test_evidence_engine import lead
from test_research_jobs import create_job

pytest_plugins = ["test_api"]
PRICE = 3500000
DOC = form_search_document({"items": {}}, max_rent_vnd=4000000)
PORT = os.getenv("HM_AUDIT_LOCAL")
LIVE = Loopback(int(PORT)) if PORT else None
AD = (
    "Cho thuê trọn căn hộ giá 3,5 triệu đồng/tháng."
    if LIVE
    else "Flat 3.5 million monthly."
)
SOURCE = "HelpRent Da Nang"


def display(label, data):
    print(label, json.dumps(data, ensure_ascii=False))


def reply(task, data, schema):
    if task == "local_terms":
        return {
            "choice": 1,
            "rent": "EXACT_UNIT",
            "dwelling": "Flat",
            "period": "monthly",
            "fees": [],
            "completeness": "",
        }, {}
    if task == "local_check":
        return {
            "choice": 1,
            "whole_month": True,
            "base_rent_vnd": PRICE,
            "complete": False,
            "extra_per_unit_vnd": None,
            "extra_per_person_vnd": None,
        }, {}
    raise AssertionError(task)


class OneSource(Search):
    def seed(self):
        self.enqueue(Action("helprent", "offer", "city", SOURCE))


def transport(req):
    record = {
        "slug": "sample",
        "type": "apartment",
        "city": "Da Nang",
        "district": "Gamma",
        "city_slug": "danang",
        "price_month": PRICE,
        "term": "long",
        "currency": "VND",
        "url": "https://helprentdanang.com/danang/rentals/apartment/sample/",
    }
    if req.url.path.endswith("/listings/"):
        return httpx.Response(200, json={"results": [record]})
    assert req.url.path.endswith("/sample/")
    return httpx.Response(
        200, json=record | {"title": "Flat", "description": AD, "area_sqm": 30}
    )


class Interrupt(Exception):
    pass


def test_recovery(clients, monkeypatch):
    monkeypatch.setenv("F02_RESEARCH_ENGINE", "normalized")
    alice, _, engine = clients
    service = alice.app.state.chat.research

    async def execute(claim, interrupt=False):
        job_id, owner, lease, _, _, _, mode, _ = claim
        hooks = JobResearchHooks(service, job_id, owner, lease)
        search = OneSource(4000000, "", DOC, mode, hooks, None)

        async def local(*args):
            return reply(*args)

        search.model.local = LIVE or local
        if interrupt:
            save = hooks.partial

            def cut(report):
                save(report)
                raise Interrupt()

            hooks.partial = cut
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(transport)
        ) as client:
            reads = PublisherReads(
                client, discovery_budget=5, detail_budget=6, hooks=hooks
            )
            report = await search.run(reads, None)
        return {
            "matched": report["summary"]["matched"],
            "wire": len(reads.actions),
            "model": len(search.model.events),
            "audit": report["audit"]["reader_outcomes"],
            "replayed": search.steps[0]["replay"],
            "credit": search.steps[0]["resolved_hard"],
        }

    def create():
        sid = create_conversation(alice, "resume")["search_id"]
        return create_job(alice, sid, max_rent_vnd=4000000).json()["id"]

    first = create()
    uninterrupted = asyncio.run(execute(service.claim(first)))
    alice.post(f"/v1/research/jobs/{first}/cancel")
    other = create()
    try:
        asyncio.run(execute(service.claim(other), True))
    except Interrupt:
        pass
    with Session(engine) as db, db.begin():
        job = db.get(ResearchJob, other)
        assert job.report["observations"] and not job.report.get("model_actions")
        job.lease_until = time.time() - 1
    replay = asyncio.run(execute(service.claim(other)))
    display("checkpoint", {"uninterrupted": uninterrupted, "resume": replay})
    assert replay["replayed"]
    if not LIVE:
        assert uninterrupted["matched"] == 1


def test_evidence_without_scope():
    body = "Flat. Deposit 10,500,000 VND. Monthly rent to be agreed."
    extract = Statement(
        mode="FIXED",
        unit="Flat",
        rent_quote=body,
        amount_vnd=10500000,
        months=3,
        fees=[],
        coverage="",
    )
    audit = Review(
        basis="UNIT",
        billing="STEADY",
        charges="UNKNOWN",
        monthly_peak_vnd=PRICE,
        extra_per_unit_vnd=None,
        extra_per_person_vnd=None,
    )
    result, reason = bind_statement(lead(), body, extract, audit)
    display(
        "false_period_stub", {"classification": reason, "evidence": result.evidence}
    )
    if LIVE:
        reader = ResearchModel(None, local=LIVE)
        rows = asyncio.run(reader.normalize(lead(), body))
        display(
            "deposit_local",
            {
                "evidence": [r.evidence for r in rows],
                "status": list(reader.outcomes.values()),
            },
        )


def test_measurement_scope():
    doc = form_search_document({"items": {}}, max_rent_vnd=4000000)
    doc["items"]["floor_area.min"] = {"state": "KNOWN", "strength": "HARD", "value": 25}

    async def run(text):
        search = Search(4000000, "", doc, "normalized", None, None)

        async def local(*args):
            return reply(*args)

        search.model.local = LIVE or local
        row = lead(floor_area_m2=30)
        search.rows[row.key] = (await search.read_document(row, text))[0]
        result = search.snapshot()[0]
        return {
            "reason": search.rows[row.key].review_reason,
            "matched": result["summary"]["matched"],
            "calls": len(search.model.events),
        }

    display(
        "measurement",
        [
            asyncio.run(run(AD + tail))
            for tail in ("", " Balcony 7 m².", " Balcony 7 m². Kitchen 8 m².")
        ],
    )


def test_budget_priority():
    async def run(reserve_next=False):
        search = Search(4000000, "", DOC, "normalized", None, None)
        from app.research_queue import EvidenceQueue

        queue = EvidenceQueue()

        async def local(task, data, schema):
            if task == "local_terms" and len(search.model.events) == 1:
                return {
                    "choice": 0,
                    "rent": "OTHER",
                    "dwelling": "",
                    "period": "",
                    "fees": [],
                    "completeness": "",
                }, {}
            if task == "local_statement":
                return {
                    "mode": "UNCLEAR",
                    "unit": "",
                    "rent_quote": "",
                    "amount_vnd": 0,
                    "months": 0,
                    "fees": [],
                    "coverage": "",
                }, {}
            return reply(task, data, schema)

        search.model.local = LIVE or local
        bed = "Ở ghép 3,5 triệu/người." if LIVE else "bed 3.5 million."
        for id_, body in (("bed", bed), ("flat", AD)):
            row = lead(url=f"https://trohanoi.com/ha-noi/area/room.{id_}")
            search.rows[row.key] = row
            assert queue.offer(row, body, None)
        if reserve_next:
            original = search.model.normalize

            async def first_pass(row, body, *, detail_title=None):
                if not search.model.events:
                    return await search.model.read_terms(
                        row, body, detail_title=detail_title
                    )
                return await original(row, body, detail_title=detail_title)

            search.model.normalize = first_pass
        await queue.resolve(search, search.model)
        return {
            "events": [e["task"] for e in search.model.events],
            "outcome": {k.split(".")[-1]: v for k, v in search.model.outcomes.items()},
            "matched": search.snapshot()[0]["summary"]["matched"],
        }

    display("budget", asyncio.run(run()))
    display("reserve_next", asyncio.run(run(True)))


def test_interrupted_trace(clients):
    alice, _, engine = clients
    service = alice.app.state.chat.research
    sid = create_conversation(alice, "trace")["search_id"]
    job_id = create_job(alice, sid, max_rent_vnd=4000000).json()["id"]
    _, owner, lease, *_ = service.claim(job_id)
    hooks = JobResearchHooks(service, job_id, owner, lease)
    assert hooks.reserve_model("local_terms", "first")
    hooks.complete_model(
        {"task": "local_terms", "key": "first", "status": "OK", "tokens": 517}
    )
    with Session(engine) as db, db.begin():
        job = db.get(ResearchJob, job_id)
        job.lease_until = time.time() - 1
        job.report = job.report | {"read_until": time.time() - 1}
    service.claim(job_id)
    with Session(engine) as db:
        report = db.get(ResearchJob, job_id).report
        display(
            "deadline",
            {
                "kept": len(report.get("model_actions", [])),
                "stop": report.get("stop_reason"),
            },
        )
