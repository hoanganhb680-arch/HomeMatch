from datetime import UTC, datetime

import pytest

from app.listing_evidence import Lead, PhysicalUnit
from app.research_scheduler import Search


def lead(**options):
    fields = {
        "title": "Studio",
        "url": "https://example.org/one",
        "price_quote": "3800000",
        "source": "test",
        "observed_at": datetime.now(UTC),
        "rent_vnd": 3800000,
        "evidence": "MONTHLY_MENTION",
        "detail_price_quote": "3800000",
        "published_region": "Alpha",
        "floor_area_m2": 25,
    }
    return Lead(**(fields | options))


def request(scope="RENT_ONLY"):
    return {
        "items": {
            "budget.max": {
                "state": "KNOWN",
                "value": 4000000,
                "strength": "HARD",
                "cost_scope": scope,
            }
        }
    }


def test_audit_distinguishes_publications_and_verified_units():
    s = Search(4000000, "", request(), "verified", None, None)
    unit = PhysicalUnit(provider="feed", workspace="w", unit_id="1")
    for n in range(9):
        row = lead(
            url=f"https://example.org/{n}",
            physical_unit=unit if n < 2 else None,
            rent_vnd=5000000 if n == 8 else 3800000,
        )
        s.rows[row.key] = row
    report, _, _ = s.snapshot()
    audit = report["audit"]
    assert audit["assessed"] == 8 and audit["excluded"] == 1
    assert audit["hard_units"] == 1 and audit["hard_offers"] == 7
    assert audit["outside_top"] == 2
    assert audit["top_identified"] == 1
    assert len(report["leads"]) == 5
    assert "https" not in str(audit)


def test_total_is_unknown_without_upper_bound_and_people():
    from app.research_matching import assess_leads

    doc = request("TOTAL_COST")
    row = lead(person_fee_vnd=200000)
    result = assess_leads([row], doc, "")[0]
    assert result.monthly_min_vnd == 4000000 and result.occupants_missing
    assert result.match_group == "NEEDS_VERIFICATION"
    doc["items"]["occupant_count"] = {"value": 2, "state": "KNOWN"}
    result = assess_leads([row], doc, "")[0]
    assert result.match_group == "EXCLUDED"
    assert result.monthly_min_vnd == 4200000


def test_conflicting_location_never_makes_a_verified_shortlist():
    s = Search(None, "Alpha", request(), "verified", None, None)
    for n, region in enumerate(["Alpha", "Beta"]):
        row = lead(
            url=f"https://example.org/{n}",
            published_region=region,
            physical_unit=PhysicalUnit(provider="a", workspace="b", unit_id="1"),
        )
        s.rows[row.key] = row
    assert not s.snapshot()[0]["leads"]


def test_monthly_unit_is_not_whole_room_and_html_title_is_not_evidence():
    from bs4 import BeautifulSoup

    from app.research_pilot import portal_observation

    row = lead(title="20m2", evidence="CARD_ONLY", floor_area_m2=None, detail_price_quote=None)
    subject = {
        "about": {"@type": "Room", "floorSize": {"unitCode": "MTK", "value": 25}},
        "offers": {
            "price": 3800000,
            "priceSpecification": {"price": 3800000, "unitCode": "MON", "priceCurrency": "VND"},
        },
    }
    out = portal_observation(
        BeautifulSoup('<p class="detail-copy">Giá thuê: 3,8 triệu/phòng/tháng</p>', "html.parser"),
        subject,
        row,
        structured_only=True,
    )
    assert out.evidence == "UNCERTAIN_DETAIL" and out.floor_area_m2 == 25
    assert out.published_monthly_vnd == 3800000 and out.area_locator == "about.floorSize"


def evidence(kind, quote, number, scale=1, subject=""):
    return {"kind": kind, "quote": quote, "number": number, "scale": scale, "subject": subject}


def test_reader_single_price_requires_matching_source_and_exact_number():
    from app.research_reader import interpret

    row = lead(evidence="MONTHLY_MENTION", published_monthly_vnd=3800000)
    body = "Thuê cả căn một tháng 3,8 triệu. Phí bắt buộc 150k/người/tháng."
    price = evidence("rent", "Thuê cả căn một tháng 3,8 triệu", "3,8", 1000000)
    fee = evidence("person_fee", "Phí bắt buộc 150k/người/tháng", "150", 1000)
    result = interpret(row, body, [price, fee])
    assert result[0].evidence == "MONTHLY_MENTION"
    assert result[0].suggested_person_fee_vnd == 150000 and not result[0].person_fee_vnd
    assert result[0].detail_price_quote == price["quote"]
    for broken in (
        dict(price, quote="bịa"),
        dict(price, number="3"),
        dict(price, number="8"),
        dict(price, number="3.8"),
        dict(price, number="38e-1"),
    ):
        with pytest.raises(ValueError):
            interpret(row, body, [broken])
    other = interpret(row.model_copy(update={"published_monthly_vnd": None}), body, [price])[0]
    assert other.evidence != "MONTHLY_MENTION"


