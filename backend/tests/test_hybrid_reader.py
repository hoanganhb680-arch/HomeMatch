"""Budget-neutral screening and independent, listing-bound deep extraction."""

import pytest
from test_batch_binding import typed
from test_source_scope import example

TEXT = "Studio 3,500,000 VND/month."
QUOTE = TEXT.rstrip(".")


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "wrong_ad",
        "timeout",
        "withdrawn",
        "closed",
        "share",
        "restricted",
        "uncertain",
        "screen_timeout",
    ],
)
async def test_deep_review_and_independent_body_audit(monkeypatch, fault):
    monkeypatch.setenv("F02_READER_POLICY", "hybrid")
    search = example()
    keys = []
    for i in range(9):
        text = TEXT if i == 0 else f"Private unit {i} for rent with balcony and kitchenette."
        (row,) = await search.read_document(typed(i), text)
        search.rows[row.key] = row
        keys.append(row.key)

    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        assert sum(map(len, data.values())) <= 3000
        if task == "local_tariff":
            if fault == "screen_timeout" and len(calls) == 1:
                raise TimeoutError
            assert len(data) == (6 if fault == "screen_timeout" else len(keys))
            return {k: "FIXED" if TEXT in t else "NONE" for k, t in data.items()}, {}
        if task == "local_focus":
            assert data["text"] == TEXT
            if fault == "timeout":
                raise TimeoutError
            return {
                "focus": {
                    "period": "month" if fault != "wrong_ad" else "week",
                    "monthly_vnd": 3500000,
                    "state": {
                        "share": "SHARE",
                        "restricted": "CONDITIONAL",
                        "uncertain": "UNKNOWN",
                    }.get(fault, "OPEN"),
                },
                "audit": {
                    k: "WITHDRAWN" if fault == "withdrawn" else "UNIT"
                    for k in data
                    if k.startswith("ad")
                },
            }, {}
        if task == "local_recovery":
            assert fault == "screen_timeout" or (fault == "timeout" and TEXT not in data.values())
            return {k: {"offer": "UNIT", "status": "UNSTATED"} for k in data}, {}
        assert task == "local_statement"
        assert set(data) == {"title", "text"}
        return {
            "mode": "UNCLEAR" if fault == "closed" else "FIXED",
            "unit": "Studio",
            "rent_quote": QUOTE,
            "amount_vnd": 3500000,
            "months": 1,
            "fees": [],
            "coverage": "",
        }, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    leads = search.snapshot()[0]["leads"]
    if fault == "screen_timeout":
        assert calls == ["local_tariff", "local_tariff", "local_recovery"]
        assert len(leads) == 5 and all(row.match_group == "NEEDS_VERIFICATION" for row in leads)
        return
    assert calls[:2] == ["local_tariff", "local_focus"]
    assert len(calls) <= 3
    if fault == "timeout":
        assert calls[-1] == "local_recovery"
    expected_match = fault in (None, "withdrawn")
    assert [r.key for r in leads if r.match_group == "MATCHES_LISTING"] == (
        [keys[0]] if expected_match else []
    )
    assert (keys[0] in {r.key for r in leads}) == expected_match
    assert len(leads) == (1 if fault == "withdrawn" else 5)


