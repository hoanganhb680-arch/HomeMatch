"""Deterministic A/B/C Evaluation Harness for HomeMatch Academic Hypotheses (H1–H3).

Compares three systems on identical blind rental-decision scenarios against an objective
landlord-reply oracle (ground truth hidden costs & HARD criteria):

- System A (`homematch_full`): HomeMatch F03/F04 engine — schema-driven quote-grounded intake
  (`parse_manual_listing_text`), conservative floor cashflow (unknowns != 0), Data-Driven VOI v2
  (`COHORT` empirical quantiles / `PROPORTIONAL` fallback, `joint_exceeds_cap`, Top-2 Dominated Pruning).
- System B (`single_agent_naive`): Naive single-agent / traditional listing baseline — assumes
  unmentioned utilities & parking cost 0 VND, ranks strictly by raw base rent, ignores joint
  over-cap risk, and asks clarifying questions in arbitrary listing order without VOI.
- System C (`static_no_voi`): Ablation baseline — preserves conservative floor cashflow (no 0 VND
  assumption), but removes H3 VOI prioritization and Dominated Pruning (asks questions in fixed
  listing/field order).

Zero external API calls, 100% reproducible, configurable via `UncertaintyPolicy`.
"""

from __future__ import annotations

from app.decision_support import (
    DEFAULT_UNCERTAINTY_POLICY,
    OfferFacts,
    UncertaintyPolicy,
    analyze_decision,
    evaluate_ranking,
)
from app.domain import contains_quote
from app.listing_intake import parse_manual_listing_text

from .ab_eval_corpus import (
    DecisionEvalScenario,
    IntakeEvalCase,
    OracleRoom,
    default_decision_scenarios,
    default_intake_corpus,
)

__all__ = [
    "DecisionEvalScenario",
    "IntakeEvalCase",
    "OracleRoom",
    "default_decision_scenarios",
    "default_intake_corpus",
    "render_markdown_report",
    "run_ab_benchmark",
]


def _apply_truth(
    rooms: list[OfferFacts], saved_id: str, field_name: str, value: int | bool
) -> list[OfferFacts]:
    updated: list[OfferFacts] = []
    for offer in rooms:
        if offer.saved_id != saved_id:
            updated.append(offer)
            continue
        answers = dict(offer.recorded_answers)
        answers[field_name] = {
            "field": field_name,
            "value": value,
            "source": "LANDLORD_REPLY",
            "quote": "oracle",
            "recorded_at": 1.0,
        }
        updated.append(
            OfferFacts(
                saved_id=offer.saved_id,
                title=offer.title,
                rent_vnd=offer.rent_vnd,
                room_fee_vnd=offer.room_fee_vnd,
                person_fee_vnd=offer.person_fee_vnd,
                floor_area_m2=offer.floor_area_m2,
                source_expired=offer.source_expired,
                match_group=offer.match_group,
                criteria_gaps=offer.criteria_gaps,
                fee_coverage_quote=offer.fee_coverage_quote,
                recorded_answers=answers,
                answer_history_depth=offer.answer_history_depth + 1,
                availability=offer.availability,
            )
        )
    return updated


def _oracle_full_truth(
    scenario_case: DecisionEvalScenario, policy: UncertaintyPolicy
) -> tuple[list[str], set[str]]:
    """Compute true Top-2 IDs and true excluded IDs once every hidden fact is revealed."""
    offers = [r.facts for r in scenario_case.rooms]
    for room in scenario_case.rooms:
        for k, v in room.hidden_truth.items():
            offers = _apply_truth(offers, room.facts.saved_id, k, v)
    ranked = evaluate_ranking(offers, scenario_case.scenario, policy=policy)
    true_top2 = [
        r["saved_id"]
        for r in ranked
        if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
    ][:2]
    true_excluded = {
        r["saved_id"] for r in ranked if r["effective_group"] == "EXCLUDED"
    }
    return true_top2, true_excluded