def test_multiple_subjects_never_exchange_attributes_or_identity():
    from app.research_reader import interpret

    parts = ["A1 3 triệu/tháng", "B2 4 triệu/tháng", "A1 phí 150k", "B2 hết"]
    claims = [
        evidence("rent", parts[0], "3", 1000000, "A1"),
        evidence("rent", parts[1], "4", 1000000, "B2"),
        evidence("unit_fee", parts[2], "150", 1000, "A1"),
    ]
    row = lead(evidence="UNCERTAIN_DETAIL", range_card=True, floor_area_m2=45)
    out = interpret(row, ". ".join(parts), claims)
    assert len(out) == 2 and all(r.physical_unit is None and r.floor_area_m2 is None for r in out)
    assert {r.room_code: r.suggested_room_fee_vnd for r in out} == {"A1": 150000, "B2": None}
    assert all(r.evidence != "MONTHLY_MENTION" for r in out)
    with pytest.raises(ValueError):
        interpret(row, ". ".join(parts), [claims[0], dict(claims[1], subject="A1")])
    out = interpret(
        row, ". ".join(parts), claims + [evidence("unavailable", parts[3], "", 1, "B2")]
    )
    assert [r.room_code for r in out] == ["A1"]


def test_conflicting_repeated_text_does_not_win_by_majority():
    from app.research_reader import interpret

    a, b = "3,8 triệu cả căn/tháng", "4 triệu cả căn/tháng"
    claims = [evidence("rent", a, "3,8", 1000000)] * 4 + [evidence("rent", b, "4", 1000000)]
    for proposal in [claims, claims[::-1]]:
        result = interpret(lead(published_monthly_vnd=3800000), a + " " + b, proposal)[0]
        assert result.evidence == "UNCERTAIN_DETAIL" and "budget.max" in result.conflicting_fields


async def test_model_permission_budget_and_planner_no_replay(monkeypatch):
    from app.research_intelligence import ResearchModel

    attempts = []

    async def ask(task, data, schema):
        attempts.append(task)
        if task == "plan":
            return {"terms": "studio"}, {}
        return {"claims": [evidence("rent", "3,8 triệu cả phòng/tháng", "3,8", 1000000)]}, {}

    model = ResearchModel(None, ask=ask, sources={"authorized"}, planner=True)
    row = lead(evidence="UNCERTAIN_DETAIL", published_monthly_vnd=3800000)
    body = "3,8 triệu cả phòng/tháng"
    assert (await model.read(row, body)) == [row] and not attempts
    row = row.model_copy(update={"source": "authorized"})
    item = (await model.read(row, body))[0]
    assert item.evidence == "UNCERTAIN_DETAIL" and item.detail_price_quote == body
    await model.read(row, body)
    assert await model.plan({"area": "Alpha"}) == "studio"
    for n in range(5):
        await model.read(row, body + str(n))
    assert attempts == ["read", "plan", "read"]
    assert body not in str(model.events)


async def test_malicious_query_and_contact_are_never_forwarded():
    from app.research_intelligence import ResearchModel

    sent = []

    async def ask(task, data, schema):
        sent.append(task)
        return {"terms": "https://external.invalid"}, {}

    model = ResearchModel(None, ask=ask, sources={"test"}, planner=True)
    row = lead()
    await model.read(row, "Call 0987 654 321 or email me@example.org")
    assert await model.plan({"area": "Alpha"}) is None
    assert sent == ["plan"]


async def test_document_title_is_context_only_and_cannot_be_a_citation():
    from app.research_intelligence import ResearchModel

    row = lead(title="Penthouse", evidence="UNCERTAIN_DETAIL", published_monthly_vnd=3800000)
    body = "Cả căn 3,8 triệu/tháng"
    calls = []

    async def ask(task, data, schema):
        calls.append(data)
        return {"claims": [evidence("rent", body, "3,8", 1000000, subject=row.title)]}, {}

    model = ResearchModel(None, ask=ask, sources={"test"})
    item = (await model.read(row, body))[0]
    assert item.evidence == "UNCERTAIN_DETAIL" and item.detail_price_quote == body
    assert calls == [{"title": row.title, "body": body}]


