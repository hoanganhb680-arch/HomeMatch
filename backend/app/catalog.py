"""F05 Scheduled Rental Catalog: deduplicated public inventory with live F01 matching.

Listings enter `catalog_listings` from two clean, non-hardcoded paths:
1. Scheduled / manual sync over registered `SourceRegistry` adapters (or fixture corpus in
   `MODEL_MODE=fixture` so local QA and E2E never scrape external portals).
2. Automatic harvesting from completed F02 research reports (`ingest_report`).

Every query runs `assess_leads()` live against the signed-in renter's F01 profile and exposes
dynamic facets derived straight from the active database rows.
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urldefrag, urlsplit
from uuid import UUID

from fastapi import Depends, FastAPI, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError

from .db import CatalogListing, SavedOffer, Search, lock_account, uid
from .listing_evidence import Lead, Point
from .preferences import PreferenceService
from .rate_limit import SlidingWindowRateLimiter
from .research_matching import assess_leads
from .research_pilot import discover
from .saved_offers import SavedOfferService
from .settings import Settings
from .source_registry import SourceRegistry, default_source_registry

logger = logging.getLogger("homematch.catalog")

CatalogSort = Literal["match", "price_asc", "price_desc", "area_desc", "newest"]

_GROUP_RANK = {
    "MATCHES_LISTING": 0,
    "SUGGESTION": 1,
    "NEEDS_VERIFICATION": 2,
    "EXCLUDED": 3,
    None: 4,
}


class CatalogError(Exception):
    def __init__(self, http_status: int, code: str, detail: str):
        super().__init__(detail)
        self.http_status = http_status
        self.code = code
        self.detail = detail


class CatalogSyncRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    regions: list[str] | None = Field(default=None, max_length=10)


def _canonical_url(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = urldefrag(raw.strip()).url
    parsed = urlsplit(cleaned)
    if parsed.scheme.casefold() not in {"http", "https"} or not parsed.netloc:
        return cleaned
    return f"{parsed.scheme.casefold()}://{parsed.netloc.casefold()}{parsed.path.rstrip('/')}"


def unit_fingerprint_for_lead(lead: Lead) -> str:
    """Deterministic cross-sync fingerprint preventing duplicate catalog rows."""
    canon_url = _canonical_url(lead.url) if lead.url else ""
    if canon_url:
        parsed = urlsplit(urldefrag(canon_url).url)
        normalized_url = f"{parsed.netloc.casefold()}{parsed.path.rstrip('/').casefold()}"
    else:
        normalized_url = ""
    basis = "|".join(
        [
            lead.source.strip().casefold(),
            (lead.offer_id or "").strip().casefold(),
            normalized_url or lead.title.strip().casefold(),
        ]
    )
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def _fixture_catalog_leads(registry: SourceRegistry) -> list[Lead]:
    """Deterministic multi-source fixture corpus used strictly when MODEL_MODE=fixture."""
    source_names = [a.display_name for a in registry.catalog_adapters()]
    src_a = source_names[0] if len(source_names) > 0 else "Trọ Hà Nội"
    src_b = source_names[1] if len(source_names) > 1 else "eno.vn"
    src_c = source_names[2] if len(source_names) > 2 else src_a
    now_iso = datetime.now(UTC).isoformat()
    return [
        Lead(
            offer_id="cat-hn-xuanla-1",
            url="https://trohanoi.com/ha-noi/tay-ho/phong-studio-ngo-12-xuan-la",
            title="Phòng studio ban công thoáng ngõ 12 Xuân La",
            source=src_a,
            price_quote="3,6 triệu/tháng",
            rent_vnd=3_600_000,
            published_monthly_vnd=3_600_000,
            room_fee_vnd=100_000,
            person_fee_vnd=150_000,
            evidence="MONTHLY_MENTION",
            street_address="Ngõ 12 Xuân La",
            published_ward="Xuân La",
            published_district="Tây Hồ",
            published_locality="Tây Hồ",
            published_region="Hà Nội",
            floor_area_m2=25.0,
            published_property_type="STUDIO",
            published_point=Point(lat=21.0644, lon=105.8058),
            availability="PUBLISHED_VACANT",
            observed_at=now_iso,
        ),
        Lead(
            offer_id="cat-hn-caugiay-2",
            url="https://eno.vn/ha-noi/cau-giay/phong-tro-khep-kin-tran-thai-tong",
            title="Phòng trọ khép kín full đồ Trần Thái Tông",
            source=src_b,
            price_quote="4,2 triệu/tháng",
            rent_vnd=4_200_000,
            published_monthly_vnd=4_200_000,
            room_fee_vnd=200_000,
            person_fee_vnd=0,
            evidence="MONTHLY_MENTION",
            street_address="88 Trần Thái Tông",
            published_ward="Dịch Vọng Hậu",
            published_district="Cầu Giấy",
            published_locality="Cầu Giấy",
            published_region="Hà Nội",
            floor_area_m2=28.0,
            published_property_type="ROOM",
            published_point=Point(lat=21.0315, lon=105.7885),
            availability="PUBLISHED_VACANT",
            observed_at=now_iso,
        ),
        Lead(
            offer_id="cat-hn-dongda-3",
            url="https://trohanoi.com/ha-noi/dong-da/can-ho-mini-chua-lang",
            title="Căn hộ mini cửa sổ rộng Chùa Láng",
            source=src_a,
            price_quote="4,8 triệu/tháng",
            rent_vnd=4_800_000,
            published_monthly_vnd=4_800_000,
            room_fee_vnd=150_000,
            person_fee_vnd=100_000,
            evidence="MONTHLY_MENTION",
            street_address="Ngõ 91 Chùa Láng",
            published_ward="Láng Thượng",
            published_district="Đống Đa",
            published_locality="Đống Đa",
            published_region="Hà Nội",
            floor_area_m2=30.0,
            published_property_type="APARTMENT",
            published_point=Point(lat=21.0235, lon=105.8049),
            availability="UNCONFIRMED",
            observed_at=now_iso,
        ),
        Lead(
            offer_id="cat-hn-hadong-4",
            url="https://eno.vn/ha-noi/ha-dong/phong-sinh-vien-nguyen-trai-ptit",
            title="Phòng trọ thoáng gần Học viện Bưu chính Nguyễn Trãi",
            source=src_c,
            price_quote="2,9 triệu/tháng",
            rent_vnd=2_900_000,
            published_monthly_vnd=2_900_000,
            room_fee_vnd=100_000,
            person_fee_vnd=0,
            evidence="MONTHLY_MENTION",
            street_address="Ngõ 4 Ao Sen, Nguyễn Trãi",
            published_ward="Mộ Lao",
            published_district="Hà Đông",
            published_locality="Hà Đông",
            published_region="Hà Nội",
            floor_area_m2=22.0,
            published_property_type="ROOM",
            published_point=Point(lat=20.9806, lon=105.7875),
            availability="PUBLISHED_VACANT",
            observed_at=now_iso,
        ),
        Lead(
            offer_id="cat-hcm-binhthanh-5",
            url="https://eno.vn/ho-chi-minh/binh-thanh/studio-dien-bien-phu",
            title="Studio có gác máy lạnh đường Điện Biên Phủ",
            source=src_b,
            price_quote="5,2 triệu/tháng",
            rent_vnd=5_200_000,
            published_monthly_vnd=5_200_000,
            room_fee_vnd=200_000,
            person_fee_vnd=0,
            evidence="MONTHLY_MENTION",
            street_address="210 Điện Biên Phủ",
            published_ward="Phường 17",
            published_district="Bình Thạnh",
            published_locality="Bình Thạnh",
            published_region="TP. Hồ Chí Minh",
            floor_area_m2=26.0,
            published_property_type="STUDIO",
            published_point=Point(lat=10.7992, lon=106.7098),
            availability="PUBLISHED_VACANT",
            observed_at=now_iso,
        ),
    ]


class CatalogService:
    def __init__(
        self,
        sessions,
        preferences: PreferenceService,
        saved_offers: SavedOfferService,
        settings: Settings,
        registry: SourceRegistry | None = None,
    ):
        self.sessions = sessions
        self.preferences = preferences
        self.saved_offers = saved_offers
        self.settings = settings
        self.registry = registry or default_source_registry()
        self._last_sync_at: float = 0.0

    def upsert_leads(
        self,
        leads: list[Lead],
        *,
        now: float | None = None,
        ttl_seconds: int | None = None,
    ) -> dict:
        ts = now if now is not None else time.time()
        ttl = ttl_seconds if ttl_seconds is not None else self.settings.catalog_ttl_seconds
        expires_at = ts + max(60, ttl)
        inserted = 0
        updated = 0

        with self.sessions.begin() as db:
            expired_result = db.execute(
                delete(CatalogListing).where(CatalogListing.expires_at <= ts)
            )
            expired_removed = int(expired_result.rowcount or 0)
            dialect_name = db.bind.dialect.name if db.bind is not None else ""
            existing_fps = set(db.scalars(select(CatalogListing.unit_fingerprint)))

            for lead in leads:
                if not lead.url or not lead.title:
                    continue
                fp = unit_fingerprint_for_lead(lead)
                snapshot = jsonable_encoder(lead)
                address_parts = [
                    p
                    for p in (
                        lead.street_address,
                        lead.published_ward,
                        lead.published_district or lead.published_locality,
                        lead.published_region,
                    )
                    if p
                ]
                address = ", ".join(dict.fromkeys(address_parts))[:300] if address_parts else None
                point = lead.published_point
                lat = float(point.lat) if point is not None else None
                lon = float(point.lon) if point is not None else None
                offer_key = (lead.offer_id or _canonical_url(lead.url) or lead.url)[:512]
                values = {
                    "id": uid(),
                    "unit_fingerprint": fp,
                    "source": lead.source[:120],
                    "offer_key": offer_key,
                    "title": lead.title[:240],
                    "url": lead.url[:2083],
                    "address": address,
                    "region": lead.published_region or None,
                    "district": lead.published_district or lead.published_locality or None,
                    "ward": lead.published_ward or None,
                    "property_type": lead.published_property_type or None,
                    "rent_vnd": lead.rent_vnd if lead.rent_vnd > 0 else None,
                    "room_fee_vnd": max(0, int(lead.room_fee_vnd or 0)),
                    "person_fee_vnd": max(0, int(lead.person_fee_vnd or 0)),
                    "floor_area_m2": lead.floor_area_m2,
                    "lat": lat,
                    "lon": lon,
                    "availability": lead.availability or "UNCONFIRMED",
                    "lead_snapshot": snapshot,
                    "observed_at": ts,
                    "expires_at": expires_at,
                    "updated_at": ts,
                }
                if dialect_name in {"postgresql", "sqlite"}:
                    insert_fn = postgresql.insert if dialect_name == "postgresql" else sqlite.insert
                    stmt = insert_fn(CatalogListing).values(**values)
                    excluded = stmt.excluded
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["unit_fingerprint"],
                        set_={
                            "source": excluded.source,
                            "offer_key": excluded.offer_key,
                            "title": excluded.title,
                            "url": excluded.url,
                            "address": func.coalesce(excluded.address, CatalogListing.address),
                            "region": func.coalesce(excluded.region, CatalogListing.region),
                            "district": func.coalesce(excluded.district, CatalogListing.district),
                            "ward": func.coalesce(excluded.ward, CatalogListing.ward),
                            "property_type": func.coalesce(
                                excluded.property_type, CatalogListing.property_type
                            ),
                            "rent_vnd": func.coalesce(excluded.rent_vnd, CatalogListing.rent_vnd),
                            "room_fee_vnd": excluded.room_fee_vnd,
                            "person_fee_vnd": excluded.person_fee_vnd,
                            "floor_area_m2": func.coalesce(
                                excluded.floor_area_m2, CatalogListing.floor_area_m2
                            ),
                            "lat": func.coalesce(excluded.lat, CatalogListing.lat),
                            "lon": func.coalesce(excluded.lon, CatalogListing.lon),
                            "availability": excluded.availability,
                            "lead_snapshot": excluded.lead_snapshot,
                            "observed_at": excluded.observed_at,
                            "expires_at": excluded.expires_at,
                            "updated_at": excluded.updated_at,
                        },
                    )
                    db.execute(stmt)
                    if fp in existing_fps:
                        updated += 1
                    else:
                        inserted += 1
                        existing_fps.add(fp)
                else:
                    existing = db.scalar(
                        select(CatalogListing).where(CatalogListing.unit_fingerprint == fp)
                    )
                    if existing is None:
                        db.add(CatalogListing(**values))
                        inserted += 1
                    else:
                        for k, v in values.items():
                            if k not in {"id", "unit_fingerprint"} and v is not None:
                                setattr(existing, k, v)
                        updated += 1

            total_active = int(
                db.scalar(
                    select(func.count())
                    .select_from(CatalogListing)
                    .where(CatalogListing.expires_at > ts)
                )
                or 0
            )
        return {
            "inserted": inserted,
            "updated": updated,
            "expired_removed": expired_removed,
            "total_active": total_active,
            "synced_at": ts,
        }

    def ingest_report(self, report: dict, *, now: float | None = None) -> dict:
        """Harvest verified leads from a completed F02 report into the shared catalog."""
        raw_rows = list(report.get("leads") or []) + list(report.get("uncertain") or [])
        leads: list[Lead] = []
        for item in raw_rows:
            if not isinstance(item, dict) or not item.get("url"):
                continue
            try:
                leads.append(Lead.model_validate(item))
            except Exception as err:  # noqa: BLE001 - never block F02 completion on partial row shape.
                logger.debug("catalog_ingest_skip err=%s", type(err).__name__)
                continue
        if not leads:
            return {"inserted": 0, "updated": 0, "expired_removed": 0, "total_active": 0}
        return self.upsert_leads(leads, now=now)

    async def sync_now(self, regions: list[str] | None = None) -> dict:
        """Refresh catalog listings through SourceRegistry (or fixture corpus in fixture mode)."""
        now = time.time()
        if self.settings.model_mode == "fixture":
            result = self.upsert_leads(_fixture_catalog_leads(self.registry), now=now)
            self._last_sync_at = now
            return result

        target_regions = regions or list(
            dict.fromkeys(
                region
                for adapter in self.registry.catalog_adapters()
                for region in adapter.default_regions
            )
        )
        if not target_regions:
            target_regions = ["Hà Nội"]

        collected: list[Lead] = []
        empty_doc = {"items": {}, "unresolved_notes": []}
        for region in target_regions[:3]:
            try:
                report = await discover(ceiling=None, area=region, document=empty_doc)
            except Exception as err:  # noqa: BLE001 - one failing region must not abort sync.
                logger.warning(
                    "catalog_sync_region_failed region=%s err=%s", region, type(err).__name__
                )
                continue
            for item in list(report.get("leads") or []) + list(report.get("uncertain") or []):
                if not isinstance(item, dict) or not item.get("url"):
                    continue
                try:
                    collected.append(Lead.model_validate(item))
                except Exception as err:  # noqa: BLE001
                    logger.debug("catalog_sync_skip err=%s", type(err).__name__)
                    continue

        result = self.upsert_leads(collected, now=now)
        self._last_sync_at = now
        return result

    async def sync_if_due(self) -> dict | None:
        if not self.settings.catalog_sync_enabled:
            return None
        if time.time() - self._last_sync_at < self.settings.catalog_sync_interval_seconds:
            return None
        return await self.sync_now()

    def sources_status(self) -> dict:
        now = time.time()
        with self.sessions() as db:
            counts = dict(
                db.execute(
                    select(CatalogListing.source, func.count())
                    .where(CatalogListing.expires_at > now)
                    .group_by(CatalogListing.source)
                ).all()
            )
            last_observed = db.scalar(
                select(func.max(CatalogListing.observed_at)).where(CatalogListing.expires_at > now)
            )
        capabilities = [
            {**cap, "active_listings": int(counts.get(cap["display_name"], 0))}
            for cap in self.registry.list_capabilities()
        ]
        return {
            "sources": capabilities,
            "total_active": sum(int(v) for v in counts.values()),
            "last_observed_at": last_observed,
            "ttl_seconds": self.settings.catalog_ttl_seconds,
            "sync_interval_seconds": self.settings.catalog_sync_interval_seconds,
        }

    def list_listings(
        self,
        owner_id: str,
        *,
        search_id: str | None = None,
        q: str | None = None,
        region: str | None = None,
        district: str | None = None,
        property_type: str | None = None,
        min_rent: int | None = None,
        max_rent: int | None = None,
        min_area: float | None = None,
        source: str | None = None,
        sort: CatalogSort = "match",
        limit: int | None = None,
    ) -> dict:
        now = time.time()
        max_rows = min(limit or self.settings.catalog_page_limit, self.settings.catalog_page_limit)
        profile_doc: dict | None = None
        versions: dict | None = None
        saved_by_key: dict[str, str] = {}

        with self.sessions() as db:
            if search_id is not None:
                search_row = db.get(Search, search_id)
                if search_row is None:
                    raise CatalogError(404, "NOT_FOUND", "Không tìm thấy đợt tìm kiếm.")
                if search_row.owner_id != owner_id:
                    raise CatalogError(403, "FORBIDDEN", "Bạn không có quyền truy cập đợt tìm này.")
                profile = self.preferences.snapshot(self.preferences.rows(db, owner_id, search_id))
                profile_doc = profile["profile"]
                versions = profile["versions"]
                for saved in db.scalars(
                    select(SavedOffer).where(
                        SavedOffer.owner_id == owner_id,
                        SavedOffer.search_id == search_id,
                        SavedOffer.status == "SAVED",
                    )
                ):
                    saved_by_key[saved.offer_key] = saved.id

            all_active = list(
                db.scalars(
                    select(CatalogListing)
                    .where(CatalogListing.expires_at > now)
                    .order_by(CatalogListing.observed_at.desc(), CatalogListing.id)
                )
            )

        # Dynamic facets derived strictly from active catalog records (zero hardcoded menus).
        regions_set = sorted({r.region for r in all_active if r.region})
        districts_set = sorted(
            {
                r.district
                for r in all_active
                if r.district
                and (not region or (r.region and r.region.casefold() == region.casefold()))
            }
        )
        types_set = sorted({r.property_type for r in all_active if r.property_type})
        sources_set = sorted({r.source for r in all_active if r.source})
        rents = [r.rent_vnd for r in all_active if r.rent_vnd is not None]
        last_observed = max((r.observed_at for r in all_active), default=None)

        # Apply user query filters.
        q_folded = q.strip().casefold() if q else ""
        filtered: list[CatalogListing] = []
        for row in all_active:
            if region and (row.region or "").casefold() != region.casefold():
                continue
            if district and (row.district or "").casefold() != district.casefold():
                continue
            if property_type and (row.property_type or "").casefold() != property_type.casefold():
                continue
            if source and row.source.casefold() != source.casefold():
                continue
            if min_rent is not None and (row.rent_vnd is None or row.rent_vnd < min_rent):
                continue
            if max_rent is not None and (row.rent_vnd is None or row.rent_vnd > max_rent):
                continue
            if min_area is not None and (row.floor_area_m2 is None or row.floor_area_m2 < min_area):
                continue
            if q_folded:
                haystack = " ".join(
                    part
                    for part in (
                        row.title,
                        row.address,
                        row.district,
                        row.ward,
                        row.region,
                        row.source,
                    )
                    if part
                ).casefold()
                if q_folded not in haystack:
                    continue
            filtered.append(row)

        # Live profile matching via F02's single-source-of-truth `assess_leads()`.
        leads_by_id: dict[str, Lead] = {}
        rebuilt: list[tuple[CatalogListing, Lead]] = []
        for row in filtered:
            try:
                lead = Lead.model_validate(row.lead_snapshot)
            except Exception:  # noqa: BLE001
                lead = Lead(
                    offer_id=row.offer_key,
                    url=row.url,
                    title=row.title,
                    source=row.source,
                    price_quote=f"{row.rent_vnd:,} ₫/tháng" if row.rent_vnd else "",
                    rent_vnd=row.rent_vnd or 0,
                    room_fee_vnd=row.room_fee_vnd,
                    person_fee_vnd=row.person_fee_vnd,
                    evidence="MONTHLY_MENTION" if row.rent_vnd else "UNCERTAIN_DETAIL",
                    street_address=row.address,
                    published_ward=row.ward,
                    published_district=row.district,
                    published_region=row.region,
                    floor_area_m2=row.floor_area_m2,
                    published_property_type=row.property_type,
                    published_point=(
                        Point(lat=row.lat, lon=row.lon)
                        if row.lat is not None and row.lon is not None
                        else None
                    ),
                    availability=row.availability,
                )
            rebuilt.append((row, lead))

        if profile_doc is not None and rebuilt:
            area_item = profile_doc.get("items", {}).get("location.area", {})
            target_area = (
                str(area_item["value"])
                if area_item.get("state") == "KNOWN" and area_item.get("value")
                else ""
            )
            assessed = assess_leads(
                [lead for _, lead in rebuilt],
                profile_doc,
                target_area,
                strict_region=False,
            )
            for (row, _), evaluated in zip(rebuilt, assessed, strict=True):
                leads_by_id[row.id] = evaluated
        else:
            for row, lead in rebuilt:
                leads_by_id[row.id] = lead

        items: list[dict] = []
        for row in filtered:
            lead = leads_by_id[row.id]
            cost = jsonable_encoder(lead.cost) if lead.cost else None
            items.append(
                {
                    "id": row.id,
                    "offer_key": row.offer_key,
                    "source": row.source,
                    "title": row.title,
                    "url": row.url,
                    "address": row.address,
                    "region": row.region,
                    "district": row.district,
                    "ward": row.ward,
                    "property_type": row.property_type,
                    "rent_vnd": row.rent_vnd,
                    "room_fee_vnd": row.room_fee_vnd,
                    "person_fee_vnd": row.person_fee_vnd,
                    "floor_area_m2": row.floor_area_m2,
                    "point": (
                        {"lat": row.lat, "lon": row.lon}
                        if row.lat is not None and row.lon is not None
                        else None
                    ),
                    "availability": row.availability,
                    "observed_at": row.observed_at,
                    "expires_at": row.expires_at,
                    "match_group": lead.match_group if profile_doc is not None else None,
                    "cost": cost,
                    "criteria_gaps": jsonable_encoder(lead.criteria_gaps) if profile_doc else [],
                    "saved_offer_id": saved_by_key.get(row.offer_key),
                }
            )

        if sort == "price_asc":
            items.sort(key=lambda x: (x["rent_vnd"] is None, x["rent_vnd"] or 10**12, x["id"]))
        elif sort == "price_desc":
            items.sort(key=lambda x: (x["rent_vnd"] is None, -(x["rent_vnd"] or 0), x["id"]))
        elif sort == "area_desc":
            items.sort(
                key=lambda x: (x["floor_area_m2"] is None, -(x["floor_area_m2"] or 0.0), x["id"])
            )
        elif sort == "newest":
            items.sort(key=lambda x: (-x["observed_at"], x["id"]))
        else:
            items.sort(
                key=lambda x: (
                    _GROUP_RANK.get(x["match_group"], 4),
                    (x["cost"] or {}).get("monthly_floor")
                    if (x["cost"] or {}).get("monthly_floor") is not None
                    else (x["rent_vnd"] if x["rent_vnd"] is not None else 10**12),
                    -x["observed_at"],
                    x["id"],
                )
            )

        return {
            "search_id": search_id,
            "versions": versions,
            "total": len(items),
            "items": items[:max_rows],
            "facets": {
                "regions": regions_set,
                "districts": districts_set,
                "property_types": types_set,
                "sources": sources_set,
                "price_min_vnd": min(rents) if rents else None,
                "price_max_vnd": max(rents) if rents else None,
                "total_catalog": len(all_active),
                "last_observed_at": last_observed,
            },
            "sources": self.registry.list_capabilities(),
        }

    def save_listing(self, owner_id: str, search_id: str, listing_id: str) -> dict:
        """1-click idempotent save from F05 Catalog into F03 SavedOffers."""
        now = time.time()
        with self.sessions.begin() as db:
            lock_account(db, owner_id)
            search_row = db.get(Search, search_id)
            if search_row is None:
                raise CatalogError(404, "NOT_FOUND", "Không tìm thấy đợt tìm kiếm.")
            if search_row.owner_id != owner_id:
                raise CatalogError(403, "FORBIDDEN", "Bạn không có quyền truy cập đợt tìm này.")

            listing = db.get(CatalogListing, listing_id)
            if listing is None:
                raise CatalogError(404, "NOT_FOUND", "Tin phòng không còn trong danh mục.")
            if listing.expires_at <= now:
                raise CatalogError(410, "LISTING_EXPIRED", "Tin phòng này đã hết hạn cập nhật.")

            existing = db.scalar(
                select(SavedOffer).where(
                    SavedOffer.owner_id == owner_id,
                    SavedOffer.search_id == search_id,
                    SavedOffer.offer_key == listing.offer_key,
                )
            )
            if existing is not None:
                existing.status = "SAVED"
                existing.updated_at = now
                saved_id = existing.id
            else:
                count = int(
                    db.scalar(
                        select(func.count())
                        .select_from(SavedOffer)
                        .where(
                            SavedOffer.owner_id == owner_id,
                            SavedOffer.search_id == search_id,
                        )
                    )
                    or 0
                )
                if count >= self.saved_offers.max_saved_per_search:
                    raise CatalogError(
                        409,
                        "SAVED_LIMIT_REACHED",
                        f"Mỗi đợt tìm lưu tối đa {self.saved_offers.max_saved_per_search} phòng.",
                    )
                fp = hashlib.sha256(
                    f"catalog|{listing.id}|{listing.offer_key}".encode()
                ).hexdigest()
                saved_row = SavedOffer(
                    id=uid(),
                    owner_id=owner_id,
                    search_id=search_id,
                    origin="RESEARCH",
                    status="SAVED",
                    source_job_id=None,
                    offer_key=listing.offer_key,
                    request_id=None,
                    fingerprint=fp,
                    title=listing.title,
                    url=listing.url,
                    source=listing.source,
                    address=listing.address,
                    floor_area_m2=listing.floor_area_m2,
                    rent_vnd=listing.rent_vnd,
                    room_fee_vnd=listing.room_fee_vnd,
                    person_fee_vnd=listing.person_fee_vnd,
                    property_type=listing.property_type,
                    lead_snapshot=dict(listing.lead_snapshot),
                    note="",
                    expires_at=listing.expires_at,
                    created_at=now,
                    updated_at=now,
                )
                try:
                    with db.begin_nested():
                        db.add(saved_row)
                        db.flush()
                    saved_id = saved_row.id
                except IntegrityError:
                    raced = db.scalar(
                        select(SavedOffer).where(
                            SavedOffer.owner_id == owner_id,
                            SavedOffer.search_id == search_id,
                            SavedOffer.offer_key == listing.offer_key,
                        )
                    )
                    if raced is None:
                        raise
                    raced.status = "SAVED"
                    raced.updated_at = now
                    saved_id = raced.id

        listed = self.saved_offers.list_offers(owner_id, search_id)
        for item in listed["offers"]:
            if item["id"] == saved_id:
                return item
        raise CatalogError(500, "SAVE_FAILED", "Không thể đọc lại phòng vừa lưu.")


def mount_catalog(app: FastAPI, service: CatalogService, principal) -> None:
    sync_limiter = SlidingWindowRateLimiter(
        max_requests=service.settings.catalog_sync_rate_limit_max,
        window_seconds=service.settings.auth_rate_limit_window_seconds,
    )
    app.state.catalog_sync_rate_limiter = sync_limiter

    @app.exception_handler(CatalogError)
    async def catalog_error(_, error: CatalogError):
        return JSONResponse(
            {"status": error.code, "detail": error.detail},
            status_code=error.http_status,
        )

    @app.get("/v1/catalog/sources")
    def catalog_sources(_owner: str = Depends(principal)):
        return service.sources_status()

    @app.get("/v1/catalog/listings")
    def catalog_listings(
        search_id: UUID | None = None,
        q: str | None = Query(default=None, max_length=160),
        region: str | None = Query(default=None, max_length=120),
        district: str | None = Query(default=None, max_length=120),
        property_type: str | None = Query(default=None, max_length=32),
        min_rent: int | None = Query(default=None, ge=0, le=1_000_000_000),
        max_rent: int | None = Query(default=None, ge=0, le=1_000_000_000),
        min_area: float | None = Query(default=None, ge=0, le=10_000),
        source: str | None = Query(default=None, max_length=120),
        sort: CatalogSort = "match",
        limit: int | None = Query(default=None, ge=1, le=200),
        owner: str = Depends(principal),
    ):
        return service.list_listings(
            owner,
            search_id=str(search_id) if search_id else None,
            q=q,
            region=region,
            district=district,
            property_type=property_type,
            min_rent=min_rent,
            max_rent=max_rent,
            min_area=min_area,
            source=source,
            sort=sort,
            limit=limit,
        )

    @app.post("/v1/catalog/sync")
    async def catalog_sync(
        request: Request,
        body: CatalogSyncRequest | None = None,
        _owner: str = Depends(principal),
    ):
        sync_limiter.enforce("catalog_sync", request)
        return await service.sync_now(body.regions if body else None)

    @app.post("/v1/catalog/listings/{listing_id}/save")
    def catalog_save_listing(
        listing_id: UUID,
        search_id: UUID,
        owner: str = Depends(principal),
    ):
        return service.save_listing(owner, str(search_id), str(listing_id))
