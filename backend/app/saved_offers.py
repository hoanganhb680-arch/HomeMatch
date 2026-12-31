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
    StrictBool,
    StrictInt,
    ValidationError,
    field_validator,
    model_validator,
)
from sqlalchemy import select

from .chat import ChatError
from .cost_model import VehicleType
from .db import ResearchJob, SavedOffer, lock_saved_offer, lock_search, uid
from .decision_support import (
    DEFAULT_UNCERTAINTY_POLICY,
    AnswerSource,
    DecisionScenario,
    OfferFacts,
    SimulatedFees,
    UncertaintyPolicy,
    analyze_decision,
    default_scenario_from_profile,
)
from .dedup_engine import score_record_pair
from .domain import FIELD_POLICIES
from .legal_tariffs import extract_metered_electricity_vnd
from .listing_evidence import Lead
from .listing_intake import parse_manual_listing_text
from .multimodal_intake import MAX_MULTIMODAL_IMAGES, parse_multimodal_listing
from .preferences import PreferenceService, fingerprint
from .research_matching import assess_leads
from .settings import Settings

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
        non_nullable = ("title", "room_fee_vnd", "person_fee_vnd", "note", "status", "source_text")
        for field_name in non_nullable:
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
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
_COST_ANSWER_FIELDS = {"utilities_vnd", "parking_fee_vnd", "deposit_vnd", "first_month_rent_vnd"}
_BOOLEAN_POLICY_FIELDS = {k for k, p in FIELD_POLICIES.items() if p.kind == "boolean"}
_MAX_ANSWER_HISTORY = 20


class DecisionRequest(_Input):
    occupants: int | None = Field(default=None, ge=1, le=20)
    budget_cap_vnd: int | None = Field(default=None, ge=1, le=1_000_000_000)
    cost_scope: Literal["RENT_ONLY", "TOTAL_COST", "UNSPECIFIED"] | None = None
    vehicle_type: VehicleType | None = None
    vehicle_count: int | None = Field(default=None, ge=0, le=10)
    max_commute_minutes: int | None = Field(default=None, ge=1, le=180)
    criteria_weights: dict[str, float] | None = None
    offer_ids: list[UUID] | None = Field(default=None, max_length=50)
    simulated_fees: dict[str, SimulatedFees] = Field(default_factory=dict, max_length=50)


class ParseManualTextInput(_Input):
    text: str = Field(min_length=1, max_length=12_000)
    url: HttpUrl | None = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: HttpUrl | None):
        return _check_safe_url(value)


class MultimodalImageInput(_Input):
    filename: str = Field(default="image.png", min_length=1, max_length=120)
    mime_type: Literal["image/png", "image/jpeg", "image/webp"] = "image/png"
    data_base64: str = Field(min_length=8, max_length=6_000_000)
    ocr_hint: str = Field(default="", max_length=4_000)
    caption: str = Field(default="", max_length=1_000)


class ParseMultimodalInput(_Input):
    text: str = Field(default="", max_length=16_000)
    url: HttpUrl | None = None
    images: list[MultimodalImageInput] = Field(
        default_factory=list, max_length=MAX_MULTIMODAL_IMAGES
    )

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: HttpUrl | None):
        return _check_safe_url(value)

    @model_validator(mode="after")
    def require_text_or_images(self):
        if not self.text and not self.images:
            raise ValueError("Provide text or at least one image.")
        return self


class RecordAnswerInput(_Input):
    field: str = Field(min_length=1, max_length=64)
    value: StrictInt | StrictBool
    source: AnswerSource = "LANDLORD_REPLY"
    quote: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_field_and_value(self):
        if self.field in _COST_ANSWER_FIELDS:
            if isinstance(self.value, bool) or not isinstance(self.value, int) or self.value < 0:
                raise ValueError("Cost answer must be a non-negative integer in VND.")
            if self.value > 1_000_000_000:
                raise ValueError("Cost answer exceeds supported range.")
            return self
        if self.field in _BOOLEAN_POLICY_FIELDS:
            if not isinstance(self.value, bool):
                raise ValueError("Criterion answer must be true or false.")
            return self
        raise ValueError("Unsupported decision answer field.")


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
        evidence="MONTHLY_MENTION" if row.rent_vnd else "UNCERTAIN_DETAIL",
        street_address=row.address,
        floor_area_m2=row.floor_area_m2,
        area_locator="manual.input" if row.floor_area_m2 is not None else "",
        area_excerpt=f"{row.floor_area_m2:g} m²" if row.floor_area_m2 is not None else None,
        published_property_type=row.property_type,
        property_type_locator="manual.input" if row.property_type else None,
        room_fee_vnd=row.room_fee_vnd,
        person_fee_vnd=row.person_fee_vnd,
        availability="UNCONFIRMED",
    )


