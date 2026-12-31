import itertools
from uuid import uuid4

from test_api import create_conversation

from app.decision_support import (
    DecisionScenario,
    OfferFacts,
    SimulatedFees,
    analyze_decision,
    project_cashflow,
)

pytest_plugins = ["test_api"]


def _offer_facts(
    saved_id: str,
    title: str,
    *,
    rent_vnd: int,
    room_fee_vnd: int = 0,
    person_fee_vnd: int = 0,
    floor_area_m2: float = 25.0,
    criteria_gaps: list[dict] | None = None,
    recorded_answers: dict | None = None,
) -> OfferFacts:
    return OfferFacts(
        saved_id=saved_id,
        title=title,
        rent_vnd=rent_vnd,
        room_fee_vnd=room_fee_vnd,
        person_fee_vnd=person_fee_vnd,
        floor_area_m2=floor_area_m2,
        source_expired=False,
        match_group="NEEDS_VERIFICATION",
        criteria_gaps=criteria_gaps or [],
        fee_coverage_quote=None,
        recorded_answers=recorded_answers or {},
        answer_history_depth=0,
    )


def test_thesis_table_24_cashflow_voi_and_simulation_invariants():
    """Verify Table 2.4 (Lan + roommate, 4.5M cap) cashflow, move-in cash, and H3 VOI ordering."""
    room_a = _offer_facts(
        "room-a",
        "Phòng A",
        rent_vnd=3_600_000,
        room_fee_vnd=100_000,
        person_fee_vnd=150_000,
        recorded_answers={
            "deposit_vnd": {
                "field": "deposit_vnd",
                "value": 3_600_000,
                "source": "LANDLORD_REPLY",
                "quote": "Cọc 1 tháng",
                "recorded_at": 1.0,
            }
        },
    )
    room_b = _offer_facts(
        "room-b",
        "Phòng B",
        rent_vnd=4_200_000,
        room_fee_vnd=200_000,
        person_fee_vnd=0,
    )
    room_c = _offer_facts(
        "room-c",
        "Phòng C",
        rent_vnd=2_800_000,
        room_fee_vnd=100_000,
        person_fee_vnd=0,
    )
    profile = {
        "versions": {"current_search": 1, "persistent": 0},
        "profile": {
            "items": {
                "occupant_count": {"state": "KNOWN", "value": 2, "strength": "HARD"},
                "budget.max": {"state": "KNOWN", "value": 4_500_000, "strength": "HARD"},
                "budget.cost_scope": {"state": "KNOWN", "value": "TOTAL_COST", "strength": "HARD"},
            }
        },
    }

    # Exact Table 2.4 numbers for 2 occupants.
    scenario_2 = DecisionScenario(occupants=2, budget_cap_vnd=4_500_000, cost_scope="TOTAL_COST")
    cash_a = project_cashflow(room_a, scenario_2)
    cash_b = project_cashflow(room_b, scenario_2)
    assert cash_a["monthly_floor_vnd"] == 4_000_000
    assert cash_a["headroom_vnd"] == 500_000
    assert cash_a["per_person_monthly_floor_vnd"] == 2_000_000
    assert cash_a["move_in_cash_vnd"] == 7_600_000
    assert cash_a["complete"] is False  # Missing utilities & parking never assumed 0.
    assert cash_b["monthly_floor_vnd"] == 4_400_000
    assert cash_b["headroom_vnd"] == 100_000
    assert cash_b["move_in_cash_vnd"] is None  # Unknown deposit stays None.

    # Changing occupants 2 -> 1 lowers ONLY person_fee_vnd (150k) on Room A, leaves Room B unchanged.
    scenario_1 = DecisionScenario(occupants=1, budget_cap_vnd=4_500_000, cost_scope="TOTAL_COST")
    assert project_cashflow(room_a, scenario_1)["monthly_floor_vnd"] == 3_850_000
    assert project_cashflow(room_b, scenario_1)["monthly_floor_vnd"] == 4_400_000

    # H3 VOI: Room A & B (both near cap where utilities can exclude/flip Top 2) outrank Room C (+1.6M headroom).
    analysis = analyze_decision([room_a, room_b, room_c], profile, scenario_2)
    top_q = analysis["questions"][0]
    assert top_q["saved_id"] in {"room-a", "room-b"}
    assert top_q["can_exclude_hard"] is True
    assert top_q["can_flip_top2"] is True
    assert top_q["impact"] == "EXCLUDES_AND_FLIPS_TOP2"
    c_util = next(
        q
        for q in analysis["questions"]
        if q["saved_id"] == "room-c" and q["field"] == "utilities_vnd"
    )
    assert c_util["can_exclude_hard"] is False


