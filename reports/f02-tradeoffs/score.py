"""Grade the masked, post-discovery sample. IDs denote publications, not rooms."""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent


def score(file="market.jsonl"):
    labels = json.loads((ROOT / "labels.json").read_text("utf8"))
    verdict = {key: label for label, ids in labels.items() for key in ids}
    assert len(verdict) == sum(map(len, labels.values()))
    counts = {}
    seen = set()

    def read(path):
        return [json.loads(line) for line in path.read_text("utf8").splitlines()]

    frozen = read(ROOT / "market.jsonl")
    for original, sample in zip(frozen, read(ROOT / file), strict=True):
        if any(
            original[key] != sample[key]
            for key in ("seal", "source", "area", "ceiling")
        ):
            raise ValueError(
                "Evidence or criteria changed. Collect new masked labels before grading."
            )
        keys = {k[:12] for k in sample["seal"]}
        assert not keys.intersection(seen) and len(keys) == len(sample["seal"])
        seen.update(keys)
        for arm in ["v10", "candidate"]:
            data = sample[arm]
            rows = data["results"]
            assert len(data["actions"]) <= 3
            assert len({row["id"] for row in rows}) == len(rows) <= 5
            counter = counts.setdefault(arm, Counter())
            counter["calls"] += len(data["actions"])
            counter["reader_errors"] += sum(a[-1] != "OK" for a in data["actions"])
            for row in rows:
                assert row["id"] in sample["seal"]
                correct = verdict[row["id"][:12]]
                declared = row["group"]
                counter[correct + ":" + declared] += 1
    assert seen == set(verdict)
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    score(*sys.argv[1:])
