"""Re-run the earlier 13 probes, adapting only the independent model fixture."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "f02-harness-redteam-1224")
)
import redteam


async def reply(task, data, schema):
    text = "Flat 3.5 million monthly"
    if task == "local_offers":
        return {
            "offers": [
                {
                    "unit": "Flat",
                    "rent_quote": text,
                    "period": "monthly",
                    "monthly_vnd": 3500000,
                    "state": "OPEN",
                    "exception": None,
                }
            ],
            "charges": "UNKNOWN",
            "coverage": "",
            "per_unit": None,
            "per_person": None,
        }, {}
    assert task == "local_statement"
    return {
        "mode": "FIXED",
        "unit": "Flat",
        "rent_quote": text,
        "amount_vnd": 3500000,
        "months": 1,
        "fees": [],
        "coverage": "",
    }, {}


if __name__ == "__main__":
    redteam.fake_reader = reply
    asyncio.run(redteam.main())
