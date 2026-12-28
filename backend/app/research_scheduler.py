"""Research schedules operate on source pages and individual detail reads."""

import os
from collections import Counter, defaultdict, deque
from datetime import UTC, datetime

import httpx

from . import research_cantho_land as cantho_land
from . import research_hausto as hausto
from . import research_helprent as helprent
from . import research_pilot as pilot
from .domain import FIELD_POLICIES, open_conditions, pending_required_condition
from .listing_evidence import Lead, hard_floor_area, lead_order, requested_types, single_title_area
from .publisher_locality import area_key, parent_candidates, region_key, split_area
from .research_actions import Action, execute_action
from .research_discovery import search_phrases, web_engines
from .research_eno import PublicationIndex, native_category
from .research_identity import consolidate
from .research_intelligence import ResearchModel
from .research_offers import area_evidence, split_offers
from .research_plan import known_value
from .research_queue import EvidenceQueue, echoes_price, suspect_measurement
from .research_reads import PublisherReads
from .research_runtime import ENGINES, LIMITS, activity, configured_reader, decision_support
from .research_unit_feed import feed_settings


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
            parent_candidates(self.locality)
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
        self.required_fields = {
            field
            for field, item in document["items"].items()
            if item.get("strength") == "HARD" and item.get("state") == "KNOWN"
        }
        self.read_priorities = {}
        self.coverage_issue = None

    def enqueue(self, action):
        key = (
            action.op,
            action.target,
            action.preferred_type,
            action.offset,
            action.text_search,
            # Exploratory discovery sends different filters. A detail URL
            # identifies the same page regardless of how it was discovered.
            action.kind == "discovery" and action.exploratory,
        )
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
        explore = decision_support()

        def overage(action):
            if not explore or not self.ceiling or action.kind != "detail":
                return 0
            row = self.rows.get(action.target)
            return max(0, row.rent_vnd - self.ceiling) if row and not row.range_card else 0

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
            over = overage(action)
            return (
                action.exploratory or bool(over),
                over,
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

        # Backup candidates may use spare reads, never reserve capacity
        # that could still be spent paging through in-budget inventory.
        pending_details = sum(
            a.kind == "detail" and not a.exploratory and not overage(a)
            for queue in self.queue.values()
            for a in queue
        )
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

    def rank_pending_reads(self, assessed, top, minimum, priorities, *, queued=None):
        """Estimate the best achievable rank from a detail read, without publishing assumptions."""
        if queued is None:
            queued = {
                a.target for queue in self.queue.values() for a in queue if a.kind == "detail"
            }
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
            # A missing detail may be verified. A conflict between published
            # values cannot be cleared merely by projecting an optimistic price.
            if self.evidence and set(row.conflicting_fields).intersection(self.required_fields):
                impact = (2, missing_hard)
            for target in targets:
                result[target] = impact
        return result

    def verification_impact(self, urls):
        """Use the same counterfactual as detail scheduling, without publishing it."""
        inventory = self._assess_inventory()
        minimum = hard_floor_area(self.document)
        priorities = known_value(self.document["items"], "priorities")
        top, _ = self._visible_shortlist(inventory, minimum, priorities)
        return self.rank_pending_reads(inventory, top, minimum, priorities, queued=urls)

    def _ambiguous_region(self, assessed: Lead) -> bool:
        return (
            self.normalized
            and configured_reader().compact
            and len(self.possible_regions) > 1
            and not self.flexible_area
            and any(
                f.field in {"location.area", "query.area"} and f.status == "UNKNOWN"
                for f in assessed.criteria_findings
            )
        )

    def _assess_inventory(self) -> list[Lead]:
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
        return [
            r.model_copy(
                update={"review_reason": "AMBIGUOUS_REGION", "match_group": "NEEDS_VERIFICATION"}
            )
            if r.match_group != "EXCLUDED" and not r.review_reason and self._ambiguous_region(r)
            else r
            for r in assessed
        ]

    def _review_only(self, assessed: list[Lead]) -> list[Lead]:
        """Keep provisional results outside the shortlist, preserving tie order."""
        over_budget: list[Lead] = []
        pending: list[Lead] = []
        area_conflicts: list[Lead] = []
        for row in assessed:
            if row.match_group == "EXCLUDED":
                continue
            if (
                self.verified
                and self.ceiling is not None
                and row.evidence != "MONTHLY_MENTION"
                and row.rent_vnd > self.ceiling
            ):
                bucket = over_budget
            elif self.evidence and (
                row.review_reason
                or (self.normalized and row.unit_scope_pending and not row.scope_excerpt)
                or (self.evidence_queue and row.key in self.evidence_queue.pending)
            ):
                bucket = pending
            elif (
                self.verified
                and self.area
                and not self.flexible_area
                and "location.area" in row.conflicting_fields
            ):
                bucket = area_conflicts
            else:
                continue
            if self.normalized and row.unit_scope_pending and not row.review_reason:
                row = row.model_copy(update={"review_reason": "UNVERIFIED"})
            bucket.append(row)
        return over_budget + pending + area_conflicts

    def _visible_shortlist(self, assessed, minimum, priorities):
        review_only = self._review_only(assessed)
        held = {r.key for r in review_only}
        top, uncertain = pilot.shortlists(
            [r for r in assessed if r.key not in held],
            citywide=not self.area,
            anchor_city=self.city if self.resolve_anchor and self.verified else None,
            min_m2=minimum,
            priorities=priorities,
        )
        return top, (uncertain + sorted(review_only, key=lead_order))[:5]

    def _shortlist(self, assessed: list[Lead], minimum):
        priorities = known_value(self.document["items"], "priorities")
        top, uncertain = self._visible_shortlist(assessed, minimum, priorities)
        if self.adaptive:
            pending = []
            if self.verified:
                cards = [r for r in self.rows.values() if not r.observed_at]
                pending = pilot.assess_leads(cards, self.document, self.area)
            self.read_priorities = self.rank_pending_reads(
                assessed + pending,
                top,
                minimum,
                priorities,
            )
        return top, uncertain

    @staticmethod
    def _evidence_credit(assessed, conditions):
        hard_rooms, claims = set(), set()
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
                and row.match_group == "MATCHES_LISTING"
                and hard
                and not needs_verification
                and all(f.status == "PASS" for f in hard)
            ):
                hard_rooms.add(identity)
        return hard_rooms, claims

    def _source_status(self):
        sources = []
        for name, counts in self.totals.items():
            status = "OK" if counts["ok"] else "UNAVAILABLE"
            if counts["error"]:
                status = "PARTIAL" if counts["ok"] else counts["last_error"]
            sources.append(
                {"name": name, "status": status, "read": counts["cards"] if counts["ok"] else None}
            )
        sources.extend(self.locators)
        return sources

    def source_audit(self, assessed, top):
        """Count assessed offers after identity consolidation by their primary publisher."""

        def empty_counts():
            return {
                "cards_seen": 0,
                "observations": 0,
                "assessed": 0,
                "excluded": 0,
                "matched": 0,
                "ambiguous_region": 0,
                "outside_top": 0,
                "missing_by_field": Counter(),
            }

        sources = defaultdict(empty_counts)
        for name, totals in self.totals.items():
            sources[name]["cards_seen"] = totals["cards"]
        for observation in self.rows.values():
            sources[observation.source]["observations"] += 1
        visible = {row.key for row in top}
        for row in assessed:
            counts = sources[row.source]
            counts["assessed"] += 1
            if row.match_group == "EXCLUDED":
                counts["excluded"] += 1
                continue
            counts["matched"] += int(row.match_group == "MATCHES_LISTING")
            counts["ambiguous_region"] += int(self._ambiguous_region(row))
            counts["outside_top"] += int(row.key not in visible)
            counts["missing_by_field"].update(
                f.field
                for f in row.criteria_findings
                if f.strength == "HARD" and f.status in {"UNKNOWN", "CONFLICT"}
            )
        return dict(sources)

    def snapshot(self):
        assessed = self._assess_inventory()
        minimum = hard_floor_area(self.document)
        top, uncertain = self._shortlist(assessed, minimum)
        conditions = open_conditions(self.document)
        hard_rooms, claims = self._evidence_credit(assessed, conditions)
        identified = len({r.physical_unit.key for r in top if r.physical_unit})
        report = {
            "schema_version": 2,
            "summary": {
                "assessed": sum(r.observed_at is not None for r in assessed),
                "matched": sum(r.match_group == "MATCHES_LISTING" for r in top),
                "published_vacant": sum(r.availability == "PUBLISHED_VACANT" for r in top),
                "identified_units": identified,
            },
            "area": self.area,
            "max_rent_vnd": self.ceiling,
            "min_floor_area_m2": minimum,
            "leads": top,
            "uncertain": uncertain,
            "sources": self._source_status(),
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
                "region_options": sorted(self.possible_regions)
                if len(self.possible_regions) > 1
                else [],
                "by_source": self.source_audit(assessed, top),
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
                "top_identified": identified,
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
                if assessed.match_group == "EXCLUDED":
                    self.model.outcomes[row.key] = "NO_PRICE_DECISION"
                    return [row]
                # The price reader cannot establish which region the renter meant.
                # Keep the source observation neutral for later profile reassessment.
                if self._ambiguous_region(assessed):
                    self.model.outcomes[row.key] = "AMBIGUOUS_REGION"
                    return [row]
                if row.floor_area_m2 is None and suspect_measurement(
                    row, body, hard_floor_area(self.document)
                ):
                    self.model.outcomes[row.key] = "AREA_REVIEW"
                    return [row.model_copy(update={"review_reason": "AREA"})]
                # A typed publication can have no narrative beyond its own price.
                # Keep it provisional. Never treat a failed text read as this case.
                if (
                    row.property_type_locator
                    and row.published_property_type
                    and row.published_monthly_vnd == row.rent_vnd
                    and not row.conflicting_fields
                    and (not body.strip() or echoes_price(row, body))
                ):
                    self.model.outcomes[row.key] = "STRUCTURED_ONLY"
                    return [row]
                if self.evidence_queue is not None:
                    queued = self.evidence_queue.offer(row, body, detail_title)
                    self.model.outcomes[row.key] = "PENDING" if queued else "INELIGIBLE"
                    if not queued and row.evidence == "UNCERTAIN_DETAIL":
                        row = row.model_copy(
                            update={"review_reason": "UNVERIFIED", "unit_scope_pending": True}
                        )
                    return [row]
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

    async def execute(self, a: Action, reads: PublisherReads):
        return await execute_action(self, a, reads)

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

    def _evaluate_action_status(self, action, outcome: dict, reads, before: int) -> str:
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
        if failures and not (action.kind == "detail" and all(x in (404, 410) for x in failures)):
            status = "RATE_LIMITED" if 429 in failures else "UNAVAILABLE"
            # Batch adapters can return valid observations even if some
            # sibling details failed. Keep the failures in the read log.
            if outcome["count"] and len(failures) < len(reads.actions) - before:
                status = "PARTIAL"
        return status

    def _merge_action_outcome(self, action, outcome: dict) -> None:
        for spec in outcome["actions"]:
            queued = Action(**spec)
            if self.enqueue(queued) and queued.verify_area and queued.op == "portal_detail":
                self.unscoped_cards.add(queued.target)
        for raw in outcome["rows"]:
            row = Lead.model_validate(raw)
            if (action.op == "hausto" or (self.city and action.op == "eno")) and (
                row.url not in self.rows
            ):
                self.unscoped_cards.add(row.url)
            if action.op == "eno_detail":
                self.unscoped_cards.discard(row.url)
            if action.kind == "detail" and action.verify_area:
                if not pilot.portal_area_evidenced(row, action.verify_area):
                    self.rows.pop(row.url, None)
                    continue
                self.unscoped_cards.discard(row.url)
            if row.key not in self.rows or action.kind == "detail":
                self.rows[row.key] = row
        for url in outcome["remove"]:
            self.rows.pop(url, None)
        self.pages.extend(outcome["pages"])
        if outcome["locator"]:
            self.locators.append(outcome["locator"])
        self.coverage_issue = outcome.get("coverage_issue") or self.coverage_issue

    async def _execute_step(self, action, reads, before: int, key: str, cached):
        outcome = {}
        try:
            reread = cached and cached.get("pending")
            outcome = cached if cached and not reread else await self.execute(action, reads)
            if self.model:
                self.model.outcomes.update(outcome.get("decisions", {}))
            status = self._evaluate_action_status(action, outcome, reads, before)
            if self.hooks and (not cached or reread) and status == "OK":
                self.checkpoint_observation(key, outcome)
            self._merge_action_outcome(action, outcome)
            return outcome, status, outcome["count"]
        except (ValueError, KeyError, TypeError):
            return outcome, "PARSE_ERROR", 0
        except httpx.HTTPError as error:
            status = (
                "RATE_LIMITED"
                if isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 429
                else "UNAVAILABLE"
            )
            return outcome, status, 0

    def _record_step(self, action, outcome, status, count, reads, before, cached, on_source):
        if action.op == "resolve":
            self.city = outcome.get("city") if status == "OK" else None
            self.locality = "" if self.city else self.area
            self.seed_sources()
        if action.op not in {"region", "web", "directory", "resolve"}:
            totals = self.totals[action.source]
            if status in {"OK", "PARTIAL"}:
                totals["ok"] += 1
                totals["cards"] += count
            if status != "OK":
                totals["error"] += 1
                totals["last_error"] = status
        report, rooms, claims = self.snapshot()
        gained, resolved = self.update_credit(action.branch, rooms, claims)
        stats = self.stats[action.branch]
        stats.update(turns=1, cost=max(1, len(reads.actions) - before))
        stats[action.kind] += 1
        stats["last"] = len(self.steps) + 1
        self.steps.append(
            {
                "branch": action.branch,
                "source": action.source,
                "operation": action.op,
                "scope": action.target,
                **({"offset": action.offset} if action.offset else {}),
                **({"preferred_type": action.preferred_type} if action.preferred_type else {}),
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
        if on_source and action.op in {
            "page",
            "eno",
            "feed",
            "helprent",
            "local_catalog",
            "hausto",
        }:
            for source in report["sources"]:
                if source["name"] == action.source:
                    on_source(source)
        if self.hooks:
            self.hooks.partial(report)
        return report

    async def _finalize_report(self, reads):
        if await self.verify_pending(opportunistic=False) and self.hooks:
            self.hooks.partial(self.snapshot()[0])
        report, _, _ = self.snapshot()
        stop = self.coverage_issue or (
            "BUDGET_EXHAUSTED" if any(self.queue.values()) else "NO_MORE_ACTIONS"
        )
        incomplete = stop != "NO_MORE_ACTIONS" or any(
            s["status"] not in {"OK", "EMPTY"} for s in report["sources"]
        )
        if decision_support():
            from .research_matrix import enrich_commutes, matrix_endpoint
            from .research_options import diagnose

            inventory = self._assess_inventory()
            report["decision"] = diagnose(
                inventory,
                dict(report, incomplete=incomplete, stop_reason=stop),
                self.document,
                self.area,
                self.model.events if self.model else [],
            )
            report["decision"]["matrix_enabled"] = bool(matrix_endpoint())
            await enrich_commutes(reads, self.document, report)
        return dict(
            report,
            stop_reason=stop,
            incomplete=incomplete,
            activity=activity(reads.actions),
            publisher_actions=reads.actions,
            scheduler={"engine": self.engine, "steps": self.steps, "stop_reason": stop},
            **({"model_actions": self.model.events} if self.model else {}),
        )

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
            outcome, status, count = await self._execute_step(a, reads, before, key, cached)
            report = self._record_step(a, outcome, status, count, reads, before, cached, on_source)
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
        return await self._finalize_report(reads)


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
