"""Screening capacity, eligibility and review decisions at the model budget boundary."""

import pytest
from test_batch_binding import typed
from test_source_scope import example

from app.research_queue import SCREEN_CAPACITY, SCREEN_CHARS
from app.research_runtime import MODEL_LIMIT


async def crowded(monkeypatch, decisions, *, fail_at=None):
    monkeypatch.setenv("F02_READER_POLICY", "coverage")
    search = example()
    keys, calls, votes = [], [], {}
    for n, kind in enumerate(decisions):
        # Different lengths force a stable ordering independently of insertion order.
        text = "Whole studio 3,500,000 VND/month. " + "Extra " * (n + 1)
        (row,) = await search.read_document(typed(n), text)
        keys.append(row.key)
        search.rows[row.key] = row
        votes[row.title + "\n" + text] = kind

    async def infer(task, data, schema):
        calls.append((task, data))
        if len(calls) == fail_at:
            raise TimeoutError
        if task == "local_price_review":
            return {
                k: "FIXED" if votes[t] in {"UNIT", "WITHDRAWN"} else "REJECT"
                for k, t in data.items()
            }, {}
        if task == "local_recovery":
            return {
                k: {
                    "offer": "UNIT",
                    "status": "WITHDRAWN"
                    if votes["Private flat\n" + t] == "WITHDRAWN"
                    else "UNSTATED",
                }
                for k, t in data.items()
            }, {}
        if task == "local_screen":
            return {
                slot: {"kind": votes[body], "quote": "Whole studio"} for slot, body in data.items()
            }, {}
        if task == "local_offers":
            return {
                "offers": [],
                "charges": "UNKNOWN",
                "coverage": "",
                "per_unit": None,
                "per_person": None,
            }, {}
        raise AssertionError(task)

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    report = search.snapshot()[0]
    assert len(calls) == len(search.model.events) <= MODEL_LIMIT
    assert report["summary"]["matched"] == 0
    for task, data in calls:
        if task in {"local_screen", "local_recovery"}:
            assert len(data) <= SCREEN_CAPACITY
        assert sum(map(len, data.values())) <= SCREEN_CHARS
    return {keys.index(row.key) for row in report["leads"]}, calls


