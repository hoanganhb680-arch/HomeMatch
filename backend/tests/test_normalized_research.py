import pytest
from test_evidence_engine import assess, lead

from app.research_intelligence import ResearchModel
from app.research_matching import assess_leads
from app.research_normalize import Review, Statement, bind_statement


def normalize(
    text, periods=1, amount=3500000, price=3500000, mode="FIXED", audit=None, subject="Flat"
):
    row = lead(rent_vnd=price, published_monthly_vnd=price)
    first = Statement(
        mode=mode,
        unit=subject,
        rent_quote=text,
        amount_vnd=amount,
        months=periods,
        fees=[],
        coverage="",
    )
    second = Review(
        period="months" if periods > 1 else "monthly",
        basis="UNIT",
        monthly_peak_vnd=audit or amount // periods,
        extra_per_unit_vnd=None,
        extra_per_person_vnd=None,
        billing="STEADY",
        charges="UNKNOWN",
    )
    return bind_statement(row, text, first, second)[0]


def test_normalize_whole_period_only_on_exact_division_and_independent_agreement():
    quote = "Flat 10,500,000 quarterly, divided into three equal months"
    assert assess(normalize(quote, 3, 10500000), 1)["budget.max"] == "PASS"
    assert assess(normalize(quote, 3, 10500000, audit=10500000), 1)["budget.max"] == "UNKNOWN"
    assert assess(normalize(quote, 3, 10500001), 1)["budget.max"] == "UNKNOWN"
    assert assess(normalize("Flat 8,100,000 quarterly", 3, 10500000), 1)["budget.max"] == "UNKNOWN"


def test_peak_can_only_disprove_ceiling_and_must_be_cited():
    text = "Flat 3.5m VND initially, 4,800,000 VND from renewal"
    row = normalize(text, amount=4800000, mode="VARIABLE")
    assert assess(row, 1)["budget.max"] == "DIFFERS"
    assert row.evidence != "MONTHLY_MENTION"
    big = {
        "items": {
            "budget.max": {
                "value": 9000000,
                "state": "KNOWN",
                "strength": "HARD",
                "cost_scope": "RENT_ONLY",
            }
        }
    }
    assert assess_leads([row], big, "")[0].match_group == "NEEDS_VERIFICATION"
    assert assess(normalize(text, amount=5800000, mode="VARIABLE"), 1)["budget.max"] == "UNKNOWN"


def test_source_subject_and_monthly_card_are_independent_requirements():
    assert assess(normalize("3.5 million monthly"), 1)["budget.max"] == "UNKNOWN"
    assert (
        assess(normalize("Flat 3.5 million monthly", price=2450000), 1)["budget.max"] == "UNKNOWN"
    )


async def test_no_eligible_provider_no_io():
    async def forbid(*args):
        raise AssertionError("unauthorized call")

    model = ResearchModel(None, local=forbid)
    row = lead(url="https://example.org", source="unlisted")
    assert await model.normalize(row, "Flat 3.5 million monthly") == [row]
    assert not model.events


async def test_district_filter_falls_back_and_never_reads_wrong_district():
    import httpx

    from app.research_helprent import LISTINGS, read_helprent
    from app.research_reads import PublisherReads

    def card(slug, district):
        return {
            "slug": slug,
            "district": district,
            "city": "Da Nang",
            "city_slug": "danang",
            "term": "long",
            "currency": "VND",
            "price_month": 6000000,
            "type": "apartment",
            "url": f"https://helprentdanang.com/danang/rentals/apartment/{slug}/",
        }

    def handle(req):
        if str(req.url).split("?")[0] == LISTINGS:
            assert req.url.params.get("district") in {"delta", None}
            return httpx.Response(
                200,
                json={
                    "results": []
                    if "district" in req.url.params
                    else [card("x", "Beta"), card("a", "Delta")]
                },
            )
        assert req.url.path.endswith("/a/")
        return httpx.Response(
            200, json=card("a", "Delta") | {"description": "Flat monthly rent 6 million"}
        )

    async def verify(row, body, **kwargs):
        assert "6 million" in body
        return [row]

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        reads = PublisherReads(client, discovery_budget=2, detail_budget=1)
        count, rows = await read_helprent(
            reads,
            7000000,
            {"items": {}},
            structured_only=True,
            district="Quận Delta",
            reader=verify,
        )
        assert count == 2 and [r.publication_id for r in rows] == ["a"]
        assert len(reads.actions) == 3


