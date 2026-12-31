import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "f02_eval"))
from f02_blind_gate import ROOT, evaluate, read_lines
from f02_blind_pool import packet


def example():
    runs = [
        {
            "case": "s",
            "arm": arm,
            "capture_id": "capture",
            "environment_id": "env",
            "hard_fields": ["rent"],
            "usage": {
                "discovery_http_attempts": 1,
                "detail_http_attempts": 1,
                "model_decisions": 0,
                "deadline_s": 30,
                "read_phase_s": 20,
            },
            "documents": {"a": ["rent"], "b": ["rent"]},
            "top5": ["a", "b"],
            "safety": {"duplicate_jobs": 0, "stale_results": 0, "false_merges": 0},
        }
        for arm in ("frozen", "new")
    ]
    labels = [
        {
            "case": "s",
            "doc": doc,
            "hard": {"rent": "PASS"},
            "basis": {"rent": "publisher price"},
            "room": "same",
            "reviewer": "R1",
            "disputed": False,
            "possible_merge": True,
            "adjudicator": "R2",
        }
        for doc in ("a", "b")
    ]
    cases = [
        {"id": "s", "split": "holdout", "family": "example", "need": "monthly rent"}
    ]
    return runs, labels, cases


def test_blind_gate_does_not_reward_duplicate_urls_or_unjudged_rooms():
    runs, labels, cases = example()
    runs[0].update(documents={"a": ["rent"]}, top5=["a"])
    result = evaluate(cases, runs, labels, "new", "frozen")
    assert result["mean_delta"] == result["top5_delta"] == 0
    labels[1].update(room=None, hard={"rent": "UNKNOWN"}, adjudicator="R1")
    result = evaluate(cases, runs, labels, "new", "frozen")
    assert not result["promote"] and result["unknown_identity"] == 1
    assert any("unsupported HARD" in p for p in result["problems"])
    assert any("independent review" in p for p in result["problems"])
    incomplete = evaluate(cases, runs, [], "new", "frozen")
    assert incomplete["unjudged"] == 2
    assert incomplete["paired_95"] is None and incomplete["mean_delta"] is None


def test_packet_includes_non_top_and_omits_arm_and_score():
    runs, _, cases = example()
    docs = [
        {
            "doc": doc,
            "case": "s",
            "source": "source",
            "url": "https://example.org/" + doc,
            "observed_at": "time",
            "facts": {},
            "arm": "private",
        }
        for doc in ("a", "b", "outside")
    ]
    rows = packet(runs, docs, cases, "seed")
    assert {r["doc"] for r in rows} == {"a", "b", "outside"}
    assert all("arm" not in r and "top5" not in r for r in rows)
    with pytest.raises(ValueError, match="lack source"):
        packet(runs, docs[:1], cases, "seed")


def test_locked_split():
    scenarios = read_lines(ROOT / "scenarios.jsonl")
    dev = [s for s in scenarios if s["split"] == "dev"]
    holdout = [s for s in scenarios if s["split"] == "holdout"]
    assert len(dev) == 12 and len(holdout) == 24
    assert {s["family"] for s in dev}.isdisjoint(s["family"] for s in holdout)


def test_release_requires_measured_gain_and_no_hard_violation_on_complete_pairs():
    runs, labels, cases = [], [], []
    for i in range(24):
        case = f"h{i}"
        pair, judgments, scenario = example()
        pair[0].update(documents={"a": ["rent"]}, top5=["a"])
        for run in pair:
            run["case"] = case
        for label in judgments:
            label.update(case=case, room=f"{case}-{label['doc']}")
        scenario[0]["id"] = case
        runs.extend(pair)
        labels.extend(judgments)
        cases.extend(scenario)
    result = evaluate(cases, runs, labels, "new", "frozen")
    assert result["promote"] and result["paired_95"] == (1, 1)
    labels[1]["hard"]["rent"] = "FAIL"
    result = evaluate(cases, runs, labels, "new", "frozen")
    assert not result["promote"]
    assert any("HARD violation in Top 5" in p for p in result["problems"])


