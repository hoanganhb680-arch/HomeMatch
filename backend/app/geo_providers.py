"""Tiered Hybrid Geo Adapter, Persistent GeoCache & PostGIS/Fallback ST_Covers (Task 14 / E17).

- Tier 0 ($0 default): Photon/OSM geocoding + Valhalla routing via SSRF-guarded outbound HTTP.
- Tier 1 (opt-in when key configured): VietMap / TrackAsia Vietnamese alley-grade geocoders
  with automatic fallback to Tier 0 on 429/5xx/timeout.
- Persistent `GeoCache` DB table: normalized address -> (lat, lon, province_2025, ward_2025),
  eliminating duplicate upstream calls.
- Spatial containment (`point_in_geojson` & `postgis_isochrone_filter`):
  runs native PostGIS `ST_Covers(ST_MakeValid(ST_GeomFromGeoJSON(:poly)), geom)` on PostgreSQL
  and exact ray-casting Polygon/MultiPolygon/hole containment on SQLite/offline runs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import unicodedata
from typing import Any

import httpx
from sqlalchemy import select, text

from .db import GeoCache, uid
from .outbound_http import safe_async_client
from .research_geo import photon_url
from .vn_admin_v2 import canonical_ward_2025, normalize_province_2025

logger = logging.getLogger("homematch.geo_providers")

DEFAULT_GEO_CACHE_TTL_SECONDS = 30 * 24 * 3600  # 30 days


def _normalize_geo_query(query: str) -> str:
    folded = unicodedata.normalize("NFC", query.strip()).casefold()
    return " ".join(folded.split())


def _query_hash(normalized: str) -> str:
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _point_in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    """Standard ray-casting algorithm with boundary inclusion."""
    inside = False
    n = len(ring)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = float(ring[i][0]), float(ring[i][1])
        xj, yj = float(ring[j][0]), float(ring[j][1])
        # Exact vertex/edge inclusion check
        if abs(lon - xi) < 1e-12 and abs(lat - yi) < 1e-12:
            return True
        if (yi > lat) != (yj > lat):
            slope_x = (xj - xi) * (lat - yi) / (yj - yi) + xi
            if abs(lon - slope_x) < 1e-12:
                return True
            if lon < slope_x:
                inside = not inside
        j = i
    return inside


def _point_in_polygon_coords(lon: float, lat: float, rings: list[list[list[float]]]) -> bool:
    if not rings or not _point_in_ring(lon, lat, rings[0]):
        return False
    # Exclude interior holes
    return all(not _point_in_ring(lon, lat, hole) for hole in rings[1:])


def extract_geojson_geometry(payload: dict[str, Any] | str) -> dict[str, Any] | None:
    """Normalize a GeoJSON string/FeatureCollection/Feature/Geometry into a Geometry dict."""
    if isinstance(payload, str):
        try:
            obj = json.loads(payload)
        except (ValueError, TypeError):
            return None
    else:
        obj = payload
    if not isinstance(obj, dict):
        return None
    gtype = obj.get("type")
    if gtype in {"Polygon", "MultiPolygon"} and isinstance(obj.get("coordinates"), list):
        return obj
    if gtype == "Feature" and isinstance(obj.get("geometry"), dict):
        return extract_geojson_geometry(obj["geometry"])
    if gtype == "FeatureCollection" and isinstance(obj.get("features"), list):
        # Take the outermost (largest) polygon feature if multiple isochrone contours are passed
        polys = []
        for feat in obj["features"]:
            geom = extract_geojson_geometry(feat)
            if geom:
                if geom["type"] == "Polygon":
                    polys.append(geom["coordinates"])
                elif geom["type"] == "MultiPolygon":
                    polys.extend(geom["coordinates"])
        if len(polys) == 1:
            return {"type": "Polygon", "coordinates": polys[0]}
        if len(polys) > 1:
            return {"type": "MultiPolygon", "coordinates": polys}
    return None


def point_in_geojson(lat: float | None, lon: float | None, geojson: dict[str, Any] | str) -> bool:
    """Return True iff (lat, lon) is covered by the GeoJSON Polygon / MultiPolygon."""
    if lat is None or lon is None:
        return False
    geom = extract_geojson_geometry(geojson)
    if geom is None:
        return False
    if geom["type"] == "Polygon":
        return _point_in_polygon_coords(float(lon), float(lat), geom["coordinates"])
    if geom["type"] == "MultiPolygon":
        return any(
            _point_in_polygon_coords(float(lon), float(lat), poly_rings)
            for poly_rings in geom["coordinates"]
        )
    return False


def postgis_covered_ids(db, geojson: dict[str, Any] | str) -> set[str] | None:
    """Query PostGIS ST_Covers using GiST index on PostgreSQL; returns None if PostGIS unavailable."""
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return None
    geom = extract_geojson_geometry(geojson)
    if geom is None:
        return set()
    try:
        # Use a SAVEPOINT (`begin_nested`) so any invalid geometry or absent PostGIS extension
        # never poisons the outer PostgreSQL transaction!
        with db.begin_nested():
            rows = db.execute(
                text(
                    """
                    SELECT id FROM catalog_listings
                    WHERE geom IS NOT NULL
                      AND ST_Covers(
                            ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(:poly), 4326)),
                            geom
                          )
                    """
                ),
                {"poly": json.dumps(geom, separators=(",", ":"))},
            ).scalars()
            return set(rows)
    except Exception as err:  # noqa: BLE001 - graceful fallback when PostGIS extension/geometry invalid
        logger.debug("postgis_st_covers_fallback err=%s", type(err).__name__)
        return None


class TieredGeoClient:
    """Tiered Hybrid Geo Adapter: DB GeoCache -> Tier 1 (VietMap/TrackAsia) -> Tier 0 (Photon)."""

    def __init__(
        self,
        *,
        sessions=None,
        vietmap_api_key: str | None = None,
        trackasia_api_key: str | None = None,
        cache_ttl_seconds: int = DEFAULT_GEO_CACHE_TTL_SECONDS,
        http_client: httpx.AsyncClient | None = None,
    ):
        self.sessions = sessions
        self.vietmap_api_key = vietmap_api_key or None
        self.trackasia_api_key = trackasia_api_key or None
        self.cache_ttl_seconds = max(60, int(cache_ttl_seconds))
        self._injected_client = http_client

    def _read_cache(self, q_hash: str) -> dict[str, Any] | None:
        if self.sessions is None:
            return None
        now = time.time()
        with self.sessions() as db:
            row = db.scalar(
                select(GeoCache).where(GeoCache.query_hash == q_hash, GeoCache.expires_at > now)
            )
            if row is None:
                return None
            return {
                "lat": row.lat,
                "lon": row.lon,
                "label": row.label,
                "provider": row.provider,
                "province_2025": row.province_2025,
                "ward_2025": row.ward_2025,
                "cached": True,
            }

    def _write_cache(self, q_hash: str, normalized: str, hit: dict[str, Any]) -> None:
        if self.sessions is None:
            return
        now = time.time()
        with self.sessions.begin() as db:
            existing = db.scalar(select(GeoCache).where(GeoCache.query_hash == q_hash))
            if existing is None:
                db.add(
                    GeoCache(
                        id=uid(),
                        query_hash=q_hash,
                        normalized_query=normalized[:320],
                        provider=str(hit["provider"])[:32],
                        lat=float(hit["lat"]),
                        lon=float(hit["lon"]),
                        label=str(hit["label"])[:320],
                        province_2025=hit.get("province_2025"),
                        ward_2025=hit.get("ward_2025"),
                        raw_payload=hit.get("raw") or {},
                        created_at=now,
                        expires_at=now + self.cache_ttl_seconds,
                    )
                )
            else:
                existing.provider = str(hit["provider"])[:32]
                existing.lat = float(hit["lat"])
                existing.lon = float(hit["lon"])
                existing.label = str(hit["label"])[:320]
                existing.province_2025 = hit.get("province_2025")
                existing.ward_2025 = hit.get("ward_2025")
                existing.expires_at = now + self.cache_ttl_seconds

    async def _query_vietmap(self, client: httpx.AsyncClient, query: str) -> dict[str, Any] | None:
        if not self.vietmap_api_key:
            return None
        res = await client.get(
            "https://maps.vietmap.vn/api/search/v3",
            params={"apikey": self.vietmap_api_key, "text": query},
        )
        res.raise_for_status()
        items = res.json()
        if not isinstance(items, list) or not items:
            return None
        first = items[0]
        lat, lon = first.get("lat"), first.get("lng")
        if lat is None or lon is None:
            return None
        label = str(first.get("display") or first.get("name") or query)
        prov, ward = canonical_ward_2025(None, None, None, label)
        return {
            "lat": float(lat),
            "lon": float(lon),
            "label": label,
            "provider": "vietmap",
            "province_2025": prov,
            "ward_2025": ward,
            "raw": first,
        }

    async def _query_trackasia(
        self, client: httpx.AsyncClient, query: str
    ) -> dict[str, Any] | None:
        if not self.trackasia_api_key:
            return None
        res = await client.get(
            "https://maps.track-asia.com/api/v1/search",
            params={"key": self.trackasia_api_key, "text": query, "size": 1},
        )
        res.raise_for_status()
        feats = res.json().get("features") or []
        if not feats:
            return None
        geom = feats[0].get("geometry") or {}
        props = feats[0].get("properties") or {}
        coords = geom.get("coordinates") or []
        if len(coords) != 2:
            return None
        label = str(props.get("label") or props.get("name") or query)
        prov, ward = canonical_ward_2025(
            props.get("region"), props.get("county"), props.get("locality"), label
        )
        return {
            "lat": float(coords[1]),
            "lon": float(coords[0]),
            "label": label,
            "provider": "trackasia",
            "province_2025": prov,
            "ward_2025": ward,
            "raw": props,
        }

    async def _query_photon(self, client: httpx.AsyncClient, query: str) -> dict[str, Any] | None:
        res = await client.get(
            photon_url() + "/api/",
            headers={
                "User-Agent": "HomeMatch/2.0 (+https://github.com/hoanganhb680-arch/HomeMatch)"
            },
            params={"q": query, "limit": 1},
        )
        res.raise_for_status()
        feats = res.json().get("features") or []
        if not feats:
            return None
        geom = feats[0].get("geometry") or {}
        props = feats[0].get("properties") or {}
        coords = geom.get("coordinates") or []
        if len(coords) != 2:
            return None
        label = (
            ", ".join(
                str(p)
                for p in (props.get("name"), props.get("district"), props.get("city"))
                if isinstance(p, str) and p
            )
            or query
        )
        prov, ward = canonical_ward_2025(props.get("city"), props.get("district"), None, label)
        if prov is None:
            prov = normalize_province_2025(props.get("city") or props.get("state"))
        return {
            "lat": float(coords[1]),
            "lon": float(coords[0]),
            "label": label,
            "provider": "photon",
            "province_2025": prov,
            "ward_2025": ward,
            "raw": props,
        }

    async def geocode(self, query: str) -> dict[str, Any] | None:
        normalized = _normalize_geo_query(query)
        if len(normalized) < 2:
            return None
        q_hash = _query_hash(normalized)
        cached = self._read_cache(q_hash)
        if cached is not None:
            return cached

        async def _execute(client: httpx.AsyncClient) -> dict[str, Any] | None:
            providers = (self._query_vietmap, self._query_trackasia, self._query_photon)
            for fn in providers:
                try:
                    hit = await fn(client, query)
                    if hit is not None:
                        return hit
                except Exception as err:  # noqa: BLE001 - fall through to next tier cleanly
                    logger.warning(
                        "geo_provider_failed fn=%s err=%s", fn.__name__, type(err).__name__
                    )
            return None

        if self._injected_client is not None:
            hit = await _execute(self._injected_client)
        else:
            async with safe_async_client(timeout=8.0) as client:
                hit = await _execute(client)

        if hit is not None:
            self._write_cache(q_hash, normalized, hit)
            return {**{k: v for k, v in hit.items() if k != "raw"}, "cached": False}
        return None