async def test_monthly_statement_reconciles_different_periods_without_transmitting_profile(
    monkeypatch,
):
    from app.research_plan import form_search_document
    from app.research_runtime import configured_engine
    from app.research_scheduler import Search

    monkeypatch.delenv("F02_RESEARCH_ENGINE", raising=False)
    assert configured_engine() == "normalized"
    monkeypatch.setenv("F02_RESEARCH_ENGINE", "baseline")
    assert configured_engine() == "baseline"
    monkeypatch.setenv("F02_RESEARCH_ENGINE", "normalized")
    assert configured_engine() == "normalized"
    text = "Flat 7,000,000 VND every two months. No additional mandatory charges."
    calls = []

    async def local(task, data, schema):
        calls.append(task)
        assert set(data) <= {"title", "lines", "text"} and data["text"] == text
        if task == "local_offers":
            return {
                "offers": [
                    {
                        "unit": "Flat",
                        "period": "every two months",
                        "rent_quote": text.split(".")[0],
                        "monthly_vnd": 3500000,
                        "state": "OPEN",
                        "exception": None,
                    }
                ],
                "charges": "NONE",
                "coverage": "No additional mandatory charges.",
                "per_unit": 0,
                "per_person": 0,
            }, {}
        if task == "local_statement":
            return {
                "mode": "FIXED",
                "unit": "Flat",
                "rent_quote": text.split(".")[0],
                "amount_vnd": 7000000,
                "months": 2,
                "fees": [],
                "coverage": "No additional mandatory charges.",
            }, {}
        return {
            "basis": "UNIT",
            "billing": "STEADY",
            "monthly_peak_vnd": 3500000,
            "charges": "NONE",
            "extra_per_person_vnd": None,
            "extra_per_unit_vnd": None,
        }, {}

    doc = form_search_document({"items": {}}, max_rent_vnd=4000000)
    search = Search(4000000, "", doc, "normalized", None, None)
    assert search.model.ask is None
    search.model.local = local
    (first,) = await search.read_document(lead(), text)
    assert assess(first, 2) == {
        "occupant_count": "UNKNOWN",
        "budget.max": "PASS",
        "budget.total_max": "PASS",
    }
    assert calls == ["local_offers", "local_statement"]
    (second,) = await search.read_document(lead(), text)
    assert second.evidence == "UNCERTAIN_DETAIL"
    assert len(calls) == 2


async def test_reader_abstains_when_cost_scope_is_disputed_or_source_not_eligible():
    from test_evidence_engine import RENT

    async def local(task, data, schema):
        if task == "local_offers":
            return {
                "offers": [
                    {
                        "unit": "phòng",
                        "period": "tháng",
                        "rent_quote": RENT,
                        "monthly_vnd": 3500000,
                        "state": "OPEN",
                        "exception": None,
                    }
                ],
                "charges": "UNKNOWN",
                "coverage": "",
                "per_unit": 190000,
                "per_person": None,
            }, {}
        if task == "local_statement":
            return {
                "mode": "FIXED",
                "unit": "phòng",
                "rent_quote": RENT,
                "amount_vnd": 3500000,
                "months": 1,
                "fees": [],
                "coverage": "Phí đóng riêng.",
            }, {}
        assert task == "local_audit"
        return {
            "basis": "UNIT",
            "billing": "STEADY",
            "monthly_peak_vnd": 3500000,
            "charges": "UNKNOWN",
            "extra_per_person_vnd": None,
            "extra_per_unit_vnd": None,
        }, {}

    model = ResearchModel(None, local=local)
    row = lead()
    assert await model.normalize(row, RENT + " test@example.org") == [row] and not model.events
    assert await model.normalize(row, "Call for pricing") == [row] and not model.events
    (rent,) = await model.normalize(row, RENT + " Phí đóng riêng.")
    assert len(model.events) == 3
    assert assess(rent, 1) == {
        "occupant_count": "UNKNOWN",
        "budget.max": "PASS",
        "budget.total_max": "UNKNOWN",
    }


def test_amount_binding_fails_closed_for_substrings_and_nonintegral_division():
    for months in range(2, 13):
        monthly = 3245111
        total = monthly * months
        valid = normalize(f"Flat {total} VND divided into {months} months", months, total, monthly)
        assert assess(valid, 1)["budget.max"] == "PASS"
        for source, extracted in [(total + 1, total + 1), (10 * total, total)]:
            rejected = normalize(
                f"Flat {source} VND divided into {months} months", months, extracted, monthly
            )
            assert assess(rejected, 1)["budget.max"] == "UNKNOWN"


