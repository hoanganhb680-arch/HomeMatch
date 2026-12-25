"""Paired, publication-level Top 5 and loss accounting for two linked reader revisions."""

import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "f02-evidence-9"


def scores(path, labels):
    samples = [json.loads(line) for line in path.read_text("utf8").splitlines()]
    series = {(s["reverse"], s["loss"]): s for s in samples}
    assert len(series) == len(samples) == 8
    expected = {key for key, label in labels.items() if label == "whole"}
    counts = Counter()
    for loss in range(4):
        orders = []
        for reverse in (False, True):
            sample = series[reverse, loss]
            calls = sample["actions"]
            assert set(sample["by_ad"]) == set(labels) and len(calls) <= 3
            dropped = [i for i, (_, mode, _) in enumerate(calls, 1) if mode == "drop"]
            assert dropped == ([loss] if 0 < loss <= len(calls) else [])
            results = sample["results"]
            order = [r["id"] for r in results]
            assert set(order) <= set(labels) and len(order) == len(set(order)) <= 5
            hard = {r["id"] for r in results if r["group"] == "MATCHES_LISTING"}
            orders.append(order)
            counts.update(
                attempts=len(calls),
                drops=len(dropped),
                errors=sum(
                    status != "OK" and mode != "drop" for _, mode, status in calls
                ),
                false_hard=len(hard - expected),
                verified=sum(sample["by_ad"][k] == "RENT_ONLY" for k in expected),
                offers=len(expected),
            )
            mode = "loss" if loss else "normal"
            counts[mode] += len(hard & expected)
            counts[mode + "_slots"] += min(len(expected), 5)
        counts["changed"] += int(set(orders[0]) != set(orders[1]))
    return counts


def isolation():
    cases = json.loads((HERE / "holdout.json").read_text("utf8"))
    labels = {
        (name, i): ok
        for name, group in cases.items()
        for i, (ok, _) in enumerate(group)
    }
    rows = [json.loads(s) for s in (HERE / "solo.jsonl").read_text("utf8").splitlines()]
    assert len(rows) == len(labels) and {(r["pool"], r["index"]) for r in rows} == set(
        labels
    )
    counts = Counter()
    for r in rows:
        expected = labels[r["pool"], r["index"]]
        assert r["expected"] == ([0] if expected else [])
        assert not r["loss"] and not r["reverse"] and len(r["tasks"]) <= 3
        assert set(r["hard"]) <= set(r["top"]) <= {0}
        counts.update(
            cases=1,
            correct=int(bool(r["hard"]) == expected),
            false_hard=int(bool(r["hard"]) and not expected),
            missed=int(expected and not r["hard"]),
            calls=len(r["tasks"]),
            errors=sum(t[1] != "OK" for t in r["tasks"]),
        )
    print("single publication", dict(counts))


def synthetic():
    # Refuse partial logs, even when a whole pool or orientation is absent.
    for dataset, before, after in [
        (
            HERE / "holdout.json",
            HERE / "holdout-before.jsonl",
            HERE / "holdout-after.jsonl",
        ),
        *(
            (
                PREVIOUS / f"{stem}.json",
                PREVIOUS / f"{stem}-after.jsonl",
                HERE / f"{stem}-after.jsonl",
            )
            for stem in ("new", "unseen")
        ),
        (
            HERE.parent / "f02-linked/renewal.json",
            PREVIOUS / "renewal-after.jsonl",
            HERE / "renewal-after.jsonl",
        ),
    ]:
        groups = json.loads(dataset.read_text("utf8"))
        expected = {
            (name, rev, loss)
            for name in groups
            for rev in (False, True)
            for loss in range(4)
        }
        for version, path in [(9, before), (10, after)]:
            rows = [json.loads(l) for l in path.read_text("utf8").splitlines()]
            assert (
                len(rows) == len(expected)
                and {(r["pool"], r["reverse"], r["loss"]) for r in rows} == expected
            ), path
            totals = Counter()
            for r in rows:
                group = groups[r["pool"]]
                positive = {i for i, (ok, _) in enumerate(group) if ok}
                hard = set(r["hard"])
                assert set(r["expected"]) == positive and len(r["outcomes"]) == len(
                    group
                )
                assert (
                    hard <= set(r["top"]) <= set(range(len(group)))
                    and len(r["top"]) <= 5
                )
                calls = r["tasks"]
                assert 0 < len(calls) <= 3
                drop = [i for i, t in enumerate(calls, 1) if t[2] == "drop"]
                assert drop == ([r["loss"]] if 0 < r["loss"] <= len(calls) else [])
                mode = "loss" if r["loss"] else "normal"
                totals[mode] += len(hard & positive)
                totals[mode + "_slots"] += min(len(positive), 5)
                totals[mode + "_false_hard"] += len(hard - positive)
                totals["errors"] += sum(t[1] != "OK" and t[2] != "drop" for t in calls)
            print(dataset.stem, version, dict(totals))


def compare():
    isolation()
    synthetic()
    totals = {9: Counter(), 10: Counter()}
    for name, stem in [
        ("caugiay", "cg"),
        ("hoangmai", "hm"),
        ("haiba", "hb"),
        ("thanhxuan", "tx"),
        ("dongda", "dd"),
        ("hadong", "hd"),
    ]:
        previous = PREVIOUS / (name + ".json")
        frozen = previous if previous.exists() else HERE / (name + ".json")
        labels = json.loads(frozen.read_text("utf8"))["labels"]
        before = (
            PREVIOUS / f"{stem}-after.jsonl"
            if previous.exists()
            else HERE / f"{stem}-before.jsonl"
        )
        for version, path in [(9, before), (10, HERE / f"{stem}-after.jsonl")]:
            metrics = scores(path, labels)
            totals[version].update(metrics)
            print(name, version, dict(metrics))
    for version, result in totals.items():
        print("all areas", version, dict(result))


if __name__ == "__main__":
    compare()