def test_f04_property_order_invariance_monotonicity_and_room_isolation():
    """Permuting input offers preserves exact ranking; adding fees never lowers cost or affects siblings."""
    offers = [
        _offer_facts("id-1", "Phòng 1", rent_vnd=3_500_000, room_fee_vnd=150_000),
        _offer_facts("id-2", "Phòng 2", rent_vnd=3_900_000, room_fee_vnd=100_000),
        _offer_facts("id-3", "Phòng 3", rent_vnd=4_300_000, room_fee_vnd=150_000),
    ]
    profile = {"versions": {"current_search": 0, "persistent": 0}, "profile": {"items": {}}}
    scenario = DecisionScenario(occupants=2, budget_cap_vnd=4_500_000, cost_scope="TOTAL_COST")

    expected_order = None
    expected_top_q = None
    for perm in itertools.permutations(offers):
        res = analyze_decision(list(perm), profile, scenario)
        order = [r["saved_id"] for r in res["ranked_offers"]]
        top_q = (res["questions"][0]["saved_id"], res["questions"][0]["field"])
        if expected_order is None:
            expected_order, expected_top_q = order, top_q
        else:
            assert order == expected_order
            assert top_q == expected_top_q

    # Fee monotonicity + sibling isolation.
    base_b = project_cashflow(offers[1], scenario)
    for extra in (0, 100_000, 350_000, 1_200_000):
        sim = DecisionScenario(
            occupants=2,
            budget_cap_vnd=4_500_000,
            cost_scope="TOTAL_COST",
            simulated_fees={"id-1": SimulatedFees(utilities_vnd=extra, parking_fee_vnd=120_000)},
        )
        base_a = project_cashflow(offers[0], scenario)
        sim_a = project_cashflow(offers[0], sim)
        sim_b = project_cashflow(offers[1], sim)
        assert sim_a["monthly_floor_vnd"] >= base_a["monthly_floor_vnd"]
        assert sim_a["headroom_vnd"] <= base_a["headroom_vnd"]
        assert sim_b == base_b  # Sibling room untouched.


