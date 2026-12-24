"""Paired diagnostics. Keep the response cache in RAM and the rank key away from labels."""

import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from bs4 import BeautifulSoup


def digest(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


class Masked:
    def __init__(self, folder: Path, approved: Path | None, review_only=False):
        self.review_only = review_only
        self.limit = 1 if review_only else 3
        self.folder = folder
        folder.mkdir(exist_ok=False)
        self.approved = (
            set(approved.read_text("utf-8-sig").split()) if approved else set()
        )
        self.runs = []
        self.docs = defaultdict(set)
        self.attempts = 0
        self.stopped = False
        self.when = datetime.now(UTC).isoformat()
        self.events = []

    def attach(self, search):
        model = getattr(search, "model", None)
        if not self.approved or model is None or not model.ask:
            return
        model.review = True
        ask = model.ask
        read = model.read
        approved_data = None

        async def authorized(row, body, **options):
            if (
                row.source != "eno.vn"
                or digest([row.title, body]) not in self.approved
                or self.stopped
                or self.attempts >= self.limit
            ):
                return [] if row.range_card else [row]
            nonlocal approved_data
            if self.review_only:
                from after.research_binding import eligible, index_document

                if (
                    not eligible(row)
                    or not index_document(row, body).corroborated
                    or "budget.max" not in options.get("attributes", ())
                ):
                    return [row]
            approved_data = (
                row.title,
                body,
                {i: l for i, l in enumerate(body.splitlines(), 1) if l.strip()},
            )
            model.sources = {"eno.vn"}
            return await read(row, body, **options)

        async def limited(task, data, schema):
            if (
                task not in ("read", "review")
                or (self.review_only and task != "review")
                or self.stopped
                or self.attempts >= self.limit
                or not approved_data
                or data["title"] != approved_data[0]
                or (
                    data["body"] != approved_data[1]
                    if task == "read"
                    else data["lines"] != approved_data[2]
                )
            ):
                raise ValueError("blocked")
            self.attempts += 1
            try:
                return await ask(task, data, schema)
            except BaseException:
                self.stopped = True
                raise

        model.ask = limited
        model.read = authorized

    def collect(self, search, report, arm, case):
        for row in [*search.rows.values(), *report["leads"]]:
            if row.observed_at or row in report["leads"]:
                self.docs[row.url].add(case)
        top = [
            {
                "doc": digest(row.url)[:10],
                "fields": {f.field: f.status for f in row.criteria_findings},
                "identified": bool(row.physical_unit),
                "local_code": bool(row.room_code),
            }
            for row in report["leads"]
        ]
        actions = report.get("model_actions", [])
        self.events.extend(
            {k: v for k, v in event.items() if k != "key"} for event in actions
        )
        self.runs.append(
            {
                "case": case,
                "arm": arm,
                "top": top,
                "usage": report["activity"],
                "audit": report.get("audit"),
                "sources": report["sources"],
            }
        )

    def finish(self, cache, pilot, *, preview_enabled=False):
        from after.research_intelligence import sensitive

        facts = {}
        for (method, url, query), raw in cache.items():
            if isinstance(raw, Exception) or raw[0] != 200:
                continue
            if method == "POST":
                detail = (
                    json.loads(raw[1])
                    .get("result", {})
                    .get("structuredContent", {})
                    .get("listing")
                )
                if detail:
                    facts[detail["url"]] = (
                        detail.get("city"),
                        detail.get("district"),
                        detail["price"],
                        detail.get("title"),
                        detail.get("description") or "",
                    )
            elif url in self.docs:
                page = BeautifulSoup(raw[1].decode("utf8"), "html.parser")
                record = pilot.listing_subject(page, url)
                about = record.get("about", {})
                place = about.get("address", {})
                facts[url] = (
                    place.get("addressRegion"),
                    place.get("addressLocality"),
                    record.get("offers", {}).get("price"),
                    about.get("floorSize"),
                    pilot.description_text(page),
                )
        docs = []
        for url in sorted(self.docs, key=digest):
            key = digest(url)[:10]
            record = facts.get(url)
            doc = {
                "id": key,
                "cases": sorted(self.docs[url]),
                "url": url,
                "observed_at": self.when,
                "fingerprint": digest(record) if record else None,
            }
            docs.append(doc)
            # Console-only short review preview, never part of the saved packet.
            if not preview_enabled:
                continue
            preview_fields = (
                record[:4] if record and not sensitive(str(record[3])) else None
            )
            print(key, doc["cases"], preview_fields, flush=True)
            if record:
                preview = " | ".join(
                    line
                    for line in record[-1].splitlines()
                    if line.strip() and not sensitive(line)
                )
                print(preview[:255])
        for name, value in [
            ("packet", docs),
            ("masked-key", self.runs),
            ("calls", self.events),
        ]:
            (self.folder / (name + ".json")).write_text(
                json.dumps(value, ensure_ascii=False, indent=2) + "\n", "utf8"
            )
        print("Gemini", self.attempts, "all model attempts", len(self.events))
