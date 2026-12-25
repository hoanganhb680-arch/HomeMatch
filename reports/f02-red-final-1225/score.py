"""Audit recorded synthetic runs separately. Repeated groups are not independent ads."""

import json
from pathlib import Path


def summarize(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    offers = hits = wrong = matches = timeouts = invalid = 0
    assert rows
    for row in rows:
        if "case" in row:
            offers += int(row["expected"])
            hits += int(row["expected"] and row["shown"])
            wrong += int(not row["expected"] and row["shown"])
            matches += row["assertions"]
        else:
            expected, shown = set(row["expected"]), set(row["shown"])
            assert len(shown) == len(row["shown"]) <= 5
            assert set(row["unsafe"]) == shown - expected
            assert set(row["missed"]) == expected - shown
            offers += len(expected)
            hits += len(expected & shown)
            wrong += len(shown - expected)
            matches += row["confirmed"]
        assert 0 < len(row["calls"]) <= 3
        timeouts += sum(
            len(c) > 2 and c[2] in {"ReadTimeout", "TimeoutError"} for c in row["calls"]
        )
        invalid += sum(c[1] == "INVALID" for c in row["calls"])
    print(path.stem, len(rows), f"{hits}/{offers}", wrong, matches, timeouts, invalid)
    return wrong


def check_observations(path):
    jobs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert jobs
    for job in jobs:
        leads = job["leads"] or []
        assert len(job["reader"] or []) <= 3
        assert len(leads) <= 5
        if job["job_status"] == "CANCELLED":
            assert not leads
        for lead in leads:
            hard = [status for _, strength, status in lead["criteria"] or [] if strength == "HARD"]
            assert "DIFFERS" not in hard
            if lead["status"] == "MATCHES_LISTING":
                assert hard and all(status == "PASS" for status in hard)
    print("source jobs", len(jobs))


if __name__ == "__main__":
    print("file groups retained incorrect confirmed timeouts invalid")
    total = sum(summarize(path) for path in sorted(Path(__file__).parent.glob("*.jsonl")))
    check_observations(Path(__file__).with_name("observations.ndjson"))
    if total:
        raise SystemExit(f"{total} off-target appearances")
