"""Evaluate the blinded source pool and the evidence that actually reached Top 5."""

import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from f02_evidence_score import evaluate, summarize


def read(path):
    return json.loads(path.read_text("utf8"))


def paired(rows, labels, ref, metric):
    flags = defaultdict(dict)
    for row in rows:
        flags[row["arm"]][row["case"]] = int(
            bool(evaluate([row], labels)["served"])
            if metric == "source"
            else any(
                k in row["asserted"] and labels[k]["status"] == "PASS"
                for k in row["top"]
            )
        )
    gains = [v - flags[ref][k] for k, v in flags["normalized"].items()]
    rand = random.Random(441)
    draws = sorted(
        sum(rand.choices(gains, k=len(gains))) / len(gains) for _ in range(10000)
    )
    return {
        "wins": gains.count(1),
        "losses": gains.count(-1),
        "delta": sum(gains) / len(gains),
        "paired_95": [draws[249], draws[9749]],
    }


def processed(rows, labels):
    scores = summarize(rows, labels)
    for arm, score in scores.items():
        subset = [r for r in rows if r["arm"] == arm]
        score["confirmed"] = sum(
            any(k in r["asserted"] and labels[k]["status"] == "PASS" for k in r["top"])
            for r in subset
        )
        score["proof"] = sum(
            any(
                k in r["price_proof"] and labels[k]["status"] == "PASS"
                for k in r["top"]
            )
            for r in subset
        )
        score["confirmed_cards"] = sum(
            len(
                {
                    labels[k]["cluster"]
                    for k in r["asserted"]
                    if labels[k]["status"] == "PASS"
                }
            )
            for r in subset
        )
    return scores


def funnel(rows):
    result = {}
    for arm in sorted({r["arm"] for r in rows}):
        group = [r for r in rows if r["arm"] == arm]
        audit = [r.get("audit", {}) for r in group]
        events = [e for r in group for e in r["model"]]
        result[arm] = {
            "ms_sum": sum(r["ms"] for r in group),
            "detail_reads": sum(r["details"] for r in group),
            "model": dict(Counter(f"{task}:{status}" for task, status, _ in events)),
            "tokens_reported": sum(e[2] or 0 for e in events),
            "actions": dict(
                Counter(f"{task}:{s}" for r in group for task, s, _ in r["actions"])
            ),
            "top": sum(len(r["top"]) for r in group),
            "attempted": sum(len(r["asserted"]) for r in group),
            "reader": dict(
                sum((Counter(a.get("reader_outcomes", {})) for a in audit), Counter())
            ),
            "missing": dict(
                sum((Counter(a.get("missing_by_field", {})) for a in audit), Counter())
            ),
        }
    return result


def score(folder):
    labels = read(folder / "labels.json")
    if (
        hashlib.sha256((folder / "labels.json").read_bytes()).hexdigest()
        != (folder / "labels.sha256").read_text().split()[0]
    ):
        raise ValueError("Review labels changed")
    rows = read(folder / "key.json")
    cases = {f"new-{i:02}": v for i, v in enumerate(read(folder / "holdout.json"), 1)}
    if set(cases) != {r["case"] for r in rows} or set(labels) != {
        k for r in rows for k in r["top"] + r.get("extra", [])
    }:
        raise ValueError("Incomplete comparison")
    prior = {
        entry["cluster"]
        for f in (folder.parent / "f02-evidence-1224").glob("*labels.json")
        for entry in read(f).values()
        if "cluster" in entry
    }
    first = {}
    repeats = set()
    for r in sorted(rows, key=lambda x: x["case"]):
        for k in r["top"] + r.get("extra", []):
            cluster = labels[k]["cluster"]
            if cluster in prior or first.setdefault(cluster, r["case"]) != r["case"]:
                repeats.add(k)
    fresh = [
        r
        | {
            "top": [k for k in r["top"] if k not in repeats],
            "asserted": [k for k in r["asserted"] if k not in repeats],
        }
        for r in rows
    ]
    return {
        "source_views": len(labels),
        "clusters": len({v["cluster"] for v in labels.values()}),
        "old_clusters": len(prior & {v["cluster"] for v in labels.values()}),
        "repeat_views": len(repeats),
        "all": processed(rows, labels),
        "without_repeats": processed(fresh, labels),
        "three_hard": processed(
            [r for r in rows if cases[r["case"]][2] is not None], labels
        ),
        "two_hard": processed([r for r in rows if cases[r["case"]][2] is None], labels),
        "funnel": funnel(rows),
        "contrasts": {
            f"vs_{arm}_{metric}": paired(rows, labels, arm, metric)
            for arm in ("baseline", "evidence")
            for metric in ("source", "confirmed")
        },
    }


if __name__ == "__main__":
    print(json.dumps(score(Path(sys.argv[1])), indent=2, sort_keys=True))
