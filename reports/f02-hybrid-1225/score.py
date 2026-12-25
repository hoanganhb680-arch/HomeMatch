"""Aggregate at case level, rejecting missing cases and mixed or partial cohorts."""

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
ARMS = ("compact", "coverage", "hybrid")


def rows(file):
    return [
        json.loads(line)
        for line in (HERE / file).read_text(encoding="utf-8-sig").splitlines()
    ]


def labeled(prefix):
    expected = None
    for arm in ARMS:
        batch = rows(prefix + arm + ".jsonl")
        labels = {r["batch"]: r["expected"] for r in batch}
        assert len(labels) == len(batch) and labels
        if expected is not None:
            assert expected == labels
        expected = labels
        for r in batch:
            shown, truth = set(r["shown"]), set(r["expected"])
            assert set(r["unsafe"]) == shown - truth
            assert set(r["missed"]) == truth - shown
            assert set(r["false_hard"]) <= set(r["matched"]) <= shown
            assert len(r["events"]) <= 3
        relevant = sum(len(r["expected"]) for r in batch)
        shown = sum(len(r["shown"]) for r in batch)
        wrong = sum(len(r["unsafe"]) for r in batch)
        hard = sum(len(r["matched"]) for r in batch)
        false = sum(len(r["false_hard"]) for r in batch)
        print(
            prefix,
            arm,
            "precision",
            f"{shown - wrong}/{shown}",
            "recall",
            f"{shown - wrong}/{relevant}",
            "valid HARD",
            hard - false,
            "false HARD",
            false,
            "calls",
            sum(len(r["events"]) for r in batch),
        )


def public(name):
    dataset = rows(name)
    arms = {a: {r["area"]: r for r in dataset if r["arm"] == a} for a in ARMS}
    assert sum(map(len, arms.values())) == len(dataset)
    for arm, group in arms.items():
        assert group and group.keys() == arms["compact"].keys()
        for area, record in group.items():
            assert "error" not in record and len(record["events"]) <= 3
            assert record["reads"] == arms["compact"][area]["reads"]
            assert record["matched"] <= record["n"] <= 5
        print(
            arm,
            {
                k: sum(r[k] for r in group.values())
                for k in ("n", "matched", "tokens", "ms", "reads")
            },
            "calls",
            sum(len(r["events"]) for r in group.values()),
            "lost HARD",
            [
                area
                for area, r in group.items()
                if r["matched"] < arms["compact"][area]["matched"]
            ],
        )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        public(sys.argv[1])
    else:
        labeled("")
        labeled("holdout-")
        public("paired.jsonl")
