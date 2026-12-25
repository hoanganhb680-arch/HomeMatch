"""Trace the local queue on a version-matched publication, without persisting text."""

import argparse
import asyncio
import json
import os
from pathlib import Path

import httpx
from f02_source_trial import Live, SourceObserver, run

from app import research_queue as q
from app import research_scheduler as api

HOLDOUT = Path(__file__).resolve().parents[1] / "f02-harness-1225/holdout"


class Trace(SourceObserver):
    def watch(self, search, result):
        super().watch(search, result)
        self.docs = {}
        self.packets = []
        original = search.read_document
        ask = search.model.local

        async def record(row, body, detail_title=None):
            text = "\n".join(dict.fromkeys(filter(None, (row.title, detail_title, body))))
            self.docs[row.key] = (text, body)
            return await original(row, body, detail_title=detail_title)

        async def invoke(task, data, schema):
            raw, stats = await ask(task, data, schema)
            self.packets.append((task, data, raw))
            return raw, stats

        search.read_document = record
        search.model.local = invoke

    def packet(self, pool, case, criteria, row):
        k = super().packet(pool, case, criteria, row)
        text, body = self.docs.get(row.key, ("", ""))
        info = self.result["trace"][k]
        info.update(
            chars=len(text),
            body=len(body),
            hits=len(q.price_candidates(row, body, include_mcp=True)),
            unique=q.unique_card_amount(row, body),
            structured=q.catalog_candidate(row, text),
            pending=row.unit_scope_pending,
            steps=[],
        )
        for task, data, raw in self.packets:
            for slot, value in data.items():
                if isinstance(value, dict):
                    value = "\n".join(value.values())
                compact = "\n".join(line.strip() for line in text.splitlines() if line.strip())
                if value not in (text, body, compact, "\n".join(filter(None, text.splitlines()))):
                    continue
                v = raw.get(slot)
                info["steps"].append(
                    [
                        task,
                        slot,
                        (v if task == "local_conversion" else v.get("kind"))
                        if isinstance(v, dict)
                        else v
                        if task
                        in {"local_catalog", "local_tenure", "local_vacancy", "local_price_review"}
                        else None,
                    ]
                )
        return k


async def main(args):
    for k in list(os.environ):
        if k.startswith(("F02_", "GOOGLE_", "GEMINI_", "GIAYTONHA_")):
            del os.environ[k]
    os.environ["F02_READER_POLICY"] = "compact"
    cases = json.loads((HOLDOUT / "queries.json").read_text("utf-8"))
    obs = Trace()
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as client:
        live = Live(client)
        live.limited.update(args.skip_host)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(live), event_hooks={"response": [obs.capture]}
        ) as shared:
            for n in args.case:
                live.cache.clear()
                result = await run(
                    api,
                    "compact",
                    "normalized",
                    None,
                    str(n),
                    cases[n - 1],
                    shared,
                    {},
                    args.port,
                    observer=obs,
                )
                for row in obs.search.rows.values():
                    if row.observed_at:
                        obs.packet({}, str(n), cases[n - 1], row)
                print(
                    json.dumps(
                        {k: result[k] for k in ("case", "top", "trace", "model", "asserted")}
                    ),
                    flush=True,
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--skip-host", action="append", default=[])
    p.add_argument("--case", type=int, action="append", required=True)
    p.add_argument("--live", action="store_true", required=True)
    asyncio.run(main(p.parse_args()))