@pytest.mark.parametrize("fault", [None, "contradiction", "timeout", "mixed", "all_in"])
async def test_multiple_quoted_rents_keep_deep_reads_isolated(monkeypatch, fault):
    monkeypatch.setenv("F02_READER_POLICY", "hybrid")
    search = example()
    keys = []
    for i in range(9):
        priced = i == 0 or (fault != "all_in" and (i != 8 or fault not in ("mixed", "timeout")))
        body = TEXT + (" Balcony." * i) if priced else f"Independent suite, unit {i}."
        (row,) = await search.read_document(typed(i), body)
        search.rows[row.key] = row
        keys.append(row.key)
    if fault == "all_in":
        search.document["items"]["budget.max"]["cost_scope"] = "TOTAL_COST"

    calls = []

    async def model(task, data, schema):
        calls.append(task)
        if task == "local_tariff":
            return {
                k: (
                    "NONE"
                    if "Independent" in t
                    else "RESTRICTED"
                    if t.count("Balcony") == 1
                    else "FIXED"
                )
                for k, t in data.items()
            }, {}
        if task == "local_recovery":
            assert fault == "timeout"
            return {k: {"offer": "UNIT", "status": "WITHDRAWN"} for k in data}, {}
        assert data == {"title": "Private flat", "text": TEXT}
        if task == "local_offers":
            if fault == "timeout":
                raise TimeoutError
            return {
                "offers": [
                    {
                        "unit": "Studio",
                        "rent_quote": QUOTE,
                        "period": "month",
                        "monthly_vnd": 3500000,
                        "state": "OPEN",
                        "exception": None,
                    }
                ],
                "coverage": "",
                "charges": "UNKNOWN",
                "per_person": None,
                "per_unit": None,
            }, {}
        assert task == "local_statement"
        return {
            "mode": "FIXED",
            "unit": "Studio",
            "rent_quote": QUOTE,
            "amount_vnd": 4000000 if fault == "contradiction" else 3500000,
            "months": 1,
            "fees": [],
            "coverage": "",
        }, {}

    search.model.local = model
    await search.verify_pending(opportunistic=False)
    leads = search.snapshot()[0]["leads"]
    assert calls == [
        "local_tariff",
        "local_offers",
        "local_recovery" if fault == "timeout" else "local_statement",
    ]
    assert keys[1] not in {r.key for r in leads}
    if fault in {"mixed", "timeout", "all_in"}:
        assert keys[8] not in {r.key for r in leads}
    assert {r.key for r in leads if r.match_group == "MATCHES_LISTING"} == (
        {keys[0]} if fault in (None, "mixed") else set()
    )
    if fault != "all_in":
        assert len(leads) == 5
        assert all(
            any(g.reason == "RENT_BASIS" for g in r.criteria_gaps)
            for r in leads
            if r.key != keys[0]
        )


@pytest.mark.parametrize("flexible", [True, False])
async def test_reader_does_not_spend_on_a_location_the_shortlist_must_hold(monkeypatch, flexible):
    monkeypatch.setenv("F02_READER_POLICY", "hybrid")
    search = example()
    search.area = "Northside"
    search.possible_regions = {"Province A", "Province B"}
    monkeypatch.setattr("app.research_matching.locality_regions", lambda _: search.possible_regions)
    search.flexible_area = flexible
    search.document["items"]["location.area"] = {
        "state": "KNOWN",
        "strength": "SOFT" if flexible else "HARD",
        "value": search.area,
    }
    ad = typed(0).model_copy(
        update={"published_region": "Province A", "published_district": "Northside"}
    )
    (row,) = await search.read_document(ad, TEXT)
    assert bool(search.evidence_queue.pending) == flexible
    if not flexible:
        search.rows[row.key] = row
        assert not await search.verify_pending(opportunistic=False)
        assert not search.snapshot()[0]["leads"]
        assert search.model.outcomes[row.key] == "AMBIGUOUS_REGION"
        assert not search.model.events


async def test_focus_resume_has_closed_peer_votes_and_primary_only_spans():
    from app.research_intelligence import ResearchModel
    from app.research_offer_reader import focus_schema

    class Log:
        def __init__(self):
            self.receipts = {}

        def reserve_model(self, task, key):
            return True

        def complete_model(self, event, receipt):
            if receipt:
                self.receipts[event["key"]] = receipt

    calls = []

    async def read(task, data, schema):
        calls.append(task)
        return {
            "focus": {
                "period": "month",
                "monthly_vnd": 3500000,
                "state": "OPEN",
            },
            "audit": {"ad3": "WITHDRAWN"},
        }, {}

    journal = Log()

    async def step(body, peer):
        reader = ResearchModel(journal, local=read)
        reader.receipts = dict(journal.receipts)
        packet = {"title": "Flat", "text": body, "ad3": peer}
        return await reader.call("local_focus", packet, focus_schema(("ad3",)), lambda v: v)

    answer = await step(TEXT, "Suite sold")
    assert answer == await step(TEXT, "Suite sold")
    assert len(calls) == 1 and len(journal.receipts) == 1
    (saved,) = journal.receipts.values()
    assert saved["focus"]["period"] == {
        "span": ["text", TEXT.index("month"), TEXT.index("month") + len("month")]
    }
    assert saved["audit"] == {"ad3": "WITHDRAWN"} and "Suite" not in str(journal.receipts)
    await step("Another property", TEXT)
    assert len(calls) == 2 and len(journal.receipts) == 1
    await step(TEXT, "Updated availability")
    assert len(calls) == 3 and len(journal.receipts) == 2
