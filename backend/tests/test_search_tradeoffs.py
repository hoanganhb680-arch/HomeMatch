"""Counterfactuals must survive the real matcher without editing the original profile."""

from copy import deepcopy
from itertools import permutations

import httpx
import pytest
from test_decision_support import known, profile, unit
from test_research_geo import request

from app.research_geo import measure_route
from app.research_matching import assess_leads
from app.research_options import apply_trial, diagnose, options
from app.research_plan import compile_search


@pytest.fixture(autouse=True)
def feature(monkeypatch):
    monkeypatch.setenv("F02_DECISION_SUPPORT", "1")


def alternative(doc, rows):
    area = doc["items"].get("location.area", {}).get("value")
    checked = assess_leads(rows, doc, area, strict_region=True)
    return options(checked, doc, area)


def test_budget_limited_is_not_failed_and_unrelated_unknowns_do_not_hide_proof():
    doc = profile(3700000)
    rows = assess_leads([unit(), unit("b", fee_coverage_quote=None, rent_vnd=3000000)], doc, None)
    report = {
        "summary": {"matched": 0},
        "incomplete": True,
        "stop_reason": "BUDGET_EXHAUSTED",
        "sources": [{"status": "OK"}],
    }
    result = diagnose(rows, report, doc, None, [])
    assert result["limited"] and result["missing"]["budget.max"] == 1
    assert result["alternatives"][0]["changes"] == {"budget.max": 3800000}
    assert not diagnose(rows, dict(report, sources=[{"status": "TIMEOUT"}]), doc, None, [])[
        "alternatives"
    ]
    assert not diagnose(rows, report, doc, None, [{"status": "TIMEOUT"}])["alternatives"]


def test_types_keep_priorities_and_never_offer_shared_tenure():
    doc = profile()
    doc["items"]["property_type"] = known(
        ["STUDIO", "HOUSE"], strength="HARD", option_order=["HOUSE"]
    )
    before = deepcopy(doc)

    def classified(code):
        return unit(code, published_property_type=code, property_type_locator="listing.type")

    choices = alternative(doc, [classified(code) for code in ["ROOM", "SHARED_ROOM", "INVALID"]])
    assert len(choices) == 1
    trial = apply_trial(doc, choices[0]["changes"])
    item = trial["items"]["property_type"]
    assert item["value"] == ["STUDIO", "HOUSE", "ROOM"] and item["option_order"] == ["HOUSE"]
    assert doc == before and choices[0]["units"] == 1


@pytest.mark.parametrize("required", [True, False])
@pytest.mark.parametrize("key", ["amenities.elevator", "living_rules.owner_shared"])
def test_boolean_relaxation_is_not_a_preference_for_the_opposite(required, key):
    doc = profile()
    doc["items"][key] = known(required, strength="HARD")
    row = unit(
        amenity_facts={
            key: {
                "name": key,
                "value": not required,
                "matches_positive_preference": not required,
            }
        }
    )
    (choice,) = alternative(doc, [row, unit("b")])
    trial = apply_trial(doc, choice["changes"])
    assert trial["items"][key] == known(required, strength="SOFT")
    assert doc["items"][key]["strength"] == "HARD" and choice["units"] == 1


def test_district_switch_is_explicit_same_parent_and_survives_compile():
    doc = profile()
    doc["items"]["location.area"] = known("Quận Hoàn Kiếm, Hà Nội", strength="HARD")
    rows = [
        unit("a", published_district="Quận Ba Đình", published_region="Hà Nội"),
        unit("b", published_district="Quận Hải Châu", published_region="Đà Nẵng"),
        unit("c", published_district="Quận Ba Đình"),
        unit("d", published_district="Untrusted", published_region="Hà Nội"),
    ]
    (choice,) = alternative(doc, rows)
    plan = compile_search({"profile": doc}, "TRIAL", {"trial_changes": choice["changes"]})
    assert plan.query == "Quận Ba Đình, Hà Nội"
    assert choice["units"] == 1
    assert assess_leads([rows[0]], plan.document, plan.query)[0].match_group == "MATCHES_LISTING"


