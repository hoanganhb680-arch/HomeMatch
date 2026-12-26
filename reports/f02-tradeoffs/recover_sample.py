"""Recollect only failed publisher pairs and require exact equality with sealed inputs."""

import asyncio
import json
import os

import market
from score import ROOT, score


def read(file):
    return [json.loads(row) for row in file.read_text("utf8").splitlines()]


async def main():
    original = read(ROOT / "final-market.jsonl")
    missing = [s for s in original if s["stats"].get("error") and not s["seal"]]
    if not missing:
        raise ValueError("No failed pair to recollect")
    # Use the same joint source acquisition and limits. Both arms run from scratch.
    sources = {f.__name__: f for f in (market.portal, market.all_cards)}
    market.SAMPLE = [
        (sources[s["source"]], s["area"].split(",")[0], s["area"]) for s in missing
    ]
    path = ROOT / "recollected.jsonl"
    os.environ["MARKET_FILE"] = str(path)
    await market.main()
    replacement = {(s["source"], s["area"]): s for s in read(path)}
    complete = ROOT / "paired.jsonl"
    with complete.open("x", encoding="utf8") as out:
        for s in original:
            if s in missing:
                s = replacement[(s["source"], s["area"])]
            print(json.dumps(s, ensure_ascii=False), file=out)
    score(complete.name)


if __name__ == "__main__":
    asyncio.run(main())
