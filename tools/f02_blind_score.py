"""Score rank-blind listing judgments against a frozen, paired retrieval snapshot."""

import json
from collections import Counter
from pathlib import Path


def grade(row, fields):
    labels = {row[field] for field in fields}
    if not labels or not labels <= {"PASS", "UNKNOWN", "FAIL"}:
        raise ValueError(f"Invalid hard judgments for {row['id']}")
    return "FAIL" if "FAIL" in labels else "UNKNOWN" if "UNKNOWN" in labels else "PASS"


def evaluate(directory):
    protocol = json.loads((directory / "protocol.json").read_text("utf8"))
    snapshot = json.loads((directory / "snapshot.json").read_text("utf8"))
    if set(snapshot) != set(protocol["cases"]):
        raise ValueError("Incomplete snapshot")
    fields = protocol["hard"]
    labels = {}
    for path in sorted(directory.glob("judgments-*.jsonl")):
        for line in path.read_text("utf8").splitlines():
            row = json.loads(line)
            case = row["case"]
            key = case, row["id"]
            if (
                key in labels
                or path.stem != "judgments-" + protocol["cases"][case]["split"]
            ):
                raise ValueError(f"Duplicate or wrong split: {key}")
            if snapshot[case]["cards"][row["id"]]["url"] != row["url"]:
                raise ValueError(f"Evidence URL mismatch: {key}")
            labels[key] = grade(row, fields)
    results = {}
    for case, data in snapshot.items():
        grades = {i: label for (tag, i), label in labels.items() if tag == case}
        results[case] = {"judged_pool": dict(Counter(grades.values())), "systems": {}}
        for system, ids in data["ranks"].items():
            if len(ids) > 5 or len(ids) != len(set(ids)):
                raise ValueError(f"Invalid shortlist: {case}/{system}")
            outcomes = [grades[i] for i in ids]
            results[case]["systems"][system] = {
                "listed": len(ids),
                "pass": outcomes.count("PASS"),
                "fail": outcomes.count("FAIL"),
                "unknown": outcomes.count("UNKNOWN"),
                "supported_per_5": outcomes.count("PASS") / 5,
                "first_supported": outcomes.index("PASS") + 1
                if "PASS" in outcomes
                else None,
            }
    return results


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[1] / "reports" / "f02-blind-hanoi"
    print(json.dumps(evaluate(directory), indent=2))
