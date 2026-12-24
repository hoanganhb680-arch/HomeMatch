"""Re-score the captured diagnostics without inference or access to a publisher."""

import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent


def read(name):
    return [
        json.loads(line) for line in (HERE / name).read_text("utf-8-sig").splitlines()
    ]


def score(rows, key, predicate):
    good = bad = 0
    for row in rows:
        if predicate(row):
            if row["expected"]:
                good += 1
            else:
                bad += 1
    print(key, "retained correct", good, "retained incorrect", bad)


def main():
    cases = read("qwen.jsonl")
    print(
        "scopes",
        Counter(
            pair for r in cases for pair in zip(r["expected"], r["actual"], strict=True)
        ),
    )
    events = [e for r in cases for e in r["events"]]
    print(len(events), "calls", sum(e[2] or 0 for e in events), "tokens")
    jobs = json.loads((HERE / "jobs.json").read_text("utf-8-sig"))
    for job in jobs:
        print(job["engine"], job["case"], job["status"], job["top"])
    for file, primary, secondary in (
        ("paired.jsonl", "current", "blind"),
        ("veto.jsonl", "base", "extra"),
    ):
        rows = read(file)
        print(
            file, "positive labels", sum(r["expected"] for r in rows), "of", len(rows)
        )
        for field in (primary, secondary):
            values = [r[field] for r in rows if r[field]]
            print(
                field,
                sum(v["attempts"] for v in values),
                "calls",
                sum(v.get("tokens", 0) for v in values),
                "tokens",
            )
        score(rows, "original", lambda r, field=primary: r[field]["pass"])
        if secondary == "blind":
            score(rows, "standalone", lambda r: r["blind"]["pass"])
        else:
            score(rows, "strict", lambda r: r["retained"])
            # Deliberately post hoc. This uses a model label alone, not validated evidence.
            score(
                rows,
                "exploratory disagreement",
                lambda r: (
                    r["base"]["pass"]
                    and (r["extra"] or {}).get("output", {}).get("verdict")
                    != "RESTRICTED"
                ),
            )


if __name__ == "__main__":
    main()