@pytest.mark.parametrize("offset", [1, 2])
async def test_vetoes_do_not_consume_slots_of_unread_offers(monkeypatch, offset):
    vetoes = ["SHARE", "CONDITIONAL", "NON_RESIDENTIAL"] * (SCREEN_CAPACITY * offset // 3)
    shown, calls = await crowded(monkeypatch, vetoes + ["UNIT", "SHARE", "UNIT"])
    assert shown == {len(vetoes), len(vetoes) + 2}
    slots = [
        k for task, data in calls if task in {"local_screen", "local_price_review"} for k in data
    ]
    assert len(slots) == len(set(slots)) == len(vetoes) + 3


async def test_verify_provisional_results_before_ranking(monkeypatch):
    shown, calls = await crowded(monkeypatch, ["UNIT"] * (SCREEN_CAPACITY + 3))
    assert len(shown) == 5
    assert calls[-1][0] == "local_recovery"


async def test_timeout_in_overflow_never_lifts_a_veto_or_grants_a_match(monkeypatch):
    shown, _ = await crowded(
        monkeypatch,
        ["UNIT"] + ["SHARE"] * (SCREEN_CAPACITY - 1) + ["UNIT", "CONDITIONAL", "UNIT"],
        fail_at=2,
    )
    assert shown == {0}


async def test_failed_first_page_does_not_consume_later_evidence(monkeypatch):
    shown, calls = await crowded(
        monkeypatch, ["UNIT"] * SCREEN_CAPACITY + ["SHARE", "UNIT", "CONDITIONAL"], fail_at=1
    )
    assert shown == {SCREEN_CAPACITY + 1}
    assert calls[-1][0] == "local_recovery"


@pytest.mark.parametrize("fail_at", [None, 3])
async def test_blind_withdrawal_veto_even_when_first_reader_selected_the_ad(monkeypatch, fail_at):
    shown, _ = await crowded(monkeypatch, ["WITHDRAWN"] + ["SHARE"] * 6 + ["UNIT"], fail_at=fail_at)
    assert shown == ({7} if fail_at is None else set())


@pytest.mark.parametrize("fault", [None, "timeout", "withdrawn", "over_cap", "unknown_area"])
async def test_budget_only_can_show_reviewed_listing_with_explicit_rent_gap(monkeypatch, fault):
    monkeypatch.setenv("F02_READER_POLICY", "coverage")
    search = example()
    search.document["items"].pop("floor_area.min")
    if fault == "over_cap":
        search.ceiling = 3000000
        search.document["items"]["budget.max"]["value"] = search.ceiling
    if fault == "unknown_area":
        search.area = "Khu chưa xác định"

    async def infer(task, data, schema):
        if task == "local_catalog":
            return dict.fromkeys(data, "NONE"), {}
        assert task == "local_recovery"
        if fault == "timeout":
            raise TimeoutError
        status = "WITHDRAWN" if fault == "withdrawn" else "UNSTATED"
        return {k: {"offer": "UNIT", "status": status} for k in data}, {}

    search.model.local = infer
    for n in range(20):
        (row,) = await search.read_document(typed(n), f"Flat with kitchen in building {n}.")
        search.rows[row.key] = row
    await search.verify_pending(opportunistic=False)
    report = search.snapshot()[0]
    assert len(search.model.events) <= MODEL_LIMIT
    assert not report["summary"]["matched"]
    if fault:
        assert not report["leads"]
    else:
        assert len(report["leads"]) == 5
        for row in report["leads"]:
            assert row.match_group == "NEEDS_VERIFICATION"
            assert [(g.field, g.status, g.reason) for g in row.criteria_gaps] == [
                ("budget.max", "UNKNOWN", "RENT_BASIS")
            ]


async def test_recovery_after_an_interrupted_page_keeps_the_original_partition(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "coverage")
    search = example()
    documents = []
    for i in range(SCREEN_CAPACITY + 2):
        text = "Apartment with its own balcony." + " Space." * i
        (row,) = await search.read_document(typed(i), text)
        search.rows[row.key] = row
        documents.append((row, text))
    lost = {
        f"ad{i}": row.title + "\n" + text
        for i, (row, text) in enumerate(documents[:SCREEN_CAPACITY], 1)
    }
    search.model.events = [
        {
            "key": search.model.request_key("local_catalog", lost),
            "task": "local_catalog",
            "status": "STARTED",
        }
    ]
    expected = {f"ad{i + 1}" for i in range(SCREEN_CAPACITY, len(documents))}
    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        assert set(data) == expected
        if task == "local_catalog":
            return dict.fromkeys(data, "NONE"), {}
        return {k: {"offer": "UNIT", "status": "UNSTATED"} for k in data}, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    assert calls == ["local_catalog", "local_recovery"]
    assert len(search.model.events) == MODEL_LIMIT
    assert {r.key for r in search.snapshot()[0]["leads"]} == {
        row.key for row, _ in documents[SCREEN_CAPACITY:]
    }


async def test_full_read_with_unclear_basis_cannot_reuse_a_positive_screen(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "coverage")
    search = example()
    text = "Suite 3,500,000 VND monthly. Rate depends on the chosen plan."

    async def infer(task, data, schema):
        if task == "local_screen":
            return {k: {"kind": "UNIT", "quote": "Suite"} for k in data}, {}
        if task == "local_offers":
            return {
                "offers": [
                    {
                        "unit": "Suite",
                        "rent_quote": text,
                        "period": "monthly",
                        "monthly_vnd": 3500000,
                        "state": "OPEN",
                        "exception": None,
                    }
                ],
                "charges": "UNKNOWN",
                "coverage": "",
                "per_unit": None,
                "per_person": None,
            }, {}
        assert task == "local_statement"
        return {
            "mode": "UNCLEAR",
            "unit": "Suite",
            "rent_quote": text,
            "amount_vnd": 3500000,
            "months": 1,
            "fees": [],
            "coverage": "",
        }, {}

    search.model.local = infer
    for i in range(2):
        (row,) = await search.read_document(typed(i), text + " " * i)
        search.rows[row.key] = row
    await search.verify_pending(opportunistic=False)
    assert search.model.outcomes[typed(0).key] == "BASIS_UNKNOWN"
    assert typed(0).key not in {r.key for r in search.snapshot()[0]["leads"]}