def test_f04_api_simulation_record_answer_rank_flip_undo_and_auth(clients):
    alice, bob, _ = clients
    search_id = create_conversation(alice, "F04 quyết định chọn phòng")["search_id"]

    # Set 2 occupants + 4.5M total cap on F01 profile.
    assert (
        alice.patch(
            f"/v1/preferences?search_id={search_id}",
            json={
                "operation_id": str(uuid4()),
                "scope": "CURRENT_SEARCH",
                "expected_versions": {"current_search": 0, "persistent": 0},
                "operations": [
                    {"op": "SET", "field": "occupant_count", "value": 2, "strength": "HARD"},
                    {"op": "SET", "field": "budget.max", "value": 4_500_000, "strength": "HARD"},
                    {
                        "op": "SET",
                        "field": "budget.cost_scope",
                        "value": "TOTAL_COST",
                        "strength": "HARD",
                    },
                ],
            },
        ).status_code
        == 200
    )

    room_a = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={
            "origin": "MANUAL",
            "title": "Phòng A Xuân La",
            "rent_vnd": 3_600_000,
            "room_fee_vnd": 100_000,
            "person_fee_vnd": 150_000,
            "floor_area_m2": 25.0,
        },
    ).json()
    room_b = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={
            "origin": "MANUAL",
            "title": "Phòng B Lạc Long Quân",
            "rent_vnd": 4_200_000,
            "room_fee_vnd": 200_000,
            "person_fee_vnd": 0,
            "floor_area_m2": 28.0,
        },
    ).json()

    # Cross-account protection.
    assert bob.post(f"/v1/saved-offers/decision?search_id={search_id}", json={}).status_code == 403
    assert (
        bob.post(
            f"/v1/saved-offers/{room_b['id']}/answers",
            json={"field": "utilities_vnd", "value": 150_000, "source": "LANDLORD_REPLY"},
        ).status_code
        == 404
    )

    # Simulation changes scenario without modifying F01 profile versions.
    sim_resp = alice.post(
        f"/v1/saved-offers/decision?search_id={search_id}",
        json={"occupants": 1, "budget_cap_vnd": 4_200_000},
    )
    assert sim_resp.status_code == 200
    sim_data = sim_resp.json()
    assert sim_data["scenario"]["occupants"] == 1
    assert sim_data["scenario"]["budget_cap_vnd"] == 4_200_000
    profile_after = alice.get(f"/v1/preferences?search_id={search_id}").json()
    assert profile_after["versions"] == {"current_search": 1, "persistent": 0}
    assert profile_after["profile"]["items"]["occupant_count"]["value"] == 2

    # Record landlord reply on Room B: utilities 150k -> 4.55M > 4.5M cap -> Room B becomes EXCLUDED.
    ans_resp = alice.post(
        f"/v1/saved-offers/{room_b['id']}/answers",
        json={
            "field": "utilities_vnd",
            "value": 150_000,
            "source": "LANDLORD_REPLY",
            "quote": "Chủ nhà nhắn điện nước trọn gói 150k",
        },
    )
    assert ans_resp.status_code == 200
    ans_body = ans_resp.json()
    assert ans_body["rank_change"]["after_group"] == "EXCLUDED"
    by_id = {r["saved_id"]: r for r in ans_body["analysis"]["ranked_offers"]}
    assert by_id[room_b["id"]]["cashflow"]["monthly_floor_vnd"] == 4_550_000
    assert by_id[room_b["id"]]["can_undo"] is True
    assert by_id[room_a["id"]]["recorded_answers"] == {}  # Room A untouched.

    # Undo restores Room B back to NEEDS_VERIFICATION with 4.4M floor.
    undo_resp = alice.post(f"/v1/saved-offers/{room_b['id']}/answers:undo")
    assert undo_resp.status_code == 200
    undo_body = undo_resp.json()
    by_id_undo = {r["saved_id"]: r for r in undo_body["analysis"]["ranked_offers"]}
    assert by_id_undo[room_b["id"]]["effective_group"] == "NEEDS_VERIFICATION"
    assert by_id_undo[room_b["id"]]["cashflow"]["monthly_floor_vnd"] == 4_400_000
    assert by_id_undo[room_b["id"]]["can_undo"] is False

    # Second undo returns 409 NOTHING_TO_UNDO.
    assert alice.post(f"/v1/saved-offers/{room_b['id']}/answers:undo").status_code == 409

    # Raising simulated budget cap revives a budget-excluded room without editing the F01 profile.
    over_cap_room = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={
            "origin": "MANUAL",
            "title": "Phòng C trên trần cũ",
            "rent_vnd": 4_700_000,
            "room_fee_vnd": 100_000,
        },
    ).json()
    assert over_cap_room["match_group"] == "EXCLUDED"
    raised = alice.post(
        f"/v1/saved-offers/decision?search_id={search_id}",
        json={"budget_cap_vnd": 5_200_000},
    ).json()
    raised_c = next(r for r in raised["ranked_offers"] if r["saved_id"] == over_cap_room["id"])
    assert raised_c["effective_group"] == "NEEDS_VERIFICATION"
    assert raised_c["cashflow"]["headroom_vnd"] == 400_000


