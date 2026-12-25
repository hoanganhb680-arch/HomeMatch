"""A later negative or abstention must survive scoring and worker replay."""

import pytest
from test_batch_binding import typed
from test_source_scope import example

from app.research_queue import restore_screen


@pytest.mark.parametrize("state", ["TAKEN", "UNKNOWN", "empty", "broken_period"])
async def test_unsound_inventory_cannot_inherit_a_positive_screen(monkeypatch, state):
    monkeypatch.setenv("F02_READER_POLICY", "hybrid")
    text = "Suite 3,500,000 VND monthly."
    if state == "TAKEN":
        text += " No longer available."

    async def infer(task, data, schema):
        if task == "local_screen":
            return {k: {"kind": "UNIT", "quote": "Suite"} for k in data}, {}
        assert task == "local_offers"
        offer = {
            "unit": "Suite",
            "rent_quote": text,
            "period": "annual" if state == "broken_period" else "monthly",
            "monthly_vnd": 3500000,
            "state": "OPEN" if state == "broken_period" else state,
            "exception": None,
        }
        return {
            "offers": [] if state == "empty" else [offer],
            "charges": "UNKNOWN",
            "coverage": "",
            "per_unit": None,
            "per_person": None,
        }, {}

    search = example()
    search.model.local = infer
    for i in range(2):
        (row,) = await search.read_document(typed(i), text + " " * i)
        search.rows[row.key] = row
    await search.verify_pending(opportunistic=False)
    key = typed(0).key
    report = search.snapshot()[0]
    if state == "empty":
        # Empty extraction is not a contradiction or a price confirmation.
        row = next(r for r in report["leads"] if r.key == key)
        assert row.match_group == "NEEDS_VERIFICATION"
        assert any(f.field == "budget.max" and f.status == "UNKNOWN" for f in row.criteria_findings)
        return
    assert key not in {r.key for r in report["leads"]}
    assert key in {r.key for r in report["uncertain"]}
    assert not search.rows[key].scope_excerpt
    assert search.rows[key].unit_scope_pending


def test_withdrawal_overrules_an_otherwise_valid_private_dwelling():
    packet = {"a": {"1": "Suite for rent", "2": "Lease signed."}, "b": {"1": "Room for rent"}}
    risks = restore_screen(
        packet,
        {
            "a": {"availability": "WITHDRAWN", "kind": "UNIT", "line": 1},
            "b": {"availability": "UNSTATED", "kind": "UNIT", "line": 1},
        },
    )
    assert risks["a"]["kind"] == "WITHDRAWN"
    assert risks["b"]["kind"] == "UNIT"


def test_same_words_in_two_ads_are_bound_to_their_own_slot():
    from app.research_offer_reader import decode_receipt, encode_receipt
    from app.research_queue import scope_schema

    packet = {"1": "Studio already rented", "2": "Studio with balcony"}
    scope = scope_schema(tuple(packet))
    result = scope.model_validate({key: {"kind": "UNIT", "quote": "Studio"} for key in packet})
    receipt = encode_receipt(result, packet)
    assert receipt["2"]["quote"]["span"] == ["2", 0, 6]
    assert scope.model_validate(decode_receipt(receipt, packet)) == result


@pytest.mark.parametrize("span", [["1", -4, 6], ["1", 0, 99], ["1", False, 5], ["2", 0, 6]])
def test_malformed_or_cross_ad_receipt_cannot_be_reused(span):
    from app.research_offer_reader import decode_receipt

    with pytest.raises(ValueError):
        decode_receipt({"1": {"quote": {"span": span}}}, {"1": "Studio", "2": "Studio"})


def test_resume_cannot_use_screen_from_another_policy(monkeypatch):
    from app.research_intelligence import ResearchModel

    packet = {"1": "A whole apartment"}
    monkeypatch.setenv("F02_READER_POLICY", "standard")
    original = ResearchModel.request_key("local_screen", packet)
    monkeypatch.setenv("F02_READER_POLICY", "hybrid")
    assert ResearchModel.request_key("local_screen", packet) != original


