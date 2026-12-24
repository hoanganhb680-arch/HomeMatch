"""Aggregate review coverage without publishing raw descriptions or URLs."""

import json
import sys
from collections import Counter
from math import ceil
from pathlib import Path

from f02_normalized_score import read


def coverage(pool, folder):
    rows = read(folder / "key.json")
    labels = read(folder / "labels.json")
    if set(pool) != set(labels):
        raise ValueError("Missing masked packet")

    def context(v):
        if "context" not in v:
            return "missing"
        return "truncated" if v.get("partial") else "complete"

    result = {"review": dict(Counter(context(v) for v in pool.values()))}
    for arm in sorted({r["arm"] for r in rows}):
        group = [r for r in rows if r["arm"] == arm]
        top = [k for r in group for k in r["top"]]
        times = sorted(r["ms"] for r in group)
        result[arm] = {
            "p50_ms": times[ceil(len(times) * 0.5) - 1],
            "p95_ms": times[ceil(len(times) * 0.95) - 1],
            "top_by_source": dict(Counter(pool[k]["facts"]["source"] for k in top)),
            "missing_or_truncated_confirmations": sum(
                context(pool[k]) != "complete" and labels[k]["status"] == "UNKNOWN"
                for r in group
                for k in r["asserted"]
            ),
            "out_of_top_only": sum(
                any(labels[k]["status"] == "PASS" for k in r.get("extra", []))
                and not any(labels[k]["status"] == "PASS" for k in r["top"])
                for r in group
            ),
        }
    return result


if __name__ == "__main__":
    print(
        json.dumps(
            coverage(read(Path(sys.argv[1])), Path(sys.argv[2])),
            indent=2,
            sort_keys=True,
        )
    )
