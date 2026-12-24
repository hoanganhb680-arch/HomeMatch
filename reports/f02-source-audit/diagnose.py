"""Follow each blind PASS through the three arms. Missing from sample does not imply not discovered."""

import json
from collections import Counter
from pathlib import Path

from f02_normalized_score import read
from f02_offer_review import score


def diagnose(folder):
    score(folder)  # verify the original label lock and run budgets
    rows = read(folder / "key.json")
    labels = read(folder / "labels.json")
    groups = {
        name: [row for row in rows if row["arm"] == name]
        for name in sorted({r["arm"] for r in rows})
    }
    by_case = {}
    for r in rows:
        keys = set(r["top"] + r.get("extra", []))
        if keys != set(r.get("trace", {})):
            raise ValueError("incomplete trace")
        by_case.setdefault(r["case"], set()).update(keys)
    report = {}
    for name, group in groups.items():
        passed = []
        leaks = []
        held = Counter()
        measured = Counter()
        for r in sorted(group, key=lambda x: x["case"]):
            for k in sorted(by_case[r["case"]]):
                label = labels[k]
                trace = r.get("trace", {}).get(k)
                pos = r["top"].index(k) + 1 if k in r["top"] else None
                row = {
                    "key": k,
                    "case": r["case"],
                    "rank": pos,
                    "confirmed": k in r["asserted"],
                    "reader": trace["reader"] if trace else "NOT_SAMPLED",
                }
                if trace:
                    measured["sampled"] += 1
                    measured["single_source_version"] += len(trace["version"]) == 1
                    if trace["review"]:
                        held[trace["review"] + "_" + label["status"]] += 1
                if label["status"] == "PASS":
                    passed.append(row)
                if pos and (
                    label["status"] == "FAIL"
                    or (row["confirmed"] and label["status"] != "PASS")
                ):
                    leaks.append(dict(row, reason=label["reason"]))
        report[name] = {
            "coverage": measured,
            "held": held,
            "pass_funnel": Counter(x["reader"] for x in passed),
            "lost_in_top": Counter(
                x["reader"] for x in passed if x["rank"] and not x["confirmed"]
            ),
            "unsafe_or_unsupported": leaks,
            "passed_source_views": passed,
            "capture_errors": sum(x.get("capture_errors", 0) for x in group),
            "source_failures": Counter(
                s for r in group for _, s, _ in r["actions"] if s not in {"OK", "EMPTY"}
            ),
        }
    return report


if __name__ == "__main__":
    print(
        json.dumps(diagnose(Path(__file__).resolve().parent), indent=1, sort_keys=True)
    )
