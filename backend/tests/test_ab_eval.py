"""Reproducible tests for the A/B/C academic evaluation harness (H1–H3)."""

from app.ab_eval import render_markdown_report, run_ab_benchmark


def test_ab_benchmark_validates_h1_h2_h3_superiority_and_determinism():
    run1 = run_ab_benchmark()
    run2 = run_ab_benchmark()
    assert run1 == run2  # 100% deterministic across repeated runs.

    # H1: Quote-grounded intake achieves 100% grounding, zero fabrication, and metered-rate immunity.
    h1 = run1["h1_intake_groundedness"]
    assert h1["cases"] >= 5
    assert h1["quote_grounding_rate"] == 1.0
    assert h1["metered_non_confusion_rate"] == 1.0
    assert h1["exact_numeric_extraction_rate"] == 1.0
    assert h1["zero_fabrication_rate"] == 1.0

    sys_a = run1["h2_h3_decision_systems"]["A"]
    sys_b = run1["h2_h3_decision_systems"]["B"]
    sys_c = run1["h2_h3_decision_systems"]["C"]

    # H2: System A makes 0 false-feasible claims (unlike naive System B which assumes unknown=0).
    assert sys_a["false_feasible_claims"] == 0
    assert sys_b["false_feasible_claims"] > 0
    assert sys_a["joint_risk_scenarios_flagged"] > sys_b["joint_risk_scenarios_flagged"]

    # H3: VOI v2 (A) resolves Top-2 with fewer or equal questions, higher first-question hit rate,
    # and zero wasted questions on Pareto-dominated candidates.
    assert sys_a["top2_resolution_accuracy"] == 1.0
    assert sys_a["wasted_dominated_questions"] == 0
    assert sys_a["avg_questions_to_resolve_top2"] <= sys_b["avg_questions_to_resolve_top2"]
    assert sys_a["avg_questions_to_resolve_top2"] <= sys_c["avg_questions_to_resolve_top2"]
    assert sys_a["first_question_decision_hit_rate"] >= sys_b["first_question_decision_hit_rate"]
    assert sys_a["first_question_decision_hit_rate"] >= sys_c["first_question_decision_hit_rate"]

    # Markdown report renders cleanly with all three systems.
    md = render_markdown_report(run1)
    assert "HomeMatch Full (VOI v2)" in md
    assert "Naive Single-Agent" in md
    assert "Static No-VOI" in md