def _safe_answers(snap: dict | None) -> dict[str, dict]:
    if not isinstance(snap, dict):
        return {}
    raw = snap.get("decision_answers")
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, dict)}


def _safe_history(snap: dict | None) -> list[dict]:
    if not isinstance(snap, dict):
        return []
    raw = snap.get("decision_history")
    if not isinstance(raw, list):
        return []
    return [entry for entry in raw if isinstance(entry, dict)]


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
            extra: dict = {}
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
            else:
                scored = score_record_pair(
                    {
                        "id": left.id,
                        "url": left.url,
                        "address": left.address,
                        "floor_area_m2": left.floor_area_m2,
                        "rent_vnd": left.rent_vnd,
                        "property_type": left.property_type,
                        "image_phash": left.image_phash,
                    },
                    {
                        "id": right.id,
                        "url": right.url,
                        "address": right.address,
                        "floor_area_m2": right.floor_area_m2,
                        "rent_vnd": right.rent_vnd,
                        "property_type": right.property_type,
                        "image_phash": right.image_phash,
                    },
                )
                if scored["match_probability"] >= 0.85:
                    reason = (
                        "VISUAL_AND_STRUCTURED_MATCH"
                        if scored["channel"] == "STRUCTURED_AND_VISUAL"
                        else "VISUAL_DUPLICATE_PHOTO"
                        if scored["channel"] == "VISUAL_PHASH"
                        else "PROBABILISTIC_MATCH"
                    )
                    extra = {
                        "match_probability": scored["match_probability"],
                        "channel": scored["channel"],
                        "waterfall_weights": scored["waterfall_weights"],
                    }
            if reason:
                warnings[left.id].append(
                    {"saved_id": right.id, "title": right.title, "reason": reason, **extra}
                )
                warnings[right.id].append(
                    {"saved_id": left.id, "title": left.title, "reason": reason, **extra}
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
    def __init__(self, sessions, preferences: PreferenceService, settings: Settings | None = None):
        self.sessions = sessions
        self.preferences = preferences
        self.max_saved_per_search = (
            settings.saved_limit_per_search if settings else MAX_SAVED_PER_SEARCH
        )
        self.max_answer_history = settings.answer_history_limit if settings else _MAX_ANSWER_HISTORY
        self.uncertainty_policy = (
            UncertaintyPolicy.from_settings(settings) if settings else DEFAULT_UNCERTAINTY_POLICY
        )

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
                    "recorded_answers": _safe_answers(row.lead_snapshot),
                    "can_undo_answer": bool(_safe_history(row.lead_snapshot)),
                }
            )
        return {
            "search_id": rows[0].search_id if rows else None,
            "versions": profile["versions"],
            "offers": serialized,
            "diff_fields": _diff_fields(serialized),
        }

    def list_offers(self, owner: str, search_id: str, *, include_dismissed: bool = True) -> dict:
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
            if lock_search(db, owner, search_id) is None:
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
        if existing_count >= self.max_saved_per_search:
            raise ChatError(
                409,
                "SAVED_LIMIT_REACHED",
                f"Mỗi đợt tìm lưu tối đa {self.max_saved_per_search} phòng. Hãy xóa bớt phòng cũ.",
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
            rent_vnd=(
                lead.get("rent_vnd")
                if lead.get("evidence") == "MONTHLY_MENTION"
                and isinstance(lead.get("rent_vnd"), int)
                and lead.get("rent_vnd") > 0
                else None
            ),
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
            row = lock_saved_offer(db, owner, saved_id)
            if row is None:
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
            row = lock_saved_offer(db, owner, saved_id)
            if row is None:
                raise ChatError(404, "SAVED_OFFER_NOT_FOUND", "Không tìm thấy phòng đã lưu.")
            db.delete(row)
        return {"status": "DELETED", "id": saved_id}

    def _to_offer_facts(
        self, rows: list[SavedOffer], serialized_offers: list[dict]
    ) -> list[OfferFacts]:
        by_id = {row.id: row for row in rows}
        facts: list[OfferFacts] = []
        for item in serialized_offers:
            if item["status"] != "SAVED":
                continue
            row = by_id[item["id"]]
            snap = row.lead_snapshot or {}
            raw_text = " ".join(
                str(part)
                for part in (
                    snap.get("source_text"),
                    snap.get("offer_excerpt"),
                    snap.get("fee_coverage_quote"),
                    row.note,
                )
                if part
            )
            elec_unit = (
                snap.get("electricity_unit_vnd")
                if isinstance(snap.get("electricity_unit_vnd"), int)
                else extract_metered_electricity_vnd(raw_text)
            )
            facts.append(
                OfferFacts(
                    saved_id=row.id,
                    title=row.title,
                    rent_vnd=item["rent_vnd"],
                    room_fee_vnd=item["room_fee_vnd"],
                    person_fee_vnd=item["person_fee_vnd"],
                    floor_area_m2=item["floor_area_m2"],
                    source_expired=item["source_expired"],
                    match_group=item["match_group"],
                    criteria_gaps=item["criteria_gaps"],
                    fee_coverage_quote=(
                        None if item["source_expired"] else snap.get("fee_coverage_quote")
                    ),
                    recorded_answers=_safe_answers(snap),
                    answer_history_depth=len(_safe_history(snap)),
                    availability=None if item["source_expired"] else snap.get("availability"),
                    property_type=item.get("property_type"),
                    electricity_unit_vnd=None if item["source_expired"] else elec_unit,
                    commute_minutes=(
                        snap.get("commute_minutes")
                        if isinstance(snap.get("commute_minutes"), (int, float))
                        else None
                    ),
                    soft_match_score=(
                        snap.get("soft_match_score")
                        if isinstance(snap.get("soft_match_score"), (int, float))
                        else None
                    ),
                    trust_score=(
                        snap.get("trust_score")
                        if isinstance(snap.get("trust_score"), (int, float))
                        else None
                    ),
                )
            )
        return facts

    def _build_scenario(self, profile: dict, body: DecisionRequest | None) -> DecisionScenario:
        base = default_scenario_from_profile(profile)
        if body is None:
            return base
        return DecisionScenario(
            occupants=body.occupants if body.occupants is not None else base.occupants,
            budget_cap_vnd=(
                body.budget_cap_vnd
                if "budget_cap_vnd" in body.model_fields_set
                else base.budget_cap_vnd
            ),
            cost_scope=body.cost_scope if body.cost_scope is not None else base.cost_scope,
            vehicle_type=(
                body.vehicle_type if body.vehicle_type is not None else base.vehicle_type
            ),
            vehicle_count=(
                body.vehicle_count if body.vehicle_count is not None else base.vehicle_count
            ),
            max_commute_minutes=(
                body.max_commute_minutes
                if body.max_commute_minutes is not None
                else base.max_commute_minutes
            ),
            criteria_weights=(
                body.criteria_weights
                if body.criteria_weights is not None
                else base.criteria_weights
            ),
            simulated_fees=body.simulated_fees,
        )

    @staticmethod
    def _rank_change_summary(
        title: str, before_entry: dict | None, after_entry: dict | None, *, undone: bool = False
    ) -> dict:
        before_rank = before_entry["rank"] if before_entry else None
        after_rank = after_entry["rank"] if after_entry else None
        before_group = before_entry["effective_group"] if before_entry else None
        after_group = after_entry["effective_group"] if after_entry else None
        if undone:
            text = f"Đã hoàn tác phản hồi gần nhất cho “{title}”."
        elif before_group != "EXCLUDED" and after_group == "EXCLUDED":
            text = f"“{title}” chuyển sang nhóm không đạt (tổng chi vượt trần hoặc trái tiêu chí bắt buộc)."
        elif before_group == "EXCLUDED" and after_group != "EXCLUDED":
            text = f"“{title}” quay lại danh sách ứng viên (hạng #{after_rank})."
        elif before_rank is not None and after_rank is not None and before_rank != after_rank:
            direction = "tăng" if after_rank < before_rank else "giảm"
            text = f"“{title}” {direction} từ hạng #{before_rank} sang hạng #{after_rank}."
        else:
            text = f"Đã ghi nhận phản hồi cho “{title}”; thứ hạng hiện giữ nguyên (#{after_rank})."
        return {
            "saved_id": after_entry["saved_id"] if after_entry else None,
            "before_rank": before_rank,
            "after_rank": after_rank,
            "before_group": before_group,
            "after_group": after_group,
            "explanation": text,
        }

    def analyze(self, owner: str, search_id: str, body: DecisionRequest | None = None) -> dict:
        profile = self.preferences.read(owner, search_id)
        if profile is None:
            raise ChatError(403, "FORBIDDEN", "Bạn không có quyền truy cập đợt tìm nhà này.")
        with self.sessions() as db:
            rows = list(
                db.scalars(
                    select(SavedOffer)
                    .where(
                        SavedOffer.owner_id == owner,
                        SavedOffer.search_id == search_id,
                        SavedOffer.status == "SAVED",
                    )
                    .order_by(SavedOffer.created_at.desc(), SavedOffer.id.desc())
                )
            )
        if body and body.offer_ids:
            wanted = {str(x) for x in body.offer_ids}
            rows = [r for r in rows if r.id in wanted]
        serialized = self._serialize(rows, profile)
        facts = self._to_offer_facts(rows, serialized["offers"])
        scenario = self._build_scenario(profile, body)
        result = analyze_decision(facts, profile, scenario, policy=self.uncertainty_policy)
        result["search_id"] = search_id
        return result

    @staticmethod
    def _ensure_answerable(row: SavedOffer) -> None:
        if row.status != "SAVED":
            raise ChatError(
                409,
                "OFFER_DISMISSED",
                "Phòng đã loại tạm; hãy khôi phục trước khi cập nhật hoặc hoàn tác phản hồi.",
            )
        if (
            row.origin == "RESEARCH"
            and row.expires_at is not None
            and time.time() >= row.expires_at
        ):
            raise ChatError(
                410,
                "REPORT_EXPIRED",
                "Dữ liệu nguồn đã hết hạn sau TTL, không thể cập nhật phản hồi.",
            )

    def record_answer(self, owner: str, saved_id: str, body: RecordAnswerInput) -> dict:
        with self.sessions.begin() as db:
            row = lock_saved_offer(db, owner, saved_id)
            if row is None:
                raise ChatError(404, "SAVED_OFFER_NOT_FOUND", "Không tìm thấy phòng đã lưu.")
            self._ensure_answerable(row)
            search_id = row.search_id
            profile = self.preferences.snapshot(self.preferences.rows(db, owner, search_id))
            all_rows = list(
                db.scalars(
                    select(SavedOffer)
                    .where(
                        SavedOffer.owner_id == owner,
                        SavedOffer.search_id == search_id,
                        SavedOffer.status == "SAVED",
                    )
                    .order_by(SavedOffer.created_at.desc(), SavedOffer.id.desc())
                )
            )
            before_analysis = analyze_decision(
                self._to_offer_facts(all_rows, self._serialize(all_rows, profile)["offers"]),
                profile,
                policy=self.uncertainty_policy,
            )
            before_entry = next(
                (r for r in before_analysis["ranked_offers"] if r["saved_id"] == saved_id), None
            )

            snap = dict(row.lead_snapshot) if isinstance(row.lead_snapshot, dict) else {}
            previous_answers = _safe_answers(snap)
            history = _safe_history(snap)
            history.append(previous_answers)
            history = history[-self.max_answer_history :]
            updated_answers = {
                **previous_answers,
                body.field: {
                    "field": body.field,
                    "value": body.value,
                    "source": body.source,
                    "quote": body.quote,
                    "recorded_at": time.time(),
                },
            }
            snap["decision_answers"] = updated_answers
            snap["decision_history"] = history
            row.lead_snapshot = snap
            row.updated_at = time.time()
            db.flush()

            after_analysis = analyze_decision(
                self._to_offer_facts(all_rows, self._serialize(all_rows, profile)["offers"]),
                profile,
                policy=self.uncertainty_policy,
            )
            after_entry = next(
                (r for r in after_analysis["ranked_offers"] if r["saved_id"] == saved_id), None
            )
            return {
                "analysis": {**after_analysis, "search_id": search_id},
                "rank_change": self._rank_change_summary(row.title, before_entry, after_entry),
            }

    def undo_answer(self, owner: str, saved_id: str) -> dict:
        with self.sessions.begin() as db:
            row = lock_saved_offer(db, owner, saved_id)
            if row is None:
                raise ChatError(404, "SAVED_OFFER_NOT_FOUND", "Không tìm thấy phòng đã lưu.")
            self._ensure_answerable(row)
            snap = dict(row.lead_snapshot) if isinstance(row.lead_snapshot, dict) else {}
            history = _safe_history(snap)
            if not history:
                raise ChatError(409, "NOTHING_TO_UNDO", "Không có phản hồi nào để hoàn tác.")
            search_id = row.search_id
            profile = self.preferences.snapshot(self.preferences.rows(db, owner, search_id))
            all_rows = list(
                db.scalars(
                    select(SavedOffer)
                    .where(
                        SavedOffer.owner_id == owner,
                        SavedOffer.search_id == search_id,
                        SavedOffer.status == "SAVED",
                    )
                    .order_by(SavedOffer.created_at.desc(), SavedOffer.id.desc())
                )
            )
            before_analysis = analyze_decision(
                self._to_offer_facts(all_rows, self._serialize(all_rows, profile)["offers"]),
                profile,
                policy=self.uncertainty_policy,
            )
            before_entry = next(
                (r for r in before_analysis["ranked_offers"] if r["saved_id"] == saved_id), None
            )

            snap["decision_answers"] = history.pop()
            snap["decision_history"] = history
            row.lead_snapshot = snap
            row.updated_at = time.time()
            db.flush()

            after_analysis = analyze_decision(
                self._to_offer_facts(all_rows, self._serialize(all_rows, profile)["offers"]),
                profile,
                policy=self.uncertainty_policy,
            )
            after_entry = next(
                (r for r in after_analysis["ranked_offers"] if r["saved_id"] == saved_id), None
            )
            return {
                "analysis": {**after_analysis, "search_id": search_id},
                "rank_change": self._rank_change_summary(
                    row.title, before_entry, after_entry, undone=True
                ),
            }


def mount_saved_offers(app: FastAPI, service: SavedOfferService, principal) -> None:
    @app.get("/v1/saved-offers")
    def list_saved_offers(
        search_id: UUID,
        include_dismissed: bool = True,
        owner: str = Depends(principal),
    ):
        return service.list_offers(owner, str(search_id), include_dismissed=include_dismissed)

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

    @app.post("/v1/saved-offers:parse-text", dependencies=[Depends(principal)])
    def parse_saved_offer_text(body: ParseManualTextInput):
        return parse_manual_listing_text(body.text, url=str(body.url) if body.url else None)

    @app.post("/v1/saved-offers:parse-multimodal", dependencies=[Depends(principal)])
    def parse_saved_offer_multimodal(body: ParseMultimodalInput):
        try:
            return parse_multimodal_listing(
                text=body.text,
                url=str(body.url) if body.url else None,
                images=[img.model_dump() for img in body.images],
            )
        except ValueError as err:
            raise ChatError(422, "INVALID_MULTIMODAL_INPUT", str(err)) from err

    @app.post("/v1/saved-offers/decision")
    def analyze_saved_offers(
        search_id: UUID,
        body: DecisionRequest | None = None,
        owner: str = Depends(principal),
    ):
        return service.analyze(owner, str(search_id), body)

    @app.post("/v1/saved-offers/{saved_id}/answers")
    def record_offer_answer(
        saved_id: UUID,
        body: RecordAnswerInput,
        owner: str = Depends(principal),
    ):
        return service.record_answer(owner, str(saved_id), body)

    @app.post("/v1/saved-offers/{saved_id}/answers:undo")
    def undo_offer_answer(saved_id: UUID, owner: str = Depends(principal)):
        return service.undo_answer(owner, str(saved_id))
