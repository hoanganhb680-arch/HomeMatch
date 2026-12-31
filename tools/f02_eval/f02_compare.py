"""Score blinded, human-adjudicated rental shortlists on shared scenarios (JSONL)."""

import argparse
import itertools
import json
import math
import random
from pathlib import Path
from statistics import mean
from urllib.parse import urlsplit


def score(rows: list) -> dict:
    if not isinstance(rows, list) or len(rows) > 5:
        raise ValueError(
            "Supply the primary shortlist in rank order, at most five rows"
        )
    verified = set()
    violations = 0
    unsupported = 0
    first_verified = None
    for rank, row in enumerate(rows, 1):
        verdict = row["verdict"]
        if verdict == "VERIFIED":
            source = urlsplit(row["source_url"])
            unit = row["unit_id"]
            if (
                source.scheme not in ("http", "https")
                or not source.hostname
                or not isinstance(unit, str)
                or not unit.strip()
            ):
                raise ValueError(
                    "A verified room needs a canonical unit_id and a source link"
                )
            verified.add(unit)
            if first_verified is None:
                first_verified = rank
        elif verdict == "VIOLATES_HARD":
            violations += 1
        elif verdict == "UNVERIFIED":
            unsupported += 1
        else:
            raise ValueError(f"Unknown verdict {verdict!r}")
    return {
        "verified_units": len(verified),
        "reciprocal_rank_first_verified": 1 / first_verified if first_verified else 0.0,
        "hard_violations": violations,
        "unverified": unsupported,
        "listed": len(rows),
    }


def paired_difference(differences: list[int]) -> dict:
    result = {"mean_difference": mean(differences), "paired_95pct_interval": None}
    if len(differences) >= 2:
        rng = random.Random(42)
        samples = sorted(
            mean(rng.choices(differences, k=len(differences))) for _ in range(2000)
        )
        result["paired_95pct_interval"] = [
            samples[math.ceil(q * len(samples)) - 1] for q in (0.025, 0.975)
        ]
    return result


def compare(runs: list, systems: list[str]) -> dict:
    if len(systems) < 2 or len(set(systems)) != len(systems):
        raise ValueError("Supply distinct system names")
    scenarios = {}
    for run in runs:
        system = run["system"]
        if system not in systems:
            raise ValueError(f"Unexpected system {system!r}")
        case = scenarios.setdefault(run["case_id"], {})
        if system in case:
            raise ValueError("Duplicate run for the same system and scenario")
        if run["status"] == "OK":
            case[system] = score(run["rows"])
        elif run["status"] == "UNAVAILABLE" and not run.get("rows"):
            case[system] = None
        else:
            raise ValueError("Invalid run status or rows")
    missing = {
        key: [s for s in systems if case.get(s) is None]
        for key, case in scenarios.items()
    }
    pairs = [case for key, case in scenarios.items() if not missing[key]]
    return {
        "paired_cases": len(pairs),
        "incomplete_cases": {k: v for k, v in missing.items() if v},
        "means_per_paired_case": {
            s: {m: mean(case[s][m] for case in pairs) for m in pairs[0][s]}
            for s in systems
        }
        if pairs
        else {},
        "verified_unit_differences": [
            {
                "first": a,
                "second": b,
                **paired_difference(
                    [
                        case[a]["verified_units"] - case[b]["verified_units"]
                        for case in pairs
                    ]
                ),
            }
            for a, b in itertools.combinations(systems, 2)
        ]
        if pairs
        else [],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--systems", nargs="+", required=True)
    args = parser.parse_args()
    with args.input.open(encoding="utf-8-sig") as data:
        result = compare(
            [json.loads(line) for line in data if line.strip()], args.systems
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))
