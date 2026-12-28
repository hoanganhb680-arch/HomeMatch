"""F03 · Account-scoped saved rental offers, duplicate warnings, and live comparison.

Deterministic service: zero model calls, strict owner isolation, idempotent writes,
never merges or deletes possible duplicates automatically, and separates personal notes
from source-attributed observations.
"""

import re
import time
import unicodedata
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, FastAPI
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    ValidationError,
    field_validator,
    model_validator,
)
from sqlalchemy import select

from .chat import ChatError
from .db import ResearchJob, SavedOffer, lock_account, uid
from .domain import FIELD_POLICIES
from .listing_evidence import Lead
from .preferences import PreferenceService, fingerprint
from .research_matching import assess_leads

MAX_SAVED_PER_SEARCH = 100
_VALID_PROPERTY_TYPES = set(FIELD_POLICIES["property_type"].options or ())


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _check_safe_url(value: HttpUrl | None) -> HttpUrl | None:
    if value is not None and (value.username or value.password):
        raise ValueError("Reference link cannot contain credentials.")
    return value


def _check_property_type(value: str | None) -> str | None:
    if value is not None and value not in _VALID_PROPERTY_TYPES:
        raise ValueError("Property type must be in the preference catalog.")
    return value


class SaveResearchOfferInput(_Input):
    origin: Literal["RESEARCH"] = "RESEARCH"
    request_id: UUID | None = None
    job_id: UUID
    offer_key: str = Field(min_length=1, max_length=512)
    note: str = Field(default="", max_length=2_000)


class SaveManualOfferInput(_Input):
    origin: Literal["MANUAL"] = "MANUAL"
    request_id: UUID | None = None
    title: str = Field(min_length=1, max_length=240)
    url: HttpUrl | None = None
    address: str | None = Field(default=None, max_length=300)
    rent_vnd: int | None = Field(default=None, ge=1, le=1_000_000_000)
    room_fee_vnd: int = Field(default=0, ge=0, le=200_000_000)
    person_fee_vnd: int = Field(default=0, ge=0, le=200_000_000)
    floor_area_m2: float | None = Field(default=None, gt=0, le=10_000)
    property_type: str | None = None
    source_text: str = Field(default="", max_length=12_000)
    note: str = Field(default="", max_length=2_000)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: HttpUrl | None):
        return _check_safe_url(value)

    @field_validator("property_type")
    @classmethod
    def validate_property_type(cls, value: str | None):
        return _check_property_type(value)


SaveOfferInput = Annotated[
    SaveResearchOfferInput | SaveManualOfferInput, Field(discriminator="origin")
]


class UpdateSavedOfferInput(_Input):
    note: str | None = Field(default=None, max_length=2_000)
    status: Literal["SAVED", "DISMISSED"] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=240)
    url: HttpUrl | None = None
    address: str | None = Field(default=None, max_length=300)
    rent_vnd: int | None = Field(default=None, ge=1, le=1_000_000_000)
    room_fee_vnd: int | None = Field(default=None, ge=0, le=200_000_000)
    person_fee_vnd: int | None = Field(default=None, ge=0, le=200_000_000)
    floor_area_m2: float | None = Field(default=None, gt=0, le=10_000)
    property_type: str | None = None
    source_text: str | None = Field(default=None, max_length=12_000)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: HttpUrl | None):
        return _check_safe_url(value)

    @field_validator("property_type")
    @classmethod
    def validate_property_type(cls, value: str | None):
        return _check_property_type(value)

    @model_validator(mode="after")
    def require_any_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        return self


_MANUAL_ONLY_FIELDS = {
    "title",
    "url",
    "address",
    "rent_vnd",
    "room_fee_vnd",
    "person_fee_vnd",
    "floor_area_m2",
    "property_type",
    "source_text",
}


def _normalize_url(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc:
        return None
    path = parts.path.rstrip("/") or "/"
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}{path}"