def test_joint_relaxation_only_when_necessary_and_result_invariant_to_input_order():
    doc = profile(3700000)
    doc["items"]["floor_area.min"] = known(30, strength="HARD")
    doc["items"]["property_type"] = known(["ROOM"], strength="HARD")
    rows = [
        unit(
            k,
            floor_area_m2=size,
            published_property_type="HOUSE",
            property_type_locator="inventory",
        )
        for k, size in (("c", 28), ("a", 28), ("b", 25))
    ]
    answers = [alternative(doc, order) for order in permutations(rows)]
    assert all(answer == answers[0] for answer in answers)
    (choice,) = answers[0]
    assert choice["units"] == 2 and choice["changes"]["floor_area.min"] == 28
    assert choice["example"] == rows[1].url


@pytest.mark.parametrize("value", [True, 0, 1.5, float("nan"), 3500000, 10**12])
def test_invalid_or_tightened_ceiling_is_never_a_relaxation(value):
    with pytest.raises(ValueError):
        apply_trial(profile(), {"budget.max": value})


def test_unsubstantiated_peak_does_not_create_a_safe_upper_bound():
    row = unit(monthly_peak_vnd=4800000, peak_quote=None)
    (checked,) = assess_leads([row], profile(), None)
    assert not checked.cost.complete
    assert checked.match_group == "NEEDS_VERIFICATION"
    assert not alternative(profile(), [row])


def test_total_target_includes_fees_and_incomplete_estimate_never_counts_as_exact():
    doc = profile()
    doc["items"]["budget.target"] = known(3700000, cost_scope="TOTAL_COST", strength="SOFT")
    rows = assess_leads([unit(), unit("b", fee_coverage_quote=None)], doc, None)
    target = [next(f for f in r.criteria_findings if f.field == "budget.target") for r in rows]
    assert target[0].status == "OTHER_VALUE" and target[0].observed == 3800000
    assert target[1].status == "UNKNOWN"


@pytest.mark.parametrize(
    ("distance", "seconds"), [(True, 30), (0.7, "20"), (1, 0), (0, 35), (0, 0)]
)
async def test_corrupt_route_cannot_claim_instant_arrival(distance, seconds):
    data = {
        "trip": {
            "status": 0,
            "units": "kilometers",
            "summary": {"length": distance, "time": seconds},
            "legs": [{"shape": "ikhag@}n`zhEfB_FnXgu@"}],
        }
    }
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=data))
    ) as client:
        with pytest.raises(ValueError):
            await measure_route(client, request())


async def test_over_cap_card_can_be_checked_only_after_affordable_cards():
    from test_research_scheduler import card

    from app.research_actions import Action, _page, _Result
    from app.research_scheduler import Search

    html = card("alpha", 1).replace("2 triệu", "5 triệu") + card("alpha", 2)
    search = Search(3000000, "Alpha", profile(3000000), "normalized", None, None)
    result = _Result()
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text=html))
    ) as client:
        await _page(
            search,
            Action("page", "page", "https://trohanoi.com/ha-noi/alpha", "portal"),
            client,
            result,
        )
    assert sorted(r.rent_vnd for r in result.rows) == [2000000, 5000000]
    for row in result.rows:
        search.rows[row.url] = row
    for action in result.actions:
        search.enqueue(action)
    search.read_priorities = {
        row.url: (0 if row.rent_vnd > 3000000 else 1, 0) for row in result.rows
    }
    budget = {"discovery": 0, "detail": 1}
    assert search.choose(budget).target.endswith("room-2")
    assert search.choose(budget).target.endswith("room-1")


async def test_exhausted_scoped_search_can_sample_same_region_only_once(monkeypatch):
    from app.research_actions import Action, _eno, _Result
    from app.research_scheduler import Search

    calls = []

    async def empty(reads, ceiling, target, **kw):
        calls.append((ceiling, target, kw["scoped_city"], kw["hard_area"], kw["property_types"]))
        return 0, []

    monkeypatch.setattr("app.research_actions.read_eno", empty)
    doc = profile()
    doc["items"]["location.area"] = known("Quận Thanh Khê, Đà Nẵng", strength="HARD")
    doc["items"]["property_type"] = known(["HOUSE"], strength="HARD")
    search = Search(4000000, doc["items"]["location.area"]["value"], doc, "normalized", None, None)
    result = _Result()
    await _eno(search, Action("eno", "direct", search.area, "eno.vn"), None, result)
    assert calls[0] == (4000000, search.area, "Đà Nẵng", search.area, ["HOUSE"])
    (probe,) = [a for a in result.actions if a.target == search.city]
    next_result = _Result()
    await _eno(search, probe, None, next_result)
    assert calls[1] == (None, "Đà Nẵng", "Đà Nẵng", None, [])
    assert next_result.actions == []