async def test_e2e_eno_plan_uses_original_area_and_calls_reader_for_authorized_documents():
    import json

    import httpx

    from app.research_intelligence import ResearchModel
    from app.research_reads import PublisherReads

    seen = []
    body = "Tiền thuê cả phòng 3,8 triệu/tháng"
    record = {
        "url": "https://eno.vn/listings/a",
        "city": "Beta",
        "district": "Alpha",
        "title": "Apartment",
        "id": "abc",
        "price": 3800000,
        "price_unit": "VND/month",
        "subcategory": "room-rental",
        "listing_type": "rent",
    }

    def handle(req):
        args = json.loads(req.content)["params"]
        seen.append(args)
        if args["name"] == "search_listings":
            result = {"listings": [record]}
        else:
            result = {"listing": dict(record, description=body, status="active")}
        return httpx.Response(200, json={"result": {"structuredContent": result}})

    async def ask(task, data, schema):
        if task == "plan":
            assert "listing" not in data and "body" not in data
            return {"terms": "ban công"}, {}
        return {"claims": [evidence("rent", body, "3,8", 1000000)]}, {}

    s = Search(4000000, "Alpha", request(), "verified", None, None)
    s.model = ResearchModel(None, ask=ask, sources={"eno.vn"}, planner=True)
    from app.research_scheduler import Action

    s.seed = lambda: s.enqueue(Action("eno", "eno", "Alpha", "eno.vn"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        report = await s.run(PublisherReads(client, discovery_budget=3, detail_budget=4), None)
    assert any(a["arguments"].get("q") == "Alpha ban công" for a in seen)
    assert len([a for a in seen if a["name"] == "get_listing_details"]) == 1
    assert [e["status"] for e in report["model_actions"]] == ["OK", "OK"]
    assert len(report["leads"]) == 1
    assert report["leads"][0].detail_price_quote == body
    assert report["leads"][0].match_group == "NEEDS_VERIFICATION"


def test_conflicting_fee_is_not_a_valid_cost_bound():
    from app.research_matching import assess_leads

    row = lead(person_fee_vnd=900000, conflicting_fields=["budget.total_max"])
    result = assess_leads([row], request("TOTAL_COST"), None)[0]
    assert result.monthly_min_vnd == row.rent_vnd and result.match_group == "NEEDS_VERIFICATION"


def test_partial_quote_and_repeated_number_cannot_make_a_claim():
    from app.research_reader import interpret

    with pytest.raises(ValueError):
        interpret(
            lead(),
            "P301 3,8 triệu par mois P302 3,8 triệu par mois",
            [evidence("rent", "3,8 triệu par mois", "3,8", 1000000)],
        )


@pytest.mark.parametrize("text", ["0987/654/321", "0987\n654\n321", "09\u200b87654321"])
def test_obfuscated_contact(text):
    from app.research_intelligence import sensitive

    assert sensitive(text)


def test_matching_price_does_not_establish_scope_or_inherit_sibling_area():
    from app.research_matching import assess_leads
    from app.research_reader import interpret

    row = lead(published_monthly_vnd=3800000, evidence="UNCERTAIN_DETAIL", detail_price_quote=None)
    body = "3,8 triệu/người/tháng"
    read = interpret(row, body, [evidence("rent", body, "3,8", 1000000)])[0]
    assert assess_leads([read], request(), "")[0].match_group == "NEEDS_VERIFICATION"
    named = interpret(
        row,
        "A1 3,8 triệu/tháng, B2 25m²",
        [evidence("rent", "A1 3,8 triệu/tháng", "3,8", 1000000, "A1")],
    )[0]
    assert named.floor_area_m2 is None and named.evidence != "MONTHLY_MENTION"


def test_authority_overrides_are_impossible():
    from app.research_reader import interpret

    with pytest.raises(ValueError):
        interpret(lead(), "3,8 triệu/người/tháng", [evidence("rent", "3,8", "3,8", 1000000)])


def test_verified_helprent_never_interprets_free_text_with_legacy_rules(monkeypatch):
    from app import research_helprent as provider

    data = {
        "slug": "a",
        "url": "https://helprentdanang.com/danang/rentals/apartment/a/",
        "price_month": 3300000,
        "currency": "VND",
        "city": "Da Nang",
        "city_slug": "danang",
        "district": "Delta",
        "type": "apartment",
        "term": "long",
    }

    def forbidden(*args, **kwargs):
        raise AssertionError("legacy parser")

    monkeypatch.setattr(provider, "monthly_verdict", forbidden)
    result = provider.observation(
        provider.PublicCard.model_validate(data), data, structured_only=True
    )
    assert result.evidence == "UNCERTAIN_DETAIL" and result.published_monthly_vnd == 3300000


def test_card_can_change_read_order_but_cannot_appear_in_verified_report():
    from app.research_scheduler import Action

    search = Search(None, "Beta", request(), "verified", None, None)
    item = lead(observed_at=None, evidence="CARD_ONLY")
    search.rows[item.url] = item
    search.enqueue(Action("eno_detail", "eno", item.url, "eno.vn", "detail"))
    report, *_ = search.snapshot()
    assert not report["leads"] and not report["uncertain"]
    assert search.read_priorities[item.url][0] == 0


def test_different_scope_does_not_turn_an_expensive_monthly_card_into_recommendation():
    s = Search(4000000, "", request(), "verified", None, None)
    row = lead(published_monthly_vnd=8100000, rent_vnd=8100000, evidence="UNCERTAIN_DETAIL")
    s.document["items"]["floor_area.min"] = {"state": "KNOWN", "value": 12, "strength": "HARD"}
    s.rows[row.key] = row
    report, *_ = s.snapshot()
    assert not report["leads"] and report["uncertain"]


async def test_request_specific_non_numeric_clauses_are_cited_without_claiming_hard_pass():
    from app.research_intelligence import ResearchModel

    clause = "Elevator access is restricted to residents above the third floor."
    seen = []

    async def ask(task, data, schema):
        seen.append(data)
        return {"claims": [evidence("condition", clause, "")]}, {}

    s = Search(
        None,
        "",
        {"items": {"amenities.elevator": {"strength": "HARD", "state": "KNOWN", "value": True}}},
        "verified",
        None,
        None,
    )
    s.model = ResearchModel(None, ask=ask, sources={"test"})
    result = await s.read_document(lead(evidence="UNCERTAIN_DETAIL"), clause)
    assert seen[0]["requested_attributes"] == ["amenities.elevator"]
    assert "value" not in seen[0]
    assert result[0].reader_notes[0]["quote"] == clause
    assert not result[0].amenity_facts


async def test_gemini_read_transport_uses_the_reserved_model_window(monkeypatch):
    import httpx

    from app import research_intelligence as intelligence

    # A job can reserve a different window. The outer guard remains the
    # authority for smaller remaining deadlines, including slow responses.
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(intelligence, "MODEL_ATTEMPT_SECONDS", 6.75)
    observed = []
    client = httpx.AsyncClient

    def respond(request):
        observed.append(request.extensions["timeout"]["read"])
        part = {"text": "{}"}
        return httpx.Response(
            200, json={"candidates": [{"finishReason": "STOP", "content": {"parts": [part]}}]}
        )

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs),
    )
    await intelligence.gemini("read", {}, intelligence.Reading)
    assert observed == [intelligence.MODEL_ATTEMPT_SECONDS]