def _normalize_address(address: str | None) -> str | None:
    if not address:
        return None
    cleaned = " ".join(unicodedata.normalize("NFC", address).casefold().split())
    cleaned = re.sub(r"[,.;]+", " ", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned if len(cleaned) >= 4 else None


def _compose_lead_address(lead: dict) -> str | None:
    parts = [
        lead.get("street_address"),
        lead.get("published_ward"),
        lead.get("published_district") or lead.get("published_locality"),
        lead.get("published_region"),
    ]
    joined = ", ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())
    return joined[:300] if joined else None


def _build_assessment_lead(row: SavedOffer, expired: bool) -> Lead | None:
    if row.origin == "RESEARCH":
        if expired or not row.lead_snapshot:
            return None
        try:
            return Lead.model_validate(row.lead_snapshot)
        except ValidationError:
            return None
    # Manual entries are evaluated transparently on user-provided numbers only.
    # Missing fees stay unknown (fee_coverage_quote=None), never assumed to be 0.
    rent = row.rent_vnd or 0
    return Lead(
        url=row.url or f"manual://saved/{row.id}",
        title=row.title,
        source=row.source or "Tự nhập",
        price_quote=f"{row.rent_vnd:,} ₫/tháng" if row.rent_vnd else "",
        rent_vnd=rent,
        detail_price_quote=f"{row.rent_vnd:,} ₫/tháng" if row.rent_vnd else None,
        evidence="MONTHLY_MENTION" if row.rent_vnd else "UNVERIFIED",
        street_address=row.address,
        floor_area_m2=row.floor_area_m2,
        area_locator="manual.input" if row.floor_area_m2 is not None else None,
        area_excerpt=f"{row.floor_area_m2:g} m²" if row.floor_area_m2 is not None else None,
        published_property_type=row.property_type,
        property_type_locator="manual.input" if row.property_type else None,
        room_fee_vnd=row.room_fee_vnd,
        person_fee_vnd=row.person_fee_vnd,
        availability="UNCONFIRMED",
    )


def _detect_duplicates(rows: list[SavedOffer]) -> dict[str, list[dict]]:
    """Flag possible duplicates among saved rows without ever merging or deleting them."""
    active = [r for r in rows if r.status == "SAVED"]
    warnings: dict[str, list[dict]] = {r.id: [] for r in rows}
    norm_urls = {r.id: _normalize_url(r.url) for r in active}
    norm_addrs = {r.id: _normalize_address(r.address) for r in active}
    flagged_urls = {
        r.id: {
            u
            for raw in (r.lead_snapshot.get("possible_duplicate_urls") or [])
            if isinstance(raw, str) and (u := _normalize_url(raw))
        }
        for r in active
    }
    for i, left in enumerate(active):
        for right in active[i + 1 :]:
            reason = None
            if norm_urls[left.id] and norm_urls[left.id] == norm_urls[right.id]:
                reason = "SAME_URL"
            elif (
                norm_urls[right.id] in flagged_urls[left.id]
                or norm_urls[left.id] in flagged_urls[right.id]
            ):
                reason = "SOURCE_FLAGGED"
            elif (
                norm_addrs[left.id]
                and norm_addrs[left.id] == norm_addrs[right.id]
                and left.floor_area_m2 is not None
                and right.floor_area_m2 is not None
                and abs(left.floor_area_m2 - right.floor_area_m2) <= 1.0
            ):
                reason = "SAME_ADDRESS_AND_AREA"
            if reason:
                warnings[left.id].append(
                    {"saved_id": right.id, "title": right.title, "reason": reason}
                )
                warnings[right.id].append(
                    {"saved_id": left.id, "title": left.title, "reason": reason}
                )
    return warnings


def _diff_fields(items: list[dict]) -> list[str]:
    active = [item for item in items if item["status"] == "SAVED"]
    if len(active) < 2:
        return []
    checks = {
        "match_group": [item.get("match_group") for item in active],
        "rent_vnd": [item.get("rent_vnd") for item in active],
        "fixed_fees_vnd": [
            (item.get("room_fee_vnd", 0), item.get("person_fee_vnd", 0)) for item in active
        ],
        "monthly_floor": [(item.get("cost") or {}).get("monthly_floor") for item in active],
        "headroom_vnd": [(item.get("cost") or {}).get("headroom_vnd") for item in active],
        "floor_area_m2": [item.get("floor_area_m2") for item in active],
        "address": [item.get("address") for item in active],
        "property_type": [item.get("property_type") for item in active],
    }
    return [name for name, values in checks.items() if len(set(values)) > 1]


class SavedOfferService:
    def __init__(self, sessions, preferences: PreferenceService):
        self.sessions = sessions
        self.preferences = preferences

    def _serialize(
        self,
        rows: list[SavedOffer],
        profile: dict,
        *,
        now: float | None = None,
    ) -> dict:
        current_time = time.time() if now is None else now
        dup_warnings = _detect_duplicates(rows)
        document = profile["profile"]
        area = document["items"].get("location.area", {}).get("value")
        leads_by_id: dict[str, Lead] = {}
        expired_map: dict[str, bool] = {}
        for row in rows:
            expired = (
                row.origin == "RESEARCH"
                and row.expires_at is not None
                and current_time >= row.expires_at
            )
            expired_map[row.id] = expired
            lead = _build_assessment_lead(row, expired)
            if lead is not None:
                leads_by_id[row.id] = lead
        assessed_map: dict[str, Lead] = {}
        if leads_by_id:
            keys = list(leads_by_id)
            evaluated = assess_leads([leads_by_id[k] for k in keys], document, area)
            assessed_map = dict(zip(keys, evaluated, strict=True))

        serialized = []
        for row in rows:
            expired = expired_map[row.id]
            lead = assessed_map.get(row.id)
            snapshot = None
            if row.origin == "MANUAL":
                snapshot = {"source_text": row.lead_snapshot.get("source_text", "")}
            elif not expired and row.lead_snapshot:
                snapshot = {
                    "price_quote": row.lead_snapshot.get("price_quote"),
                    "detail_price_quote": row.lead_snapshot.get("detail_price_quote"),
                    "fee_coverage_quote": row.lead_snapshot.get("fee_coverage_quote"),
                    "offer_excerpt": row.lead_snapshot.get("offer_excerpt"),
                    "availability": row.lead_snapshot.get("availability"),
                    "room_code": row.lead_snapshot.get("room_code"),
                    "posted_on": row.lead_snapshot.get("posted_on"),
                    "observed_at": row.lead_snapshot.get("observed_at"),
                }
            serialized.append(
                {
                    "id": row.id,
                    "search_id": row.search_id,
                    "origin": row.origin,
                    "status": row.status,
                    "source_job_id": row.source_job_id,
                    "offer_key": row.offer_key,
                    "title": row.title,
                    "url": None if expired else row.url,
                    "source": row.source,
                    "address": None if expired else row.address,
                    "floor_area_m2": None if expired else row.floor_area_m2,
                    "rent_vnd": None if expired else row.rent_vnd,
                    "room_fee_vnd": 0 if expired else row.room_fee_vnd,
                    "person_fee_vnd": 0 if expired else row.person_fee_vnd,
                    "property_type": None if expired else row.property_type,
                    "note": row.note,
                    "source_expired": expired,
                    "expires_at": row.expires_at,
                    "created_at": row.created_at,
                    "updated_at": row.updated_at,
                    "source_details": snapshot,
                    "match_group": lead.match_group if lead else None,
                    "cost": lead.cost.model_dump() if lead and lead.cost else None,
                    "criteria_gaps": (
                        [gap.model_dump() for gap in lead.criteria_gaps] if lead else []
                    ),
                    "criteria_findings": (
                        [finding.model_dump() for finding in lead.criteria_findings] if lead else []
                    ),
                    "duplicate_warnings": dup_warnings[row.id],
                }
            )
        return {
            "search_id": rows[0].search_id if rows else None,
            "versions": profile["versions"],
            "offers": serialized,
            "diff_fields": _diff_fields(serialized),
        }

    def list(self, owner: str, search_id: str, *, include_dismissed: bool = True) -> dict:
        profile = self.preferences.read(owner, search_id)
        if profile is None:
            raise ChatError(403, "FORBIDDEN", "Bạn không có quyền truy cập đợt tìm nhà này.")
        with self.sessions() as db:
            stmt = (
                select(SavedOffer)
                .where(SavedOffer.owner_id == owner, SavedOffer.search_id == search_id)
                .order_by(SavedOffer.created_at.desc(), SavedOffer.id.desc())
            )
            if not include_dismissed:
                stmt = stmt.where(SavedOffer.status == "SAVED")
            rows = list(db.scalars(stmt))
        result = self._serialize(rows, profile)
        result["search_id"] = search_id
        return result

    def save(self, owner: str, search_id: str, body: SaveOfferInput) -> dict:
        req_id = str(body.request_id) if body.request_id else None
        payload_hash = fingerprint(
            [search_id, body.model_dump(mode="json", exclude={"request_id"})]
        )
        with self.sessions.begin() as db:
            lock_account(db, owner)
            if self.preferences.owned_search(db, owner, search_id) is None:
                raise ChatError(403, "FORBIDDEN", "Bạn không có quyền truy cập đợt tìm nhà này.")
            if req_id:
                replayed = db.scalar(
                    select(SavedOffer).where(
                        SavedOffer.owner_id == owner, SavedOffer.request_id == req_id
                    )
                )
                if replayed is not None:
                    if replayed.fingerprint != payload_hash:
                        raise ChatError(
                            409,
                            "REQUEST_CONFLICT",
                            "Mã yêu cầu đã được dùng cho thao tác lưu phòng khác.",
                        )
                    target_id = replayed.id
                    profile = self.preferences.snapshot(self.preferences.rows(db, owner, search_id))
                    rows = list(
                        db.scalars(
                            select(SavedOffer)
                            .where(SavedOffer.owner_id == owner, SavedOffer.search_id == search_id)
                            .order_by(SavedOffer.created_at.desc(), SavedOffer.id.desc())
                        )
                    )
                    serialized = self._serialize(rows, profile)
                    return next(item for item in serialized["offers"] if item["id"] == target_id)

            if isinstance(body, SaveResearchOfferInput):
                row = self._save_research_offer(db, owner, search_id, body, req_id, payload_hash)
            else:
                row = self._save_manual_offer(db, owner, search_id, body, req_id, payload_hash)
            db.flush()
            profile = self.preferences.snapshot(self.preferences.rows(db, owner, search_id))
            rows = list(
                db.scalars(
                    select(SavedOffer)
                    .where(SavedOffer.owner_id == owner, SavedOffer.search_id == search_id)
                    .order_by(SavedOffer.created_at.desc(), SavedOffer.id.desc())
                )
            )
            serialized = self._serialize(rows, profile)
            return next(item for item in serialized["offers"] if item["id"] == row.id)

    def _check_capacity(self, db, owner: str, search_id: str) -> None:
        existing_count = len(
            list(
                db.scalars(
                    select(SavedOffer.id).where(
                        SavedOffer.owner_id == owner, SavedOffer.search_id == search_id
                    )
                )
            )
        )
        if existing_count >= MAX_SAVED_PER_SEARCH:
            raise ChatError(
                409,
                "SAVED_LIMIT_REACHED",
                f"Mỗi đợt tìm lưu tối đa {MAX_SAVED_PER_SEARCH} phòng. Hãy xóa bớt phòng cũ.",
            )

    def _save_research_offer(
        self,
        db,
        owner: str,
        search_id: str,
        body: SaveResearchOfferInput,
        req_id: str | None,
        payload_hash: str,
    ) -> SavedOffer:
        job = db.get(ResearchJob, str(body.job_id))
        if job is None or job.owner_id != owner or job.search_id != search_id:
            raise ChatError(404, "JOB_NOT_FOUND", "Không tìm thấy lượt tìm kiếm thuộc đợt này.")
        now = time.time()
        if job.status == "EXPIRED" or (job.expires_at is not None and now >= job.expires_at):
            raise ChatError(410, "REPORT_EXPIRED", "Kết quả nguồn đã hết hạn, không thể lưu mới.")
        report = job.report or {}
        candidates = [*(report.get("leads") or []), *(report.get("uncertain") or [])]
        matched = [
            item
            for item in candidates
            if (item.get("offer_id") or item.get("url")) == body.offer_key
        ]
        if not matched:
            raise ChatError(404, "OFFER_NOT_FOUND", "Không tìm thấy tin trong lượt tìm này.")
        lead = matched[0]
        existing = db.scalar(
            select(SavedOffer).where(
                SavedOffer.owner_id == owner,
                SavedOffer.search_id == search_id,
                SavedOffer.offer_key == body.offer_key,
            )
        )
        if existing is not None:
            existing.status = "SAVED"
            if body.note:
                existing.note = body.note
            existing.updated_at = now
            return existing
        self._check_capacity(db, owner, search_id)
        row = SavedOffer(
            id=uid(),
            owner_id=owner,
            search_id=search_id,
            origin="RESEARCH",
            status="SAVED",
            source_job_id=job.id,
            offer_key=body.offer_key,
            request_id=req_id,
            fingerprint=payload_hash,
            title=str(lead.get("title") or "Phòng thuê")[:240],
            url=lead.get("url"),
            source=str(lead.get("source") or "Nguồn tìm kiếm")[:120],
            address=_compose_lead_address(lead),
            floor_area_m2=lead.get("floor_area_m2"),
            rent_vnd=lead.get("rent_vnd") if lead.get("evidence") == "MONTHLY_MENTION" else None,
            room_fee_vnd=int(lead.get("room_fee_vnd") or 0),
            person_fee_vnd=int(lead.get("person_fee_vnd") or 0),
            property_type=lead.get("published_property_type"),
            lead_snapshot=dict(lead),
            note=body.note,
            expires_at=job.expires_at,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        return row

    def _save_manual_offer(
        self,
        db,
        owner: str,
        search_id: str,
        body: SaveManualOfferInput,
        req_id: str | None,
        payload_hash: str,
    ) -> SavedOffer:
        self._check_capacity(db, owner, search_id)
        now = time.time()
        saved_id = uid()
        row = SavedOffer(
            id=saved_id,
            owner_id=owner,
            search_id=search_id,
            origin="MANUAL",
            status="SAVED",
            source_job_id=None,
            offer_key=f"manual:{req_id or saved_id}",
            request_id=req_id,
            fingerprint=payload_hash,
            title=body.title,
            url=str(body.url) if body.url else None,
            source="Tự nhập",
            address=body.address,
            floor_area_m2=body.floor_area_m2,
            rent_vnd=body.rent_vnd,
            room_fee_vnd=body.room_fee_vnd,
            person_fee_vnd=body.person_fee_vnd,
            property_type=body.property_type,
            lead_snapshot={"source_text": body.source_text},
            note=body.note,
            expires_at=None,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        return row

    def update(self, owner: str, saved_id: str, body: UpdateSavedOfferInput) -> dict:
        with self.sessions.begin() as db:
            lock_account(db, owner)
            row = db.get(SavedOffer, saved_id)
            if row is None or row.owner_id != owner:
                raise ChatError(404, "SAVED_OFFER_NOT_FOUND", "Không tìm thấy phòng đã lưu.")
            if row.origin != "MANUAL" and body.model_fields_set.intersection(_MANUAL_ONLY_FIELDS):
                raise ChatError(
                    422,
                    "SOURCE_READ_ONLY",
                    "Chỉ có thể sửa ghi chú hoặc trạng thái với tin lưu từ nguồn tìm kiếm.",
                )
            if "note" in body.model_fields_set and body.note is not None:
                row.note = body.note
            if "status" in body.model_fields_set and body.status is not None:
                row.status = body.status
            if row.origin == "MANUAL":
                for field_name in (
                    "title",
                    "address",
                    "rent_vnd",
                    "room_fee_vnd",
                    "person_fee_vnd",
                    "floor_area_m2",
                    "property_type",
                ):
                    if field_name in body.model_fields_set:
                        setattr(row, field_name, getattr(body, field_name))
                if "url" in body.model_fields_set:
                    row.url = str(body.url) if body.url else None
                if "source_text" in body.model_fields_set and body.source_text is not None:
                    row.lead_snapshot = {**row.lead_snapshot, "source_text": body.source_text}
            row.updated_at = time.time()
            search_id = row.search_id
            profile = self.preferences.snapshot(self.preferences.rows(db, owner, search_id))
            rows = list(
                db.scalars(
                    select(SavedOffer)
                    .where(SavedOffer.owner_id == owner, SavedOffer.search_id == search_id)
                    .order_by(SavedOffer.created_at.desc(), SavedOffer.id.desc())
                )
            )
            serialized = self._serialize(rows, profile)
            return next(item for item in serialized["offers"] if item["id"] == row.id)

    def delete(self, owner: str, saved_id: str) -> dict:
        with self.sessions.begin() as db:
            lock_account(db, owner)
            row = db.get(SavedOffer, saved_id)
            if row is None or row.owner_id != owner:
                raise ChatError(404, "SAVED_OFFER_NOT_FOUND", "Không tìm thấy phòng đã lưu.")
            db.delete(row)
        return {"status": "DELETED", "id": saved_id}


def mount_saved_offers(app: FastAPI, service: SavedOfferService, principal) -> None:
    @app.get("/v1/saved-offers")
    def list_saved_offers(
        search_id: UUID,
        include_dismissed: bool = True,
        owner: str = Depends(principal),
    ):
        return service.list(owner, str(search_id), include_dismissed=include_dismissed)

    @app.post("/v1/saved-offers", status_code=201)
    def save_offer(search_id: UUID, body: SaveOfferInput, owner: str = Depends(principal)):
        return service.save(owner, str(search_id), body)

    @app.patch("/v1/saved-offers/{saved_id}")
    def update_saved_offer(
        saved_id: UUID, body: UpdateSavedOfferInput, owner: str = Depends(principal)
    ):
        return service.update(owner, str(saved_id), body)

    @app.delete("/v1/saved-offers/{saved_id}")
    def delete_saved_offer(saved_id: UUID, owner: str = Depends(principal)):
        return service.delete(owner, str(saved_id))