def test_f04_voi_v2_cohort_empirical_bounds_proportional_scaling_joint_and_pruning():
    """Verify Data-Driven VOI v2: empirical COHORT quantiles, PROPORTIONAL scaling, joint risk, and Top-2 pruning."""
    profile = {"versions": {"current_search": 0, "persistent": 0}, "profile": {"items": {}}}

    # 1. Component-based priors adapt realistically by segment (not linear rent ratios!):
    # a 20M apartment uses EVN + management fee (~1.8-2.5M), NOT 22% of 20M (4.4M), and motorbike
    # parking stays realistic (~100-160k) rather than exploding with rent.
    budget_room = _offer_facts("budget-3m", "Phòng 3tr", rent_vnd=3_000_000, floor_area_m2=20.0)
    luxury_apt = _offer_facts("lux-20m", "Căn hộ 20tr", rent_vnd=20_000_000, floor_area_m2=65.0)
    res_budget = analyze_decision(
        [budget_room],
        profile,
        DecisionScenario(occupants=1, budget_cap_vnd=3_800_000, cost_scope="TOTAL_COST"),
    )
    res_lux = analyze_decision(
        [luxury_apt],
        profile,
        DecisionScenario(occupants=1, budget_cap_vnd=24_000_000, cost_scope="TOTAL_COST"),
    )
    q_budget = next(q for q in res_budget["questions"] if q["field"] == "utilities_vnd")
    q_lux = next(q for q in res_lux["questions"] if q["field"] == "utilities_vnd")
    assert q_budget["bounds_source"] == "COMPONENT"
    assert q_lux["bounds_source"] == "COMPONENT"
    assert q_lux["probe_bounds_vnd"][1] > q_budget["probe_bounds_vnd"][1] * 2
    assert q_lux["probe_bounds_vnd"][1] < 3_000_000

    # 2. Same-segment Empirical Bayes hierarchical shrinkage kicks in smoothly from sibling rooms.
    obs_1 = _offer_facts(
        "obs-1",
        "Phòng đã biết 1",
        rent_vnd=4_000_000,
        recorded_answers={
            "utilities_vnd": {
                "field": "utilities_vnd",
                "value": 600_000,
                "source": "LANDLORD_REPLY",
                "quote": "",
                "recorded_at": 1.0,
            },
            "parking_fee_vnd": {
                "field": "parking_fee_vnd",
                "value": 150_000,
                "source": "LANDLORD_REPLY",
                "quote": "",
                "recorded_at": 1.0,
            },
        },
    )
    obs_2 = _offer_facts(
        "obs-2",
        "Phòng đã biết 2",
        rent_vnd=4_200_000,
        recorded_answers={
            "utilities_vnd": {
                "field": "utilities_vnd",
                "value": 900_000,
                "source": "LANDLORD_REPLY",
                "quote": "",
                "recorded_at": 1.0,
            },
            "parking_fee_vnd": {
                "field": "parking_fee_vnd",
                "value": 250_000,
                "source": "LANDLORD_REPLY",
                "quote": "",
                "recorded_at": 1.0,
            },
        },
    )
    unknown_room = _offer_facts("unk-3", "Phòng chưa rõ phí", rent_vnd=4_100_000)
    res_cohort = analyze_decision(
        [obs_1, obs_2, unknown_room],
        profile,
        DecisionScenario(occupants=2, budget_cap_vnd=5_200_000, cost_scope="TOTAL_COST"),
    )
    unk_util = next(
        q
        for q in res_cohort["questions"]
        if q["saved_id"] == "unk-3" and q["field"] == "utilities_vnd"
    )
    assert unk_util["bounds_source"] == "EMPIRICAL_BAYES"
    assert unk_util["probe_bounds_vnd"][0] < 750_000 < unk_util["probe_bounds_vnd"][1]
    unk_row = next(r for r in res_cohort["ranked_offers"] if r["saved_id"] == "unk-3")
    assert (
        unk_row["cashflow"]["combined_high_floor_vnd"] > unk_row["cashflow"]["high_month_floor_vnd"]
    )

    # 3. Joint uncertainty detection: neither utilities nor parking alone exceeds cap, but combined they do.
    joint_room = _offer_facts(
        "joint-1", "Phòng sát trần gộp", rent_vnd=3_000_000, room_fee_vnd=450_000
    )
    # Cap = 4_050_000 -> floor = 3_450_000 (headroom 600k).
    # For 1 occupant: utilities high = 18% of 3M = 540k (< 600k), parking high = 5% of 3M = 150k (< 600k),
    # combined = 3_450_000 + 540k + 150k = 4_140_000 > 4_050_000 -> joint_exceeds_cap = True!
    res_joint = analyze_decision(
        [joint_room],
        profile,
        DecisionScenario(occupants=1, budget_cap_vnd=4_050_000, cost_scope="TOTAL_COST"),
    )
    joint_cash = res_joint["ranked_offers"][0]["cashflow"]
    assert joint_cash["exceeds_cap"] is False
    assert joint_cash["joint_exceeds_cap"] is True
    assert joint_cash["combined_high_floor_vnd"] > 4_050_000
    assert res_joint["questions"][0]["joint_risk"] is True

    # 4. Top-2 Dominated Candidate Pruning: Room 3 strictly worse than BOTH Top-2 worst-cases is pruned.
    dom_1 = _offer_facts("dom-1", "Phòng tốt 1", rent_vnd=2_800_000, floor_area_m2=30.0)
    dom_2 = _offer_facts("dom-2", "Phòng tốt 2", rent_vnd=3_000_000, floor_area_m2=28.0)
    dom_3 = _offer_facts("dom-3", "Phòng kém ưu thế", rent_vnd=4_200_000, floor_area_m2=22.0)
    res_dom = analyze_decision(
        [dom_1, dom_2, dom_3],
        profile,
        DecisionScenario(occupants=1, budget_cap_vnd=5_000_000, cost_scope="TOTAL_COST"),
    )
    by_id = {r["saved_id"]: r for r in res_dom["ranked_offers"]}
    assert by_id["dom-1"]["dominated_by"] is None
    assert by_id["dom-2"]["dominated_by"] is None
    assert by_id["dom-3"]["dominated_by"] == "dom-1"
    dom3_questions = [q for q in res_dom["questions"] if q["saved_id"] == "dom-3"]
    non_dom_questions = [q for q in res_dom["questions"] if q["saved_id"] != "dom-3"]
    assert non_dom_questions
    if dom3_questions:
        assert all(q["dominated"] for q in dom3_questions)
        assert res_dom["questions"][0]["dominated"] is False
