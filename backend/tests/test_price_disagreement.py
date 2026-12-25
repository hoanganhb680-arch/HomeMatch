"""Scope evidence alone is insufficient to select between two advertised prices."""

import pytest
from test_batch_binding import typed
from test_source_scope import example

from app.research_binding import conversion_candidate
from app.research_queue import unique_card_amount


@pytest.mark.parametrize(
    ("title", "description"),
    [
        ("Flat", "Studio 3,5 million monthly. Correction 6.500.000 VND/month."),
        ("Flat", "Studio 3,500,000 VND monthly. Current rent 6 triệu/tháng."),
        ("Flat 6.500.000 VND/month", "Studio 3,5 million monthly."),
        ("Flat", "Studio 3,500,000 VND monthly. Actual rent 6500000 đ/month."),
    ],
)
async def test_scope_only_must_not_select_stale_price(monkeypatch, title, description):
    monkeypatch.setenv("F02_READER_POLICY", "compact")
    s = example()

    async def classify(task, data, schema):
        if task == "local_screen":
            return {key: {"kind": "UNIT", "quote": "Studio"} for key in data}, {}
        raise TimeoutError

    s.model.local = classify
    for i in range(2):
        row = typed(i).model_copy(update={"title": title})
        (r,) = await s.read_document(row, description)
        s.rows[r.key] = r
    await s.verify_pending(opportunistic=False)
    assert not s.snapshot()[0]["leads"]
    assert len(s.model.events) <= 3


@pytest.mark.parametrize("later", ["6 triệu/tháng", "6500000 đ/month", "6.5 million monthly"])
def test_two_readers_can_agree_on_the_same_obsolete_quote(later):
    from test_evidence_engine import assess, lead

    from app.research_normalize import Review, Statement, bind_statement

    quote = "Flat 3,500,000 VND monthly"
    statement = Statement(
        mode="FIXED",
        unit="Flat",
        rent_quote=quote,
        months=1,
        amount_vnd=3500000,
        fees=[],
        coverage="",
    )
    review = Review(
        basis="UNIT",
        billing="STEADY",
        period="monthly",
        charges="UNKNOWN",
        monthly_peak_vnd=3500000,
        extra_per_unit_vnd=None,
        extra_per_person_vnd=None,
    )
    row, _ = bind_statement(lead(), quote + ". Updated " + later, statement, review)
    assert assess(row, 1)["budget.max"] != "PASS"


@pytest.mark.parametrize("mode", ["screen", "timeout"])
async def test_lower_unclassified_charge_keeps_scope_but_never_proves_budget(monkeypatch, mode):
    monkeypatch.setenv("F02_READER_POLICY", "compact")
    s = example()

    async def classify(task, data, schema):
        if task == "local_screen" and mode == "screen":
            return {k: {"kind": "UNIT", "quote": "Apartment"} for k in data}, {}
        if task == "local_price_review":
            return dict.fromkeys(data, "FIXED"), {}
        if task == "local_recovery":
            return {k: {"offer": "UNIT", "status": "UNSTATED"} for k in data}, {}
        raise TimeoutError

    s.model.local = classify
    for i in range(2):
        (row,) = await s.read_document(
            typed(i), "Apartment 3,5 triệu/tháng. Access card service 72 nghìn/month."
        )
        s.rows[row.key] = row
    await s.verify_pending(opportunistic=False)
    report = s.snapshot()[0]
    assert len(report["leads"]) == 2
    for row in report["leads"]:
        assert row.match_group == "NEEDS_VERIFICATION"
        budget = next(f for f in row.criteria_findings if f.field == "budget.max")
        assert budget.status == "UNKNOWN"


@pytest.mark.parametrize("correction", ["", ", new rent 6500000 VND/month"])
def test_a_validated_fee_only_explains_its_own_number(correction):
    from test_evidence_engine import assess, lead

    from app.research_normalize import Review, Statement, bind_statement

    price = "Flat 3,500,000 VND monthly"
    fee = "Maintenance 125000 VND/month" + correction
    statement = Statement(
        mode="FIXED",
        unit="Flat",
        rent_quote=price,
        months=1,
        amount_vnd=3500000,
        fees=[{"basis": "UNIT", "quote": fee, "number": "125000", "scale": 1}],
        coverage="",
    )
    review = Review(
        basis="UNIT",
        billing="STEADY",
        period="monthly",
        charges="UNKNOWN",
        monthly_peak_vnd=3500000,
        extra_per_unit_vnd=125000,
        extra_per_person_vnd=None,
    )
    row, _ = bind_statement(lead(), price + ". " + fee, statement, review)
    assert (assess(row, 1)["budget.max"] == "PASS") == (not correction)


def test_conversion_cannot_hide_separate_monthly_amount():
    pair = "Rent £127/month\nConverted at 27,550 VND per £"
    assert not conversion_candidate(pair + "\nUpdated 6,500,000 VND/month", 3500000, 4000000)


def test_dimensioned_utility_and_address_do_not_compete_with_monthly_price():
    assert unique_card_amount(typed(1), "Flat 12. Studio 3,5 million monthly. 4000 đ/kWh.")
