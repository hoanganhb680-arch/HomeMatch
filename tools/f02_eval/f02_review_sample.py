"""Prepare or unblind a small diagnostic. The full independent release gate is separate."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from .f02_blind_gate import ROOT, by_key, read_lines

ARMS = ("serving", "round_robin", "adaptive")


def order(value):
    return hashlib.sha256(("top5-read-v1/" + value).encode()).digest()


def review_sample(cases, profiles, runs, observations):
    by_case = by_key(profiles, lambda row: row["case"])
    by_run = by_key(runs, lambda row: (row["case"], row["arm"]))
    facts = by_key(observations, lambda row: (row["case"], row["doc"]))
    result = []
    holdout = sorted(
        (s for s in cases if s["split"] == "holdout"), key=lambda s: order(s["id"])
    )
    for scenario in holdout[:3]:
        case = scenario["id"]
        profile = by_case[case]["profile"]
        hard = {
            k: v["value"]
            for k, v in profile["items"].items()
            if v.get("strength") == "HARD"
        }
        hard.update(
            {
                f"note:{i}": n["text"]
                for i, n in enumerate(profile.get("unresolved_notes", []))
                if n.get("strength") == "HARD" and n.get("state") != "RESOLVED"
            }
        )
        selected = [by_run[case, arm] for arm in ARMS]
        top = set().union(*(r["top5"] for r in selected))
        pool = set().union(*(r["documents"] for r in selected))
        outside = sorted(pool - top, key=lambda doc: order(case + "/" + doc))[:1]
        rows = []
        for doc in sorted(top.union(outside), key=lambda d: order(case + "/" + d)):
            observation = facts[case, doc]
            rows.append(
                {k: observation[k] for k in ("doc", "source", "observed_at", "facts")}
            )
        result.append(
            {"case": case, "need": scenario["need"], "hard": hard, "observations": rows}
        )
    return result


def summarize(sample, runs, grades):
    by_run = by_key(runs, lambda row: (row["case"], row["arm"]))
    indexed = by_key(grades, lambda row: (row["case"], row["doc"]))
    expected = {(s["case"], r["doc"]) for s in sample for r in s["observations"]}
    if expected != indexed.keys():
        raise ValueError("Grades must cover the entire blinded sample exactly once")
    totals = {arm: Counter() for arm in ARMS}
    for scenario in sample:
        case, required = scenario["case"], scenario["hard"].keys()
        observations = by_key(scenario["observations"], lambda row: row["doc"])
        for doc in observations:
            grade = indexed[case, doc]
            if (
                grade["hard"].keys() != required
                or grade["basis"].keys() != required
                or not all(grade["basis"].values())
                or not set(grade["hard"].values())
                <= {"PASS", "FAIL", "UNKNOWN", "CONFLICT"}
            ):
                raise ValueError("Incomplete grade or basis")
        for arm in ARMS:
            units = set()
            summary = totals[arm]
            for doc in by_run[case, arm]["top5"]:
                states = set(indexed[case, doc]["hard"].values())
                summary["slots"] += 1
                if "FAIL" in states:
                    summary["violations"] += 1
                elif states == {"PASS"}:
                    summary["all_hard_supported"] += 1
                    unit = observations[doc]["facts"].get("physical_unit")
                    if unit:
                        units.add(
                            (unit["provider"], unit["workspace"], unit["unit_id"])
                        )
                else:
                    summary["incomplete"] += 1
            summary["identified_rooms_all_hard"] += len(units)
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--grades", type=Path)
    args = parser.parse_args()
    runs = read_lines(args.directory / "runs.jsonl")
    path = args.directory / "review-sample.json"
    if args.grades:
        result = summarize(
            json.loads(path.read_text("utf8")), runs, read_lines(args.grades)
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        sample = review_sample(
            read_lines(ROOT / "scenarios.jsonl"),
            read_lines(ROOT / "eval-profiles.jsonl"),
            runs,
            read_lines(args.directory / "packet.jsonl"),
        )
        path.write_text(json.dumps(sample, ensure_ascii=False, indent=2), "utf8")