def test_verified_gate_does_not_count_reworded_scenarios_as_new_families():
    cases, runs, labels = [], [], []
    for i in range(24):
        pair, review, spec = example()
        name = str(i)
        spec[0].update(id=name)
        cases.extend(spec)
        pair[0].update(documents={"a": ["rent"]}, top5=["a"])
        for arm in pair:
            arm["case"] = name
        for j in review:
            j.update(
                case=name,
                room=name + j["doc"],
                identity_basis="inventory",
                available="YES",
            )
        labels.extend(review)
        runs.extend(pair)
    score = evaluate(cases, runs, labels, "new", "frozen", verified=True)
    assert not score["promote"] and score["families"] == 1
    for item in cases:
        item["family"] = item["id"]
    score = evaluate(cases, runs, labels, "new", "frozen", verified=True)
    assert score["families"] == 24 and score["top5_95"] == (1, 1)
    assert score["coverage_delta"] == 0
    assert not score[
        "promote"
    ]  # No proof of independent safety and availability checks.


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "shared_room",
        "wrong_budget",
        "repeated_unit",
        "blank_basis",
        "same_reviewer",
        "phantom_attempt",
        "empty_claims",
    ],
)
def test_verified_gate_does_not_promote_manufactured_gains(fault):
    cases, runs, labels = [], [], []
    for i in range(24):
        pair, reviews, spec = example()
        case = f"request-{i}"
        spec[0].update(id=case, family=case)
        cases.extend(spec)
        pair[0].update(documents={"a": ["rent"]}, top5=["a"])
        for run in pair:
            run.update(case=case, capture_id=case)
            run["usage"].update(model_http_attempts=1, model_decisions=1)
            run["safety"].update(
                deferred_jobs=0, privacy_errors=0, after_cancel=0, source_instructions=0
            )
        for review in reviews:
            review.update(
                case=case,
                room=case + review["doc"],
                identity_basis="provider unit",
                available="YES",
            )
        if fault == "shared_room":
            reviews[1]["room"] = "one apartment"
        elif fault == "wrong_budget":
            pair[1]["usage"]["detail_http_attempts"] = 0.5
        elif fault == "repeated_unit":
            pair[1]["documents"]["copy"] = ["rent"]
            pair[1]["top5"].append("copy")
            reviews.append(dict(reviews[1], doc="copy"))
        elif fault == "blank_basis":
            reviews[1]["basis"]["rent"] = " "
        elif fault == "same_reviewer":
            reviews[1]["adjudicator"] = " r1 "
        elif fault == "phantom_attempt":
            pair[1]["usage"]["model_http_attempts"] = 0
        elif fault == "empty_claims":
            pair[1]["documents"]["b"] = []
        runs.extend(pair)
        labels.extend(reviews)
    result = evaluate(cases, runs, labels, "new", "frozen", verified=True)
    assert result["promote"] == (fault == "none"), result


def test_masked_arm_name_cannot_change_scoring_protocol():
    pair, labels, cases = example()
    expected = evaluate(cases, pair, labels, "new", "frozen", verified=False)
    pair[1]["arm"] = "verified"
    assert (
        evaluate(cases, pair, labels, "verified", "frozen", verified=False) == expected
    )


def test_scoring_never_uses_the_arm_to_supply_extra_evidence(monkeypatch):
    import runpy

    monkeypatch.syspath_prepend(str(ROOT.parent / "f02-decision"))
    monkeypatch.setenv("TRIAL", "candidate")
    monkeypatch.setenv("F02_DECISION_SUPPORT", "1")
    replay = runpy.run_path(str(ROOT.parent / "f02-decision/replay.py"))
    run = replay["run"]
    case = next(
        row for row in replay["pools"]() if any(item["closed"] for item in row["items"])
    )
    observed = []
    factory = replay["api"].pilot.Lead

    def capture(**kwargs):
        observed.append(kwargs)
        return factory(**kwargs)

    monkeypatch.setattr(replay["api"].pilot, "Lead", capture)
    run(case)
    before = observed.copy()
    observed.clear()
    monkeypatch.setenv("TRIAL", "baseline")
    monkeypatch.setenv("F02_DECISION_SUPPORT", "0")
    run(case)
    assert observed and observed == before


def test_trial_checks_the_loaded_scheduler_independently_of_directory_name(
    tmp_path, monkeypatch
):
    import f02_trial_setup as trial

    monkeypatch.setattr(trial, "ROOT", tmp_path)
    new = tmp_path / "backend"
    old = tmp_path / "archive" / "backend"
    for root in (new, old):
        (root / "app").mkdir(parents=True)
        (root / "app/research_scheduler.py").touch()
    monkeypatch.setenv("TRIAL_BASELINE_BACKEND", str(old))
    for name, expected, other in (("baseline", old, new), ("candidate", new, old)):
        monkeypatch.setenv("TRIAL", name)
        assert trial.is_candidate(expected / "app/research_scheduler.py") == (
            name == "candidate"
        )
        with pytest.raises(RuntimeError):
            trial.is_candidate(other / "app/research_scheduler.py")
    monkeypatch.setenv("TRIAL", "typo")
    with pytest.raises(ValueError):
        trial.is_candidate(new / "app/research_scheduler.py")
    monkeypatch.setenv("TRIAL_BASELINE_BACKEND", str(new))
    with pytest.raises(ValueError):
        trial.baseline_backend()
