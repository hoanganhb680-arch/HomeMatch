"""Sample once. Never write body text, contacts, or model input to the report."""

import asyncio
import hashlib
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

import httpx
from f02_trial_setup import baseline_backend, schedulers
from live import measure, portal


async def main():
    before, after = schedulers(baseline_backend())
    os.environ["F02_PORTAL_LOCAL_PORT"] = "17827"
    held = bool(os.environ.get("HOLDOUT"))
    out = Path(__file__).with_name(os.environ.get("MARKET_FILE", "market.jsonl"))
    with out.open("x", encoding="utf8") as f:
        async with httpx.AsyncClient(timeout=7, trust_env=False) as client:
            for area in (
                ["Hà Đông", "Nam Từ Liêm", "Hai Bà Trưng"]
                if held
                else ["Cầu Giấy", "Thanh Xuân", "Đống Đa"]
            ):
                try:
                    docs, stats = await portal(client, area, 5700000, 8)
                except (httpx.HTTPError, ValueError, KeyError) as exc:
                    print(area, type(exc).__name__)
                    continue
                print(area, stats, flush=True)
                if not docs:
                    continue
                args = SimpleNamespace(area=area + ", Hà Nội", ceiling=5700000)
                for row, text, *_ in docs:
                    assert row.pop("cost", None) is None
                    if os.environ.get("BLIND_REVIEW") == "1":
                        print(
                            row["url"].rsplit(".", 1)[-1],
                            row["rent_vnd"],
                            row.get("published_locality"),
                            text,
                            flush=True,
                        )
                seal = {
                    row["url"]: hashlib.sha256(text.encode()).hexdigest()
                    for row, text, *_ in docs
                }
                stress = os.environ.get("STRESS") == "1"
                if stress:
                    reference = Path(__file__).with_name(
                        "held-market.jsonl" if held else "market.jsonl"
                    )
                    previous = [
                        json.loads(x) for x in reference.read_text("utf8").splitlines()
                    ]
                    if not any(
                        x["area"] == args.area and x["seal"] == seal for x in previous
                    ):
                        print(
                            "Changed packet, excluded from paired measurement",
                            area,
                            flush=True,
                        )
                        continue
                for reverse in [False, True] if stress else [False]:
                    caches = {before: {}, after: {}}
                    for loss in range(4 if stress else 1):
                        for api in [before, after]:
                            os.environ["F02_DECISION_SUPPORT"] = str(int(api is after))
                            stream = io.StringIO()
                            try:
                                with redirect_stdout(stream):
                                    await measure(
                                        api,
                                        "linked",
                                        docs,
                                        args,
                                        reverse,
                                        loss,
                                        caches[api],
                                    )
                                record = json.loads(stream.getvalue())
                            except AssertionError as exc:
                                record = {"error": str(exc), "area": args.area}
                            record.update(arm=api is after, seal=seal, stats=stats)
                            print(
                                json.dumps(record, ensure_ascii=False),
                                file=f,
                                flush=True,
                            )


if __name__ == "__main__":
    asyncio.run(main())