@pytest.mark.parametrize("second_peak", [None, 4200000])
def test_duplicate_must_not_erase_different_peak_price(second_peak):
    from app.research_identity import consolidate

    first = unit(monthly_peak_vnd=4900000, peak_quote="after discount")
    other = unit(
        url="https://example.org/new",
        monthly_peak_vnd=second_peak,
        peak_quote="after discount" if second_peak else None,
    )
    for ordered in permutations([first, other]):
        (merged,) = consolidate(ordered)
        (result,) = assess_leads([merged], profile(4650000), None)
        assert result.match_group != "MATCHES_LISTING"
        assert not result.cost or not result.cost.complete
        assert not alternative(profile(3000000), [merged])


def test_repeated_trial_does_not_replace_an_accepted_property_type():
    import time
    from types import SimpleNamespace

    from app.chat_research import ChatResearch, ResearchError, evidence_version, fingerprint

    doc = profile()
    doc["items"]["property_type"] = known(["ROOM"], strength="HARD")
    state = {"profile": doc, "versions": {"current_search": 1, "persistent": 0}}
    job = SimpleNamespace(
        inputs={"trial_changes": {"property_type": "HOUSE"}},
        origin="TRIAL",
        status="COMPLETED",
        versions=state["versions"],
        expires_at=time.time() + 60,
    )
    base = compile_search(state, job.origin, job.inputs)
    job.report = {
        "input_digest": fingerprint(base.document),
        "evidence_policy": evidence_version(),
        "decision": {"alternatives": [{"changes": {"property_type": "STUDIO"}}]},
    }
    inputs = ChatResearch.trial_inputs(job, state, 0)
    final = compile_search(state, "TRIAL", inputs).document
    assert final["items"]["property_type"]["value"] == ["ROOM", "HOUSE", "STUDIO"]
    assert doc["items"]["property_type"]["value"] == ["ROOM"]
    with pytest.raises(ResearchError):
        ChatResearch.trial_inputs(job, state, False)
    job.report["decision"]["alternatives"][0]["changes"] = {"property_type": "SHARED_ROOM"}
    with pytest.raises(ResearchError):
        ChatResearch.trial_inputs(job, state, 0)


def test_joint_choices_keep_distinct_tradeoffs_not_first_column_only():
    doc = profile(3700000)
    doc["items"]["floor_area.min"] = known(30, strength="HARD")
    rows = [
        unit(k, floor_area_m2=size, rent_vnd=rent)
        for k, size, rent in (
            ("small", 15, 3500000),
            ("large", 29, 3800000),
            ("worse", 14, 3900000),
        )
    ]
    observed = [alternative(doc, p) for p in permutations(rows)]
    assert all(x == observed[0] for x in observed)
    assert {tuple(sorted(opt["changes"].values())) for opt in observed[0]} == {
        (15, 3800000),
        (29, 4100000),
    }


def test_conflicting_map_coordinates_of_same_unit_are_not_resolved_by_url():
    from app.research_identity import consolidate

    rows = [
        unit(published_point={"lat": 21, "lon": 105}),
        unit(url="https://example.org/b", published_point={"lat": 22, "lon": 105}),
    ]
    for order in permutations(rows):
        (merged,) = consolidate(order)
        assert merged.published_point is None
        assert assess_leads([merged], profile(), None)[0].match_group == "MATCHES_LISTING"


def test_rent_target_reflects_non_promotional_month_and_no_unproven_peak():
    doc = {"items": {"budget.target": known(3500000, strength="SOFT", cost_scope="RENT_ONLY")}}
    rows = assess_leads(
        [
            unit(monthly_peak_vnd=4200000, peak_quote="after first month"),
            unit("b", monthly_peak_vnd=4100000),
        ],
        doc,
        None,
    )
    first, second = [r.criteria_findings[0] for r in rows]
    assert first.status == "OTHER_VALUE" and first.observed == 4200000
    assert second.status == "UNKNOWN"


