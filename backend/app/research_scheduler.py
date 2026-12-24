"""Research schedules operate on source pages and individual detail reads."""

import hashlib
import json
import os
from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime

import httpx
from bs4 import BeautifulSoup

from . import research_cantho_land as cantho_land
from . import research_hausto as hausto
from . import research_helprent as helprent
from . import research_pilot as pilot
from .domain import FIELD_POLICIES, open_conditions, pending_required_condition
from .listing_evidence import Lead, hard_floor_area, lead_order, requested_types, single_title_area
from .publisher_locality import area_key, locality_regions, region_key, split_area
from .research_discovery import search_phrases, web_engines
from .research_eno import PublicationIndex, eno_detail, native_category, read_eno
from .research_identity import consolidate
from .research_intelligence import ResearchModel
from .research_offers import area_evidence, split_offers
from .research_queue import EvidenceQueue, suspect_measurement
from .research_reads import PublisherReads
from .research_region import discovery_areas
from .research_runtime import ENGINES, LIMITS, activity
from .research_unit_feed import feed_page, feed_settings, feed_units
from .research_web import discover_web


@dataclass(frozen=True)
class Action:
    op: str
    branch: str
    target: str
    source: str
    kind: str = "discovery"
    card_location: tuple[str, str] | None = None
    unit_inventory: bool = False
    verify_area: str | None = None
    preferred_type: str | None = None
    offset: int = 0
    text_search: bool = False

    def checkpoint_key(self):
        # Scheduling hints do not change the external read or its recovery key.
        identity = asdict(self)
        identity.pop("unit_inventory")
        if not self.offset:
            identity.pop("offset")
        if not self.text_search:
            identity.pop("text_search")
        if self.preferred_type is None:
            identity.pop("preferred_type")
        if self.verify_area is None:
            identity.pop("verify_area")
        return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


