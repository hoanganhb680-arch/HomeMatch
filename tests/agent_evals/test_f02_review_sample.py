import os

import pytest
from tools.f02_eval.f02_discovery_trial import trial_sources
from tools.f02_eval.f02_review_sample import review_sample, summarize


def test_inventory_runs_require_explicit_mode_and_workspace_settings(monkeypatch):
    monkeypatch.setenv("GIAYTONHA_API_KEY", "synthetic")
    monkeypatch.setenv("F02_INVENTORY_PUBLIC_URL", "https://example.org/{listing_id}")
    monkeypatch.delenv("F02_INVENTORY_WORKSPACE", raising=False)
    with pytest.raises(ValueError), trial_sources("", authorized_inventory=True):
        pass
    monkeypatch.setenv("F02_INVENTORY_WORKSPACE", "test")
    with trial_sources(""):
        assert not os.getenv("GIAYTONHA_API_KEY")
    with trial_sources("", authorized_inventory=True):
        assert os.environ["GIAYTONHA_API_KEY"] == "synthetic"


def test_blind_sample_covers_competitors_and_rejects_incomplete_grades():
    runs = [
        {"case": "x", "arm": arm, "top5": [doc], "documents": {doc: [], "other": []}}
        for arm, doc in (("serving", "a"), ("round_robin", "b"), ("adaptive", "b"))
    ]
    facts = [
        {
            "case": "x",
            "doc": doc,
            "facts": {},
            "source": "publisher",
            "observed_at": "now",
        }
        for doc in ("a", "b", "other")
    ]
    cases = [{"id": "x", "split": "holdout", "need": "25 square metres"}]
    profiles = [
        {"case": "x", "profile": {"items": {"size": {"value": 25, "strength": "HARD"}}}}
    ]
    sample = review_sample(cases, profiles, runs, facts)
    assert {r["doc"] for r in sample[0]["observations"]} == {"a", "b", "other"}
    assert all("arm" not in r and "rank" not in r for r in sample[0]["observations"])
    with pytest.raises(ValueError):
        summarize(sample, runs, [])
    grades = [
        {
            "case": "x",
            "doc": r["doc"],
            "hard": {"size": "UNKNOWN"},
            "basis": {"size": "missing"},
        }
        for r in sample[0]["observations"]
    ]
    totals = summarize(sample, runs, grades)
    assert totals["adaptive"] == totals["round_robin"] == totals["serving"]
    assert totals["adaptive"]["incomplete"] == 1