def test_missing_authoritative_region_cannot_confirm_same_named_ward():
    doc = {"items": {"location.area": known("Phường An Hải, Đà Nẵng", strength="HARD")}}
    row = unit(published_ward="Phường An Hải", published_region="Unknown province")
    (result,) = assess_leads([row], doc, None, strict_region=True)
    assert result.match_group == "NEEDS_VERIFICATION"


def test_nonpositive_or_forged_fees_never_count_as_discount():
    from pydantic import ValidationError

    for field in ("room_fee_vnd", "person_fee_vnd"):
        for value in (-500000, True, 1000.5):
            with pytest.raises(ValidationError):
                unit(**{field: value})


def test_only_known_fields_may_be_trialed_even_with_malformed_old_snapshot():
    with pytest.raises(ValueError):
        apply_trial(
            {"items": {"budget.max": known(2000000, strength="HARD")}}, {"budget.max": 10**400}
        )


def test_offline_price_remains_separate_from_a_malformed_peak():
    doc = profile()
    doc["items"]["budget.max"]["cost_scope"] = "RENT_ONLY"
    row = unit(monthly_peak_vnd=4500000, peak_quote="  ")
    (assessed,) = assess_leads([row], doc, None)
    assert assessed.match_group == "NEEDS_VERIFICATION"
    assert not assessed.cost.complete


@pytest.mark.parametrize("explore_first", [True, False])
def test_fallback_and_direct_discovery_share_one_detail_read(explore_first):
    from app.research_actions import Action
    from app.research_scheduler import Search

    search = Search(4000000, "Central", profile(), "normalized", None, None)
    actions = [
        Action(
            "eno_detail",
            "wide" if explore else "direct",
            "https://example.org/one",
            "source",
            kind="detail",
            exploratory=explore,
        )
        for explore in (explore_first, not explore_first)
    ]
    for action in actions:
        search.enqueue(action)
    remaining = {"detail": 2, "discovery": 0}
    assert search.choose(remaining).target == actions[0].target
    assert search.choose(remaining) is None


def test_no_fallback_may_block_paging_the_in_budget_source():
    from app.research_actions import Action
    from app.research_scheduler import Search

    search = Search(3000000, "Central", profile(3000000), "normalized", None, None)
    expensive = unit("over", rent_vnd=5000000)
    search.rows[expensive.url] = expensive
    search.enqueue(Action("portal_detail", "area", expensive.url, "A", "detail"))
    search.enqueue(Action("eno", "catalog", "Central", "B", offset=20))
    assert search.choose({"detail": 1, "discovery": 1}).op == "eno"


def test_generated_counterfactuals_are_supported_by_the_independent_cost_equation():
    from random import Random

    rng = Random(51174)
    for _ in range(100):
        count = rng.randrange(1, 6)
        minimum = rng.randrange(12, 65)
        cap = rng.randrange(1600000, 6300000)
        base = profile(cap, count)
        base["items"]["floor_area.min"] = known(minimum, strength="HARD")
        rows = []
        costs = {}
        for n in range(8):
            first, peak = sorted(rng.sample(range(1000000, 7300000), 2))
            per_person = rng.randrange(10000, 190000)
            room = rng.randrange(1000, 250000)
            size = rng.randrange(9, 70)
            row = unit(
                str(n),
                rent_vnd=first,
                monthly_peak_vnd=peak,
                peak_quote=str(peak),
                floor_area_m2=size,
                room_fee_vnd=room,
                person_fee_vnd=per_person,
            )
            rows.append(row)
            costs[row.url] = (peak + room + per_person * count, size)

        def eligible(price, area, costs=costs):
            return {url for url, (amount, m2) in costs.items() if amount <= price and m2 >= area}

        original = eligible(cap, minimum)
        snapshot = deepcopy(base)
        alternatives = alternative(base, rows)
        assert alternatives == alternative(base, reversed(rows))
        assert bool(alternatives) == (len(original) < len(rows))
        for option in alternatives:
            changes = option["changes"]
            gained = (
                eligible(changes.get("budget.max", cap), changes.get("floor_area.min", minimum))
                - original
            )
            assert option["example"] in gained and len(gained) == option["units"]
        assert snapshot == base