class Search:
    def __init__(self, ceiling, area, document, engine, hooks, ablate):
        self.ceiling, self.area, self.document = ceiling, area or "", document
        self.engine, self.hooks, self.ablate = engine, hooks, ablate
        self.evidence_queue = None
        self.unfinished = {}
        self.normalized = engine == "normalized"
        self.evidence = self.normalized or engine == "evidence"
        self.federated = engine == "federated" or self.evidence
        self.flexible_area = (
            self.evidence and document["items"].get("location.area", {}).get("strength") == "SOFT"
        )
        self.routed = False
        self.model = ResearchModel(hooks) if engine == "verified" or self.federated else None
        if self.evidence:
            self.model.ask = None
            self.model.sources = set()
        self.verified = (
            self.evidence
            or engine == "verified"
            or bool(self.federated and (self.model.local or self.model.sources))
        )
        self.adaptive = (
            engine in {"verified", "adaptive", "federated", "evidence", "normalized"}
            and ablate != "schedule"
        )
        self.engines = web_engines() if self.federated else ("mwmbl",)
        self.locators = []
        self.planned_gaps: set[frozenset[str]] = set()
        self.locality, self.city = split_area(self.area)
        anchor = document["items"].get("location.anchor", {})
        self.resolve_anchor = bool(
            self.area
            and anchor.get("state") == "KNOWN"
            and area_key(anchor["value"]) == area_key(self.area)
            and document["items"].get("location.area", {}).get("state") != "KNOWN"
        )
        self.possible_regions = (
            locality_regions(self.area)
            if self.evidence and not self.city and not self.resolve_anchor
            else frozenset()
        )
        self.rows = {}
        self.unscoped_cards = set()
        self.publications = PublicationIndex()
        self.queue = defaultdict(deque)
        self.seen = set()
        self.steps = []
        self.stats = defaultdict(Counter)
        self.totals = defaultdict(Counter)
        self.pages = []
        self.web_endpoint = os.getenv("F02_WEB_SEARCH_URL")
        self.credit_owner = {"rooms": {}, "resolved": {}}
        self.read_priorities = {}
        self.coverage_issue = None

    def enqueue(self, action):
        key = action.op, action.target, action.preferred_type, action.offset, action.text_search
        if key not in self.seen:
            self.seen.add(key)
            self.queue[action.branch].append(action)
            return True
        return False

    def card_hint(self, action):
        """Weak signals change the order of reads only. Never fabricate a finding."""
        row = self.rows.get(action.target)
        if not row or action.kind != "detail":
            return 0
        if self.federated and row.floor_area_m2 is not None:
            minimum = hard_floor_area(self.document)
            if minimum:
                return -1 if row.floor_area_m2 >= minimum else 1
        if self.verified:
            if self.ceiling and row.rent_vnd > self.ceiling:
                return 1
            minimum = hard_floor_area(self.document)
            size = single_title_area(row.title) if minimum else None
            return -1 if size and size >= minimum else 0
        minimum = hard_floor_area(self.document)
        if minimum and (area := single_title_area(row.title)):
            return -1 if area >= minimum else 1
        return 0

    def choose(self, remaining):
        adaptive = self.adaptive

        def priority(action):
            s = self.stats[action.branch]
            if self.engine == "baseline":
                # Stable source order, discovery first, then price order within each source.
                return action.kind != "discovery", tuple(self.queue).index(action.branch)
            if not adaptive:
                return bool(s["turns"]), s["turns"], s["last"]
            # Try feasible source/action kinds before using their observed yield.
            gain = (s["rooms"] + s["resolved"]) / max(1, s["cost"])
            impact = self.read_priorities.get(action.target, (1, 0))
            if action.unit_inventory:
                # One authorized inventory read can expose several separately identified units.
                impact = (0, 0)
            # A directory lookup can require another page before the first detail is feasible.
            explored = bool(s[action.kind] and s["detail"])
            card = self.rows.get(action.target)
            if card and card.range_card:
                # One read can expose multiple options; no score or assumed minimum is published.
                impact = (0, 0)
            return (
                # A successor ward can cover several districts. Complete the direct
                # directory path before spending its discovery slot on a weaker alias.
                self.federated
                and action.branch in {"aliases", "text"}
                and not self.pages
                and any(x.op == "page" for x in self.queue.get("area", ())),
                explored,
                impact[0],
                int(self.federated and action.branch == "aliases" and action.kind == "detail"),
                self.card_hint(action),
                impact[1],
                -gain,
                s["turns"],
                s["last"],
            )

        pending_details = sum(a.kind == "detail" for queue in self.queue.values() for a in queue)
        candidates = (
            action
            for queue in self.queue.values()
            for action in queue
            if remaining[action.kind] > 0
            and (not self.federated or remaining["detail"] > 0 or action.op in {"feed", "resolve"})
            and (not action.offset or remaining["detail"] > pending_details)
        )
        action = min(candidates, key=priority, default=None)
        if action:
            self.queue[action.branch].remove(action)
        return action

    def update_credit(self, branch, rooms, claims):
        gained = []
        for metric, current in (("rooms", rooms), ("resolved", claims)):
            owners = self.credit_owner[metric]
            for key in owners.keys() - current:
                self.stats[owners.pop(key)][metric] -= 1
            additions = current - owners.keys()
            for key in additions:
                owners[key] = branch
            self.stats[branch][metric] += len(additions)
            gained.append(len(additions))
        return tuple(gained)

    def rank_pending_reads(self, assessed, top, minimum, priorities):
        """Estimate the best achievable rank from a detail read, without publishing assumptions."""
        queued = {a.target for queue in self.queue.values() for a in queue if a.kind == "detail"}
        result = {}
        for row in assessed:
            targets = queued.intersection([row.url, *row.publication_urls])
            if not targets:
                continue
            # Only missing information could improve. Contradictions and known differences stay.
            retained = [
                g for g in row.criteria_gaps if g.status != "UNKNOWN" or g.reason == "CONFLICT"
            ]
            missing_hard = sum(g.strength == "HARD" for g in row.criteria_gaps if g not in retained)
            projection = row.model_copy(
                update={
                    "criteria_gaps": retained,
                    "floor_area_m2": row.floor_area_m2
                    if row.floor_area_m2 is not None
                    else minimum,
                    "evidence": "MONTHLY_MENTION",
                }
            )
            competitors = [r for r in top if r.key != row.key]
            best, _ = pilot.shortlists(
                [*competitors, projection],
                citywide=not self.area,
                min_m2=minimum,
                priorities=priorities,
            )
            could_enter = any(r.key == row.key for r in best)
            useful = row.evidence != "MONTHLY_MENTION" or len(retained) < len(row.criteria_gaps)
            impact = (0, missing_hard) if could_enter and useful else (2, 0)
            for target in targets:
                result[target] = impact
        return result

    def snapshot(self):
        rows = (
            row
            for url, row in self.rows.items()
            if url not in self.unscoped_cards
            and not row.range_card
            and not (
                row.source == "eno.vn" and self.publications.disputed(row.publication_id, row.url)
            )
        )
        units = rows if self.ablate == "identity" else consolidate(rows)
        # Consolidate before filtering to preserve conflicting unit observations.
        regions = {self.city} if self.city else self.possible_regions
        if regions and not self.flexible_area:
            allowed = {region_key(region) for region in regions}
            units = [
                r
                for r in units
                if not r.published_region or region_key(r.published_region) in allowed
            ]
        if self.verified:
            units = [r for r in units if r.observed_at]
        assessed = pilot.assess_leads(units, self.document, self.area, strict_region=self.evidence)
        minimum = hard_floor_area(self.document)
        priorities = self.document["items"].get("priorities", {})
        review_only = []
        if self.verified and self.ceiling is not None:
            review_only = [
                r
                for r in assessed
                if r.evidence != "MONTHLY_MENTION"
                and r.rent_vnd > self.ceiling
                and r.match_group != "EXCLUDED"
            ]
        if self.evidence:
            review_only.extend(
                r
                for r in assessed
                if (
                    r.review_reason
                    or (self.evidence_queue and r.key in self.evidence_queue.pending)
                )
                and r.match_group != "EXCLUDED"
                and r not in review_only
            )
        if self.verified and self.area and not self.flexible_area:
            # Explain contradictory addresses without recommending a guessed location.
            review_only.extend(
                r
                for r in assessed
                if "location.area" in r.conflicting_fields
                and r.match_group != "EXCLUDED"
                and r not in review_only
            )
        held = {r.key for r in review_only}
        top, uncertain = pilot.shortlists(
            [r for r in assessed if r.key not in held],
            citywide=not self.area,
            anchor_city=self.city if self.resolve_anchor and self.verified else None,
            min_m2=minimum,
            priorities=priorities.get("value") if priorities.get("state") == "KNOWN" else None,
        )
        uncertain = (uncertain + sorted(review_only, key=lead_order))[:5]
        if self.adaptive:
            pending = []
            if self.verified:
                cards = [r for r in self.rows.values() if not r.observed_at]
                pending = pilot.assess_leads(cards, self.document, self.area)
            self.read_priorities = self.rank_pending_reads(
                assessed + pending,
                top,
                minimum,
                priorities.get("value") if priorities.get("state") == "KNOWN" else None,
            )
        hard_rooms, claims = set(), set()
        conditions = open_conditions(self.document)
        needs_verification = pending_required_condition(conditions)
        for row in assessed:
            if row.match_group == "EXCLUDED":
                continue
            identity = (
                row.physical_unit.key
                if row.physical_unit
                else (row.source, row.offer_id or row.publication_id or row.url)
            )
            hard = [f for f in row.criteria_findings if f.strength == "HARD"]
            # Reward new evidence on viable candidates. Rejections remain in the ledger.
            claims.update((identity, f.field) for f in hard if f.status == "PASS")
            if (
                row.physical_unit
                and hard
                and not needs_verification
                and all(f.status == "PASS" for f in hard)
            ):
                hard_rooms.add(identity)
        sources = []
        for name, counts in self.totals.items():
            status = "OK" if counts["ok"] else "UNAVAILABLE"
            if counts["error"]:
                status = "PARTIAL" if counts["ok"] else counts["last_error"]
            sources.append(
                {"name": name, "status": status, "read": counts["cards"] if counts["ok"] else None}
            )
        sources.extend(self.locators)
        report = {
            "schema_version": 2,
            "summary": {
                "assessed": sum(r.observed_at is not None for r in assessed),
                "matched": sum(r.match_group == "MATCHES_LISTING" for r in top),
                "published_vacant": sum(r.availability == "PUBLISHED_VACANT" for r in top),
                "identified_units": len({r.physical_unit.key for r in top if r.physical_unit}),
            },
            "area": self.area,
            "max_rent_vnd": self.ceiling,
            "min_floor_area_m2": minimum,
            "leads": top,
            "uncertain": uncertain,
            "sources": sources,
            "unverified_conditions": list(dict.fromkeys(n["text"] for n in conditions)),
            "condition_details": conditions,
            "portal_pages": self.pages.copy(),
            "checked_at": datetime.now(UTC),
            "engine": self.engine,
            "remaining_by_source": dict(
                Counter(action.source for q in self.queue.values() for action in q)
            ),
        }
        if self.verified or self.federated:
            eligible = [r for r in assessed if r.match_group != "EXCLUDED"]
            report["audit"] = {
                **(
                    {"reader_outcomes": dict(Counter(self.model.outcomes.values()))}
                    if self.normalized
                    else {}
                ),
                "unreadable_web_hits": sum(loc.get("unsupported_hits", 0) for loc in self.locators),
                "cards_seen": sum(c["cards"] for c in self.totals.values()),
                "observations": len(self.rows),
                "assessed": len(assessed),
                "excluded": len(assessed) - len(eligible),
                "outside_top": len(eligible) - len(top),
                "hard_units": len(hard_rooms),
                "hard_offers": sum(r.match_group == "MATCHES_LISTING" for r in eligible),
                "top_identified": len({r.physical_unit.key for r in top if r.physical_unit}),
                "missing_by_field": dict(
                    Counter(
                        f.field
                        for r in eligible
                        for f in r.criteria_findings
                        if f.strength == "HARD" and f.status in {"UNKNOWN", "CONFLICT"}
                    )
                ),
            }
        return report, hard_rooms, claims

    def seed(self):
        if self.resolve_anchor:
            self.enqueue(Action("resolve", "anchor", self.area, "Photon"))
        else:
            self.seed_sources()

    def seed_sources(self):
        portal = "Trọ Hà Nội"
        query = self.locality or self.city or self.area
        # Only this adapter is geographically limited. Country-wide adapters
        # and authorized inventory stay independent of its coverage.
        portal_covered = bool(
            self.area
            and (
                (not self.city and not self.evidence)
                or pilot.PORTAL_REGION in self.possible_regions
                or region_key(self.city) == region_key(pilot.PORTAL_REGION)
            )
        )
        if portal_covered:
            if self.locality:
                self.enqueue(Action("directory", "area", self.locality, portal))
            else:
                self.enqueue(Action("page", "wide", pilot.PORTAL + "/ha-noi", portal))
            if self.web_endpoint and not self.federated:
                self.enqueue(Action("web", "web", query, "SearXNG · Mwmbl"))
        if self.federated:
            if city_code := hausto.CITIES.get(region_key(self.city)):
                self.enqueue(Action("hausto", "hausto", city_code, hausto.SOURCE))
            if self.area and self.web_endpoint and self.engines:
                for query_text in search_phrases(self.area, self.document):
                    self.enqueue(Action("web", "web", query_text, "SearXNG"))
        if helprent.covers_city(self.city):
            self.enqueue(Action("helprent", "helprent", self.city, helprent.SOURCE))
        if os.getenv("F02_CANTHOLAND_LOCAL_REFERENCES") == "1" and region_key(
            self.city
        ) == region_key(cantho_land.CITY):
            self.enqueue(Action("local_catalog", "local_catalog", self.city, cantho_land.SOURCE))
        # Without a proven city a national province search cannot verify a
        # landmark. A scoped publisher directory may still have an exact page.
        if self.resolve_anchor and not self.city and not self.evidence:
            return
        if self.evidence and self.area and not self.city:
            self.coverage_issue = "UNRESOLVED_REGION"
            self.enqueue(Action("eno", "text", self.area, "eno.vn", text_search=True))
        # An unfiltered first page may contain only fallback types. Spend one
        # discovery slot on the first choice, retaining the broad search.
        item = self.document["items"].get("property_type", {})
        order = item.get("option_order") if item.get("state") == "KNOWN" else None
        if order and native_category(order[:1]):
            self.enqueue(Action("eno", "eno", query, "eno.vn", preferred_type=order[0]))
        if not self.evidence or self.city or not self.area:
            self.enqueue(Action("eno", "eno", query, "eno.vn"))
        if self.federated and self.locality and self.city:
            self.enqueue(Action("eno", "text", self.locality, "eno.vn", text_search=True))
        if feed_settings():
            self.enqueue(Action("feed", "inventory", "1", "GiayToNha", unit_inventory=True))
        if (
            portal_covered
            and self.ablate != "geo"
            and self.document["items"].get("location.anchor", {}).get("state") == "KNOWN"
        ):
            self.enqueue(Action("region", "inbound", self.area, portal))

    async def read_document(self, row, body, *, detail_title=None):
        if self.evidence:
            if row.range_card:
                # Only the complete, typed price table can establish separate offers.
                return split_offers(row, body) if not row.conflicting_fields else []
            # Preserve independently supported measurements when price inference abstains.
            measured = area_evidence(body, detail_title or row.title, structured=row.floor_area_m2)
            if detail_title and detail_title != row.title:
                cross = area_evidence(
                    body, row.title, structured=measured.get("floor_area_m2", row.floor_area_m2)
                )
                if cross.get("conflicting_fields"):
                    measured = cross
            if measured:
                measured["conflicting_fields"] = sorted(
                    set(row.conflicting_fields) | set(measured.get("conflicting_fields", ()))
                )
                row = row.model_copy(update=measured)
            if self.normalized:
                assessed = pilot.assess_leads([row], self.document, self.area, strict_region=True)[
                    0
                ]
                if assessed.match_group == "EXCLUDED" or not any(
                    f.field.startswith("budget.") and f.status == "UNKNOWN"
                    for f in assessed.criteria_findings
                ):
                    self.model.outcomes[row.key] = "NO_PRICE_DECISION"
                    return [row]
                if row.floor_area_m2 is None and suspect_measurement(
                    row, body, hard_floor_area(self.document)
                ):
                    self.model.outcomes[row.key] = "AREA_REVIEW"
                    return [row.model_copy(update={"review_reason": "AREA"})]
                if self.evidence_queue is not None:
                    queued = self.evidence_queue.offer(row, body, detail_title)
                    self.model.outcomes[row.key] = "PENDING" if queued else "INELIGIBLE"
                    return [row]
                return await self.model.normalize(row, body, detail_title=detail_title)
            return await self.model.normalize(row, body, detail_title=detail_title)
        if self.model.local and row.source == "Trọ Hà Nội" and row.evidence == "UNCERTAIN_DETAIL":
            # This reader resolves pricing only. Spend the limited calls first on
            # listings where the other required facts are already supported.
            assessed = pilot.assess_leads([row], self.document, self.area)[0]
            if any(
                f.strength == "HARD" and f.status != "PASS" and f.reason != "RENT_BASIS"
                for f in assessed.criteria_findings
            ):
                return (
                    [] if row.range_card else [row.model_copy(update={"unit_scope_pending": True})]
                )
        attributes = [
            key
            for key, item in self.document["items"].items()
            if key in FIELD_POLICIES and item.get("state") == "KNOWN"
        ]
        return await self.model.read(row, body, attributes=attributes)

    async def replan(self, report, remaining):
        if self.evidence:
            from .research_routing import route

            return await route(self, report, remaining, Action)
        if not self.model or not self.model.planner or not self.area or not all(remaining.values()):
            return
        if report["summary"]["matched"] >= 5 or (
            self.federated
            and any(
                a.kind == "discovery"
                and a.op in {"directory", "page", "eno", "web", "hausto"}
                and not (a.op == "page" and self.stats[a.branch]["detail"])
                and not a.offset
                for actions in self.queue.values()
                for a in actions
                if a.branch not in {"aliases", "text"}
            )
        ):
            return
        gaps = report["audit"]["missing_by_field"]
        if not report["audit"]["assessed"] and any(
            a.kind == "detail" for actions in self.queue.values() for a in actions
        ):
            return
        usable = {s["operation"] for s in self.steps if s["status"] in {"OK", "PARTIAL", "EMPTY"}}
        if not self.federated:
            usable.intersection_update({"eno"})
        if not usable.intersection({"eno", "directory", "web", "page"}):
            return
        signature = frozenset(gaps) if self.federated else frozenset()
        if signature in self.planned_gaps:
            return
        self.planned_gaps.add(signature)
        terms = await self.model.plan(
            {
                "property_types": requested_types(self.document),
                "gaps": gaps,
                "criteria": [
                    k for k, v in self.document["items"].items() if v.get("state") == "KNOWN"
                ],
                "matched": report["summary"]["matched"],
                **(
                    {
                        "outcomes": [
                            [s["name"], s["status"], s.get("read")] for s in report["sources"]
                        ]
                    }
                    if self.federated
                    else {}
                ),
            }
        )
        if not terms:
            return
        query = self.area + " " + terms
        if self.web_endpoint and self.engines and "web" in usable:
            self.enqueue(Action("web", "web", query, "SearXNG"))
        if "eno" in usable:
            self.enqueue(Action("eno", "replan", query, "eno.vn", text_search=True))
        if usable.intersection({"directory", "page"}):
            url = httpx.URL(pilot.PORTAL + "/tim-phong", params={"q": query})
            self.enqueue(
                Action("page", "replan-portal", str(url), "Trọ Hà Nội", verify_area=self.area)
            )

    async def execute(self, a, reads):
        new, rows, remove, pages = [], [], [], []
        issues = set()
        count, locator = 0, None
        coverage_issue = None
        pagination = {}
        if a.op == "resolve":
            city = await pilot.anchor_city(reads, a.target)
            return {
                "city": city,
                "actions": [],
                "rows": [],
                "remove": [],
                "pages": [],
                "count": 0,
                "locator": None,
            }
        if a.op == "hausto":
            count, rows, more, invalid = await hausto.search(
                reads, a.target, a.offset, self.ceiling
            )
            new.extend(
                Action("hausto_detail", a.branch, r.url, a.source, "detail", verify_area=self.area)
                for r in sorted(rows, key=lead_order)
                if not self.area or pilot.portal_area_evidenced(r, self.area)
            )
            if more:
                new.append(replace(a, offset=a.offset + count))
            if invalid:
                coverage_issue = "INVALID_CARD"
        elif a.op == "hausto_detail":
            row = await hausto.detail(reads, a.target, self.rows.get(a.target), self.ceiling)
            if row:
                rows.append(row)
            else:
                remove.append(a.target)
        elif a.op == "helprent":
            count, rows = await helprent.read_helprent(
                reads,
                self.ceiling,
                self.document,
                **({"structured_only": True} if self.verified else {}),
                issues=issues,
                **(
                    {
                        "district": None if self.flexible_area else self.locality,
                        "reader": self.read_document,
                    }
                    if self.normalized
                    else {}
                ),
            )
        elif a.op == "local_catalog":
            count, rows = await cantho_land.read_cantho_land(
                reads,
                self.ceiling,
                a.target,
                self.document,
                **({"structured_only": True} if self.verified else {}),
            )
        elif a.op == "directory":
            directory_pages = [] if self.federated and a.branch == "area" else None
            url = await pilot.hanoi_page(reads, a.target, alternatives=directory_pages)
            if not a.branch.startswith("inbound-") or url.path != "/tim-phong":
                new.append(Action("page", a.branch, str(url), a.source))
            if directory_pages:
                for path in directory_pages:
                    new.append(
                        Action(
                            "page", "aliases", pilot.PORTAL + path, a.source, verify_area=self.area
                        )
                    )
        elif a.op == "region":
            for locality in await discovery_areas(reads, self.document):
                new.append(Action("directory", "inbound-" + locality, locality, a.source))
        elif a.op == "page":
            response = await reads.get(a.target)
            response.raise_for_status()
            count, rows = pilot.campus_leads(
                response.text,
                None if self.verified and not self.evidence else self.ceiling,
                include_intervals=True,
                structured_only=self.verified,
            )
            needs_area_evidence = bool(a.verify_area) or response.url.path == "/tim-phong"
            pages.append(a.target)
            link = BeautifulSoup(response.text, "html.parser").select_one("a[rel~=next][href]")
            if link:
                url = response.url.join(link["href"])
                if (
                    url.host == "trohanoi.com"
                    and url.scheme == "https"
                    and url.path == response.url.path
                ):
                    new.append(replace(a, target=str(url)))
            new.extend(
                Action(
                    "portal_detail",
                    a.branch,
                    row.url,
                    a.source,
                    "detail",
                    verify_area=self.area if needs_area_evidence else None,
                )
                for row in sorted(rows, key=lead_order)
            )
        elif a.op == "portal_detail":
            options = await pilot.read_portal_offers(
                reads,
                self.rows[a.target],
                **({"reader": self.read_document} if self.verified else {}),
            )
            if not options or options[0].offer_id:
                remove.append(a.target)
            rows.extend(
                option
                for option in options
                if self.ceiling is None
                or option.rent_vnd <= self.ceiling
                or (self.verified and option.evidence != "MONTHLY_MENTION")
            )
        elif a.op == "eno":
            card_locations = {}
            count, rows = await read_eno(
                reads,
                None if self.verified and not self.normalized else self.ceiling,
                a.target,
                detail_limit=0,
                structured_only=self.verified,
                card_locations=card_locations,
                offset=a.offset,
                text_search=a.text_search,
                pagination=pagination,
                scoped_city=None if self.flexible_area else self.city,
                hard_area=self.area
                if self.document["items"].get("location.area", {}).get("strength") == "HARD"
                else None,
                property_types=[a.preferred_type]
                if a.preferred_type
                else requested_types(self.document),
            )
            new.extend(
                Action(
                    "eno_detail", a.branch, row.url, a.source, "detail", card_locations.get(row.url)
                )
                for row in rows
                if row.publication_id
            )
            if self.evidence and not rows and not a.text_search and a.target and self.city:
                new.append(replace(a, branch="text", text_search=True, offset=0))
            cursor = pagination.get("next_offset")
            if pagination.get("capped"):
                coverage_issue = "SOURCE_CAPPED"
            elif cursor is not None:
                if type(cursor) is not int or cursor <= a.offset:
                    coverage_issue = "CURSOR_STALLED"
                else:
                    new.append(
                        replace(
                            a,
                            offset=cursor,
                            text_search=pagination.get("text_search", a.text_search),
                        )
                    )
        elif a.op == "eno_detail":
            lead = self.rows[a.target]
            documents = [] if self.verified else None
            row = await eno_detail(
                reads,
                lead,
                lead.publication_id,
                {lead.url: (lead, a.card_location)},
                documents=documents,
            )
            if row and (
                self.flexible_area
                or not self.city
                or region_key(row.published_region) == region_key(self.city)
            ):
                if documents:
                    rows.extend(
                        await self.read_document(
                            row,
                            documents[0],
                            detail_title=documents[1] if len(documents) > 1 else None,
                        )
                    )
                    if not rows or rows[0].offer_id:
                        remove.append(lead.url)
                else:
                    rows.append(row)
            else:
                remove.append(lead.url)
        elif a.op == "web":
            result = await discover_web(
                a.target if self.federated else " ".join(filter(None, ("cho thuê nhà", self.area))),
                self.web_endpoint,
                reader=reads,
                engines=self.engines,
                federated=self.federated,
            )
            locator = result.report
            for url in result.urls if self.federated else result.urls[:3]:
                if self.federated and url in self.rows:
                    continue
                if hausto.property_url(url):
                    new.append(
                        Action(
                            "hausto_detail",
                            a.branch,
                            url,
                            hausto.SOURCE,
                            "detail",
                            verify_area=self.area,
                        )
                    )
                elif not self.city or region_key(self.city) == region_key(pilot.PORTAL_REGION):
                    new.append(
                        Action(
                            "web_detail",
                            a.branch,
                            url,
                            "Trọ Hà Nội",
                            "detail",
                            verify_area=self.area or None,
                        )
                    )
        elif a.op == "web_detail":
            row = await pilot.read_discovered_room(
                reads,
                a.target,
                self.ceiling,
                **({"structured_only": True} if self.verified else {}),
            )
            if row:
                rows.append(
                    row.model_copy(update={"discovered_via": "SearXNG"}) if self.federated else row
                )
        elif a.op == "feed":
            ids, more = await feed_page(reads, self.area, int(a.target))
            count = len(ids)
            new.extend(
                Action("feed_detail", a.branch, key, a.source, "detail", unit_inventory=True)
                for key in ids
            )
            if more:
                new.append(
                    Action("feed", a.branch, str(int(a.target) + 1), a.source, unit_inventory=True)
                )
        elif a.op == "feed_detail":
            units = await feed_units(reads, a.target)
            rows = [row for row in units if self.ceiling is None or row.rent_vnd <= self.ceiling]
        if any(row.disputed_monthly_vnd for row in rows):
            issues.add("PRICE_CONFLICT")
        return {
            "issues": sorted(issues),
            "actions": [asdict(item) for item in new],
            "rows": [r.model_dump(mode="json") for r in rows],
            "remove": remove,
            "pages": pages,
            "count": count,
            "locator": locator,
            "coverage_issue": coverage_issue,
            **({"publisher_page": pagination} if a.op == "eno" else {}),
        }

    def checkpoint_observation(self, key, outcome):
        # Never persist raw ad bodies. A pending observation authorizes only a
        # fresh, budgeted read through the original publisher adapter on resume.
        if self.evidence_queue:
            pending = [
                row.key
                for raw in outcome["rows"]
                if (row := Lead.model_validate(raw)).key in self.evidence_queue.pending
            ]
            if pending:
                outcome = dict(outcome, pending=pending)
                self.unfinished[key] = outcome
        self.hooks.checkpoint(key, outcome)

    async def verify_pending(self, *, opportunistic):
        if not self.evidence_queue or not self.evidence_queue.pending:
            return False
        if not await self.evidence_queue.resolve(self, self.model, opportunistic=opportunistic):
            return False
        for key, outcome in list(self.unfinished.items()):
            retained = []
            pending = set(outcome["pending"])
            for raw in outcome["rows"]:
                original = Lead.model_validate(raw)
                if original.key not in pending:
                    retained.append(raw)
                else:
                    retained.extend(
                        r.model_dump(mode="json")
                        for r in self.rows.values()
                        if r.url == original.url
                    )
            updated = dict(
                outcome,
                rows=retained,
                pending=sorted(pending.intersection(self.evidence_queue.pending)),
                decisions={k: self.model.outcomes[k] for k in pending if k in self.model.outcomes},
            )
            self.hooks.checkpoint(key, updated)
            if updated["pending"]:
                self.unfinished[key] = updated
            else:
                self.unfinished.pop(key)
        return True

    async def run(self, reads, on_source):
        if self.normalized:
            self.evidence_queue = EvidenceQueue()
            if self.hooks:
                self.model.events, self.model.receipts = self.hooks.previous_model_work()
        self.seed()
        while a := self.choose(reads.remaining):
            if a.op == "eno_detail":
                card = self.rows[a.target]
                if self.publications.disputed(card.publication_id, card.url):
                    continue
            reads.branch = a.branch
            before = len(reads.actions)
            key = a.checkpoint_key()
            cached = self.hooks.cached(key) if self.hooks else None
            try:
                reread = cached and cached.get("pending")
                outcome = cached if cached and not reread else await self.execute(a, reads)
                if self.model:
                    self.model.outcomes.update(outcome.get("decisions", {}))
                failures = [
                    entry["status"]
                    for entry in reads.actions[before:]
                    if not isinstance(entry["status"], int) or entry["status"] >= 400
                ]
                status = outcome["locator"]["status"] if outcome.get("locator") else "OK"
                if outcome.get("issues") or outcome.get("coverage_issue") == "INVALID_CARD":
                    status = "PARTIAL"
                if page := outcome.get("publisher_page"):
                    self.publications.observe(page.get("observations", []))
                    if self.publications.conflicts or page.get("invalid_card"):
                        status = "PARTIAL"
                if failures and not (a.kind == "detail" and all(x in (404, 410) for x in failures)):
                    status = "RATE_LIMITED" if 429 in failures else "UNAVAILABLE"
                    # Batch adapters can return valid observations even if some
                    # sibling details failed. Keep the failures in the read log.
                    if outcome["count"] and len(failures) < len(reads.actions) - before:
                        status = "PARTIAL"
                if self.hooks and (not cached or reread) and status == "OK":
                    self.checkpoint_observation(key, outcome)
                for spec in outcome["actions"]:
                    queued = Action(**spec)
                    if self.enqueue(queued) and queued.verify_area and queued.op == "portal_detail":
                        self.unscoped_cards.add(queued.target)
                for raw in outcome["rows"]:
                    row = Lead.model_validate(raw)
                    if (
                        a.op == "hausto" or (self.city and a.op == "eno")
                    ) and row.url not in self.rows:
                        self.unscoped_cards.add(row.url)
                    if a.op == "eno_detail":
                        self.unscoped_cards.discard(row.url)
                    if a.kind == "detail" and a.verify_area:
                        if not pilot.portal_area_evidenced(row, a.verify_area):
                            self.rows.pop(row.url, None)
                            continue
                        self.unscoped_cards.discard(row.url)
                    if row.key not in self.rows or a.kind == "detail":
                        self.rows[row.key] = row
                for url in outcome["remove"]:
                    self.rows.pop(url, None)
                self.pages.extend(outcome["pages"])
                if outcome["locator"]:
                    self.locators.append(outcome["locator"])
                self.coverage_issue = outcome.get("coverage_issue") or self.coverage_issue
                count = outcome["count"]
            except (ValueError, KeyError, TypeError):
                status, count = "PARSE_ERROR", 0
            except httpx.HTTPError as error:
                status = (
                    "RATE_LIMITED"
                    if isinstance(error, httpx.HTTPStatusError)
                    and error.response.status_code == 429
                    else "UNAVAILABLE"
                )
                count = 0
            if a.op == "resolve":
                self.city = outcome.get("city") if status == "OK" else None
                self.locality = "" if self.city else self.area
                self.seed_sources()
            if a.op not in {"region", "web", "directory", "resolve"}:
                totals = self.totals[a.source]
                if status in {"OK", "PARTIAL"}:
                    totals["ok"] += 1
                    totals["cards"] += count
                if status != "OK":
                    totals["error"] += 1
                    totals["last_error"] = status
            report, rooms, claims = self.snapshot()
            gained, resolved = self.update_credit(a.branch, rooms, claims)
            stats = self.stats[a.branch]
            stats.update(turns=1, cost=max(1, len(reads.actions) - before))
            stats[a.kind] += 1
            stats["last"] = len(self.steps) + 1
            self.steps.append(
                {
                    "branch": a.branch,
                    "source": a.source,
                    "operation": a.op,
                    "scope": a.target,
                    **({"offset": a.offset} if a.offset else {}),
                    **({"preferred_type": a.preferred_type} if a.preferred_type else {}),
                    "status": status,
                    **(
                        {"issues": outcome["issues"]}
                        if status == "PARTIAL" and outcome.get("issues")
                        else {}
                    ),
                    "wire_attempts": len(reads.actions) - before,
                    "new_qualified_rooms": gained,
                    "resolved_hard": resolved,
                    "replay": bool(cached),
                }
            )
            if on_source and a.op in {"page", "eno", "feed", "helprent", "local_catalog", "hausto"}:
                for source in report["sources"]:
                    if source["name"] == a.source:
                        on_source(source)
            if self.hooks:
                self.hooks.partial(report)
            if (
                self.adaptive
                and not reads.remaining["detail"]
                and await self.verify_pending(opportunistic=True)
            ):
                report, rooms, claims = self.snapshot()
                gained, resolved = self.update_credit(a.branch, rooms, claims)
                self.steps[-1]["new_qualified_rooms"] += gained
                self.steps[-1]["resolved_hard"] += resolved
                if self.hooks:
                    self.hooks.partial(report)
            await self.replan(report, reads.remaining)
        if await self.verify_pending(opportunistic=False) and self.hooks:
            self.hooks.partial(self.snapshot()[0])
        report, _, _ = self.snapshot()
        stop = self.coverage_issue or (
            "BUDGET_EXHAUSTED" if any(self.queue.values()) else "NO_MORE_ACTIONS"
        )
        incomplete = stop != "NO_MORE_ACTIONS" or any(
            s["status"] not in {"OK", "EMPTY"} for s in report["sources"]
        )
        return dict(
            report,
            stop_reason=stop,
            incomplete=incomplete,
            activity=activity(reads.actions),
            publisher_actions=reads.actions,
            scheduler={"engine": self.engine, "steps": self.steps, "stop_reason": stop},
            **({"model_actions": self.model.events} if self.model else {}),
        )


async def scheduled_search(ceiling, area, document, on_source, engine, hooks, ablate):
    if engine not in ENGINES or ablate not in {
        None,
        "identity",
        "geo",
        "schedule",
    }:
        raise ValueError("Unsupported research configuration")
    search = Search(ceiling, area, document, engine, hooks, ablate)
    async with httpx.AsyncClient(timeout=6) as client:
        return await search.run(
            PublisherReads(
                client,
                discovery_budget=LIMITS["discovery"],
                detail_budget=LIMITS["detail"],
                hooks=hooks,
            ),
            on_source,
        )
