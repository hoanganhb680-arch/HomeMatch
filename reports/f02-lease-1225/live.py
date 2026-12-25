"""Live, read-only eno MCP. Share the same documents in RAM, never serialize the source text."""

import argparse
import asyncio
import json
import os
from collections import Counter
from pathlib import Path

import httpx
from f02_trial_setup import schedulers


async def collect(client, area, ceiling, limit):
    from app.research_eno import eno_detail, read_eno
    from app.research_intelligence import sensitive
    from app.research_queue import typed_card, unique_card_amount

    locations = {}
    total, cards = await read_eno(
        client,
        ceiling,
        area=area,
        detail_limit=0,
        card_locations=locations,
        structured_only=True,
    )
    counts = Counter(found=total, cards=len(cards))
    docs = []
    for row in cards:
        if not row.publication_id or not row.url or row.rent_vnd > ceiling:
            continue
        if counts["detail"] >= limit:
            break
        counts["detail"] += 1
        parts = []
        try:
            result = await eno_detail(
                client,
                row,
                row.publication_id,
                {row.url: (row, locations.get(row.url))},
                documents=parts,
            )
        except httpx.HTTPStatusError as exc:
            counts[str(exc.response.status_code)] += 1
            if exc.response.status_code in (401, 402, 403, 429):
                break
            continue
        except (ValueError, KeyError, TypeError, httpx.TransportError) as exc:
            counts[type(exc).__name__] += 1
            continue
        if not result or not parts or not parts[0].strip():
            counts["no_body"] += 1
            continue
        text = parts[0]
        title = parts[1] if len(parts) > 1 else None
        full = "\n".join(dict.fromkeys(filter(None, (row.title, title, text))))
        if any(
            sensitive(v, published_vnd=result.published_monthly_vnd)
            for v in (row.title, title or "", text)
        ):
            counts["not_for_model"] += 1
            continue
        if not typed_card(result) or not unique_card_amount(
            result, text, publication=full
        ):
            counts["outside_single_price"] += 1
            continue
        if sum(d[3] for d in docs) + len(full) > 3000:
            counts["length_limit"] += 1
            continue
        docs.append((result.model_dump(mode="json"), text, title, len(full)))
        if len(docs) >= 6:
            break
    counts["eligible"] = len(docs)
    return docs, counts


async def portal(client, area, ceiling, limit):
    from app.research_intelligence import sensitive
    from app.research_local import eligible_price
    from app.research_pilot import (
        campus_leads,
        hanoi_page,
        portal_area_evidenced,
        read_portal_offers,
    )
    from app.research_queue import typed_card, unique_card_amount

    url = await hanoi_page(client, area)
    page = await client.get(url)
    page.raise_for_status()
    count, cards = campus_leads(
        page.text, ceiling, include_intervals=True, structured_only=True
    )
    stats = Counter(found=count, cards=len(cards))
    docs = []

    async def capture(row, body):
        if not body or not eligible_price(row, include_mcp=True):
            stats["ineligible"] += 1
        elif any(sensitive(v, published_vnd=row.rent_vnd) for v in (row.title, body)):
            stats["not_for_model"] += 1
        elif not unique_card_amount(row, body, publication=row.title + "\n" + body):
            stats["outside_single_price"] += 1
        elif sum(x[3] for x in docs) + len(body) + len(row.title) + 1 > 3000:
            stats["length_limit"] += 1
        elif url.path == "/tim-phong" and not portal_area_evidenced(row, area):
            stats["unbound_area"] += 1
        else:
            stats["typed"] += int(typed_card(row))
            docs.append(
                (
                    row.model_dump(mode="json"),
                    body,
                    None,
                    len(row.title) + len(body) + 1,
                )
            )
        return [row]

    for card in cards[:limit]:
        stats["detail"] += 1
        try:
            await read_portal_offers(client, card, reader=capture)
        except httpx.HTTPStatusError as exc:
            stats[str(exc.response.status_code)] += 1
            if exc.response.status_code in (401, 402, 403, 429):
                break
        except (ValueError, httpx.TransportError) as exc:
            stats[type(exc).__name__] += 1
        if len(docs) >= 6:
            break
    stats["eligible"] = len(docs)
    return docs, stats


