"""Measure decoder references *before* fallback on synthetic inputs only.

Run once per implementation, with the corresponding app package first on PYTHONPATH.
No publication downloads, persistence, cloud inference or invocation of the deep reader.
"""

import argparse
import asyncio
import json
import runpy
from pathlib import Path

from test_evidence_engine import lead
from test_source_scope import example

from app import research_queue
from app.research_local import Loopback

CASES = runpy.run_path(str(Path(__file__).parents[1] / "qa-a1b8ea3-2026-12-24/challenge.py"))[
    "CASES"
]


async def probe(rows, port):
    search = example()
    observations = {}
    labels = {}
    for name, _, text in rows:
        row = lead(
            floor_area_m2=25,
            url=f"https://trohanoi.com/ha-noi/area/item.{name.lower().replace('_', '')}",
        )
        (row,) = await search.read_document(row, text)
        search.rows[row.key] = row
        labels[text] = name

    original = research_queue.restore_screen

    def observe(packet, raw):
        restored = original(packet, raw)
        for ordinal, (key, parts) in enumerate(packet.items(), 1):
            (name,) = [
                name
                for body, name in labels.items()
                if body in "\n".join(parts.values()) or body in " ".join(parts.values())
            ]
            selection = raw.get(key, {}).get("line")
            observations[name] = {
                "slot": ordinal,
                "lines": len(parts),
                "reference": selection,
                "valid_reference": str(selection) in parts,
                "restored": restored[key]["kind"],
            }
        return restored

    async def skip(row, text, **kwargs):
        return [row]

    research_queue.restore_screen = observe
    try:
        search.model.local = Loopback(port)
        search.model.normalize = skip
        await search.verify_pending(opportunistic=False)
    finally:
        research_queue.restore_screen = original
    return {
        "rows": observations,
        "actions": [e["status"] for e in search.model.events],
    }


async def main(port):
    for start in range(0, len(CASES), research_queue.SCREEN_CAPACITY):
        data = CASES[start : start + research_queue.SCREEN_CAPACITY]
        print(json.dumps(await probe(data, port)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    asyncio.run(main(parser.parse_args().port))
