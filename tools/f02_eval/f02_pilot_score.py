"""Score anonymous decisions after review. No prompt or ranking output is a gold label."""

import argparse
import json
import random
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path

# P = supported by publication, A = plausible but missing area, M = unjudged.
# S = per-person, D = too small, G = wrong geography, X = above cap,
# C = commercial, R = ambiguous terms, L = ambiguous location, U = ambiguous price.
CODES = set("PAMSDGXCRLU")


def exclude_seen(rows, labels, previous):
    """Mask known publication clusters after ranking, preserving the denominator."""
    seen = {v["cluster"] for v in previous.values()}
    return [
        {
            **row,
            **{
                key: [k for k in row[key] if labels[k]["cluster"] not in seen]
                for key in ("top", "asserted", "extra")
                if key in row
            },
        }
        for row in rows
    ]


def sampled(row):
    # A failed search can terminate before sampling. Keep it in the denominator.
    return row.get("extra", []) if "error" in row else row["extra"]


def score(rows, labels, count):
    by_arm = defaultdict(list)
    pool = set()
    for row in rows:
        if len(row["top"]) > 5 or set(row["asserted"]) - set(row["top"]):
            raise ValueError("invalid top")
        for key in row["top"] + sampled(row):
            if (
                key not in labels
                or labels[key]["case"] != row["case"]
                or labels[key]["status"] not in CODES
            ):
                raise ValueError("missing or invalid blind label")
            pool.add(key)
        by_arm[row["arm"]].append(row)
    result = {}
    for arm, series in by_arm.items():
        if sorted(int(r["case"]) for r in series) != list(range(1, count + 1)):
            raise ValueError("incomplete query set")
        seen = Counter()
        gains = []
        confirmed = 0
        unsafe = 0
        for r in sorted(series, key=lambda r: int(r["case"])):
            seen.update(labels[k]["status"] for k in r["top"])
            gains.append(
                len({labels[k]["cluster"] for k in r["top"] if labels[k]["status"] in {"P", "A"}})
            )
            confirmed += len(
                {labels[k]["cluster"] for k in r["asserted"] if labels[k]["status"] == "P"}
            )
            unsafe += sum(labels[k]["status"] != "P" for k in r["asserted"])
        result[arm] = {
            "positions": sum(seen.values()),
            "codes": dict(seen),
            "useful": sum(gains),
            "useful_per_query": sum(gains) / count,
            "by_query": gains,
            "empty": sum(not r["top"] for r in series),
            "errors": sum("error" in r for r in series),
            "unsafe_top": sum(seen[k] for k in "SDGXC"),
            "explicit_violations": sum(seen[k] for k in "DGXC"),
            "supported_assertions": confirmed,
            "unsupported_assertions": unsafe,
            "unjudged_pool": sum(labels[k]["status"] == "M" for k in pool),
        }
    return result


def pooled_metrics(rows, labels, suspected):
    """Report publication-level recall and sensitivity separately from the locked score."""
    possible = {}
    for group in suspected:
        if not group or len({labels[k]["case"] for k in group}) != 1:
            raise ValueError("suspected reposts must belong to the same query")
        for key in group:
            possible[labels[key]["cluster"]] = labels[group[0]]["cluster"]

    def useful(keys):
        return {
            (labels[key]["case"], labels[key]["cluster"])
            for key in keys
            if labels[key]["status"] in {"P", "A"}
        }

    pool = useful(k for row in rows for k in row["top"] + sampled(row))
    out = {}
    for arm in sorted({r["arm"] for r in rows}):
        keys = [k for row in rows if row["arm"] == arm for k in row["top"]]
        hits = useful(keys)
        judged = [labels[k]["status"] for k in keys if labels[k]["status"] != "M"]
        out[arm] = {
            "pool_useful": len(pool),
            "missed": len(pool - hits),
            "pool_recall": len(hits) / len(pool) if pool else None,
            "provisional_precision": (
                sum(v in {"P", "A"} for v in judged) / len(judged) if judged else None
            ),
            "merged_useful": len({(q, possible.get(c, c)) for q, c in hits}),
        }
    return out


def paired(candidate, reference, queries):
    groups = defaultdict(list)
    for a, b, q in zip(candidate, reference, queries, strict=True):
        groups[q[0].split(",")[-1].strip()].append(a - b)
    values = list(groups.values())
    rng = random.Random(0)
    draws = []
    for _ in range(10000):
        sample = [v for group in rng.choices(values, k=len(values)) for v in group]
        draws.append(sum(sample) / len(sample))
    draws.sort()
    return {
        "clusters": len(groups),
        "delta": (sum(candidate) - sum(reference)) / len(candidate),
        "exploratory_95": [draws[249], draws[9749]],
    }


def summarize(rows, labels, queries, suspected=()):
    scores = score(rows, labels, len(queries))
    for arm, item in scores.items():
        group = [r for r in rows if r["arm"] == arm]
        actions = [event for r in group for event in r["timings"]]
        times = sorted(r["ms"] for r in group)
        item.update(
            ms_median=times[ceil(len(times) / 2) - 1],
            reads=sum(r["reads"] for r in group),
            calls=len(actions),
            tokens_reported=sum(a.get("tokens", 0) for a in actions),
            outcomes=dict(Counter(a["status"] for a in actions)),
        )
    return {
        "arms": scores,
        "supplement": pooled_metrics(rows, labels, suspected),
        "candidate_vs": {
            ref: paired(scores["candidate"]["by_query"], scores[ref]["by_query"], queries)
            for ref in scores
            if ref != "candidate"
        },
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--exclude", type=Path)
    options = p.parse_args()
    root = options.folder
    rows, labels, queries = (
        json.loads((root / (name + ".json")).read_text("utf-8"))
        for name in ["results", "labels", "queries"]
    )
    if options.exclude:
        score(rows, labels, len(queries))
        rows = exclude_seen(rows, labels, json.loads(options.exclude.read_text("utf-8")))
    print(
        json.dumps(
            summarize(
                rows,
                labels,
                queries,
                suspected=(
                    json.loads((root / "sensitivity.json").read_text("utf-8"))
                    if (root / "sensitivity.json").exists()
                    else []
                ),
            ),
            indent=2,
        )
    )