@pytest.mark.parametrize("policy", ["standard", "compact"])
async def test_last_screen_survives_worker_restart_without_rebilling(monkeypatch, policy):
    from app.research_intelligence import ResearchModel
    from app.research_queue import SCREEN_CAPACITY

    monkeypatch.setenv("F02_READER_POLICY", policy)
    events, receipts = [], {}

    class Journal:
        def reserve_model(self, task, key):
            assert len(events) < 3
            return True

        def complete_model(self, event, receipt):
            events.append(event)
            if receipt:
                receipts[event["key"]] = receipt

    async def infer(task, data, schema):
        if task == "local_screen":
            return {k: {"kind": "UNIT", "quote": "Suite"} for k in data}, {}
        assert task == "local_offers"
        return {
            "offers": [],
            "charges": "UNKNOWN",
            "coverage": "",
            "per_unit": None,
            "per_person": None,
        }, {}

    rows = [typed(i) for i in range(SCREEN_CAPACITY + 1)]

    async def resume():
        search = example()
        search.model = ResearchModel(Journal(), local=infer)
        search.model.events = list(events)
        search.model.receipts = dict(receipts)
        for i, original in enumerate(rows):
            body = "Suite 3,500,000 VND monthly." + " Balcony." * i
            (row,) = await search.read_document(original, body)
            search.rows[row.key] = row
        await search.verify_pending(opportunistic=False)
        last = search.rows[typed(SCREEN_CAPACITY).key]
        assert last.scope_excerpt == "Suite" and not last.unit_scope_pending
        return search.snapshot()[0]["leads"]

    first = await resume()
    assert [e["task"] for e in events] == ["local_screen", "local_offers", "local_screen"]
    assert await resume() == first
    assert len(events) == 3


@pytest.mark.parametrize("policy", ["standard", "corroborated"])
async def test_withdrawal_veto_survives_ambiguous_citation_and_does_not_claim_price_change(
    monkeypatch, policy
):
    monkeypatch.setenv("F02_READER_POLICY", policy)
    search = example()
    for i in range(2):
        (row,) = await search.read_document(typed(i), "Suite 3,500,000 VND monthly. Suite taken.")
        search.rows[row.key] = row

    async def infer(task, data, schema):
        if policy == "corroborated":
            assert task == "local_disposition"
            return {i: {"actor": "PROVIDER", "terms": "CLOSED"} for i in data}, {}
        assert task == "local_screen"
        return {i: {"kind": "WITHDRAWN", "quote": "Suite"} for i in data}, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    report = search.snapshot()[0]
    assert not report["leads"]
    assert len(report["uncertain"]) == 2
    assert all(r.review_reason == "UNVERIFIED" and not r.scope_excerpt for r in report["uncertain"])
    assert all(v == "SCREEN_WITHDRAWN" for v in search.model.outcomes.values())


async def test_broad_review_preserves_a_withdrawal_and_still_checks_another_unit(monkeypatch):
    from app.research_queue import SCREEN_CAPACITY

    monkeypatch.setenv("F02_READER_POLICY", "hybrid")
    search = example()
    for i in range(SCREEN_CAPACITY + 1):
        body = "Suite 3,500,000 VND monthly." + " Balcony." * i
        (row,) = await search.read_document(typed(i), body)
        search.rows[row.key] = row

    async def infer(task, data, schema):
        if task == "local_tariff":
            return dict.fromkeys(data, "WITHDRAWN") | {"ad2": "FIXED"}, {}
        assert task == "local_offers"
        assert data["text"].count("Balcony.") == 1
        return {
            "offers": [],
            "charges": "UNKNOWN",
            "coverage": "",
            "per_unit": None,
            "per_person": None,
        }, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    assert search.model.outcomes[typed(0).key] == "CATALOG_WITHDRAWN"
    assert search.model.outcomes[typed(1).key] == "NO_OFFER"
    assert not search.snapshot()[0]["leads"]
    assert len(search.model.events) == 2
