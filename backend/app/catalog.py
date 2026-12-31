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
from typing import Literal
from urllib.parse import urldefrag, urlsplit
from uuid import UUID

from fastapi import Depends, FastAPI, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError

from .catalog_fixtures import fixture_catalog_leads as _fixture_catalog_leads
from .catalog_fixtures import lead_from_catalog_row
from .db import CatalogListing, SavedOffer, Search, lock_search, uid
from .geo_providers import extract_geojson_geometry, point_in_geojson, postgis_covered_ids
from .hybrid_search import embed_text_768, hybrid_rank_documents
from .listing_evidence import Lead
from .preferences import PreferenceService
from .rate_limit import SlidingWindowRateLimiter
from .research_matching import assess_leads
from .research_pilot import discover
from .saved_offers import SavedOfferService
from .settings import Settings
from .source_registry import SourceRegistry, default_source_registry
from .vn_admin_v2 import canonical_ward_2025, matches_bitemporal_area, normalize_province_2025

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
                _, ward_2025 = canonical_ward_2025(
                    lead.published_region,
                    lead.published_district or lead.published_locality,
                    lead.published_ward,
                    address,
                )
                searchable_text = " ".join(
                    part
                    for part in (
                        lead.title,
                        address,
                        lead.published_ward,
                        ward_2025,
                        lead.published_district or lead.published_locality,
                        lead.published_region,
                        lead.offer_excerpt,
                    )
                    if part
                )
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
                    "ward_2025": ward_2025,
                    "property_type": lead.published_property_type or None,
                    "rent_vnd": lead.rent_vnd if lead.rent_vnd > 0 else None,
                    "room_fee_vnd": max(0, int(lead.room_fee_vnd or 0)),
                    "person_fee_vnd": max(0, int(lead.person_fee_vnd or 0)),
                    "floor_area_m2": lead.floor_area_m2,
                    "lat": lat,
                    "lon": lon,
                    "availability": lead.availability or "UNCONFIRMED",
                    "lead_snapshot": snapshot,
                    "embedding_json": embed_text_768(searchable_text),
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
                            "ward_2025": func.coalesce(
                                excluded.ward_2025, CatalogListing.ward_2025
                            ),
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
                            "embedding_json": excluded.embedding_json,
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

            if dialect_name == "postgresql":
                # Keep PostGIS `geom` synchronized with (lon, lat) inside a SAVEPOINT so
                # ST_Covers queries always see newly upserted listings on PostgreSQL 17!
                try:
                    with db.begin_nested():
                        db.execute(
                            text(
                                """
                                UPDATE catalog_listings
                                SET geom = ST_SetSRID(ST_MakePoint(lon, lat), 4326)
                                WHERE lat IS NOT NULL AND lon IS NOT NULL
                                  AND (geom IS NULL OR ST_X(geom) <> lon OR ST_Y(geom) <> lat)
                                """
                            )
                        )
                except Exception as err:  # noqa: BLE001 - safe fallback when PostGIS extension absent
                    logger.debug("catalog_geom_sync_skipped err=%s", type(err).__name__)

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
        ward: str | None = None,
        isochrone_geojson: str | None = None,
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
        pg_covered: set[str] | None = None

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

            if isochrone_geojson:
                if extract_geojson_geometry(isochrone_geojson) is None:
                    raise CatalogError(
                        422,
                        "INVALID_ISOCHRONE",
                        "Dữ liệu vùng isochrone GeoJSON không hợp lệ.",
                    )
                pg_covered = postgis_covered_ids(db, isochrone_geojson)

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
        wards_set = sorted(
            {
                (r.ward_2025 or r.ward)
                for r in all_active
                if (r.ward_2025 or r.ward)
                and (not region or (r.region and r.region.casefold() == region.casefold()))
            }
        )
        types_set = sorted({r.property_type for r in all_active if r.property_type})
        sources_set = sorted({r.source for r in all_active if r.source})
        rents = [r.rent_vnd for r in all_active if r.rent_vnd is not None]
        last_observed = max((r.observed_at for r in all_active), default=None)

        # Apply deterministic structured & spatial filters first.
        region_norm = normalize_province_2025(region) if region else None
        pre_q_filtered: list[CatalogListing] = []
        for row in all_active:
            if region:
                row_region_norm = normalize_province_2025(row.region)
                if (row.region or "").casefold() != region.casefold() and (
                    not region_norm or row_region_norm != region_norm
                ):
                    continue
            if district and not matches_bitemporal_area(
                f"{district}, {region}" if region else district,
                region=row.region,
                district=row.district,
                ward=row.ward,
                ward_2025=row.ward_2025,
            ):
                continue
            if ward and not matches_bitemporal_area(
                f"{ward}, {region}" if region else ward,
                region=row.region,
                district=row.district,
                ward=row.ward,
                ward_2025=row.ward_2025,
            ):
                continue
            if isochrone_geojson:
                if pg_covered is not None:
                    if row.id not in pg_covered:
                        continue
                elif not point_in_geojson(row.lat, row.lon, isochrone_geojson):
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
            pre_q_filtered.append(row)

        # Tier 1 + Tier 2 Hybrid Search (BM25 + 768-dim Vector + RRF k=60) when `q` is given.
        search_score_map: dict[str, dict] = {}
        if q and q.strip():
            soft_notes = [
                n.get("text", "")
                for n in ((profile_doc or {}).get("unresolved_notes") or [])
                if isinstance(n, dict) and n.get("text")
            ]
            docs_for_search = [
                {
                    "id": row.id,
                    "text": " ".join(
                        part
                        for part in (
                            row.title,
                            row.address,
                            row.district,
                            row.ward,
                            row.ward_2025,
                            row.region,
                            row.source,
                            (row.lead_snapshot or {}).get("offer_excerpt"),
                        )
                        if part
                    ),
                    "embedding": row.embedding_json,
                }
                for row in pre_q_filtered
            ]
            ranked_hits = hybrid_rank_documents(
                docs_for_search,
                q.strip(),
                soft_constraints=soft_notes or None,
                reranker_enabled=self.settings.f05_reranker_enabled,
            )
            by_row_id = {r.id: r for r in pre_q_filtered}
            filtered = []
            for hit in ranked_hits:
                search_score_map[hit["id"]] = {
                    "rrf": hit["rrf_score"],
                    "bm25": hit["bm25_score"],
                    "vector": hit["vector_score"],
                    "reranked": hit["reranked"],
                }
                if hit["id"] in by_row_id:
                    filtered.append(by_row_id[hit["id"]])
        else:
            filtered = pre_q_filtered

        # Live profile matching via F02's single-source-of-truth `assess_leads()`.
        leads_by_id: dict[str, Lead] = {}
        rebuilt: list[tuple[CatalogListing, Lead]] = [
            (row, lead_from_catalog_row(row)) for row in filtered
        ]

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
                    "ward_2025": row.ward_2025,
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
                    "search_scores": search_score_map.get(row.id),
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
        elif search_score_map:
            items.sort(
                key=lambda x: (
                    -((x.get("search_scores") or {}).get("rrf") or 0.0),
                    _GROUP_RANK.get(x["match_group"], 4),
                    -x["observed_at"],
                    x["id"],
                )
            )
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
                "wards": wards_set,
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
            search_row = lock_search(db, owner_id, search_id)
            if search_row is None:
                if db.get(Search, search_id) is None:
                    raise CatalogError(404, "NOT_FOUND", "Không tìm thấy đợt tìm kiếm.")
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
        redis_url=service.settings.redis_url,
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
        ward: str | None = Query(default=None, max_length=120),
        isochrone_geojson: str | None = Query(default=None, max_length=65_536),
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
            ward=ward,
            isochrone_geojson=isochrone_geojson,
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