async def measure(api, policy, docs, args, reverse, loss, cache):
    os.environ["F02_READER_POLICY"] = policy
    doc = api.pilot.form_search_document(
        {"items": {}}, area=args.area, max_rent_vnd=args.ceiling
    )
    search = api.Search(args.ceiling, args.area, doc, "normalized", None, None)
    search.evidence_queue = api.EvidenceQueue()
    calls = []
    local = search.model.local

    async def infer(task, data, schema):
        order = list(data)
        swapped = (
            dict(zip(order, reversed(order)))
            if reverse and all(k.isdigit() or k.startswith("ad") for k in order)
            else {}
        )
        wire = {k: data[swapped.get(k, k)] for k in order}
        key = (
            policy,
            task,
            json.dumps(wire, ensure_ascii=False),
            json.dumps(schema.model_json_schema()),
        )
        if loss == len(calls) + 1:
            calls.append([task, "drop"])
            raise TimeoutError
        calls.append([task, "replay" if key in cache else "live"])
        if key not in cache:
            cache[key] = await local(task, wire, schema)
        value, usage = cache[key]
        if swapped:
            value = {k: value[swapped[k]] for k in order}
        return value, usage

    search.model.local = infer
    for raw, text, title, _ in reversed(docs) if reverse else docs:
        row = api.pilot.Lead.model_validate(raw)
        for r in await search.read_document(row, text, detail_title=title):
            search.rows[r.key] = r
    assert search.evidence_queue.pending, "No evaluated documents in queue"
    await search.verify_pending(opportunistic=False)
    leads = search.snapshot()[0]["leads"]
    assert len(calls) == len(search.model.events) <= 3 and len(leads) <= 5
    print(
        json.dumps(
            {
                "area": args.area,
                "policy": policy,
                "reverse": reverse,
                "loss": loss,
                "actions": [
                    [*c, e["status"]] for c, e in zip(calls, search.model.events)
                ],
                "outcomes": Counter(search.model.outcomes.values()),
                "by_ad": {
                    raw["url"]: search.model.outcomes.get(
                        api.pilot.Lead.model_validate(raw).key
                    )
                    for raw, *_ in docs
                },
                "results": [
                    {
                        "url": r.url,
                        "group": r.match_group,
                        "price": r.rent_vnd,
                        "gaps": [g.field for g in r.criteria_gaps],
                    }
                    for r in leads
                ],
            }
        ),
        flush=True,
    )


async def main(args):
    before, current = schedulers(args.before.resolve())
    os.environ["F02_PORTAL_LOCAL_PORT"] = str(args.port)
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as client:
        locality = current.split_area(args.area)[0] if args.portal else args.area
        docs, counts = await (portal if args.portal else collect)(
            client, locality or args.area, args.ceiling, args.limit
        )
    print(
        json.dumps(
            {
                "area": args.area,
                "source": "trohanoi.com" if args.portal else "eno.vn",
                "counts": counts,
                "observations": [
                    {"url": d["url"], "observed": d["observed_at"]}
                    for d, _, _, _ in docs
                ],
            }
        ),
        flush=True,
    )
    if not docs or args.inspect:
        return
    cache = {}
    for api, policy in [(before, args.baseline), (current, args.candidate)]:
        for reverse in (False, True):
            for loss in args.loss:
                await measure(api, policy, docs, args, reverse, loss, cache)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--area", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--limit", type=int, choices=range(1, 21), default=12)
    p.add_argument("--before", type=Path, required=True)
    p.add_argument("--baseline", choices=["standard", "corroborated"], default="standard")
    p.add_argument("--candidate", choices=["corroborated", "linked"], default="corroborated")
    p.add_argument("--loss", type=int, nargs="+", choices=range(4), default=range(4))
    p.add_argument("--ceiling", type=int, required=True)
    p.add_argument("--portal", action="store_true")
    p.add_argument("--inspect", action="store_true")
    asyncio.run(main(p.parse_args()))