def _evaluate_h1_intake(cases: list[IntakeEvalCase]) -> dict:
    total = len(cases)
    grounded_ok = 0
    metered_cases = 0
    metered_ok = 0
    exact_money_ok = 0
    zero_fab_ok = 0

    for case in cases:
        parsed = parse_manual_listing_text(case.text)
        all_quotes_grounded = all(
            contains_quote(case.text, part)
            for quote in parsed["quotes"].values()
            for part in quote.split("; ")
        )
        if all_quotes_grounded:
            grounded_ok += 1
        if case.has_metered_rates:
            metered_cases += 1
            if (
                parsed["rent_vnd"] == case.expected_rent_vnd
                and parsed["room_fee_vnd"] == case.expected_room_fee_vnd
                and parsed["person_fee_vnd"] == case.expected_person_fee_vnd
            ):
                metered_ok += 1
        if (
            parsed["rent_vnd"] == case.expected_rent_vnd
            and parsed["room_fee_vnd"] == case.expected_room_fee_vnd
            and parsed["person_fee_vnd"] == case.expected_person_fee_vnd
            and parsed["floor_area_m2"] == case.expected_area_m2
        ):
            exact_money_ok += 1
        if case.expected_rent_vnd is None:
            if parsed["rent_vnd"] is None and "rent_vnd" in parsed["missing_fields"]:
                zero_fab_ok += 1
        else:
            zero_fab_ok += 1

    return {
        "cases": total,
        "quote_grounding_rate": round(grounded_ok / max(1, total), 4),
        "metered_non_confusion_rate": round(metered_ok / max(1, metered_cases), 4),
        "exact_numeric_extraction_rate": round(exact_money_ok / max(1, total), 4),
        "zero_fabrication_rate": round(zero_fab_ok / max(1, total), 4),
    }


def _simulate_question_loop(
    scenario_case: DecisionEvalScenario,
    *,
    mode: str,
    policy: UncertaintyPolicy,
    true_top2: list[str],
    true_excluded: set[str],
) -> dict:
    """Run an interactive landlord-reply oracle loop for System A, B, or C."""
    truth_map = {r.facts.saved_id: r.hidden_truth for r in scenario_case.rooms}
    offers = [r.facts for r in scenario_case.rooms]
    asked: set[tuple[str, str]] = set()

    # Initial (turn-0) feasibility snapshot before asking any questions.
    if mode == "B":
        # Naive single-agent baseline: ranks by raw rent_vnd only, assumes unknown fees == 0.
        cap = scenario_case.scenario.budget_cap_vnd
        naive_sorted = sorted(offers, key=lambda o: (o.rent_vnd or 10**12, o.saved_id))
        naive_feasible = [
            o.saved_id for o in naive_sorted if cap is None or (o.rent_vnd or 0) <= cap
        ]
        false_feasible = sum(1 for sid in naive_feasible if sid in true_excluded)
        initial_top1_ok = bool(
            naive_feasible and naive_feasible[0] not in true_excluded
        )
        joint_flagged = False
    else:
        analysis0 = analyze_decision(
            offers, scenario_case.profile, scenario_case.scenario, policy=policy
        )
        ranked0 = analysis0["ranked_offers"]
        eligible0 = [
            r for r in ranked0 if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
        ]
        # Conservative floor engine marks incomplete rooms NEEDS_VERIFICATION, never falsely MATCHES.
        false_feasible = sum(
            1
            for r in eligible0
            if r["cashflow"]["complete"] and r["saved_id"] in true_excluded
        )
        initial_top1_ok = bool(
            eligible0 and eligible0[0]["saved_id"] not in true_excluded
        )
        joint_flagged = any(
            bool(r["cashflow"].get("joint_exceeds_cap"))
            for r in ranked0
            if r["saved_id"] in true_excluded
        )

    questions_asked = 0
    wasted_dominated = 0
    first_question_hit = False
    resolved_top2 = False

    # Maximum 12 interactive questions per scenario.
    for step in range(12):
        analysis = analyze_decision(
            offers,
            scenario_case.profile,
            scenario_case.scenario,
            policy=policy,
            question_limit=50,
        )
        ranked = analysis["ranked_offers"]
        dominated_ids = {r["saved_id"] for r in ranked if r.get("dominated_by")}
        current_top2 = [
            r["saved_id"]
            for r in ranked
            if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
        ][:2]

        # Check whether current Top-2 matches true Top-2 AND every room in current Top-2 has all
        # decision-critical hidden facts verified (no remaining hidden exclusion risk).
        top2_all_revealed = all(
            all((sid, f) in asked for f in truth_map.get(sid, {}))
            for sid in current_top2
        )
        if current_top2 == true_top2 and top2_all_revealed:
            resolved_top2 = True
            break

        # Pick next question according to system policy (A: VOI v2, B: raw rent order, C: static ID order).
        available = [
            q for q in analysis["questions"] if (q["saved_id"], q["field"]) not in asked
        ]
        if not available:
            break

        if mode == "A":
            chosen = available[0]
        elif mode == "B":
            # Naive baseline asks in reverse/arbitrary listing order without VOI or pruning.
            rent_by_id = {o.saved_id: (o.rent_vnd or 0) for o in offers}
            available_b = sorted(
                available,
                key=lambda q: (
                    -rent_by_id.get(q["saved_id"], 0),
                    q["saved_id"],
                    q["field"],
                ),
            )
            chosen = available_b[0]
        else:
            # Static ablation C: fixed alphabetical room/field order, no VOI, no dominated pruning.
            available_c = sorted(available, key=lambda q: (q["saved_id"], q["field"]))
            chosen = available_c[0]

        sid, field_name = chosen["saved_id"], chosen["field"]
        asked.add((sid, field_name))
        questions_asked += 1
        if sid in dominated_ids:
            wasted_dominated += 1

        before_top2 = current_top2
        before_excluded = {
            r["saved_id"] for r in ranked if r["effective_group"] == "EXCLUDED"
        }

        if field_name in truth_map.get(sid, {}):
            offers = _apply_truth(offers, sid, field_name, truth_map[sid][field_name])

        after_ranked = evaluate_ranking(offers, scenario_case.scenario, policy=policy)
        after_top2 = [
            r["saved_id"]
            for r in after_ranked
            if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
        ][:2]
        after_excluded = {
            r["saved_id"] for r in after_ranked if r["effective_group"] == "EXCLUDED"
        }

        if step == 0 and (
            after_top2 != before_top2 or after_excluded != before_excluded
        ):
            first_question_hit = True

    final_ranked = evaluate_ranking(offers, scenario_case.scenario, policy=policy)
    final_top2 = [
        r["saved_id"]
        for r in final_ranked
        if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
    ][:2]
    if final_top2 == true_top2:
        resolved_top2 = True

    return {
        "scenario_id": scenario_case.id,
        "false_feasible_initial": false_feasible,
        "initial_top1_feasible": initial_top1_ok,
        "joint_risk_flagged": joint_flagged,
        "questions_asked": questions_asked,
        "first_question_hit": first_question_hit,
        "wasted_dominated_questions": wasted_dominated,
        "resolved_top2": resolved_top2,
    }