@pytest.mark.parametrize("fault", ["headers", "body", "invalid", "rate", "repeated"])
async def test_remote_timeout_is_metered_once_and_only_before_headers(monkeypatch, fault):
    import httpx

    from app import research_intelligence as intelligence

    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    client = httpx.AsyncClient
    payloads = []

    async def respond(request):
        payloads.append(request.content)
        if fault == "rate":
            return httpx.Response(429)
        if (len(payloads) == 1 or fault == "repeated") and fault != "invalid":
            trace = request.extensions["trace"]
            await trace("http11.send_request_body.complete", {})
            await trace(
                "http11.receive_response_"
                + ("body" if fault == "body" else "headers")
                + ".started",
                {},
            )
            raise httpx.ReadTimeout("not for logging")
        text = "invalid" if fault == "invalid" else '{"terms":"studio"}'
        return httpx.Response(
            200,
            json={"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}]},
        )

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(respond), **kw)
    )
    model = intelligence.ResearchModel(None, planner=True)
    request = {"area": "Alpha"}
    assert await model.plan(request) == ("studio" if fault == "headers" else None)
    assert await model.plan(request) is None
    assert len(payloads) == len(model.events) == (2 if fault in {"headers", "repeated"} else 1)
    assert len(set(payloads)) == 1
    assert len({e["key"] for e in model.events}) == len(model.events)
    assert "not for logging" not in str(model.events)
