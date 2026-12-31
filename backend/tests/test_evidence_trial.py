import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "f02_eval"))
from f02_evidence_score import evaluate


def test_empty_is_counted_duplicate_not_rewarded_and_unjudged_bounded():
    runs = [
        {"case": "x", "top": ["p", "q", "a"]},
        {"case": "y", "top": []},
        {"case": "z", "top": ["u"]},
    ]
    labels = {k: {"status": "PASS", "cluster": "one"} for k in ("p", "q")}
    labels["a"] = {"status": "UNKNOWN"}
    score = evaluate(runs, labels)
    assert (score["served"], score["possible"], score["requests"]) == (1, 2, 3)
    assert score["verified"] == 1 and score["unjudged"] == 1
    assert score["violations"] == 0


def test_duplicate_cases_and_unknown_labels_fail_closed():
    with pytest.raises(ValueError):
        evaluate([{"case": "a", "top": []}] * 2, {})
    with pytest.raises(ValueError):
        evaluate([{"case": "a", "top": ["b"]}], {"b": {"status": "MAYBE"}})