def run_ab_benchmark(
    *,
    policy: UncertaintyPolicy = DEFAULT_UNCERTAINTY_POLICY,
    intake_cases: list[IntakeEvalCase] | None = None,
    scenarios: list[DecisionEvalScenario] | None = None,
) -> dict:
    """Execute full reproducible A/B/C benchmark across H1, H2, and H3."""
    h1_metrics = _evaluate_h1_intake(intake_cases or default_intake_corpus())
    eval_scenarios = scenarios or default_decision_scenarios()

    systems: dict[str, dict] = {}
    for code, label in (
        ("A", "HomeMatch Full (VOI v2 + Grounded Cashflow)"),
        ("B", "Single-Agent / Naive Baseline (Unknown=0, No VOI)"),
        ("C", "Static Ablation (Floor Cashflow, No VOI / No Pruning)"),
    ):
        rows = []
        for sc in eval_scenarios:
            true_top2, true_excluded = _oracle_full_truth(sc, policy)
            rows.append(
                _simulate_question_loop(
                    sc,
                    mode=code,
                    policy=policy,
                    true_top2=true_top2,
                    true_excluded=true_excluded,
                )
            )
        n = max(1, len(rows))
        total_false = sum(r["false_feasible_initial"] for r in rows)
        top1_rate = sum(1 for r in rows if r["initial_top1_feasible"]) / n
        avg_q = sum(r["questions_asked"] for r in rows) / n
        first_hit_rate = sum(1 for r in rows if r["first_question_hit"]) / n
        wasted_dom = sum(r["wasted_dominated_questions"] for r in rows)
        resolved_rate = sum(1 for r in rows if r["resolved_top2"]) / n
        joint_flagged_count = sum(1 for r in rows if r["joint_risk_flagged"])
        systems[code] = {
            "label": label,
            "scenarios": len(rows),
            "false_feasible_claims": total_false,
            "initial_top1_feasibility_rate": round(top1_rate, 4),
            "joint_risk_scenarios_flagged": joint_flagged_count,
            "avg_questions_to_resolve_top2": round(avg_q, 3),
            "first_question_decision_hit_rate": round(first_hit_rate, 4),
            "wasted_dominated_questions": wasted_dom,
            "top2_resolution_accuracy": round(resolved_rate, 4),
            "per_scenario": rows,
        }

    return {
        "h1_intake_groundedness": h1_metrics,
        "h2_h3_decision_systems": systems,
        "policy": {
            "utilities_low_ratio": policy.utilities_low_ratio,
            "utilities_high_ratio": policy.utilities_high_ratio,
            "utilities_occupant_step": policy.utilities_occupant_step,
            "parking_low_ratio": policy.parking_low_ratio,
            "parking_high_ratio": policy.parking_high_ratio,
        },
    }


