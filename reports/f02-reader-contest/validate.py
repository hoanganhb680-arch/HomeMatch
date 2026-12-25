"""Check scoring failures and score the additional winner-only trial."""

import argparse
import json
from copy import deepcopy
from pathlib import Path

from score import HERE, compare, evaluate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=HERE)
    args = parser.parse_args()
    table = compare()
    winner = next(iter(table))
    _, policy = winner.split("-")
    labels = {
        pool: [ad[0] for ad in rows]
        for pool, rows in json.loads(
            (HERE / "confirmation.json").read_text("utf8")
        ).items()
    }
    read = (args.out / "confirmation" / f"{winner}.jsonl").read_text("utf8")
    rows = [json.loads(line) for line in read.splitlines()]
    stats = evaluate(rows, policy, labels=labels)
    for attempt in (
        "omission",
        "duplicate",
        "label",
        "budget",
        "foreign",
        "wrong_policy",
    ):
        invalid = deepcopy(rows)
        first = invalid[0]
        if attempt == "omission":
            invalid.pop()
        if attempt == "duplicate":
            invalid[-1] = first
        if attempt == "label":
            first["expected"] = []
        if attempt == "budget":
            first["calls"] *= 4
        if attempt == "foreign":
            first["top"].append(len(labels[first["pool"]]))
        if attempt == "wrong_policy":
            first["policy"] = "incorrect"
        try:
            evaluate(invalid, policy, labels=labels)
        except (AssertionError, ValueError):
            continue
        raise ValueError(f"Invalid result accepted: {attempt}")
    print(json.dumps({winner: stats}, indent=2))


if __name__ == "__main__":
    main()
