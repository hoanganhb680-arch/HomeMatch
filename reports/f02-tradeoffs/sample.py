"""Run blind post-read comparison. Selected locations are eval inputs only."""

import asyncio
import os
from pathlib import Path

import market

if __name__ == "__main__":
    market.SAMPLE = [
        (market.portal, area, area + ", Hà Nội")
        for area in ("Hai Bà Trưng", "Thanh Xuân", "Nam Từ Liêm")
    ] + [(market.all_cards, area, area) for area in ("Quận 3", "Quận Phú Nhuận")]
    os.environ["MARKET_FILE"] = str(
        Path(__file__).resolve().with_name(os.getenv("SAMPLE_OUTPUT", "market.jsonl"))
    )
    asyncio.run(market.main())
