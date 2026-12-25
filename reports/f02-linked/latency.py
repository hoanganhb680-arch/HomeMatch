"""Charge every inference. Measure one warm request and two competing jobs locally."""

import argparse
import asyncio
import json
import os
from pathlib import Path
from time import monotonic

from app.research_contract import disposition_schema
from app.research_intelligence import ResearchModel
from app.research_local import Loopback, local_pool


async def once(port, data):
    reader = ResearchModel(None, local=Loopback(port), planner=False, review=False)
    start = monotonic()
    result = await reader.call(
        "local_disposition", data, disposition_schema(tuple(data)), lambda x: x
    )
    event = reader.events[0]
    return {
        **{k: v for k, v in event.items() if k != "key"},
        "total_ms": round((monotonic() - start) * 1000),
        "usable": result is not None,
    }


async def run(port):
    os.environ["F02_READER_POLICY"] = "linked"
    sample = json.loads(
        Path(__file__).with_name("probe.json").read_text(encoding="utf8")
    )
    data = {
        f"ad{i}": {"body": text, "titles": []}
        for i, (_, text) in enumerate(next(iter(sample.values())), 1)
    }
    print(json.dumps({"single": await once(port, data)}), flush=True)
    print(
        json.dumps(
            {"overlap": await asyncio.gather(once(port, data), once(port, data))}
        ),
        flush=True,
    )
    async with local_pool():
        print(
            json.dumps(
                {"queued": await asyncio.gather(once(port, data), once(port, data))}
            ),
            flush=True,
        )


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--port", type=int, required=True)
    asyncio.run(run(args.parse_args().port))
