"""One job per synthetic ad, with the same tool budget. Diagnostic only."""

import argparse
import asyncio
import json
from pathlib import Path

from matrix import Loopback, measure


async def run():
    p = argparse.ArgumentParser()
    p.add_argument("dataset", type=Path)
    p.add_argument("--port", type=int, default=17827)
    p.add_argument("--trace", action="store_true")
    args = p.parse_args()
    reader = Loopback(args.port)
    for group, entries in json.loads(args.dataset.read_text("utf8")).items():
        for i, item in enumerate(entries):
            result = await measure(
                reader, "linked", group, [item], False, 0, {}, args.trace
            )
            result["index"] = i
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    asyncio.run(run())
