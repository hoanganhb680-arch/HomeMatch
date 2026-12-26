"""Source operations. Only the scheduler admits work and applies returned checkpoints."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field, replace
from typing import TYPE_CHECKING

from bs4 import BeautifulSoup

from . import research_cantho_land as cantho_land
from . import research_hausto as hausto
from . import research_helprent as helprent
from . import research_pilot as pilot
from .listing_evidence import Lead, lead_order, requested_types
from .publisher_locality import region_key
from .research_eno import eno_detail, read_eno
from .research_reads import PublisherReads
from .research_region import discovery_areas
from .research_runtime import decision_support
from .research_unit_feed import feed_page, feed_units
from .research_web import discover_web

if TYPE_CHECKING:
    from .research_scheduler import Search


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
    exploratory: bool = False

    def checkpoint_key(self):
        # Scheduling hints do not change the external read or its recovery key.
        identity = asdict(self)
        identity.pop("unit_inventory")
        if not self.exploratory:
            identity.pop("exploratory")
        if not self.offset:
            identity.pop("offset")
        if not self.text_search:
            identity.pop("text_search")
        if self.preferred_type is None:
            identity.pop("preferred_type")
        if self.verify_area is None:
            identity.pop("verify_area")
        return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


@dataclass
class _Result:
    actions: list[Action] = field(default_factory=list)
    rows: list[Lead] = field(default_factory=list)
    remove: list[str] = field(default_factory=list)
    pages: list[str] = field(default_factory=list)
    issues: set[str] = field(default_factory=set)
    count: int = 0
    locator: dict | None = None
    coverage_issue: str | None = None
    pagination: dict = field(default_factory=dict)

    def checkpoint(self, op: str) -> dict:
        if any(row.disputed_monthly_vnd for row in self.rows):
            self.issues.add("PRICE_CONFLICT")
        return {
            "issues": sorted(self.issues),
            "actions": [asdict(item) for item in self.actions],
            "rows": [row.model_dump(mode="json") for row in self.rows],
            "remove": self.remove,
            "pages": self.pages,
            "count": self.count,
            "locator": self.locator,
            "coverage_issue": self.coverage_issue,
            **({"publisher_page": self.pagination} if op == "eno" else {}),
        }


async def _hausto(search: Search, action: Action, reads: PublisherReads, result: _Result):
    result.count, result.rows, more, invalid = await hausto.search(
        reads, action.target, action.offset, search.ceiling
    )
    result.actions.extend(
        Action(
            "hausto_detail", action.branch, r.url, action.source, "detail", verify_area=search.area
        )
        for r in sorted(result.rows, key=lead_order)
        if not search.area or pilot.portal_area_evidenced(r, search.area)
    )
    if more:
        result.actions.append(replace(action, offset=action.offset + result.count))
    if invalid:
        result.coverage_issue = "INVALID_CARD"


async def _hausto_detail(search: Search, action: Action, reads: PublisherReads, result: _Result):
    row = await hausto.detail(reads, action.target, search.rows.get(action.target), search.ceiling)
    if row:
        result.rows.append(row)
    else:
        result.remove.append(action.target)


async def _helprent(search: Search, action: Action, reads: PublisherReads, result: _Result):
    result.count, result.rows = await helprent.read_helprent(
        reads,
        search.ceiling,
        search.document,
        **({"structured_only": True} if search.verified else {}),
        issues=result.issues,
        **(
            {
                "district": None if search.flexible_area else search.locality,
                "reader": search.read_document,
            }
            if search.normalized
            else {}
        ),
    )


async def _local_catalog(search: Search, action: Action, reads: PublisherReads, result: _Result):
    result.count, result.rows = await cantho_land.read_cantho_land(
        reads,
        search.ceiling,
        action.target,
        search.document,
        **({"structured_only": True} if search.verified else {}),
    )


async def _directory(search: Search, action: Action, reads: PublisherReads, result: _Result):
    directory_pages = [] if search.federated and action.branch == "area" else None
    url = await pilot.hanoi_page(reads, action.target, alternatives=directory_pages)
    if not action.branch.startswith("inbound-") or url.path != "/tim-phong":
        result.actions.append(Action("page", action.branch, str(url), action.source))
    if directory_pages:
        for path in directory_pages:
            result.actions.append(
                Action(
                    "page", "aliases", pilot.PORTAL + path, action.source, verify_area=search.area
                )
            )


async def _region(search: Search, action: Action, reads: PublisherReads, result: _Result):
    for locality in await discovery_areas(reads, search.document):
        result.actions.append(Action("directory", "inbound-" + locality, locality, action.source))


async def _page(search: Search, action: Action, reads: PublisherReads, result: _Result):
    response = await reads.get(action.target)
    response.raise_for_status()
    result.count, result.rows = pilot.campus_leads(
        response.text,
        None if (search.verified and not search.evidence) or decision_support() else search.ceiling,
        include_intervals=True,
        structured_only=search.verified,
    )
    needs_area_evidence = bool(action.verify_area) or response.url.path == "/tim-phong"
    result.pages.append(action.target)
    link = BeautifulSoup(response.text, "html.parser").select_one("a[rel~=next][href]")
    if link:
        url = response.url.join(link["href"])
        if url.host == "trohanoi.com" and url.scheme == "https" and url.path == response.url.path:
            result.actions.append(replace(action, target=str(url)))
    result.actions.extend(
        Action(
            "portal_detail",
            action.branch,
            row.url,
            action.source,
            "detail",
            verify_area=search.area if needs_area_evidence else None,
        )
        for row in sorted(result.rows, key=lead_order)
    )


async def _portal_detail(search: Search, action: Action, reads: PublisherReads, result: _Result):
    options = await pilot.read_portal_offers(
        reads,
        search.rows[action.target],
        **({"reader": search.read_document} if search.verified else {}),
    )
    if not options or options[0].offer_id:
        result.remove.append(action.target)
    result.rows.extend(
        option
        for option in options
        if decision_support()
        or search.ceiling is None
        or option.rent_vnd <= search.ceiling
        or (search.verified and option.evidence != "MONTHLY_MENTION")
    )


async def _eno(search: Search, action: Action, reads: PublisherReads, result: _Result):
    card_locations = {}
    result.count, result.rows = await read_eno(
        reads,
        None
        if action.exploratory or (search.verified and not search.normalized)
        else search.ceiling,
        action.target,
        detail_limit=0,
        structured_only=search.verified,
        card_locations=card_locations,
        offset=action.offset,
        text_search=action.text_search,
        pagination=result.pagination,
        scoped_city=None if search.flexible_area else search.city,
        hard_area=search.area
        if not action.exploratory
        and search.document["items"].get("location.area", {}).get("strength") == "HARD"
        else None,
        property_types=[]
        if action.exploratory
        else [action.preferred_type]
        if action.preferred_type
        else requested_types(search.document),
    )
    result.actions.extend(
        Action(
            "eno_detail",
            action.branch,
            row.url,
            action.source,
            "detail",
            card_locations.get(row.url),
            exploratory=action.exploratory,
        )
        for row in result.rows
        if row.publication_id
    )
    if action.exploratory:
        return
    if (
        decision_support()
        and search.normalized
        and not result.rows
        and not action.offset
        and search.city
        and not search.flexible_area
        and (search.ceiling or requested_types(search.document) or search.locality)
    ):
        # One low-priority sample of the same parent, never a new job or a new budget.
        result.actions.append(
            Action("eno", "alternatives", search.city, action.source, exploratory=True)
        )
    if (
        search.evidence
        and not result.rows
        and not action.text_search
        and action.target
        and search.city
    ):
        result.actions.append(replace(action, branch="text", text_search=True, offset=0))
    cursor = result.pagination.get("next_offset")
    if result.pagination.get("capped"):
        result.coverage_issue = "SOURCE_CAPPED"
    elif cursor is not None:
        if type(cursor) is not int or cursor <= action.offset:
            result.coverage_issue = "CURSOR_STALLED"
        else:
            result.actions.append(
                replace(
                    action,
                    offset=cursor,
                    text_search=result.pagination.get("text_search", action.text_search),
                )
            )


async def _eno_detail(search: Search, action: Action, reads: PublisherReads, result: _Result):
    lead = search.rows[action.target]
    documents = [] if search.verified else None
    row = await eno_detail(
        reads,
        lead,
        lead.publication_id,
        {lead.url: (lead, action.card_location)},
        documents=documents,
    )
    if row and (
        search.flexible_area
        or not search.city
        or region_key(row.published_region) == region_key(search.city)
    ):
        if documents:
            result.rows.extend(
                await search.read_document(
                    row,
                    documents[0],
                    detail_title=documents[1] if len(documents) > 1 else None,
                )
            )
            if not result.rows or result.rows[0].offer_id:
                result.remove.append(lead.url)
        else:
            result.rows.append(row)
    else:
        result.remove.append(lead.url)


async def _web(search: Search, action: Action, reads: PublisherReads, result: _Result):
    discovery = await discover_web(
        action.target
        if search.federated
        else " ".join(filter(None, ("cho thuê nhà", search.area))),
        search.web_endpoint,
        reader=reads,
        engines=search.engines,
        federated=search.federated,
    )
    result.locator = discovery.report
    for url in discovery.urls if search.federated else discovery.urls[:3]:
        if search.federated and url in search.rows:
            continue
        if hausto.property_url(url):
            result.actions.append(
                Action(
                    "hausto_detail",
                    action.branch,
                    url,
                    hausto.SOURCE,
                    "detail",
                    verify_area=search.area,
                )
            )
        elif not search.city or region_key(search.city) == region_key(pilot.PORTAL_REGION):
            result.actions.append(
                Action(
                    "web_detail",
                    action.branch,
                    url,
                    "Trọ Hà Nội",
                    "detail",
                    verify_area=search.area or None,
                )
            )


async def _web_detail(search: Search, action: Action, reads: PublisherReads, result: _Result):
    row = await pilot.read_discovered_room(
        reads,
        action.target,
        search.ceiling,
        **({"structured_only": True} if search.verified else {}),
    )
    if row:
        result.rows.append(
            row.model_copy(update={"discovered_via": "SearXNG"}) if search.federated else row
        )


async def _feed(search: Search, action: Action, reads: PublisherReads, result: _Result):
    ids, more = await feed_page(reads, search.area, int(action.target))
    result.count = len(ids)
    result.actions.extend(
        Action("feed_detail", action.branch, key, action.source, "detail", unit_inventory=True)
        for key in ids
    )
    if more:
        result.actions.append(
            Action(
                "feed",
                action.branch,
                str(int(action.target) + 1),
                action.source,
                unit_inventory=True,
            )
        )


async def _feed_detail(search: Search, action: Action, reads: PublisherReads, result: _Result):
    units = await feed_units(reads, action.target)
    result.rows = (
        units
        if decision_support()
        else [row for row in units if search.ceiling is None or row.rent_vnd <= search.ceiling]
    )


_OPERATIONS = {
    "hausto": _hausto,
    "hausto_detail": _hausto_detail,
    "helprent": _helprent,
    "local_catalog": _local_catalog,
    "directory": _directory,
    "region": _region,
    "page": _page,
    "portal_detail": _portal_detail,
    "eno": _eno,
    "eno_detail": _eno_detail,
    "web": _web,
    "web_detail": _web_detail,
    "feed": _feed,
    "feed_detail": _feed_detail,
}


async def execute_action(search: Search, action: Action, reads: PublisherReads) -> dict:
    if action.op == "resolve":
        city = await pilot.anchor_city(reads, action.target)
        return {
            "city": city,
            "actions": [],
            "rows": [],
            "remove": [],
            "pages": [],
            "count": 0,
            "locator": None,
        }
    result = _Result()
    handler = _OPERATIONS.get(action.op)
    if handler:
        await handler(search, action, reads, result)
    return result.checkpoint(action.op)
