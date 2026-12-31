"""Ranking-blind publication diagnostic, separate from the unit-level release gate."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

FIELDS = ("location.area", "budget.max", "floor_area.min")


def read(path):
    return json.loads(path.read_text("utf-8-sig"))


def score(reference, experiment, *, seen_urls=frozenset()):
    packet = read(reference / "packet.json")
    documents = {x["id"]: (x["cases"], x["fingerprint"], x["url"]) for x in packet}
    candidate = read(experiment / "packet.json")
    if (
        len(packet) != len(documents)
        or len(candidate) != len(documents)
        or documents
        != {x["id"]: (x["cases"], x["fingerprint"], x["url"]) for x in candidate}
        or any(not fp for cases, fp, url in documents.values())
    ):
        raise ValueError("Pairing needs identical observations")
    with (reference / "labels.csv").open(encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    labels = {r["id"]: r for r in rows}
    if (
        labels.keys() != documents.keys()
        or len(rows) != len(labels)
        or any(r[f] not in {"P", "F", "U"} for r in rows for f in FIELDS)
    ):
        raise ValueError("Incomplete or ambiguous labels")
    totals = defaultdict(Counter)
    cases = defaultdict(set)
    for run in read(experiment / "masked-key.json"):
        case, arm = run["case"], run["arm"]
        top = run["top"]
        if (
            case in cases[arm]
            or len(top) > 5
            or len({r["doc"] for r in top}) != len(top)
            or run["usage"]["detail"] > 5
            or run["usage"]["discovery"] > 4
        ):
            raise ValueError("Invalid arm, budget or publication duplicates")
        cases[arm].add(case)
        counts = totals[arm]
        counts.update(
            cases=1,
            shown=len(top),
            detail=run["usage"]["detail"],
            discovery=run["usage"]["discovery"],
        )
        for row in top:
            doc = row["doc"]
            if case not in documents[doc][0] or set(row["fields"]) != set(FIELDS):
                raise ValueError("Unpaired case")
            if documents[doc][2] in seen_urls:
                counts.update(overlap=1, shown=-1)
                continue
            gold = labels[doc]
            for field in FIELDS:
                if row["fields"][field] == "PASS":
                    counts.update(
                        {
                            ("supported_" if gold[field] == "P" else "unsupported_")
                            + field: 1
                        }
                    )
            relevant = all(gold[f] == "P" for f in FIELDS)
            predicted = all(row["fields"][f] == "PASS" for f in FIELDS)
            counts.update(
                gold_top=int(relevant),
                declared=int(predicted),
                supported=int(predicted and relevant),
                failed_in_top=int(any(gold[f] == "F" for f in FIELDS)),
                unsupported_fields=sum(
                    row["fields"][f] == "PASS" and gold[f] != "P" for f in FIELDS
                ),
                missed_rent=int(
                    gold["budget.max"] == "P" and row["fields"]["budget.max"] != "PASS"
                ),
                missed_area=int(
                    gold["floor_area.min"] == "P"
                    and row["fields"]["floor_area.min"] != "PASS"
                ),
                local_codes=int(row["local_code"]),
                identified=int(row["identified"]),
            )
    if (
        "before-baseline" not in cases
        or len(cases) < 2
        or any(k != cases["before-baseline"] for k in cases.values())
    ):
        raise ValueError("Unpaired arms")
    return dict(totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("experiment", type=Path)
    parser.add_argument(
        "--exclude-packet",
        type=Path,
        action="append",
        default=[],
        help="Exclude previously seen URLs without refilling the Top 5",
    )
    args = parser.parse_args()
    seen = {d["url"] for packet in args.exclude_packet for d in read(packet)}
    print(json.dumps(score(args.labels, args.experiment, seen_urls=seen), indent=2))
