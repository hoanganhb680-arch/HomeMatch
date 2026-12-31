"""Blind Success@5. Labels come only from a separate evidence review."""

import json
import sys
from collections import defaultdict
from pathlib import Path


def evaluate(runs, labels):
    out = {
        "requests": len(runs),
        "served": 0,
        "possible": 0,
        "verified": 0,
        "unjudged": 0,
        "violations": 0,
        "false_pass": 0,
        "pending": 0,
        "empty": 0,
    }
    if len({r["case"] for r in runs}) != len(runs):
        raise ValueError("duplicated request")
    for r in runs:
        seen = set()
        pending = False
        out["empty"] += not r["top"]
        for key in r["top"][:5]:
            label = labels.get(key, {})
            status = label.get("status", "UNJUDGED")
            if status not in {"PASS", "FAIL", "UNKNOWN", "UNJUDGED", "CONFLICT"}:
                raise ValueError("invalid label")
            if status == "UNJUDGED":
                out["unjudged"] += 1
                pending = True
                continue
            if status == "PASS":
                seen.add(label.get("cluster") or key)
            elif key in r.get("asserted", []):
                out["false_pass"] += 1
            out["violations"] += status == "FAIL"
            out["pending"] += status in {"UNKNOWN", "CONFLICT"}
        out["verified"] += len(seen)
        out["served"] += bool(seen)
        out["possible"] += bool(seen or pending)
    return out


def summarize(rows, labels):
    groups = defaultdict(list)
    for r in rows:
        groups[r["arm"]].append(r)
    if len({frozenset(x["case"] for x in g) for g in groups.values()}) != 1:
        raise ValueError("unpaired runs")
    return {
        arm: dict(
            evaluate(group, labels),
            reads=sum(x["reads"] for x in group),
            calls=sum(x["calls"] for x in group),
            errors=sum(bool(x.get("error")) for x in group),
        )
        for arm, group in groups.items()
    }


if __name__ == "__main__":
    root = Path(sys.argv[1])
    print(
        json.dumps(
            summarize(
                json.loads((root / "key.json").read_text("utf8")),
                json.loads((root / "labels.json").read_text("utf8")),
            ),
            indent=2,
        )
    )
