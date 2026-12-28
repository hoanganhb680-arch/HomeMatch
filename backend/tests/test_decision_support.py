"""Gate examples use no provider, keyword or production URL data."""

import pytest
from test_evidence_engine import known, lead

from app.research_identity import consolidate
from app.research_matching import assess_leads
from app.research_ranking import shortlists
from app.research_scheduler import Search


@pytest.fixture(autouse=True)
def enable(monkeypatch):
    monkeypatch.setenv("F02_DECISION_SUPPORT", "1")


def profile(cap=4_000_000, people=2):
    items = {"budget.max": known(cap, strength="HARD", cost_scope="TOTAL_COST")}
    if people:
        items["occupant_count"] = known(people)
    return {"items": items}


@pytest.mark.parametrize(
    "title,subject,kind,noun,wanted,accepted",
    [
        ("Phòng có gác", "Phòng có lối riêng", "ROOM", "Phòng", "ROOM", True),
        ("Studio nội thất", "Studio cho thuê", "HOME", "Studio", "STUDIO", True),
        ("Căn hộ mới", "Căn hộ thoáng", "HOME", "Căn hộ", "APARTMENT", True),
        ("Căn hộ mới", "Phòng có lối riêng", "ROOM", "Phòng", "ROOM", False),
        ("Phòng có gác", "Phòng có lối riêng", "HOME", "Phòng", "ROOM", False),
        ("Phòng có gác", "Phòng có lối riêng", "ROOM", "Căn", "ROOM", False),
        ("Phòng có gác", "Nhà có phòng ngủ", "ROOM", "phòng", "ROOM", False),
        ("Phòng ngủ", "Phòng ngủ của căn hộ", "ROOM", "Phòng", "ROOM", False),
        ("Phòng trọ ở ghép", "Phòng trọ ở ghép", "ROOM", "Phòng", "ROOM", False),
        ("Phòng trọ studio", "Phòng trọ studio", "ROOM", "Phòng", "ROOM", False),
        ("Căn hộ mới", "Căn hộ thoáng", "HOME", "Căn", "APARTMENT", False),
        ("Studio mới", "Studio cho thuê", "HOME", "Studio", "APARTMENT", False),
    ],
)
async def test_private_lease_needs_corroborated_catalog_type(
    title, subject, kind, noun, wanted, accepted, monkeypatch
):
    from test_linked_reader import audit
    from test_source_scope import example

    monkeypatch.setenv("F02_READER_POLICY", "linked")
    s = example()
    s.document["items"]["property_type"] = known([wanted], strength="HARD")
    row = lead(title=title, floor_area_m2=29)
    body = f"{subject}. Giá thuê 3.500.000 đồng/tháng."
    (read,) = await s.read_document(row, body)
    s.rows[row.key] = read

    async def infer(task, data, schema):
        if task == "local_lease_audit":
            return audit(data, line=1), {}
        if task == "local_offer_state":
            return {k: {"state": "PRIVATE", "dwelling": noun} for k in data}, {}
        assert task == "local_entitlement"
        return {k: {"kind": kind, "billing": "REGULAR", "dwelling": noun} for k in data}, {}

    s.model.local = infer
    await s.verify_pending(opportunistic=False)
    (result,) = s._assess_inventory()
    assert (result.match_group == "MATCHES_LISTING") is accepted
    if accepted:
        finding = next(f for f in result.criteria_findings if f.field == "property_type")
        assert finding.observed == wanted and finding.excerpt in body
    else:
        assert result.published_property_type != wanted


