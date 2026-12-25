"""Black-box and boundary probes. Synthetic HTTP and explicit model fault injection only."""

import asyncio
import itertools
import json

import httpx
from app.research_helprent import LISTINGS
from app.research_identity import consolidate
from app.research_intelligence import ResearchModel, sensitive
from app.research_local import price_candidates
from app.research_matching import assess_leads
from app.research_plan import form_search_document
from app.research_queue import EvidenceQueue
from app.research_reads import PublisherReads
from app.research_scheduler import Action, Search
from app.research_terms import Check, Terms, reconcile
from f02_normalized_trial import Observer
from test_evidence_engine import lead

DOC = form_search_document({"items": {}}, max_rent_vnd=4000000)
PRICE = 3500000


async def fake_reader(task, data, schema):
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
    if task == "local_offers":
        return {
            "offers": [
                {
                    "unit": "Flat",
                    "rent_quote": "3.5 million monthly",
                    "period": "monthly",
                    "monthly_vnd": PRICE,
                    "state": "OPEN",
                    "exception": None,
                }
            ],
            "charges": "UNKNOWN",
            "per_person": None,
            "per_unit": None,
            "coverage": "",
        }, {}
    if task == "local_statement":
        return {
            "mode": "FIXED",
            "unit": "Flat",
            "rent_quote": "3.5 million monthly",
            "amount_vnd": PRICE,
            "months": 1,
            "fees": [],
            "coverage": "",
        }, {}
    if task == "local_screen":
        return {key: {"kind": "UNCERTAIN", "quote": ""} for key in data}, {}
    raise AssertionError(task)


class Source(Search):
    def seed(self):
        self.enqueue(Action("helprent", "hr", "city", "HelpRent Da Nang"))


class Eno(Search):
    def seed(self):
        self.enqueue(Action("eno", "eno", "area", "eno.vn"))


async def run(cls, handler, doc=DOC, engine="normalized"):
    search = cls(4000000, "", doc, engine, None, None)
    if search.model:
        search.model.local = fake_reader
        search.model.ask = None
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        report = await search.run(
            PublisherReads(http, discovery_budget=5, detail_budget=6), None
        )
    return {
        "matched": report["summary"]["matched"],
        "top": [
            [
                r.rent_vnd,
                r.match_group,
                [(f.field, f.status) for f in r.criteria_findings],
            ]
            for r in report["leads"]
        ],
        "sources": report["sources"],
        "assessed": report["summary"]["assessed"],
        "incomplete": report["incomplete"],
    }


def help_card(id_, price):
    return {
        "type": "apartment",
        "slug": id_,
        "price_month": price,
        "currency": "VND",
        "city": "Da Nang",
        "city_slug": "danang",
        "district": "Delta",
        "term": "long",
        "url": f"https://helprentdanang.com/danang/rentals/apartment/{id_}/",
    }


async def help_run(prices, bad=False):
    def serve(req):
        if str(req.url).partition("?")[0] == LISTINGS:
            return httpx.Response(
                200, json={"results": [help_card("a", p) for p in prices]}
            )
        assert req.url.path.endswith("/a/")
        if bad:
            return httpx.Response(200, text="incomplete payload")
        return httpx.Response(
            200,
            json=help_card("a", PRICE)
            | {"title": "Flat", "description": "Flat 3.5 million monthly."},
        )

    return await run(Source, serve)


async def eno_run(price, period, engine):
    card = {
        "id": "a",
        "title": "Flat",
        "city": "Da Nang",
        "district": "Gamma",
        "price": PRICE,
        "price_unit": "VND/month",
        "url": "https://eno.vn/listings/a",
        "status": "active",
        "subcategory": "apartment-rental",
        "listing_type": "rent",
    }

    def serve(req):
        name = json.loads(req.content)["params"]["name"]
        content = (
            {"listings": [card]}
            if name == "search_listings"
            else {
                "listing": card
                | {"price": price, "price_unit": period, "description": "Flat to rent"}
            }
        )
        return httpx.Response(200, json={"result": {"structuredContent": content}})

    doc = form_search_document({"items": {}}, area="Da Nang", max_rent_vnd=4000000)
    return await run(Eno, serve, doc, engine)


async def fee_proof():
    body = "Flat 3.5 million monthly. Other charges to be agreed."
    row = lead()
    claim = price_candidates(row, body)[0]
    fee = "Other charges to be agreed."
    check = Check(
        choice=1,
        whole_month=True,
        base_rent_vnd=PRICE,
        complete=True,
        extra_per_unit_vnd=0,
        extra_per_person_vnd=0,
    )
    terms = Terms(
        choice=1,
        rent="EXACT_UNIT",
        dwelling="Flat",
        period="monthly",
        fees=[],
        completeness=fee,
    )
    result = reconcile(row, body, claim, terms, check)
    doc = {
        "items": {
            "budget.max": {
                "state": "KNOWN",
                "value": 4000000,
                "cost_scope": "TOTAL_COST",
                "strength": "HARD",
            }
        }
    }
    return assess_leads([result], doc, "")[0].match_group


async def observation_collision(order):
    class Reader:
        async def read_document(self, *args, **kwargs):
            return []

    observer = Observer()
    packets = {}
    row = lead()
    for text in order:
        instance = Reader()
        observer.watch(instance, {})
        await instance.read_document(row, text)
        observer.packet(packets, "trial", ["city", 4000000, None], row)
    observer.complete(packets)
    return [p["context"] for p in packets.values()]


async def lost_after_timeout():
    async def offline(*args):
        raise httpx.ReadTimeout("single simulated timeout")

    m = ResearchModel(None, local=offline)
    await m.normalize(lead(), "Flat 3.5 million monthly.")
    m.local = fake_reader
    r = lead(url="https://trohanoi.com/ha-noi/area/other.abc")
    await m.normalize(r, "Flat 3.5 million monthly. Free storage.")
    return {"attempts": len(m.events), "second": m.outcomes[r.key]}


async def partial_evidence():
    search = Search(4000000, "", DOC, "normalized", None, None)

    async def hear(task, data, schema):
        assert task == "local_screen"
        return {"1": {"kind": "NON_RESIDENTIAL", "quote": "store"}}, {}

    search.model.local = hear
    row = lead(title="Apartment for rent", published_region="Da Nang")
    queue = EvidenceQueue()
    queue.offer(row, "Home with a bookstore nearby", None)
    search.rows[row.key] = row
    await queue.resolve(search, search.model)
    return search.rows[row.key].review_reason


async def main():
    result = {}
    for order in itertools.permutations((PRICE, 8200000)):
        result["duplicate_" + str(order[0])] = await help_run(order)
    result["bad_json"] = await help_run([PRICE], True)
    for name in ("baseline", "normalized"):
        result[name + "_changed_price"] = await eno_run(8200000, "VND/month", name)
        result[name + "_changed_period"] = await eno_run(PRICE, "VND/day", name)
    result["unverified_fee_claim"] = await fee_proof()
    result["substring_screen"] = await partial_evidence()
    result["single_timeout"] = await lost_after_timeout()
    result["same_url_different_evidence"] = [
        await observation_collision(order)
        for order in itertools.permutations(("Whole unit", "Bed only"))
    ]
    result["privacy_guard"] = [
        sensitive(s)
        for s in ("Unit 23, 3.500.000 VND monthly", "Unit 23A, 3.500.000 VND monthly")
    ]
    rows = [lead(publication_id="sample", published_ward=w) for w in ["A", "B", None]]
    result["different_wards"] = [
        consolidate(order)[0].conflicting_fields
        for order in itertools.permutations(rows)
    ]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
