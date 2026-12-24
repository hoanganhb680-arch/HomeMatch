"""Run the real job service, DB lease, scheduler, reader and public API with isolated synthetic supply."""

import json
import os
from uuid import uuid4

import httpx
import pytest
from app import chat_research
from app.db import ResearchJob
from app.research_reads import PublisherReads
from app.research_runtime import LIMITS
from app.research_scheduler import Action, Search
from reader import CASES
from sqlalchemy.orm import Session
from test_api import create_conversation

pytest_plugins = ["test_api"]


class OnlyEno(Search):
    def seed(self):
        self.enqueue(Action("eno", "eno", "Da Nang", "eno.vn"))


@pytest.mark.parametrize(
    "case", ["multiple", "title_dispute", "positive", "changed_price"]
)
@pytest.mark.parametrize("strategy", ["baseline", "evidence", "normalized"])
async def test_worker(clients, monkeypatch, case, strategy):
    port = os.environ["HM_AUDIT_LOCAL"]
    assert port.isdecimal()
    monkeypatch.setenv("F02_PORTAL_LOCAL_PORT", port)
    monkeypatch.setenv("F02_RESEARCH_ENGINE", strategy)
    alice, bob, db_engine = clients
    service = alice.app.state.chat.research
    sid = create_conversation(alice, "review")["search_id"]
    _, title, body, *_ = next(
        row
        for row in CASES
        if row[0] == ("positive" if case == "changed_price" else case)
    )
    card = {
        "id": "a",
        "title": title,
        "city": "Da Nang",
        "district": "Gamma",
        "price": 3500000,
        "price_unit": "VND/month",
        "url": "https://eno.vn/listings/a",
        "status": "active",
        "subcategory": "apartment-rental",
        "listing_type": "rent",
    }

    def serve(req):
        name = json.loads(req.content)["params"]["name"]
        detail = card | (
            {"price": 8200000, "description": "Giá hiện tại 8,2 triệu/tháng."}
            if case == "changed_price"
            else {"description": body}
        )
        content = (
            {"listings": [card]} if name == "search_listings" else {"listing": detail}
        )
        return httpx.Response(200, json={"result": {"structuredContent": content}})

    async def discover(ceiling, area, *, document, on_source, engine, hooks):
        assert engine == strategy
        search = OnlyEno(ceiling, area, document, engine, hooks, None)
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            reads = PublisherReads(
                client,
                discovery_budget=LIMITS["discovery"],
                detail_budget=LIMITS["detail"],
                hooks=hooks,
            )
            return await search.run(reads, on_source)

    monkeypatch.setattr(chat_research, "discover", discover)
    request = {
        "request_id": str(uuid4()),
        "expected_versions": {"current_search": 0, "persistent": 0},
        "area": "Da Nang",
        "max_rent_vnd": 4000000,
    }

    def submit():
        return alice.post(
            "/v1/research/jobs", params={"search_id": sid}, json=request
        ).json()["id"]

    job_id = submit()
    assert submit() == job_id
    assert await service.process_one(job_id)
    assert not await service.process_one(job_id)
    path = f"/v1/research/jobs/{job_id}"
    assert bob.get(path).status_code == 403
    result = alice.get(path).json()
    assert result["status"] == "COMPLETED", result["status"]
    report = result["report"]
    with Session(db_engine) as db:
        job = db.get(ResearchJob, job_id)
        events = job.report.get("model_actions", [])
        assert len(events) <= 3
        print(
            json.dumps(
                {
                    "case": case,
                    "engine": strategy,
                    "status": result["status"],
                    "calls": [(e["task"], e["status"]) for e in events],
                    "matched": report["summary"]["matched"],
                    "top": [(x["rent_vnd"], x["match_group"]) for x in report["leads"]],
                    "outcomes": job.report.get("audit", {}).get("reader_outcomes", {}),
                }
            )
        )
