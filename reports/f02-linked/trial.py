"""Same slot permutation, logical cost and loss injection for both policies."""

import argparse
import asyncio
import json
from pathlib import Path

from matrix import Loopback, measure


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("policy", choices=("linked", "corroborated"))
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--port", type=int, default=17827)
    args = parser.parse_args()
    pools = json.loads(args.dataset.read_text(encoding="utf8"))
    cache = {}
    reader = Loopback(args.port)
    for name, group in pools.items():
        for reverse in (False, True):
            for loss in range(4):
                result = await measure(
                    reader, args.policy, name, group, reverse, loss, cache, args.trace
                )
                print(json.dumps(result), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
