"""Regression tests against publisher permutations and independently grounded evidence."""

import httpx
import pytest
from test_evidence_engine import lead

from app.research_helprent import LISTINGS, SOURCE
from app.research_normalize import Review, Statement, bind_statement
from app.research_plan import form_search_document
from app.research_reads import PublisherReads
from app.research_scheduler import Action, Search


async def observed(op, source, serve, engine):
    class Only(Search):
        def seed(self):
            self.enqueue(Action(op, op, "area", source))

    doc = form_search_document({"items": {}}, area="Da Nang", max_rent_vnd=4100000)
    search = Only(4100000, "", doc, engine, None, None)
    if search.model:
        search.model.local = search.model.ask = None
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as http:
        return await search.run(PublisherReads(http, discovery_budget=3, detail_budget=4), None)


@pytest.mark.parametrize("engine", ["baseline", "evidence", "normalized"])
async def test_changed_monthly_price_never_recommends_stale_card(engine):
    card = {
        "id": "u",
        "title": "Rental",
        "city": "Da Nang",
        "district": "Delta",
        "price": 3100000,
        "price_unit": "VND/month",
        "url": "https://eno.vn/listings/u",
        "status": "active",
        "subcategory": "apartment-rental",
        "listing_type": "rent",
    }

    def serve(req):
        data = (
            {"listings": [card]}
            if b"search_listings" in req.content
            else {"listing": dict(card, price=7200000)}
        )
        return httpx.Response(200, json={"result": {"structuredContent": data}})

    report = await observed("eno", "eno.vn", serve, engine)
    assert not report["leads"]
    assert report["incomplete"]
    assert any(x["status"] == "PARTIAL" for x in report["sources"])


def apartment(name, price):
    return {
        "type": "apartment",
        "slug": name,
        "price_month": price,
        "currency": "VND",
        "city": "Da Nang",
        "city_slug": "danang",
        "district": "Delta",
        "term": "long",
        "url": f"https://helprentdanang.com/danang/rentals/apartment/{name}/",
    }


@pytest.mark.parametrize("reverse", [False, True])
async def test_conflicting_siblings_quarantined_before_filter_and_valid_sibling_kept(reverse):
    cards = [apartment("u", 3300000), apartment("u", 7300000), apartment("v", 3400000)]

    def serve(req):
        if str(req.url).partition("?")[0] == LISTINGS:
            return httpx.Response(200, json={"results": cards[::-1] if reverse else cards})
        return httpx.Response(200, json=cards[0] if req.url.path.endswith("/u/") else cards[2])

    report = await observed("helprent", SOURCE, serve, "normalized")
    assert report["incomplete"]
    assert [r.publication_id for r in report["leads"]] == ["v"]


async def test_broken_json_is_not_complete_coverage():
    def serve(req):
        if str(req.url).partition("?")[0] == LISTINGS:
            return httpx.Response(200, json={"results": [apartment("a", 3200000)]})
        return httpx.Response(200, text="broken")

    report = await observed("helprent", SOURCE, serve, "normalized")
    assert report["incomplete"] and report["sources"][0]["status"] != "OK"


def test_manufactured_payment_period_does_not_turn_deposit_into_rent():
    body = "Flat. Deposit 10,500,000 VND. Monthly rent to be agreed."
    claim = Statement(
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
        monthly_peak_vnd=3500000,
        extra_per_unit_vnd=None,
        extra_per_person_vnd=None,
    )
    row, _ = bind_statement(lead(), body, claim, audit)
    assert row.evidence != "MONTHLY_MENTION"


def test_no_fee_agreement_without_independent_coverage_span():
    from app.research_local import price_candidates
    from app.research_terms import Check, Terms, reconcile

    body = "Flat 3.5 million monthly. Other charges to be agreed."
    fact = price_candidates(lead(), body)[0]
    terms = Terms(
        choice=1,
        rent="EXACT_UNIT",
        dwelling="Flat",
        period="monthly",
        fees=[],
        completeness="Other charges to be agreed.",
    )
    check = Check(
        choice=1,
        whole_month=True,
        base_rent_vnd=3500000,
        complete=True,
        extra_per_unit_vnd=0,
        extra_per_person_vnd=0,
    )
    assert not reconcile(lead(), body, fact, terms, check).fee_coverage_quote


