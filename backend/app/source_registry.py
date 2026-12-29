"""Extensible Plugin Registry for rental listing sources (F02 Live Search & F05 Catalog Sync).

Replaces hardcoded source branching in `research_scheduler.py` and `research_intelligence.py`
with declarative `SourceAdapter` registrations. Adding a new rental source only requires
registering an adapter on `SourceRegistry` — zero edits to scheduler or catalog core logic.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import ClassVar, Literal

from . import research_cantho_land as cantho_land
from . import research_hausto as hausto
from . import research_helprent as helprent
from . import research_pilot as pilot
from .publisher_locality import region_key
from .research_actions import Action
from .research_discovery import search_phrases
from .research_eno import native_category
from .research_unit_feed import feed_settings

SeedPhase = Literal["regional", "national", "inbound"]


@dataclass(frozen=True)
class SourceContext:
    """Normalized read-only context passed to every registered source adapter during seeding."""

    area: str
    locality: str
    city: str
    possible_regions: frozenset[str]
    document: dict
    federated: bool
    evidence: bool
    resolve_anchor: bool
    web_endpoint: str | None
    engines: tuple[str, ...]
    ablate: str | None

    @property
    def query(self) -> str:
        return self.locality or self.city or self.area

    @property
    def portal_covered(self) -> bool:
        return bool(
            self.area
            and (
                (not self.city and not self.evidence)
                or pilot.PORTAL_REGION in self.possible_regions
                or region_key(self.city) == region_key(pilot.PORTAL_REGION)
            )
        )


@dataclass(frozen=True)
class SeedResult:
    """Actions yielded by an adapter plus optional coverage hints."""

    actions: tuple[Action, ...] = ()
    coverage_issue: str | None = None


@dataclass(frozen=True)
class SourceAdapter:
    """Declarative descriptor & action factory for a rental listing source."""

    id: str
    display_name: str
    phase: SeedPhase
    build_seed: Callable[[SourceContext], SeedResult]
    supports_local_rent_audit: bool = False
    supports_catalog_sync: bool = False
    requires_resolved_city: bool = False
    default_regions: tuple[str, ...] = ()
    description: str = ""
    aliases: tuple[str, ...] = field(default_factory=tuple)

    def matches_source_name(self, source_name: str) -> bool:
        return source_name == self.display_name or source_name in self.aliases

    def capability_dict(self) -> dict:
        return {
            "id": self.id,
            "display_name": self.display_name,
            "phase": self.phase,
            "supports_local_rent_audit": self.supports_local_rent_audit,
            "supports_catalog_sync": self.supports_catalog_sync,
            "default_regions": list(self.default_regions),
            "description": self.description,
        }


class SourceRegistry:
    """Ordered registry of `SourceAdapter` plugins shared by F02 search and F05 catalog."""

    _PHASE_ORDER: ClassVar[dict[SeedPhase, int]] = {"regional": 0, "national": 1, "inbound": 2}

    def __init__(self, adapters: list[SourceAdapter] | None = None):
        self._adapters: list[SourceAdapter] = list(adapters or [])

    def register(self, adapter: SourceAdapter) -> None:
        self._adapters = [existing for existing in self._adapters if existing.id != adapter.id]
        self._adapters.append(adapter)

    def all_adapters(self) -> tuple[SourceAdapter, ...]:
        return tuple(self._adapters)

    def catalog_adapters(self) -> tuple[SourceAdapter, ...]:
        return tuple(a for a in self._adapters if a.supports_catalog_sync)

    def supports_local_rent_audit(self, source_name: str) -> bool:
        return any(
            a.supports_local_rent_audit and a.matches_source_name(source_name)
            for a in self._adapters
        )

    def list_capabilities(self) -> list[dict]:
        seen: set[str] = set()
        capabilities: list[dict] = []
        for adapter in self._adapters:
            if adapter.display_name in seen:
                continue
            seen.add(adapter.display_name)
            capabilities.append(adapter.capability_dict())
        return capabilities

    def seed_actions(self, ctx: SourceContext) -> tuple[list[Action], str | None]:
        """Collect initial actions across all registered adapters in deterministic phase order."""
        actions: list[Action] = []
        coverage_issue: str | None = None
        unresolved_anchor = ctx.resolve_anchor and not ctx.city and not ctx.evidence
        ordered = sorted(self._adapters, key=lambda a: self._PHASE_ORDER[a.phase])
        for adapter in ordered:
            if adapter.requires_resolved_city and unresolved_anchor:
                continue
            result = adapter.build_seed(ctx)
            if result.coverage_issue and coverage_issue is None:
                coverage_issue = result.coverage_issue
            actions.extend(result.actions)
        return actions, coverage_issue


def _seed_trohanoi_regional(ctx: SourceContext) -> SeedResult:
    portal = "Trọ Hà Nội"
    if not ctx.portal_covered:
        return SeedResult()
    items: list[Action] = []
    if ctx.locality:
        items.append(Action("directory", "area", ctx.locality, portal))
    else:
        items.append(Action("page", "wide", pilot.PORTAL + "/ha-noi", portal))
    if ctx.web_endpoint and not ctx.federated:
        items.append(Action("web", "web", ctx.query, "SearXNG · Mwmbl"))
    return SeedResult(tuple(items))


def _seed_trohanoi_inbound(ctx: SourceContext) -> SeedResult:
    if (
        ctx.portal_covered
        and ctx.ablate != "geo"
        and ctx.document["items"].get("location.anchor", {}).get("state") == "KNOWN"
    ):
        return SeedResult((Action("region", "inbound", ctx.area, "Trọ Hà Nội"),))
    return SeedResult()


def _seed_hausto(ctx: SourceContext) -> SeedResult:
    if ctx.federated and (city_code := hausto.CITIES.get(region_key(ctx.city))):
        return SeedResult((Action("hausto", "hausto", city_code, hausto.SOURCE),))
    return SeedResult()


def _seed_searxng_federated(ctx: SourceContext) -> SeedResult:
    if ctx.federated and ctx.area and ctx.web_endpoint and ctx.engines:
        return SeedResult(
            tuple(
                Action("web", "web", phrase, "SearXNG")
                for phrase in search_phrases(ctx.area, ctx.document)
            )
        )
    return SeedResult()


def _seed_helprent(ctx: SourceContext) -> SeedResult:
    if helprent.covers_city(ctx.city):
        return SeedResult((Action("helprent", "helprent", ctx.city, helprent.SOURCE),))
    return SeedResult()


def _seed_cantho_land(ctx: SourceContext) -> SeedResult:
    if os.getenv("F02_CANTHOLAND_LOCAL_REFERENCES") == "1" and region_key(ctx.city) == region_key(
        cantho_land.CITY
    ):
        return SeedResult((Action("local_catalog", "local_catalog", ctx.city, cantho_land.SOURCE),))
    return SeedResult()


def _seed_eno(ctx: SourceContext) -> SeedResult:
    items: list[Action] = []
    coverage_issue: str | None = None
    if ctx.evidence and ctx.area and not ctx.city:
        coverage_issue = "UNRESOLVED_REGION"
        items.append(Action("eno", "text", ctx.area, "eno.vn", text_search=True))
    item = ctx.document["items"].get("property_type", {})
    order = item.get("option_order") if item.get("state") == "KNOWN" else None
    if order and native_category(order[:1]):
        items.append(Action("eno", "eno", ctx.query, "eno.vn", preferred_type=order[0]))
    if not ctx.evidence or ctx.city or not ctx.area:
        items.append(Action("eno", "eno", ctx.query, "eno.vn"))
    if ctx.federated and ctx.locality and ctx.city:
        items.append(Action("eno", "text", ctx.locality, "eno.vn", text_search=True))
    return SeedResult(tuple(items), coverage_issue=coverage_issue)


def _seed_giaytonha(_ctx: SourceContext) -> SeedResult:
    if feed_settings():
        return SeedResult((Action("feed", "inventory", "1", "GiayToNha", unit_inventory=True),))
    return SeedResult()


def build_default_registry() -> SourceRegistry:
    """Create the default registry containing all built-in verified source adapters."""
    return SourceRegistry(
        [
            SourceAdapter(
                id="trohanoi",
                display_name="Trọ Hà Nội",
                phase="regional",
                build_seed=_seed_trohanoi_regional,
                supports_local_rent_audit=True,
                supports_catalog_sync=True,
                default_regions=(pilot.PORTAL_REGION,),
                description="Danh bạ phòng trọ công khai khu vực Hà Nội.",
            ),
            SourceAdapter(
                id="hausto",
                display_name=hausto.SOURCE,
                phase="regional",
                build_seed=_seed_hausto,
                supports_catalog_sync=True,
                default_regions=("Hà Nội", "TP. Hồ Chí Minh", "Đà Nẵng"),
                description="Nguồn niêm yết phòng và căn hộ đa tỉnh thành.",
            ),
            SourceAdapter(
                id="searxng",
                display_name="SearXNG",
                phase="regional",
                build_seed=_seed_searxng_federated,
                aliases=("SearXNG · Mwmbl",),
                description="Chỉ mục tìm kiếm mở rộng khi bật SearXNG cục bộ.",
            ),
            SourceAdapter(
                id="helprent",
                display_name=helprent.SOURCE,
                phase="regional",
                build_seed=_seed_helprent,
                supports_catalog_sync=True,
                description="Nguồn tin thuê nhà có cấu trúc theo thành phố.",
            ),
            SourceAdapter(
                id="cantho_land",
                display_name=cantho_land.SOURCE,
                phase="regional",
                build_seed=_seed_cantho_land,
                default_regions=(cantho_land.CITY,),
                description="Nguồn tham chiếu khu vực Cần Thơ (tùy chọn).",
            ),
            SourceAdapter(
                id="eno",
                display_name="eno.vn",
                phase="national",
                build_seed=_seed_eno,
                supports_catalog_sync=True,
                requires_resolved_city=True,
                default_regions=("Hà Nội", "TP. Hồ Chí Minh", "Đà Nẵng"),
                description="Chỉ mục niêm yết toàn quốc hỗ trợ lọc theo loại nhà.",
            ),
            SourceAdapter(
                id="giaytonha",
                display_name="GiayToNha",
                phase="national",
                build_seed=_seed_giaytonha,
                supports_catalog_sync=True,
                requires_resolved_city=True,
                description="Kho phòng ủy quyền qua feed API chuẩn.",
            ),
            SourceAdapter(
                id="trohanoi_inbound",
                display_name="Trọ Hà Nội",
                phase="inbound",
                build_seed=_seed_trohanoi_inbound,
                supports_local_rent_audit=True,
                requires_resolved_city=True,
                default_regions=(pilot.PORTAL_REGION,),
                description="Mở rộng theo điểm mốc khu vực trên Trọ Hà Nội.",
            ),
        ]
    )


_DEFAULT_REGISTRY = build_default_registry()


def default_source_registry() -> SourceRegistry:
    return _DEFAULT_REGISTRY
