"""An offer is the unit of evidence, a sentence is only a location within it."""

import pytest
from test_batch_binding import typed
from test_linked_reader import audit
from test_source_scope import example


@pytest.mark.parametrize("loss", range(4))
@pytest.mark.parametrize("swap", [False, True])
@pytest.mark.parametrize(
    "relation,exception,accept",
    [
        ("SINGLE", "NONE", True),
        ("SINGLE", "EXTRAS", True),
        ("MULTIPLE", "NONE", False),
        ("SINGLE", "RENT", False),
        ("SINGLE", "UNKNOWN", False),
        ("UNKNOWN", "NONE", False),
    ],
)
async def test_independent_audit_controls_binding(
    monkeypatch, loss, swap, relation, exception, accept
):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    search = example()
    (row,) = await search.read_document(
        typed(0), "Studio with a terrace. This apartment is furnished. Rent 3,500,000 VND/month."
    )
    search.rows[row.key] = row
    history = []

    async def infer(task, data, schema):
        history.append(task)
        if len(history) == loss:
            raise TimeoutError
        if task == "local_lease_audit":
            return audit(data, relation=relation, exception=exception, line=1), {}
        noun = ("Studio", "apartment")[(task in {"local_counterparty", "local_offer_state"}) ^ swap]
        if task == "local_offer_state":
            return {k: {"state": "PRIVATE", "dwelling": noun} for k in data}, {}
        return {k: {"billing": "REGULAR", "kind": "HOME", "dwelling": noun} for k in data}, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    leads = search.snapshot()[0]["leads"]
    assert len(history) <= 3
    assert [r.match_group for r in leads] == (["MATCHES_LISTING"] if accept else [])
    if accept:
        assert leads[0].scope_excerpt in ("Studio with a terrace.", "This apartment is furnished.")


@pytest.mark.parametrize(
    "other,exception,charges,accepted",
    [
        ("Cleaning 200,000 VND/person.", "EXTRAS", "SERVICES", True),
        ("Cleaning 200,000 VND/person.", "NONE", "NONE", False),
        ("Utilities 200,000 VND/room.", "NONE", "SERVICES", True),
        ("Reduced rent 200,000 VND/room.", "NONE", "RENT", False),
        ("Alternative 2,000,000 VND/room/month.", "EXTRAS", "SERVICES", False),
        ("Alternative 2,000,000 VND/room per month.", "EXTRAS", "SERVICES", False),
        ("Cleaning 200,000 VND/person.", "RENT", "SERVICES", False),
        ("Another rent 2,000,000 VND/month.", "EXTRAS", "SERVICES", False),
        ("Another option 2,000,000 VND.", "EXTRAS", "SERVICES", False),
    ],
)
async def test_other_amounts_need_distinct_dimensions_and_positive_attribution(
    monkeypatch, other, exception, charges, accepted
):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    search = example()
    (row,) = await search.read_document(typed(0), "Flat 3,500,000 VND/month. " + other)
    search.rows[row.key] = row

    async def infer(task, data, schema):
        if task == "local_rate_audit":
            return {
                k: {**v, "charges": charges}
                for k, v in audit(data, exception=exception, line=1).items()
            }, {}
        if task == "local_offer_state":
            return {k: {"state": "PRIVATE", "dwelling": "Flat"} for k in data}, {}
        return {k: {"billing": "REGULAR", "kind": "HOME", "dwelling": "Flat"} for k in data}, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    assert bool(search.snapshot()[0]["leads"]) is accepted


