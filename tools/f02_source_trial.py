"""Blind reader-independent collection from responses actually received by this arm."""

import argparse
import asyncio
import importlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx
from bs4 import BeautifulSoup
from f02_evidence_trial import ROOT, run, write
from f02_normalized_trial import Live, digest
from f02_offer_trial import sha


class SourceObserver:
    def watch(self, search, result):
        self.versions = {}
        self.search = search
        self.result = result
        result.update(price_proof=[], trace={})

    async def capture(self, response):
        """httpx response hook, before either application parser or model."""
        from app import research_eno as eno
        from app import research_helprent as hr
        from app import research_pilot as portal
        from app.research_intelligence import sensitive
        from app.research_web import publisher_url

        if not response.is_success:
            return
        req = response.request
        uri = str(req.url)
        await response.aread()
        try:
            if uri == eno.ENO:
                params = json.loads(req.content)["params"]
                if params.get("name") != "get_listing_details":
                    return
                x = response.json()["result"]["structuredContent"]["listing"]
                if not x["id"] or x["id"] != params["arguments"]["id"]:
                    return
                ident = ("eno.vn", x["id"], x["url"])
                fields = {
                    "title": x.get("title"),
                    "text": x.get("description"),
                    "price": x["price"],
                    "period": x.get("price_unit"),
                    "city": x.get("city"),
                    "area": x.get("district"),
                    "size": x.get("area_m2"),
                }
            elif uri.startswith(hr.LISTINGS):
                x = response.json()
                if not x.get("slug") or uri != hr.LISTINGS + x["slug"] + "/":
                    return
                ident = (hr.SOURCE, x["slug"], x["url"])
                fields = {
                    "title": x.get("title"),
                    "text": x.get("description"),
                    "price": x["price_month"],
                    "period": x["currency"] + "/month",
                    "city": x.get("city"),
                    "area": x.get("district"),
                    "size": x.get("area_sqm"),
                }
            elif publisher_url(uri) == uri:
                page = BeautifulSoup(response.text, "html.parser")
                x = portal.listing_subject(page, uri)
                if not x:
                    return
                offers = x.get("offers") or {}
                spec = offers.get("priceSpecification") or {}
                about = x.get("about") or {}
                address = about.get("address") or {}
                ident = ("Trọ Hà Nội", None, uri)
                fields = {
                    "title": x.get("name") or about.get("name"),
                    "text": portal.description_text(page),
                    "price": offers.get("price"),
                    "period": spec.get("unitCode"),
                    "amount": spec.get("price"),
                    "city": address.get("addressRegion"),
                    "area": address.get("addressLocality"),
                    "size": about.get("floorSize"),
                }
            else:
                return
            version = digest(fields)
            safe = {
                k: v
                for k, v in fields.items()
                if v is not None
                and (
                    type(v) in (int, float) or (isinstance(v, str) and not sensitive(v))
                )
            }
            size = fields.get("size")
            if (
                isinstance(size, dict)
                and isinstance(size.get("value"), (float, int))
                and size.get("unitCode") == "MTK"
            ):
                safe["size"] = size["value"]
            self.versions.setdefault(ident, {})[version] = safe
        except (TypeError, KeyError, ValueError, AttributeError):
            self.result["capture_errors"] = self.result.get("capture_errors", 0) + 1

    def packet(self, pool, case, criteria, row):
        versions = self.versions.get((row.source, row.publication_id, row.url), {})
        facts = next(iter(versions.values())) if len(versions) == 1 else {}
        cluster = digest([row.url, row.room_code])
        key = digest([case, cluster, sorted(versions), row.rent_vnd])
        pool[key] = {
            "case": case,
            "cluster": cluster,
            "facts": facts,
            "card": row.rent_vnd,
            "unit": row.room_code,
            "source": row.source,
        }
        result = self.result
        if row.evidence == "MONTHLY_MENTION" and row.detail_price_quote:
            result["price_proof"].append(key)
        model = self.search.model
        result["trace"][key] = {
            "version": sorted(versions),
            "reader": model.outcomes.get(row.key, "NOT_ROUTED")
            if model
            else "NO_MODEL",
            "review": row.review_reason,
            "source": row.source,
        }
        return key


REPORT = ROOT / "reports/f02-source-audit"


async def compare(old, out, port):
    for k in list(os.environ):
        if k.startswith(("F02_", "GEMINI_", "GOOGLE_", "GIAYTONHA_")):
            del os.environ[k]
    out.mkdir(exist_ok=False)
    sys.path[:0] = [str(old.parent), str(ROOT / "backend")]
    previous = importlib.import_module(old.name + ".app.research_scheduler")
    current = importlib.import_module("app.research_scheduler")
    assert Path(previous.__file__).resolve().parent == old / "app"
    cases = json.loads((REPORT / "holdout.json").read_text("utf8"))
    arms = [
        (previous, "baseline", "baseline"),
        (previous, "prior", "normalized"),
        (current, "normalized", "normalized"),
    ]
    paths = {"before": old / "app", "after": ROOT / "backend/app"}
    lock = {
        name: {p.name: sha(p) for p in folder.glob("*") if p.suffix in {".py", ".json"}}
        for name, folder in paths.items()
    }
    lock["protocol"] = {
        p.name: sha(p)
        for p in [
            Path(__file__),
            REPORT / "protocol.md",
            REPORT / "holdout.json",
            REPORT / "history.json",
            ROOT / "docs/f02-source-permissions.md",
            *[
                ROOT / f"tools/f02_{name}.py"
                for name in (
                    "offer_review",
                    "normalized_score",
                    "evidence_score",
                    "normalized_trial",
                    "evidence_trial",
                    "offer_trial",
                )
            ],
        ]
    }
    lock["started"] = datetime.now(UTC).isoformat()
    write(out, "lock", lock)
    rows = []
    observer = SourceObserver()
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as upstream:
        live = Live(upstream)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(live),
            event_hooks={"response": [observer.capture]},
        ) as client:
            for i, criteria in enumerate(cases, 1):
                live.cache.clear()
                pool = {}
                for api, arm, engine in arms:
                    result = await run(
                        api,
                        arm,
                        engine,
                        None,
                        f"new-{i:02}",
                        criteria,
                        client,
                        pool,
                        port,
                        observer=observer,
                    )
                    rows.append(result)
                write(out, "key", rows)
                write(
                    out,
                    "wire",
                    {"requests": live.count, "limited": sorted(live.limited)},
                )
                # Private review stream only. Never store source descriptions in the report.
                print(
                    json.dumps([i, dict(sorted(pool.items()))], ensure_ascii=False),
                    flush=True,
                )
                arms = arms[1:] + arms[:1]
                await asyncio.sleep(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    asyncio.run(compare(args.before.resolve(), args.output, args.port))
