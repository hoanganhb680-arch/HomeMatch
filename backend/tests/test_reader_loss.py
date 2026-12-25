"""A failed read costs an attempt but is not evidence against a lease."""

import pytest
from test_batch_binding import typed
from test_source_scope import example

from app.research_queue import SCREEN_CAPACITY, restore_screen


@pytest.mark.parametrize("status", ["WANTED", "NON_RENTAL", "WITHDRAWN"])
def test_rental_subject_without_a_live_offer_is_not_a_unit(status):
    packet = {"doc": {"1": "A furnished room for two"}}
    output = restore_screen(packet, {"doc": {"availability": status, "kind": "UNIT", "line": 1}})
    assert output["doc"] == {"kind": status, "quote": ""}


PRICE = "Rent 3,500,000 VND/month."
UNIT = "Private suite"


async def run(monkeypatch, policy, infer, reverse=False):
    monkeypatch.setenv("F02_READER_POLICY", policy)
    search = example()
    search.model.local = infer
    count = SCREEN_CAPACITY + 2 if policy == "hybrid" else 4
    for i in reversed(range(count)) if reverse else range(count):
        body = f"{UNIT} {i}. {PRICE}" + " Desk." * i
        (row,) = await search.read_document(typed(i), body)
        search.rows[row.key] = row
    await search.verify_pending(opportunistic=False)
    assert len(search.model.events) <= 3
    return search, search.snapshot()[0]["leads"]


@pytest.mark.parametrize("policy", ["standard", "hybrid"])
@pytest.mark.parametrize("reverse", [False, True])
async def test_first_loss_does_not_blind_the_tail(monkeypatch, policy, reverse):
    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        if len(calls) == 1:
            raise TimeoutError
        if task in {"local_price_review", "local_tariff"}:
            return {
                k: "FIXED"
                if text.count("Desk.") in (0, 1, 2, len(data) - 1)
                else ("OTHER" if task == "local_tariff" else "REJECT")
                for k, text in data.items()
            }, {}
        assert task == "local_recovery"
        return {
            k: {
                "offer": "SHARE" if text.count("Desk.") == 1 else "UNIT",
                "status": "WITHDRAWN" if text.count("Desk.") == 2 else "UNSTATED",
            }
            for k, text in data.items()
        }, {}

    search, leads = await run(monkeypatch, policy, infer, reverse)
    assert len(calls) == 3 and search.model.events[0]["status"] == "UNAVAILABLE"
    assert {r.key for r in leads} == {typed(0).key, typed(len(search.rows) - 1).key}
    assert all(
        r.match_group == "NEEDS_VERIFICATION" and r.availability == "UNCONFIRMED" for r in leads
    )
    assert all(
        any(f.field == "budget.max" and f.status == "UNKNOWN" for f in r.criteria_findings)
        for r in leads
    )


@pytest.mark.parametrize("policy", ["standard", "hybrid"])
@pytest.mark.parametrize(
    "failure",
    ["inventory", "terms", "separate", "made_up", "changed", "per_person", "wrong_clause"],
)
async def test_lease_proof_and_price_proof_have_different_lifetimes(monkeypatch, policy, failure):
    async def infer(task, data, schema):
        if task == "local_screen":
            quote = PRICE if failure in {"inventory", "terms"} else UNIT
            return {k: {"quote": quote, "kind": "UNIT"} for k in data}, {}
        if task in {"local_tariff", "local_price_review"}:
            return dict.fromkeys(data, "FIXED"), {}
        if task == "local_offers":
            if failure == "inventory":
                raise TimeoutError
            return {
                "offers": [
                    {
                        "unit": UNIT,
                        "rent_quote": PRICE,
                        "period": "month",
                        "monthly_vnd": 3500000,
                        "state": "SHARE" if failure == "per_person" else "OPEN",
                        "exception": None,
                    }
                ],
                "charges": "UNKNOWN",
                "coverage": "",
                "per_unit": None,
                "per_person": None,
            }, {}
        if task == "local_recovery":
            return {k: {"offer": "UNIT", "status": "UNSTATED"} for k in data}, {}
        assert task == "local_statement"
        if failure == "terms":
            raise TimeoutError
        return {
            "unit": "Penthouse" if failure == "made_up" else UNIT,
            "mode": "FIXED",
            "rent_quote": "0." if failure == "wrong_clause" else PRICE,
            "amount_vnd": 4800000 if failure == "changed" else 3500000,
            "months": 1,
            "fees": [],
            "coverage": "",
        }, {}

    search, leads = await run(monkeypatch, policy, infer)
    focus = typed(0).key
    if failure in {"made_up", "changed", "per_person", "wrong_clause"}:
        assert focus not in {r.key for r in leads}
    else:
        row = next(r for r in leads if r.key == focus)
        assert row.match_group == "NEEDS_VERIFICATION"
        assert any(f.field == "budget.max" and f.status == "UNKNOWN" for f in row.criteria_findings)
        assert search.model.outcomes[focus] in {
            "MISSING_UNIT",
            "EXTRACT_FAILED",
            "READ_FAILED",
            "RECOVERED_SCOPE",
        }