async def test_unpriced_peer_cannot_bypass_price_audit(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    search = example()
    samples = ("Flat 3,500,000 VND/month. First period waived.", "Loft with a balcony.")
    for i, body in enumerate(samples):
        (row,) = await search.read_document(typed(i), body)
        search.rows[row.key] = row

    async def infer(task, data, schema):
        assert task == "local_lease_audit"
        assert len(data) == 1
        return audit(data, exception="RENT", line=1), {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    assert search.model.outcomes[typed(0).key] == "REJECTED_EXCEPTION_RENT"
    assert search.rows[typed(1).key].unit_scope_pending
    assert not search.snapshot()[0]["leads"]


async def test_interrupted_audit_retry_is_charged_once_and_restored(monkeypatch):
    from test_linked_reader import MemoryJournal

    from app.research_intelligence import ResearchModel
    from app.research_linked import audit_schema

    monkeypatch.setenv("F02_READER_POLICY", "linked")
    journal = MemoryJournal()

    async def infer(task, data, schema):
        if not journal.events:
            raise TimeoutError
        return audit(data, exception="RENT", line=1), {}

    args = (
        "local_lease_audit",
        {"1": "Flat. Rent changes later."},
        audit_schema(("1",)),
        lambda x: x,
    )
    reader = ResearchModel(journal, local=infer)
    assert not await reader.call(*args, retry_transport=True)
    assert not await reader.call(*args)
    result = await reader.call(*args, retry_transport=True)
    assert getattr(result, "1").exception == "RENT"
    assert len({e["key"] for e in journal.events}) == 2
    other = ResearchModel(journal, local=infer)
    other.receipts = journal.receipts
    other.events = list(journal.events)
    other.disabled = True
    assert not await other.call(*args)
    assert await other.call(*args, retry_transport=True) == result
    assert len(journal.events) == 2


@pytest.mark.parametrize("failure", ["timeout", "invalid", "bad_ref"])
async def test_missing_audit_cannot_be_outvoted(monkeypatch, failure):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    search = example()
    (row,) = await search.read_document(typed(0), "Flat for rent 3,500,000 VND/month.")
    search.rows[row.key] = row

    async def infer(task, data, schema):
        assert task == "local_lease_audit"
        if failure == "timeout":
            raise TimeoutError
        if failure == "invalid":
            return {}, {}
        return audit(data, line=99), {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    assert not search.snapshot()[0]["leads"]
    assert len(search.model.events) == (2 if failure == "timeout" else 1)


@pytest.mark.parametrize(
    "query,expected",
    [
        ("Long Biên, Hà Nội", "UNKNOWN"),
        ("Hoàn Kiếm, Hà Nội", "UNKNOWN"),
        ("Quận Long Biên, Hà Nội", "PASS"),
        ("Phường Hoàn Kiếm, Hà Nội", "PASS"),
        ("Hà Nội", "PASS"),
    ],
)
def test_homonymous_administrative_levels_are_not_interchangeable(query, expected):
    from app.publisher_locality import compare_locality

    assert compare_locality(query, "Phường Hoàn Kiếm, Long Biên", "Hà Nội", None)[0] == expected


@pytest.mark.parametrize("loss", range(4))
async def test_linked_batch_separates_discount_from_fees_under_loss(monkeypatch, loss):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    search = example()
    ads = (
        "Home with garden. Rent 3,500,000 VND/month. Electricity 1,500 VND/unit.",
        "Studio 3,500,000 VND/month. Utilities 80,000 VND/person. Final month waived.",
        "Apartment at 3,500,000 VND/month. Annual lease.",
        "Room at 3,500,000 VND.",
    )
    for i, ad in enumerate(ads):
        (row,) = await search.read_document(typed(i), ad)
        search.rows[row.key] = row
    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        if len(calls) == loss:
            raise TimeoutError
        if task == "local_rate_audit":
            out = {}
            assert len(data) == 3
            for key, text in data.items():
                i = next(i for i, a in enumerate(ads) if a.split(".")[0] in text)
                out[key] = {
                    "charges": ("SERVICES", "SERVICES", "UNKNOWN")[i],
                    "exception": ("NONE", "RENT", "NONE")[i],
                    "relation": "SINGLE",
                    "subject_line": 1,
                }
            return out, {}
        assert ads[1] not in data.values()
        if task == "local_offer_state":
            return {
                k: {"state": "PRIVATE", "dwelling": text.split()[0]} for k, text in data.items()
            }, {}
        assert task in {"local_rate_entitlement", "local_counterparty"}
        return {
            k: {"billing": "REGULAR", "kind": "HOME", "dwelling": text.split()[0]}
            for k, text in data.items()
        }, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    assert len(calls) == 3
    assert {row.key for row in search.snapshot()[0]["leads"]} == {typed(0).key, typed(2).key}


def test_charge_review_calls_out_source_amount_without_erasing_exceptions():
    from app.research_linked import payment_context

    lines = {
        "1": "Apartment.",
        "2": "Rent 3,500,000 VND/month.",
        "3": "Power 3,000 VND/kWh.",
        "4": "First month waived.",
    }
    result = payment_context(lines)
    assert result["monthly_amount_line"] == "2"
    assert list(result["publication"].items()) == list(lines.items())
    conflict = {**lines, "5": "Then 4,500,000 VND/month."}
    assert payment_context(conflict) == conflict


@pytest.mark.parametrize(
    "text",
    [
        "Apartment available. Rent by negotiation.",
        "Lease 3,500,000 VND/month, then 5,000,000 VND/month.",
        "Flat 3,500,000 VND/month. Flat 3,500,000 VND/month.",
    ],
)
def test_review_does_not_choose_among_missing_or_competing_amounts(text):
    from app.research_binding import indexed_packet
    from app.research_linked import payment_context

    lines = indexed_packet({"ad": text})["ad"]
    assert payment_context(lines) == lines