async def test_evidence_queue_scores_whole_pool_before_first_inference():
    from app.research_plan import form_search_document
    from app.research_queue import EvidenceQueue
    from app.research_scheduler import Search

    doc = form_search_document({"items": {}}, max_rent_vnd=4200000)
    doc["items"]["floor_area.min"] = {"state": "KNOWN", "strength": "HARD", "value": 23}
    calls = []

    class Reader:
        async def call(self, task, data, schema, parse):
            assert task == "local_screen"

        def __init__(self):
            self.outcomes = {}
            self.events = []
            self.receipts = {}

        async def normalize(self, row, body, **kwargs):
            calls.append(row.key)
            return [row]

    for sequence in [("a", "b", "c"), ("c", "b", "a")]:
        search = Search(4200000, "", doc, "normalized", None, None)
        queue = EvidenceQueue()
        for id_ in sequence:
            row = lead(
                url=f"https://trohanoi.com/ha-noi/area/flat.{id_}",
                floor_area_m2=29 if id_ != "a" else None,
            )
            search.rows[row.key] = row
            queue.offer(
                row,
                "Rent for flat 3.5 million monthly"
                if id_ != "b"
                else "Flat, 30 metres from the sea",
                None,
            )
        assert not calls
        await queue.resolve(search, Reader())
        assert calls[0].endswith(".c")
        calls.clear()


def test_weak_measurement_never_promotes_and_conflicting_area_is_reviewed():
    from app.research_queue import suspect_measurement

    for text in ("studio 18 sqm", "Unit 10.5 m²", "Room size 21 m2"):
        assert suspect_measurement(lead(), text, 23)
    assert not suspect_measurement(lead(), "Apartment 91 m²", 23)
    assert not suspect_measurement(lead(), "29 minutes from university", 30)
    assert not suspect_measurement(lead(), "Apartment 9 m²", None)


async def test_screening_requires_verbatim_evidence_from_same_ad_and_cannot_upgrade_it():
    from app.research_plan import form_search_document
    from app.research_queue import EvidenceQueue
    from app.research_scheduler import Search

    async def local(task, data, schema):
        assert task == "local_screen"
        assert len(data) == 2
        with pytest.raises(ValueError):
            schema.model_validate({"999": {"kind": "NON_RESIDENTIAL", "quote": "warehouse"}})
        return {i: {"kind": "NON_RESIDENTIAL", "quote": "warehouse"} for i in data}, {}

    search = Search(
        3900000,
        "",
        form_search_document({"items": {}}, max_rent_vnd=3900000),
        "normalized",
        None,
        None,
    )
    search.model.local = local
    queue = EvidenceQueue()
    for ident, text in [
        ("x", "Commercial warehouse only"),
        ("y", "Small residential flat"),
        ("z", "A second warehouse"),
    ]:
        row = lead(url="https://trohanoi.com/ha-noi/area/unit." + ident)
        queue.offer(row, text, None)
        search.model.outcomes[row.key] = "PENDING"
        if ident != "z":
            search.rows[row.key] = row
    await queue.resolve(search, search.model)
    assert [row.review_reason for row in search.rows.values()] == ["NON_RESIDENTIAL", None]
    assert all(row.evidence == "UNCERTAIN_DETAIL" for row in search.rows.values())
    assert "PENDING" not in search.model.outcomes.values()
    assert not queue.pending
    report = search.snapshot()[0]
    assert all(row.review_reason is None for row in report["leads"])
    assert any(row.review_reason == "NON_RESIDENTIAL" for row in report["uncertain"])
    assert len(search.model.events) == 1


@pytest.mark.parametrize("status", [402, 429, 503])
async def test_detail_limit_preserves_observed_siblings_and_stops_source(status):
    import httpx

    from app.research_helprent import LISTINGS, read_helprent
    from app.research_reads import PublisherReads

    def listing(id_):
        return {
            "slug": id_,
            "type": "house",
            "city": "Da Nang",
            "district": "Gamma",
            "city_slug": "danang",
            "price_month": 5200000,
            "term": "long",
            "currency": "VND",
            "url": f"https://helprentdanang.com/danang/rentals/house/{id_}/",
        }

    def serve(req):
        if str(req.url).split("?")[0] == LISTINGS:
            return httpx.Response(200, json={"results": [listing(k) for k in ("aa", "bb", "cc")]})
        if req.url.path.endswith("/aa/"):
            return httpx.Response(200, json=listing("aa") | {"description": "House"})
        assert req.url.path.endswith("/bb/")
        return httpx.Response(status)

    async def read(row, text):
        return [row]

    async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
        reads = PublisherReads(client, discovery_budget=2, detail_budget=6)
        count, rows = await read_helprent(
            reads, 6000000, {"items": {}}, structured_only=True, district="Gamma", reader=read
        )
        assert count == 3 and [row.publication_id for row in rows] == ["aa"]
        assert [a["status"] for a in reads.actions] == [200, 200, status]
