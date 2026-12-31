"""Adversarial scope and evidence lineage tests, using invented listings."""

from pathlib import Path

import httpx
import pytest
from test_evidence_engine import lead

from app.research_plan import form_search_document
from app.research_queue import EvidenceQueue
from app.research_scheduler import Search


def example():
    doc = form_search_document({"items": {}}, max_rent_vnd=4000000)
    doc["items"]["floor_area.min"] = {"state": "KNOWN", "strength": "HARD", "value": 20}
    s = Search(4000000, "", doc, "normalized", None, None)
    s.evidence_queue = EvidenceQueue()
    return s


@pytest.mark.parametrize("reverse", [True, False])
async def test_scope_checked_before_first_price_read_and_partial_results(reverse):
    s = example()
    texts = [
        "Studio, rent 3.5 million monthly. Water per head.",
        "Price 3.5 million monthly for one bunk in a shared flat.",
    ]
    for i in reversed(range(2)) if reverse else range(2):
        row = lead(floor_area_m2=26, url=f"https://trohanoi.com/ha-noi/area/flat.{i}")
        await s.read_document(row, texts[i])
        s.rows[row.key] = row
    assert not s.snapshot()[0]["leads"]
    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        if task == "local_screen":
            return {
                k: (
                    {"kind": "SHARE", "quote": "one bunk"}
                    if "one bunk" in t
                    else {"kind": "UNIT", "quote": "Studio"}
                )
                for k, t in data.items()
            }, {}
        assert "one bunk" not in data["text"]
        return {
            "offers": [],
            "coverage": "",
            "charges": "UNKNOWN",
            "per_unit": None,
            "per_person": None,
        }, {}

    s.model.local = infer
    await s.verify_pending(opportunistic=False)
    assert calls == ["local_screen", "local_offers"]
    report = s.snapshot()[0]
    assert len(report["leads"]) == 1 and report["leads"][0].key.endswith(".0")
    assert report["leads"][0].match_group != "MATCHES_LISTING"
    assert any(r.review_reason == "SHARE" for r in report["uncertain"])


def test_scope_receipt_keeps_offsets_not_quotes():
    from app.research_offer_reader import decode_receipt, encode_receipt
    from app.research_queue import scope_schema

    data = {"1": "Paid individually per tenant", "2": "An entire flat"}
    cls = scope_schema(tuple(data))
    result = cls.model_validate(
        {
            "1": {"kind": "SHARE", "quote": "per tenant"},
            "2": {"kind": "UNIT", "quote": "entire flat"},
        }
    )
    receipt = encode_receipt(result, data)
    assert receipt and "tenant" not in str(receipt)
    assert cls.model_validate(decode_receipt(receipt, data)) == result
    with pytest.raises(ValueError):
        cls.model_validate({"1": {"kind": "UNIT", "quote": "flat"}})


async def test_blind_source_precedes_reader_and_does_not_borrow_other_version(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools" / "f02_eval"))
    from f02_source_trial import SourceObserver

    from app.research_eno import ENO

    row = lead(source="eno.vn", url="https://eno.vn/listings/r1", publication_id="r1")
    observer = SourceObserver()
    pool = {}
    keys = []
    for text in ["Studio monthly", None, "Studio monthly", "New terms", "contact user@example.org"]:
        observer.watch(example(), {})
        if text:
            req = httpx.Request(
                "POST",
                ENO,
                json={"params": {"name": "get_listing_details", "arguments": {"id": "r1"}}},
            )
            payload = {
                "id": "r1",
                "url": row.url,
                "title": "Studio",
                "description": text,
                "price": 3500000,
                "price_unit": "VND/month",
            }
            await observer.capture(
                httpx.Response(
                    200, json={"result": {"structuredContent": {"listing": payload}}}, request=req
                )
            )
        keys.append(observer.packet(pool, "test", ["", 4000000, None], row))
    assert keys[0] == keys[2] and len(set(keys)) == 4
    assert pool[keys[0]]["facts"]["text"] == "Studio monthly"
    assert not pool[keys[1]]["facts"] and "example.org" not in str(pool)


async def test_conflicting_response_versions_are_not_selected_by_arrival_order(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools" / "f02_eval"))
    from f02_source_trial import SourceObserver

    from app.research_helprent import LISTINGS, SOURCE

    row = lead(
        source=SOURCE,
        url="https://helprentdanang.com/danang/rentals/apartment/a/",
        publication_id="a",
    )
    pool = {}
    for amounts in ((3, 7), (7, 3)):
        observer = SourceObserver()
        observer.watch(example(), {})
        for amount in amounts:
            req = httpx.Request("GET", LISTINGS + "a/")
            payload = {
                "url": row.url,
                "slug": "a",
                "currency": "VND",
                "price_month": amount * 1000000,
                "description": "Unit A",
            }
            await observer.capture(httpx.Response(200, json=payload, request=req))
        key = observer.packet(pool, "conflict", None, row)
        assert not pool[key]["facts"] and len(observer.result["trace"][key]["version"]) == 2
    assert len(pool) == 1


async def test_trace_does_not_turn_an_unknown_into_an_assertion(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools" / "f02_eval"))
    from f02_source_trial import SourceObserver

    row = lead()
    payload = {
        "@type": "RealEstateListing",
        "url": row.url,
        "name": "Studio",
        "about": {"address": {"addressRegion": "Delta", "addressLocality": "Gamma"}},
        "offers": {
            "price": row.rent_vnd,
            "priceSpecification": {"unitCode": "MON", "price": row.rent_vnd},
        },
    }
    import json

    prefix = "..." * 90
    body = f'<script type="application/ld+json">{json.dumps(payload)}</script><p class="detail-copy">{prefix} <strong>Only per person</strong></p>'
    pool = {}
    observer = SourceObserver()
    for verdict in ("BUDGET", "NO_PRICE_DECISION"):
        s = example()
        s.model.outcomes[row.key] = verdict
        result = {}
        observer.watch(s, result)
        await observer.capture(
            httpx.Response(200, request=httpx.Request("GET", row.url), text=body)
        )
        k = observer.packet(pool, "ad", None, row)
        assert pool[k]["facts"]["text"].endswith("Only per person")
        assert result["trace"][k]["reader"] == verdict
        assert verdict not in str(pool)
        assert result["price_proof"] == []
    assert len(pool) == 1


async def test_scope_recovery_never_uses_a_receipt_for_changed_text():
    from app.research_intelligence import ResearchModel
    from app.research_queue import scope_schema

    class Journal:
        def __init__(self):
            self.events = []
            self.receipts = {}

        def reserve_model(self, task, key):
            return len(self.events) < 3

        def complete_model(self, event, receipt):
            self.events.append(event)
            if receipt:
                self.receipts[event["key"]] = receipt

    hooks = Journal()

    async def local(task, data, schema):
        return {"1": {"quote": data["1"], "kind": "SHARE"}}, {}

    async def read(text):
        model = ResearchModel(hooks, local=local)
        model.events = list(hooks.events)
        model.receipts = dict(hooks.receipts)
        packet = {"1": text}
        result = await model.call("local_screen", packet, scope_schema(tuple(packet)), lambda x: x)
        return getattr(result, "1").quote

    assert await read("an individual bunk") == "an individual bunk"
    assert await read("an individual bunk") == "an individual bunk"
    assert len(hooks.events) == 1
    assert await read("a single dorm slot") == "a single dorm slot"
    assert len(hooks.events) == 2
    assert "bunk" not in str(hooks.receipts)