@pytest.mark.parametrize("policy", ["standard", "hybrid"])
async def test_worker_restarts_after_lost_group_with_no_extra_call(monkeypatch, policy):
    from app.research_intelligence import ResearchModel

    monkeypatch.setenv("F02_READER_POLICY", policy)
    events, receipts = [], {}

    class Journal:
        def reserve_model(self, task, key):
            assert len(events) < 3
            assert all(event["key"] != key for event in events)
            events.append({"key": key, "task": task, "status": "STARTED"})
            return True

        def complete_model(self, event, receipt):
            events[-1] = event
            if receipt:
                receipts[event["key"]] = receipt

    async def infer(task, data, schema):
        if len(events) == 1:
            raise TimeoutError
        if task == "local_tariff":
            return {
                k: "FIXED" if text.count("desk") == 0 else "OTHER" for k, text in data.items()
            }, {}
        assert task == "local_recovery"
        return {k: {"offer": "UNIT", "status": "UNSTATED"} for k in data}, {}

    docs = [
        (typed(i), f"Private room. {PRICE}" + " desk" * i)
        for i in range(SCREEN_CAPACITY + 2 if policy == "hybrid" else 3)
    ]

    async def execute():
        search = example()
        search.model = ResearchModel(Journal(), local=infer)
        search.model.events = list(events)
        search.model.receipts = dict(receipts)
        for row, body in docs:
            (parsed,) = await search.read_document(row, body)
            search.rows[parsed.key] = parsed
        await search.verify_pending(opportunistic=False)
        return search.snapshot()[0]["leads"]

    leads = await execute()
    assert [r.key for r in leads] == [docs[0][0].key]
    assert len(events) == 3 and len(receipts) == 2
    events[0]["status"] = "STARTED"
    assert await execute() == leads
    assert len(events) == 3


async def test_identical_title_and_body_do_not_repeat_a_lost_request(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "hybrid")
    search = example()
    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        if task == "local_tariff":
            raise TimeoutError
        if task == "local_price_review":
            return {k: "FIXED" if k == "ad1" else "REJECT" for k in data}, {}
        assert task == "local_recovery"
        return {k: {"offer": "UNIT", "status": "UNSTATED"} for k in data}, {}

    search.model.local = infer
    for i in range(SCREEN_CAPACITY + 1):
        body = f"Private flat {i}. {PRICE}"
        (row,) = await search.read_document(typed(i).model_copy(update={"title": body}), body)
        search.rows[row.key] = row
    await search.verify_pending(opportunistic=False)
    assert calls == ["local_tariff", "local_price_review", "local_recovery"]
    assert [r.match_group for r in search.snapshot()[0]["leads"]] == ["NEEDS_VERIFICATION"]


@pytest.mark.parametrize("loss", ["local_offers", "local_statement"])
async def test_interruption_does_not_attach_an_unrelated_amount_to_a_scope(loss):
    search = example()
    body = "Looking for a suite. My allowance is 3,500,000 VND/month."
    row = typed(0).model_copy(
        update={"scope_excerpt": "Looking for a suite.", "unit_scope_pending": False}
    )

    async def infer(task, data, schema):
        if task == loss:
            raise TimeoutError
        assert task == "local_offers"
        return {
            "offers": [
                {
                    "unit": "suite",
                    "rent_quote": "3,500,000 VND/month",
                    "period": "month",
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

    search.model.local = infer
    (result,) = await search.model.normalize(row, body)
    assert search.model.events[-1]["status"] == "UNAVAILABLE"
    assert result.unit_scope_pending and result.scope_excerpt is None


async def test_remaining_pass_can_veto_a_nonmonthly_price_after_inventory_timeout(monkeypatch):
    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        if task == "local_tariff":
            return dict.fromkeys(data, "FIXED"), {}
        if task == "local_offers":
            raise TimeoutError
        assert task == "local_price_review"
        assert len(data) == 1
        return dict.fromkeys(data, "REJECT"), {}

    search, leads = await run(monkeypatch, "hybrid", infer)
    assert calls == ["local_tariff", "local_offers", "local_price_review"]
    assert search.model.outcomes[typed(0).key] == "PRICE_UNBOUND"
    assert typed(0).key not in {r.key for r in leads}
    assert all(row.match_group == "NEEDS_VERIFICATION" for row in leads)