@pytest.mark.parametrize("state", ["CONDITIONAL", "TAKEN", "SHARE", "UNKNOWN"])
async def test_noncurrent_or_restricted_ad_cannot_borrow_base_price(state):
    from app.research_intelligence import ResearchModel

    body = "Unit S1 rent 3,500,000 VND monthly. A condition applies."

    async def local(task, data, schema):
        assert "candidate" not in data
        if task == "local_offers":
            return {
                "offers": [
                    {
                        "unit": "S1",
                        "state": state,
                        "exception": "A condition applies.",
                        "monthly_vnd": 3500000,
                        "period": "monthly",
                        "rent_quote": body.split(".")[0],
                    }
                ],
                "coverage": "",
                "charges": "UNKNOWN",
                "per_unit": None,
                "per_person": None,
            }, {}
        raise AssertionError(task)

    model = ResearchModel(None, local=local)
    rows = await model.normalize(lead(), body)
    assert all(row.evidence != "MONTHLY_MENTION" for row in rows)
    assert len(model.events) == 1


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("other_state", ["OPEN", "TAKEN"])
async def test_multi_unit_offer_neither_borrows_sibling_features_nor_uses_order(
    reverse, other_state
):
    from app.research_intelligence import ResearchModel

    rent = "Studio K9 costs 3,500,000 VND monthly"
    other = "Studio K2 costs 5,800,000 VND monthly"
    note = "Studio K2 has been taken"
    body = ". ".join([rent, other, note] if other_state == "TAKEN" else [rent, other])
    records = [
        {
            "unit": "Studio K9",
            "period": "monthly",
            "rent_quote": rent,
            "monthly_vnd": 3500000,
            "state": "OPEN",
            "exception": None,
        },
        {
            "unit": "Studio K2",
            "period": "monthly",
            "rent_quote": other,
            "monthly_vnd": 5800000,
            "state": other_state,
            "exception": note if other_state == "TAKEN" else None,
        },
    ]

    async def local(task, data, schema):
        if task == "local_offers":
            return {
                "offers": records[::-1] if reverse else records,
                "coverage": "",
                "charges": "UNKNOWN",
                "per_unit": None,
                "per_person": None,
            }, {}
        assert task == "local_statement"
        return {
            "unit": "Studio K9",
            "rent_quote": rent,
            "amount_vnd": 3500000,
            "months": 1,
            "mode": "FIXED",
            "fees": [],
            "coverage": "",
        }, {}

    model = ResearchModel(None, local=local)
    (row,) = await model.normalize(lead(floor_area_m2=83), body)
    if other_state == "TAKEN":
        assert row.room_code == "Studio K9" and row.floor_area_m2 is None
        assert row.evidence == "MONTHLY_MENTION" and row.physical_unit is None
    else:
        assert row.review_reason == "MULTIPLE" and row.evidence != "MONTHLY_MENTION"


async def test_weak_auxiliary_measurement_does_not_override_bound_area():
    doc = form_search_document({"items": {}}, max_rent_vnd=4100000)
    doc["items"]["floor_area.min"] = {"state": "KNOWN", "strength": "HARD", "value": 25}
    search = Search(4100000, "", doc, "normalized", None, None)
    search.model.local = None
    for suffix in ("", " A private balcony measures 7 m².", " Balcony 7 m², kitchen 8 m²."):
        (row,) = await search.read_document(
            lead(floor_area_m2=30), "Flat 3.5 million monthly." + suffix
        )
        assert row.floor_area_m2 == 30 and row.review_reason is None


def test_resume_receipt_holds_only_indices_and_verified_enumerations():
    from app.research_offer_reader import Inventory, decode_receipt, encode_receipt

    words = "Unit F7 costs 2,760,000 VND monthly"
    offer = {
        "unit": "Unit F7",
        "state": "OPEN",
        "exception": None,
        "period": "monthly",
        "monthly_vnd": 2760000,
        "rent_quote": words,
    }
    book = Inventory(offers=[offer], coverage="", charges="UNKNOWN", per_unit=None, per_person=None)
    data = {"title": "Rental", "text": words}
    receipt = encode_receipt(book, data)
    assert words not in str(receipt) and "F7" not in str(receipt)
    assert Inventory.model_validate(decode_receipt(receipt, data)) == book
    assert encode_receipt(book, {"title": "Rental", "text": "Different unit"}) is None


@pytest.mark.parametrize("reverse", [True, False])
def test_merge_never_turns_price_disagreement_into_a_recommendation(reverse):
    from app.listing_evidence import price_dispute

    row = lead(published_region="Da Nang")
    disputed = row.model_copy(update=price_dispute(3500000, 7800000))
    doc = form_search_document({"items": {}}, max_rent_vnd=4000000, area="Da Nang")
    s = Search(4000000, "Da Nang", doc, "normalized", None, None)
    rows = [row, disputed]
    s.rows = {str(i): r for i, r in enumerate(reversed(rows) if reverse else rows)}
    result = s.snapshot()[0]
    assert not result["leads"]


async def test_observer_isolates_different_versions_of_same_ad(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools" / "f02_eval"))
    from f02_normalized_trial import Observer

    class Reader:
        async def read_document(self, *args):
            return []

    for texts in (("Whole unit", "Bed only"), ("Bed only", "Whole unit")):
        r = lead()
        pool = {}
        observer = Observer()
        for text in texts:
            search = Reader()
            observer.watch(search, {})
            await search.read_document(r, text)
            observer.packet(pool, "review", [], r)
        observer.complete(pool)
        assert sorted(x["context"] for x in pool.values()) == ["Bed only", "Whole unit"]
