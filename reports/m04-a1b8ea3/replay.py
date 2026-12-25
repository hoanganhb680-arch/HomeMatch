"""Measure local scheduler and validation overhead, excluding network and inference."""

import asyncio
import json
import os
import statistics
import time
from pathlib import Path

from test_evidence_engine import lead
from test_source_scope import example


async def main():
    summary = {}

    async def abstain(task, data, schema):
        await asyncio.sleep(0)
        if task == "local_screen":
            return {i: {"quote": "Entire apartment", "kind": "UNIT"} for i in data}, {}
        if task == "local_offers":
            return {
                "offers": [],
                "coverage": "",
                "charges": "UNKNOWN",
                "per_unit": None,
                "per_person": None,
            }, {}
        raise AssertionError(task)

    async def measure():
        t = time.perf_counter()
        s = example()
        s.model.local = abstain
        for i in range(6):
            row = lead(url=f"https://trohanoi.com/ha-noi/area/demo.{i}", floor_area_m2=25)
            (r,) = await s.read_document(row, f"Entire apartment {i}, 3.5 million monthly.")
            s.rows[r.key] = r
        assert not s.snapshot()[0]["leads"]
        await s.verify_pending(opportunistic=False)
        report = s.snapshot()[0]
        assert len(s.model.events) <= 3 and len(report["leads"]) <= 5
        assert not report["summary"]["matched"]
        return 1000 * (time.perf_counter() - t)

    for policy in ["standard", "compact"]:
        os.environ["F02_READER_POLICY"] = policy
        for concurrency in [1, 2]:
            times = []
            warmup = await measure()
            for _ in range(100 // concurrency):
                times.extend(await asyncio.gather(*(measure() for _ in range(concurrency))))
            summary[f"{policy}-{concurrency}"] = {
                "warmup_ms": warmup,
                "n": len(times),
                "p50_ms": statistics.median(times),
                "p95_ms": sorted(times)[94],
            }
    Path(__file__).with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", "utf8")


if __name__ == "__main__":
    asyncio.run(main())
