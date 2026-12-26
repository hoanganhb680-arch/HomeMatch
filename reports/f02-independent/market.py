"""Sample each permitted source once per location, evaluate the same bytes with both arms."""

import asyncio
import hashlib
import io
import json
import os
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

import httpx
from f02_trial_setup import baseline_backend, schedulers
from live import collect, measure, portal

ROOT = Path(__file__).parent
SAMPLE = [
    (portal, name, name + ", Hà Nội")
    for name in ("Tây Hồ", "Hoàng Mai", "Bắc Từ Liêm", "Long Biên")
]
SAMPLE.extend(
    (collect, area, area)
    for area in ("Đà Nẵng", "Quận Bình Thạnh", "Quận 7", "Hải Phòng")
)


async def all_cards(client, area, ceiling, limit):
    # No selection on predicted outcome, explicit numeric mention or single price.
    from app.research_eno import eno_detail, read_eno
    from app.research_intelligence import sensitive

    locations = {}
    total, cards = await read_eno(
        client,
        ceiling,
        area=area,
        detail_limit=0,
        card_locations=locations,
        structured_only=True,
    )
    docs = []
    stats = Counter(found=total, cards=len(cards))
    for row in cards[:limit]:
        if not row.publication_id or not row.url:
            continue
        stats["detail"] += 1
        parts = []
        result = await eno_detail(
            client,
            row,
            row.publication_id,
            {row.url: (row, locations.get(row.url))},
            documents=parts,
        )
        if not result or not parts or not parts[0].strip():
            stats["no_document"] += 1
            continue
        if any(
            sensitive(v, published_vnd=result.published_monthly_vnd)
            for v in [row.title, *parts]
        ):
            stats["not_for_model"] += 1
            continue
        title = parts[1] if len(parts) > 1 else None
        docs.append((result.model_dump(mode="json"), parts[0], title, len(parts[0])))
    stats["eligible"] = len(docs)
    return docs, stats


def seal(row, title, body):
    return hashlib.sha256(
        json.dumps([row["url"], row["title"], title, body, row["rent_vnd"]]).encode()
    ).hexdigest()


async def snapshot(api, docs, args):
    # Missing queue is an observable outcome (e.g. disjoint area), not a skipped test.
    doc = api.pilot.form_search_document(
        {"items": {}}, area=args.area, max_rent_vnd=args.ceiling
    )
    search = api.Search(args.ceiling, args.area, doc, "normalized", None, None)
    search.evidence_queue = api.EvidenceQueue()
    for raw, body, title, _ in docs:
        row = api.pilot.Lead.model_validate(raw)
        for item in await search.read_document(row, body, detail_title=title):
            search.rows[item.key] = item
    await search.verify_pending(opportunistic=False)
    rows = search.snapshot()[0]["leads"]
    assert len(search.model.events) <= 3 and len(rows) <= 5
    return {
        "results": [{"url": r.url, "group": r.match_group} for r in rows],
        "actions": [[e["task"], e["status"]] for e in search.model.events],
        "outcomes": dict(Counter(search.model.outcomes.values())),
    }


def redact(pair):
    """Retain anonymous fingerprints for scoring, not a directory of publishers' ads."""
    keys = pair["seal"]
    for arm in ("candidate", "v10"):
        result = pair.get(arm, {})
        if "by_ad" in result:
            result["by_ad"] = {keys[k]: v for k, v in result["by_ad"].items()}
        for r in result.get("results", []):
            r["id"] = keys[r.pop("url")]
            r.pop("price", None)
    pair["seal"] = sorted(keys.values())
    return pair


async def main():
    before, after = schedulers(baseline_backend())
    os.environ["F02_PORTAL_LOCAL_PORT"] = "17827"
    if os.getenv("TRIAL_DOCKER"):
        os.environ["F02_READER_NETWORK"] = "docker-desktop"
    samples = SAMPLE
    if os.getenv("PROVIDER") == "all_cards":
        samples = [
            (all_cards, x, x) for x in ("Quận Bình Thạnh", "Quận 7", "Hải Phòng")
        ]
    seen = set()
    async with httpx.AsyncClient(timeout=7, trust_env=False) as client:
        with (ROOT / os.environ.get("MARKET_FILE", "market.jsonl")).open(
            "x", encoding="utf8"
        ) as output:
            for idx, (fn, place, area) in enumerate(samples):
                if os.environ.get("PROVIDER") and fn.__name__ != os.environ["PROVIDER"]:
                    continue
                cap = 6000000
                try:
                    docs, stats = await fn(client, place, cap, 8)
                except (httpx.HTTPError, ValueError, KeyError) as exc:
                    stats = {"error": type(exc).__name__}
                    docs = []
                inputs = {}
                paired = []
                for row, text, title, size in docs:
                    row.pop("cost", None)
                    if row["url"] in seen:
                        continue
                    seen.add(row["url"])
                    key = seal(row, title, text)
                    inputs[row["url"]] = key
                    paired.append((row, text, title, size))
                    if os.getenv("BLIND_REVIEW") == "1":
                        print(
                            key[:12],
                            row["rent_vnd"],
                            row.get("published_region"),
                            row.get("published_locality")
                            or row.get("published_district"),
                            row["title"],
                            text,
                            flush=True,
                        )
                print(area, stats, len(paired), flush=True)
                pair = {
                    "area": area,
                    "stats": stats,
                    "source": fn.__name__,
                    "seal": inputs,
                    "ceiling": cap,
                }
                for api in [before, after] if idx % 2 else [after, before]:
                    if not paired:
                        break
                    os.environ["F02_DECISION_SUPPORT"] = str(int(api is after))
                    if fn is all_cards:
                        pair["v10" if api is before else "candidate"] = await snapshot(
                            api, paired, SimpleNamespace(area=area, ceiling=cap)
                        )
                        continue
                    stream = io.StringIO()
                    try:
                        with redirect_stdout(stream):
                            await measure(
                                api,
                                "linked",
                                paired,
                                SimpleNamespace(area=area, ceiling=cap),
                                False,
                                0,
                                {},
                            )
                        result = json.loads(stream.getvalue())
                    except AssertionError as exc:
                        result = {"error": str(exc)}
                    pair["v10" if api is before else "candidate"] = result
                print(
                    json.dumps(redact(pair), ensure_ascii=False),
                    file=output,
                    flush=True,
                )


if __name__ == "__main__":
    asyncio.run(main())
