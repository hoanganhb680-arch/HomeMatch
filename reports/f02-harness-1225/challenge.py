"""A controlled lost first response. All remaining calls go to the actual local reader."""

import argparse
import asyncio
import json
import runpy
from pathlib import Path

import httpx
from test_batch_binding import typed
from test_evidence_engine import lead
from test_source_scope import example

from app.research_local import Loopback

REPORTS = Path(__file__).resolve().parents[1]
TYPED = runpy.run_path(str(REPORTS / "f02-group-reader-1225/catalog_cases.py"))["CASES"]
PRICED = runpy.run_path(str(REPORTS / "qa-a1b8ea3-2026-12-24/challenge.py"))["CASES"]


async def check(port, mode, batch, texts, expected, structured):
    s = example()
    reader = Loopback(port)
    attempts = []

    async def invoke(task, data, schema):
        attempts.append(task)
        if len(attempts) == 1:
            if mode == "timeout":
                raise httpx.ReadTimeout("injected")
            if mode == "abstain":
                # A typed publication may still require a price screen.
                # Inject an abstention for the actual wire contract.
                if task == "local_tenure":
                    vote = "OTHER"
                elif task == "local_screen":
                    vote = {"kind": "UNCERTAIN", "quote": ""}
                else:
                    raise AssertionError(f"unexpected first review: {task}")
                return dict.fromkeys(data, vote), {}
        return await reader(task, data, schema)

    s.model.local = invoke
    keys = []
    for i, text in enumerate(texts):
        ad = (
            typed(i)
            if structured
            else lead(floor_area_m2=25, url=f"https://trohanoi.com/ha-noi/area/rent.{i}")
        )
        (row,) = await s.read_document(ad, text)
        keys.append(row.key)
        s.rows[row.key] = row
    await s.verify_pending(opportunistic=False)
    report = s.snapshot()[0]
    shown = sorted(keys.index(r.key) for r in report["leads"])
    assert len(attempts) == len(s.model.events) <= 3
    print(
        json.dumps(
            {
                "mode": mode,
                "batch": batch,
                "expected": expected,
                "shown": shown,
                "missed": sorted(set(expected) - set(shown)),
                "unsafe": sorted(set(shown) - set(expected)),
                "confirmed": report["summary"]["matched"],
                "calls": [
                    [e["task"], e["status"], e.get("failure"), e["elapsed_ms"]]
                    for e in s.model.events
                ],
                "reasons": [s.model.outcomes.get(k) for k in keys],
            }
        ),
        flush=True,
    )


async def run(port, mode):
    for i, (texts, expected) in enumerate(zip(TYPED, [[0, 4], [0, 3], [0, 3]], strict=True)):
        await check(port, mode, f"cards-{i}", texts, expected, True)
    for i in (0, 6):
        group = PRICED[i : i + 6]
        await check(
            port,
            mode,
            f"priced-{i}",
            [x[2] for x in group],
            [j for j, x in enumerate(group) if x[1] == "private"],
            False,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["timeout", "abstain", "live"], required=True)
    p.add_argument("--port", type=int, required=True)
    args = p.parse_args()
    asyncio.run(run(args.port, args.mode))