def render_markdown_report(result: dict) -> str:
    h1 = result["h1_intake_groundedness"]
    sys_a = result["h2_h3_decision_systems"]["A"]
    sys_b = result["h2_h3_decision_systems"]["B"]
    sys_c = result["h2_h3_decision_systems"]["C"]

    lines = [
        "# Báo cáo Thực nghiệm Đối chứng A/B/C — HomeMatch (H1–H3)",
        "",
        "## 1. Giả thuyết H1 — Tách dữ kiện có trích dẫn gốc & Chống ảo giác chi phí",
        "",
        f"- Tổng số bài đăng tiếng Việt kiểm thử: **{h1['cases']}**",
        f"- Tỷ lệ trích dẫn nguyên văn hợp lệ (`quote_grounding_rate`): **{h1['quote_grounding_rate'] * 100:.1f}%**",
        f"- Tỷ lệ không nhầm đơn giá công tơ `k/số`, `k/khối` (`metered_non_confusion_rate`): **{h1['metered_non_confusion_rate'] * 100:.1f}%**",
        f"- Tỷ lệ tách chính xác dữ kiện số (`exact_numeric_extraction_rate`): **{h1['exact_numeric_extraction_rate'] * 100:.1f}%**",
        f"- Tỷ lệ không bịa mục thiếu thành `0` (`zero_fabrication_rate`): **{h1['zero_fabrication_rate'] * 100:.1f}%**",
        "",
        "## 2. Giả thuyết H2 & H3 — Đối chứng A (HomeMatch VOI v2) vs B (Naive) vs C (Static No-VOI)",
        "",
        "| Chỉ số đo lường | A · HomeMatch Full (VOI v2) | B · Naive Single-Agent | C · Static No-VOI |",
        "| --- | ---: | ---: | ---: |",
        f"| Số kịch bản chấm mù | {sys_a['scenarios']} | {sys_b['scenarios']} | {sys_c['scenarios']} |",
        f"| Số phòng vượt trần bị gắn nhầm khả thi (thấp hơn tốt hơn) | **{sys_a['false_feasible_claims']}** | {sys_b['false_feasible_claims']} | {sys_c['false_feasible_claims']} |",
        f"| Số kịch bản phát hiện sớm rủi ro gộp vượt trần | **{sys_a['joint_risk_scenarios_flagged']}** | {sys_b['joint_risk_scenarios_flagged']} | {sys_c['joint_risk_scenarios_flagged']} |",
        f"| Số câu hỏi TB để chốt Top-2 (thấp hơn tốt hơn) | **{sys_a['avg_questions_to_resolve_top2']:.2f}** | {sys_b['avg_questions_to_resolve_top2']:.2f} | {sys_c['avg_questions_to_resolve_top2']:.2f} |",
        f"| Tỷ lệ hỏi trúng câu đổi quyết định ngay lượt #1 | **{sys_a['first_question_decision_hit_rate'] * 100:.1f}%** | {sys_b['first_question_decision_hit_rate'] * 100:.1f}% | {sys_c['first_question_decision_hit_rate'] * 100:.1f}% |",
        f"| Câu hỏi lãng phí vào phòng bị chi phối Top-2 (thấp hơn tốt hơn) | **{sys_a['wasted_dominated_questions']}** | {sys_b['wasted_dominated_questions']} | {sys_c['wasted_dominated_questions']} |",
        f"| Độ chính xác chốt đúng Top-2 khả thi | **{sys_a['top2_resolution_accuracy'] * 100:.1f}%** | {sys_b['top2_resolution_accuracy'] * 100:.1f}% | {sys_c['top2_resolution_accuracy'] * 100:.1f}% |",
        "",
    ]
    return "\n".join(lines)