async def test_single_refinement_reserves_decisions_for_validation(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    s = Search(
        None,
        "Huế",
        {"items": {"property_type": known(["ROOM"], strength="HARD")}},
        "normalized",
        None,
        None,
    )
    s.steps = [{"operation": "eno", "status": "OK"}]

    async def infer(*args):
        pytest.fail("no choice needs a model")

    s.model.local = infer
    await s.replan(s.snapshot()[0], {"detail": 4, "discovery": 2})
    assert len(s.queue["refine"]) == 1 and not s.model.events


def test_limited_review_prioritizes_affordable_over_shorter_overage(monkeypatch):
    from types import SimpleNamespace

    from app.research_linked import select_packet

    s = Search(4_000_000, "", {"items": {}}, "normalized", None, None)
    monkeypatch.setattr(s, "verification_impact", lambda urls: {})

    def check(rent, length):
        doc = SimpleNamespace(row=lead(rent_vnd=rent))
        return SimpleNamespace(
            other_rates=(), entry=SimpleNamespace(doc=doc, full_text="x" * length)
        )

    candidates = {"1": check(4_800_000, 45), "2": check(3_900_000, 70)}
    assert list(select_packet(candidates, s, s.model, 75)) == ["2"]


def unit(key="a", **kwargs):
    values = {
        "url": f"https://example.org/{key}",
        "source": "inventory",
        "evidence": "MONTHLY_MENTION",
        "physical_unit": {"provider": "demo", "workspace": "owner", "unit_id": key},
        "detail_price_quote": "3.5m",
        "fee_coverage_quote": "included",
        "room_fee_vnd": 100000,
        "person_fee_vnd": 100000,
    }
    return lead(**(values | kwargs))


def test_peak_and_fixed_charges_are_compared_in_the_same_month():
    row = unit(monthly_peak_vnd=3800000, peak_quote="month 2 onwards")
    (evaluated,) = assess_leads([row], profile(), None)
    assert evaluated.cost.headroom_vnd == -100000
    assert evaluated.cost.monthly_floor == 3800000
    assert evaluated.criteria_findings[0].observed == 4100000
    assert evaluated.match_group == "EXCLUDED"
    (higher,) = assess_leads([evaluated], profile(4100000), None)
    assert higher.match_group == "MATCHES_LISTING"
    assert higher.cost.headroom_vnd == 0
    rent = profile()
    rent["items"]["budget.max"]["cost_scope"] = "RENT_ONLY"
    (rent_only,) = assess_leads([evaluated], rent, None)
    assert rent_only.match_group == "MATCHES_LISTING" and rent_only.cost.headroom_vnd is None


@pytest.mark.parametrize("count,proof", [(None, "fixed"), (3, None)])
def test_unverified_cost_does_not_turn_into_a_complete_total(count, proof):
    (row,) = assess_leads([unit(fee_coverage_quote=proof)], profile(people=count), None)
    assert not row.cost.complete and row.match_group == "NEEDS_VERIFICATION"


@pytest.mark.parametrize("reverse", [True, False])
def test_withdrawal_is_not_lost_to_a_sibling_publication(reverse):
    rows = [
        unit(availability="WITHDRAWN"),
        unit(url="https://elsewhere.example/2", availability="PUBLISHED_VACANT"),
    ]
    merged = consolidate(rows[::-1] if reverse else rows)
    checked = assess_leads(merged, profile(), None)
    assert checked[0].availability == "DISPUTED"
    assert checked[0].match_group == "EXCLUDED"
    assert shortlists(checked, citywide=False, min_m2=None) == ([], [])
    assert Search._evidence_credit(checked, []) == (set(), set())


def test_rank_prefers_supported_and_distinct_localities_across_providers():
    rows = [
        unit(
            str(i),
            published_district=d,
            published_region="A",
            source=f"publisher{i}",
            rent_vnd=3000000 + i,
        )
        for i, d in enumerate(["West", "West", "East", "East"])
    ]
    checked = assess_leads(rows, profile(), None)
    top, _ = shortlists(checked, citywide=True, min_m2=None)
    assert [r.published_district for r in top] == ["West", "East", "West", "East"]
    assert all(r.published_point is None for r in top)


def test_options_use_verified_floor_and_count_distinct_units():
    from copy import deepcopy

    from app.research_options import diagnose

    base = profile(3700000)
    before = deepcopy(base)
    rows = [
        unit(),
        unit(url="https://elsewhere.test/2"),
        unit("b", rent_vnd=3700000),
        unit("c", fee_coverage_quote=None),
        unit("d", availability="WITHDRAWN"),
    ]
    assessed = assess_leads(consolidate(rows), base, None)
    report = {"summary": {"matched": 0}}
    result = diagnose(assessed, report, base, None, [])
    assert result["alternatives"][0]["changes"] == {"budget.max": 3800000}
    assert result["alternatives"][0]["units"] == 1
    assert not diagnose(assessed, report, base, None, [{"status": "UNAVAILABLE"}])["alternatives"]
    assert not diagnose(assessed, dict(report, incomplete=True), base, None, [])["alternatives"]
    assert base == before


def test_never_trade_cost_for_unproven_hard_constraints():
    from app.research_options import options

    doc = profile(3700000)
    doc["items"]["floor_area.min"] = known(25, strength="HARD")
    rows = assess_leads([unit(), unit("b", floor_area_m2=23)], doc, None)
    choices = options(rows, doc, None)
    assert len(choices) == 1 and choices[0]["units"] == 1
    assert choices[0]["changes"] == {"budget.max": 3800000, "floor_area.min": 23}


async def test_inbound_matrix_deduplicates_and_never_swaps_origins(monkeypatch):
    import json

    import httpx

    from app.research_matrix import MatrixRequest, matrix_endpoint, measure_many

    monkeypatch.setenv("F02_LOCAL_MATRIX_URL", "https://demo.example.org")
    assert not matrix_endpoint()
    monkeypatch.setenv("F02_LOCAL_MATRIX_URL", "http://localhost:8002")
    coords = [{"lat": 12, "lon": 103}, {"lat": 13, "lon": 104}]
    body = MatrixRequest(
        origins=[*coords, coords[0]], destination={"lat": 10, "lon": 105}, mode="MOTORBIKE"
    )
    wrong = False

    async def endpoint(req):
        payload = json.loads(req.content)
        assert payload["sources"] == coords and payload["targets"] == [{"lat": 10, "lon": 105}]
        assert payload["costing"] == "motorcycle"
        return httpx.Response(
            200,
            json={
                "units": "kilometers",
                "sources_to_targets": [
                    [{"from_index": int(wrong), "to_index": 0, "time": 613, "distance": 4.1}],
                    [{"from_index": 1, "to_index": 0, "time": None, "distance": None}],
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(endpoint)) as client:
        values = await measure_many(client, body)
        assert values[0] == values[2] and values[0]["seconds"] == 613 and values[1] is None
        wrong = True
        with pytest.raises(ValueError):
            await measure_many(client, body)


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("loss", [0, 1, 2, 3])
async def test_terminal_status_is_checked_within_the_original_budget(monkeypatch, reverse, loss):
    from test_batch_binding import typed
    from test_linked_reader import audit
    from test_source_scope import example

    monkeypatch.setenv("F02_READER_POLICY", "linked")
    search = example()
    docs = [
        "Flat to rent. Two beds. Monthly rent 3,500,000 VND/month.",
        "Studio available for 3,500,000 VND/month. Payment received, lease signed.",
        "Looking for a flatmate. One bed for 3,500,000 VND/month.",
    ]
    ids = list(range(len(docs)))
    rows = [typed(i) for i in ids]
    for i in ids[::-1] if reverse else ids:
        (row,) = await search.read_document(rows[i], docs[i])
        search.rows[row.key] = row
    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        if loss == len(calls):
            raise TimeoutError
        if task == "local_lease_audit":
            return audit(data), {}
        if task == "local_offer_state":
            return {
                k: {
                    "state": ("PRIVATE", "BLOCKED", "SHARE")[docs.index(d)],
                    "dwelling": "Flat" if d == docs[0] else "",
                }
                for k, d in data.items()
            }, {}
        assert task == "local_entitlement" and list(data.values()) == [docs[0]]
        return {k: {"kind": "HOME", "billing": "REGULAR", "dwelling": "Flat"} for k in data}, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    assert len(calls) == 3
    assert [(r.key, r.match_group) for r in search.snapshot()[0]["leads"]] == [
        (rows[0].key, "MATCHES_LISTING")
    ]
    assert search.rows[rows[1].key].availability == "WITHDRAWN"


@pytest.mark.parametrize("scenario", ["ambiguous", "budget", "ok", "unreachable"])
async def test_automatic_journey_is_bounded_and_cannot_change_verdict(monkeypatch, scenario):
    import httpx

    from app.research_matrix import enrich_commutes
    from app.research_reads import PublisherReads

    monkeypatch.setenv("F02_PHOTON_URL", "http://photon")
    monkeypatch.setenv("F02_LOCAL_MATRIX_URL", "http://valhalla")
    doc = profile()
    doc["items"].update({"location.anchor": known("Campus Gate"), "commute.mode": known(["WALK"])})
    (row,) = assess_leads([unit(published_point={"lat": 16.1, "lon": 108.2})], profile(), None)
    report = {"decision": {}, "leads": [row]}

    def handle(request):
        if request.url.host == "photon":
            return httpx.Response(
                200,
                json={
                    "features": [
                        {
                            "geometry": {"type": "Point", "coordinates": [108.21 + i, 16.1]},
                            "properties": {"name": "Campus Gate"},
                        }
                        for i in range(2 if scenario == "ambiguous" else 1)
                    ]
                },
            )
        assert request.url.host == "valhalla"
        if scenario == "unreachable":
            raise httpx.ReadTimeout("route unavailable")
        return httpx.Response(
            200,
            json={
                "units": "kilometers",
                "sources_to_targets": [
                    [{"from_index": 0, "to_index": 0, "distance": 2.3, "time": 1650}]
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        reads = PublisherReads(
            client, discovery_budget=1 if scenario == "budget" else 2, detail_budget=0
        )
        await enrich_commutes(reads, doc, report)
        assert len(reads.actions) == {"budget": 0, "ambiguous": 1}.get(scenario, 2)
    decision = report["decision"]
    assert decision["journey"] == {"ok": "ESTIMATE", "unreachable": "UNAVAILABLE"}.get(
        scenario, scenario.upper()
    )
    if scenario == "ok":
        assert decision["routes"][0]["key"] == row.key
    assert report["leads"] == [row] and row.match_group == "MATCHES_LISTING"


def test_opt_out_preserves_v10_and_invalidates_experimental_assessments(monkeypatch):
    from app.research_runtime import decision_ranking, decision_reader, evidence_version

    variants = set()
    for reader in ["0", "1"]:
        for ranking in ["0", "1"]:
            monkeypatch.setenv("F02_DECISION_READER", reader)
            monkeypatch.setenv("F02_DECISION_RANKING", ranking)
            variants.add(evidence_version())
            assert decision_reader() == (reader == "1") and decision_ranking() == (ranking == "1")
    assert len(variants) == 4
    monkeypatch.setenv("F02_DECISION_SUPPORT", "0")
    assert not decision_reader() and not decision_ranking() and evidence_version() not in variants


def test_trial_excludes_unobserved_offer_even_at_an_already_proven_price():
    from app.research_options import options

    base = profile(3700000)
    rows = assess_leads([unit(), unit("unknown", observed_at=None)], base, None)
    assert options(rows, base, None)[0]["units"] == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"listing_request_quote": "Try the older offer."},
        {"listing_request_quote": None},
        {"search_decision": "KEEP_SEARCH_STATE"},
        {"search_decision": "POSTPONE"},
        {"try_alternative": 2},
        {"try_alternative": True},
        {"try_alternative": 0},
    ],
)
def test_no_research_authority_from_old_quote_or_unselected_trial(overrides):
    from app.gemini_wire import GeminiReply

    current = "Try the first scenario once."
    fields = {
        "reply_text": "",
        "search_decision": "REQUEST_LISTINGS_NOW",
        "listing_request_quote": current,
        "try_alternative": 1,
    }
    with pytest.raises(ValueError):
        GeminiReply.model_validate(fields | overrides).authorize_trial(
            "job", [{"changes": {}}], current
        )


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("reason", ["SHARE", "NON_RESIDENTIAL", "MULTIPLE", "CONDITIONAL"])
def test_unit_identity_cannot_resolve_incompatible_offers(reverse, reason):
    from datetime import UTC, datetime

    contested = unit(
        url="https://example.org/old",
        review_reason=reason,
        scope_excerpt="incompatible terms",
        observed_at=datetime(2025, 1, 1, tzinfo=UTC),
    )
    clean = unit(
        url="https://example.org/new",
        scope_excerpt="entire unit",
        observed_at=datetime(2025, 2, 1, tzinfo=UTC),
    )
    rows = [contested, clean] if reverse else [clean, contested]
    (one,) = assess_leads(consolidate(rows), profile(), None)
    assert one.match_group != "MATCHES_LISTING"
    assert one.review_reason and one.unit_scope_pending
    assert one.cost is None


@pytest.mark.parametrize("reverse", [False, True])
def test_equally_recent_publication_cannot_gain_authority_from_input_order(reverse):
    from datetime import UTC, datetime

    instant = datetime(2025, 1, 10, tzinfo=UTC)
    rows = [unit(observed_at=instant, fee_coverage_quote=proof) for proof in [None, "inclusive"]]
    (one,) = assess_leads(consolidate(rows[::-1] if reverse else rows), profile(), None)
    assert one.match_group == "MATCHES_LISTING" and one.cost.complete
