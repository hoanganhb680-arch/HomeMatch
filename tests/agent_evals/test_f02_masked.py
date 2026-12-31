"""A rank-blind publication comparison is not an identified-unit release gate."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "f02_eval"))
from f02_masked_score import score


def sample(tmp_path):
    packet = [
        {"id": "x", "cases": [1], "url": "https://example.org", "fingerprint": "a"}
    ]
    (tmp_path / "packet.json").write_text(json.dumps(packet))
    (tmp_path / "labels.csv").write_text(
        "id,location.area,budget.max,floor_area.min\nx,P,U,P\n"
    )
    runs = [
        {
            "case": 1,
            "arm": tag,
            "usage": {"detail": 5, "discovery": 4},
            "top": [
                {
                    "doc": "x",
                    "fields": {
                        "location.area": "PASS",
                        "budget.max": status,
                        "floor_area.min": "PASS",
                    },
                    "local_code": True,
                    "identified": False,
                }
            ],
        }
        for tag, status in [("before-baseline", "UNKNOWN"), ("candidate", "PASS")]
    ]
    (tmp_path / "masked-key.json").write_text(json.dumps(runs))
    return runs


def test_do_not_count_unsupported_claim_or_local_identifier(tmp_path):
    sample(tmp_path)
    row = score(tmp_path, tmp_path)["candidate"]
    assert row["declared"] == 1 and row["unsupported_fields"] == 1
    assert row["supported"] == row["identified"] == 0


@pytest.mark.parametrize("change", ["duplicate", "missing", "budget", "drift"])
def test_invalid_comparisons_are_rejected(tmp_path, change):
    runs = sample(tmp_path)
    fresh = tmp_path / "other"
    fresh.mkdir()
    packet = (tmp_path / "packet.json").read_text()
    if change == "duplicate":
        runs[-1]["top"] *= 2
    if change == "missing":
        runs.pop()
    if change == "budget":
        runs[-1]["usage"]["detail"] += 1
    if change == "drift":
        packet = packet.replace('"a"', '"b"')
    (fresh / "packet.json").write_text(packet)
    (fresh / "masked-key.json").write_text(json.dumps(runs))
    with pytest.raises(ValueError):
        score(tmp_path, fresh)


def test_seen_url_removed_symmetrically_without_refilling(tmp_path):
    sample(tmp_path)
    for arm in score(tmp_path, tmp_path, seen_urls={"https://example.org"}).values():
        assert arm["shown"] == 0 and arm["overlap"] == 1
        assert arm["cases"] == 1 and arm["detail"] == 5
