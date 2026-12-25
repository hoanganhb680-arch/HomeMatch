"""Paired end-to-end local reader trials. Only synthetic texts may be saved."""

import argparse
import asyncio
import hashlib
import json
import os
import time
from pathlib import Path

import httpx
from app import research_scheduler as api
from app.research_local import Loopback
from live import portal
from score import REAL as SIZES
from test_batch_binding import typed
from test_source_scope import example

HERE = Path(__file__).parent
REAL = {"thanhxuan": "Thanh Xuân", "haiba": "Hai Bà Trưng"}
CASES = json.loads((HERE / "cases.json").read_text("utf8"))


def synthetic(entries):
    return [
        (typed(i).model_copy(update={"title": title}), text, None, ok)
        for i, (ok, title, text) in enumerate(entries)
    ]


async def collect(client, name):
    if name in CASES:
        return synthetic(CASES[name])
    docs, _ = await portal(client, REAL[name], 6000000, 10)
    seal = json.loads(
        (HERE.parent / "f02-evidence-9" / (name + ".json")).read_text("utf8")
    )
    # Freeze the common five from the earlier labelled sample at first contact.
    size = SIZES[name]
    keys = list(seal["digest"])[:size]
    out = []
    ids = []
    for r, body, title, _ in docs:
        k = r["url"].split(".")[-1]
        if k not in keys:
            continue
        ids.append(k)
        digest = hashlib.sha256(
            json.dumps([r["title"], body, r["rent_vnd"]]).encode()
        ).hexdigest()
        if seal["digest"].get(k) != digest:
            raise ValueError("publication changed")
        out.append(
            (
                api.pilot.Lead.model_validate(r),
                body,
                title,
                seal["labels"][k] == "whole",
            )
        )
    assert ids == keys and len(set(ids)) == len(ids) > 0
    return out


async def run(reader, policy, name, docs, reverse, loss, cache):
    os.environ["F02_READER_POLICY"] = policy
    if name in REAL:
        area = REAL[name] + ", Hà Nội"
        req = api.pilot.form_search_document(
            {"items": {}}, area=area, max_rent_vnd=6000000
        )
        search = api.Search(6000000, area, req, "normalized", None, None)
        search.evidence_queue = api.EvidenceQueue()
    else:
        search = example()
    calls = []

    async def infer(task, data, schema):
        keys = list(data)
        assert all(k.isdigit() or k.startswith("ad") for k in keys), task
        mapping = dict(zip(keys, reversed(keys) if reverse else keys))
        wire = {k: data[mapping[k]] for k in keys}
        key = (
            task,
            json.dumps(wire, ensure_ascii=False),
            json.dumps(schema.model_json_schema()),
        )
        if len(calls) + 1 == loss:
            calls.append("drop")
            raise TimeoutError
        calls.append("cached" if key in cache else "live")
        if key not in cache:
            cache[key] = await reader(task, wire, schema)
        raw, usage = cache[key]
        return {k: raw[mapping[k]] for k in keys}, usage

    search.model.local = infer
    for row, body, title, _ in reversed(docs) if reverse else docs:
        for r in await search.read_document(row, body, detail_title=title):
            search.rows[r.key] = r
    assert search.evidence_queue.pending
    start = time.monotonic()
    await search.verify_pending(opportunistic=False)
    elapsed = round((time.monotonic() - start) * 1000)
    leads = search.snapshot()[0]["leads"]
    ids = {r.key: i for i, (r, *_) in enumerate(docs)}
    hard = [ids[r.key] for r in leads if r.match_group == "MATCHES_LISTING"]
    top = [ids[r.key] for r in leads]
    assert (
        len(calls) == len(search.model.events) <= 3 and len(set(top)) == len(top) <= 5
    )
    return {
        "pool": name,
        "policy": policy,
        "reverse": reverse,
        "loss": loss,
        "ms": elapsed,
        "top": top,
        "hard": hard,
        "expected": [i for i, x in enumerate(docs) if x[-1]],
        "outcomes": [search.model.outcomes.get(x[0].key) for x in docs],
        "calls": [
            [
                e["task"],
                c,
                e["status"],
                e.get("failure"),
                e.get("tokens"),
                e.get("elapsed_ms"),
            ]
            for e, c in zip(search.model.events, calls)
        ],
    }


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("model")
    p.add_argument("policies", nargs="+", choices=("corroborated", "linked"))
    p.add_argument("--port", default=17827, type=int)
    p.add_argument("--out", type=Path, default=HERE)
    p.add_argument("--confirmation", action="store_true")
    a = p.parse_args()
    for key in list(os.environ):
        if key.startswith(("F02_", "GEMINI_", "GOOGLE_", "GIAYTONHA_")):
            del os.environ[key]
    os.environ["F02_PORTAL_LOCAL_PORT"] = str(a.port)
    reader = Loopback(a.port)
    async with httpx.AsyncClient(timeout=8, trust_env=False) as client:
        info = (await client.get(reader.base_url + "/props")).raise_for_status().json()
        path = Path(info["model_path"])
        assert path.stem == a.model and info["total_slots"] == 1
        if a.confirmation:
            extra = json.loads((HERE / "confirmation.json").read_text("utf8"))
            data = {name: synthetic(entries) for name, entries in extra.items()}
            a.out = a.out / "confirmation"
        else:
            data = {k: await collect(client, k) for k in [*CASES, *REAL]}
        await client.post(
            reader.base_url + "/v1/chat/completions",
            json={
                "messages": [{"role": "user", "content": "Hello"}],
                "max_tokens": 4,
                "temperature": 0,
            },
            timeout=35,
        )
    a.out.mkdir(exist_ok=True, parents=True)
    for policy in a.policies:
        with (a.out / f"{a.model}-{policy}.jsonl").open("x", encoding="utf8") as file:
            for name, docs in data.items():
                cache = {}
                for reverse in (False, True):
                    for loss in range(4):
                        record = await run(
                            reader, policy, name, docs, reverse, loss, cache
                        )
                        print(json.dumps(record), file=file, flush=True)
                print(a.model, policy, name, len(cache), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
