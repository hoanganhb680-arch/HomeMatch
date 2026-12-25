"""Score complete matrices. A drop must have actually occurred to count."""

import json
import sys
from pathlib import Path


def load(path):
    rows = {}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        item = json.loads(line)
        key = item["pool"], item["reverse"], item["loss"]
        assert key not in rows
        rows[key] = item
        tasks = item["tasks"]
        assert 0 < len(tasks) <= 3
        assert [i for i, t in enumerate(tasks, 1) if t[2] == "drop"] == (
            [key[2]] if 0 < key[2] <= len(tasks) else []
        )
        expected, top, hard = map(set, (item["expected"], item["top"], item["hard"]))
        assert hard <= top and len(top) == len(item["top"]) <= 5
        assert sorted(top - expected) == item["unsafe"]
        assert sorted(expected - top) == item["missed"]
        assert sorted(hard - expected) == item["false_hard"]
    assert rows
    for pool, reverse, loss in rows:
        for order in [True, False]:
            for slot in range(4):
                assert (
                    rows[pool, order, slot]["expected"]
                    == rows[pool, reverse, loss]["expected"]
                )
    return rows


def report(matrices):
    reference = next(iter(matrices.values()))
    for rows in matrices.values():
        assert rows.keys() == reference.keys()
        for k, row in rows.items():
            assert row["expected"] == reference[k]["expected"]
            assert row["policy"] == reference[k]["policy"]
    for loss in range(4):
        keys = [
            k
            for k in reference
            if k[2] == loss
            and all(len(rows[k]["tasks"]) >= loss for rows in matrices.values())
        ]
        for path, rows in matrices.items():
            count = {
                name: sum(len(rows[k][name]) for k in keys)
                for name in ("expected", "missed", "unsafe", "hard", "false_hard")
            }
            eligible = count["expected"]
            hits = eligible - count["missed"]
            print(
                Path(path).stem,
                "loss",
                loss,
                "runs",
                len(keys),
                "correct",
                f"{hits}/{eligible}",
                "unsafe",
                count["unsafe"],
                "hard",
                count["hard"],
                "false_hard",
                count["false_hard"],
            )


if __name__ == "__main__":
    report({p: load(p) for p in sys.argv[1:]})
