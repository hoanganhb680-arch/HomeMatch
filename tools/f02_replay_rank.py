"""Replay the shipped F02 shortlist on frozen observations. Uses no network or model."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.listing_evidence import Lead
from app.research_pilot import shortlists


def replay(directory):
    cases = json.loads((directory / "protocol.json").read_text("utf8"))["cases"]
    snapshot = json.loads((directory / "snapshot.json").read_text("utf8"))
    for case, data in snapshot.items():
        rows = [
            Lead(
                **{k: v for k, v in card.items() if k != "previous_evidence"},
                title="",
                price_quote="",
            )
            for card in data["cards"].values()
        ]
        ids = {card["url"]: key for key, card in data["cards"].items()}
        minimum = cases[case]["min_m2"]
        variants = [
            ("previous", None, True),
            ("size_only", minimum, True),
            ("meter_only", None, False),
            ("revised", minimum, False),
        ]
        for system, threshold, old_prices in variants:
            observations = (
                [
                    r.model_copy(
                        update={
                            "evidence": data["cards"][ids[r.url]]["previous_evidence"]
                        }
                    )
                    for r in rows
                ]
                if old_prices
                else rows
            )
            selected, _ = shortlists(observations, citywide=False, min_m2=threshold)
            if [ids[row.url] for row in selected] != data["ranks"][system]:
                raise ValueError(
                    f"Ranking changed for {case}/{system}; review the new run"
                )
        cheapest = sorted(
            rows,
            key=lambda r: (
                r.rent_vnd,
                -(r.posted_on.toordinal() if r.posted_on else 0),
                r.url,
            ),
        )
        if [ids[row.url] for row in cheapest[:5]] != data["ranks"]["baseline"]:
            raise ValueError(f"Baseline changed for {case}")
    return len(snapshot)


if __name__ == "__main__":
    print(
        "Reproduced paired rankings for",
        replay(ROOT / "reports" / "f02-blind-hanoi"),
        "cases",
    )
