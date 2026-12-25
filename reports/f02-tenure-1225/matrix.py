"""Local Qwen with held-out pools, exact packet replay and charged transport loss."""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path

from app.research_local import Loopback
from test_batch_binding import typed
from test_source_scope import example

DIGESTS = {
    "independent": "dce6a8a7337b21867854a960126394a4b48fb31fc192c0dcd5b7bd76c5e60de3",
    "transfer": "71ec393861af02a75d69c989348f35c73a0c3dda1b6b33250a7ed03463d91471",
    "sealed": "4a8b1f3147c1cd91915f74d971312e48c0171816ed540cb60230392ab26e1719",
    "pools": "ce356e2bab06b71260bbaa7f9eab99a83b405bf30e06f7a19555c8046ebbb97d",
}


def pools(dataset):
    if dataset == "dev":
        from mixed import CASES as old
        from tenure import CASES as large
        from unseen import CASES as small

        return {
            k: [(tag == "hard", text) for tag, text in group]
            for k, group in (small | large | old).items()
        }
    raw = Path(__file__).with_name(dataset + ".json").read_text(encoding="utf8")
    assert hashlib.sha256(raw.encode()).hexdigest() == DIGESTS[dataset]
    return json.loads(raw)


async def measure(reader, policy, name, entries, reverse, loss, cache, trace):
    os.environ["F02_READER_POLICY"] = policy
    search = example()
    rows = [typed(i) for i in range(len(entries))]
    ids = {row.key: i for i, row in enumerate(rows)}
    order = list(ids.values())
    if reverse:
        order.reverse()
    for i in order:
        (row,) = await search.read_document(rows[i], entries[i][1])
        search.rows[row.key] = row

    calls = []

    async def infer(task, data, schema):
        # Reverse actual document slots as well. The scheduler sorts on evidence,
        # so reversing only insertion order would often be a no-op.
        slots = [
            k
            for k in data
            if k.isdecimal() or (k.startswith("ad") and k[2:].isdecimal())
        ]
        swap = dict(zip(slots, reversed(slots))) if reverse else {}
        wire = {k: data[swap.get(k, k)] for k in data}
        key = (
            policy,
            task,
            json.dumps(wire, ensure_ascii=False),
            json.dumps(schema.model_json_schema()),
        )
        loss_here = loss == len(calls) + 1
        calls.append("drop" if loss_here else "replay" if key in cache else "live")
        if loss_here:
            raise TimeoutError
        if key not in cache:
            cache[key] = await reader(task, wire, schema)
        raw, usage = cache[key]
        if swap:
            if task == "local_focus":
                raw = dict(raw, audit={k: raw["audit"][swap[k]] for k in slots})
            else:
                raw = {k: raw[swap[k]] for k in slots}
        if trace:
            import sys

            print(task, json.dumps([data, raw], ensure_ascii=False), file=sys.stderr)
        return raw, usage

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    result = search.snapshot()[0]["leads"]
    expected = {i for i, (ok, _) in enumerate(entries) if ok}
    top = {ids[r.key] for r in result}
    hard = {ids[r.key] for r in result if r.match_group == "MATCHES_LISTING"}
    events = search.model.events
    assert len(events) == len(calls) <= 3 and len(top) == len(result) <= 5
    return {
        "pool": name,
        "policy": policy,
        "reverse": reverse,
        "loss": loss,
        "expected": sorted(expected),
        "top": sorted(top),
        "hard": sorted(hard),
        "missed": sorted(expected - top),
        "unsafe": sorted(top - expected),
        "false_hard": sorted(hard - expected),
        "tasks": [
            [e["task"], e["status"], mode, e["elapsed_ms"]]
            for e, mode in zip(events, calls)
        ],
        "outcomes": [search.model.outcomes.get(r.key) for r in rows],
    }


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    group = parser.add_mutually_exclusive_group()
    for name in ["dev", "transfer", "sealed", "independent"]:
        group.add_argument(
            "--" + name, dest="dataset", action="store_const", const=name
        )
    parser.set_defaults(dataset="pools")
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--loss", type=int, nargs="+", default=[0, 1, 2, 3])
    parser.add_argument("--forward", action="store_true")
    parser.add_argument("--policy", choices=["standard", "hybrid"])
    args = parser.parse_args()
    reader = Loopback(args.port)
    cache = {}
    for name, entries in pools(args.dataset).items():
        if args.only and name not in args.only:
            continue
        policy = args.policy or ("hybrid" if len(entries) > 6 else "standard")
        for reverse in [False] if args.forward else [False, True]:
            for loss in args.loss:
                report = await measure(
                    reader, policy, name, entries, reverse, loss, cache, args.trace
                )
                print(json.dumps(report), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
