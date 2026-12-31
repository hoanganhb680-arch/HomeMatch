from pathlib import Path

import pytest


def test_cluster_disjoint_results_do_not_refill_or_drop_empty_queries(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools" / "f02_eval"))
    from f02_pilot_score import exclude_seen

    known = {"old": {"cluster": "duplicate"}}
    labels = {"new": {"cluster": "fresh"}, "x": {"cluster": "duplicate"}}
    rows = [{"top": ["x"], "asserted": ["x"], "extra": ["new"]}]
    result = exclude_seen(rows, labels, known)
    assert result == [{"top": [], "asserted": [], "extra": ["new"]}]
    assert rows[0]["top"] == ["x"]


def test_scorer_detects_wrong_acceptance_duplicate_and_empty_search(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools" / "f02_eval"))
    from f02_pilot_score import score

    labels = {
        key: {"case": "1", "status": status, "cluster": cluster}
        for key, status, cluster in [
            ("a", "P", "room"),
            ("b", "P", "room"),
            ("c", "S", "bed"),
            ("d", "A", "missing"),
            ("e", "M", "no-source"),
        ]
    }
    rows = [
        {
            "arm": "trial",
            "case": "1",
            "top": ["a", "b", "c", "d"],
            "asserted": ["d", "c"],
            "extra": ["e"],
        },
        {"arm": "trial", "case": "2", "top": [], "asserted": [], "extra": []},
    ]
    result = score(rows, labels, 2)["trial"]
    assert result["useful"] == 2 and result["useful_per_query"] == 1
    assert (
        result["empty"] == 1 and result["unsafe_top"] == 1 and result["unsupported_assertions"] == 2
    )
    assert result["unjudged_pool"] == 1
    from f02_pilot_score import pooled_metrics

    stats = pooled_metrics(rows, labels, [["a", "d"]])["trial"]
    assert stats["merged_useful"] == 1
    assert stats["pool_useful"] == 2
    assert stats["missed"] == 0
    assert stats["provisional_precision"] == 0.75
    assert stats["pool_recall"] == 1
    timed_out = {**rows[1], "error": "TimeoutError"}
    timed_out.pop("extra")
    failed = score([rows[0], timed_out], labels, 2)["trial"]
    assert failed["empty"] == failed["errors"] == 1 and failed["by_query"] == [2, 0]
    with pytest.raises(ValueError):
        score(rows, {}, 2)
    with pytest.raises(ValueError):
        score(rows[:1], labels, 2)
