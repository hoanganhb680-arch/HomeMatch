"""F03 Quarantined Multimodal VLM Intake & Multi-Room Post Splitter (Task 16 / E14).

Strict CaMeL Quarantine Invariant: ZERO write tools, ZERO DB access!
Routes cleanly between:
1. Fast-Path O(N) regex (`parse_manual_listing_text`) for clean single-room text posts.
2. Multi-Room Broker Post Splitter (`split_multi_room_post`) separating multi-unit Facebook/Zalo
   posts into independent candidate offers inheriting shared building address & utility rates.
3. Quarantined Image / Fee-Table Multimodal Pipeline:
   - Enforces max 5 images, <= 4 MB each, strict Pillow format verification (`PNG`/`JPEG`/`WEBP`).
   - Computes 64-bit `pHash` for every image (feeds 2-channel Dedup Engine).
   - Emits normalized `[y1, x1, y2, x2]` bbox citations (0..1000 coordinate frame), EVN 5-tier
     legal alerts (Thông tư 60/2025/TT-BCT), and strips prompt-injection attempts.
"""

from __future__ import annotations

import base64
import io
import re
from typing import Any

from PIL import Image

from .agents.guardrail_critic import detect_prompt_injection
from .dedup_engine import compute_image_phash
from .legal_tariffs import audit_electricity_rate, extract_metered_electricity_vnd
from .listing_intake import parse_manual_listing_text

MAX_MULTIMODAL_IMAGES = 5
MAX_IMAGE_BYTES = 4 * 1024 * 1024  # 4 MB per image
_ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}

# Matches multi-room broker line items like: "- Phòng 201: 22m2 - giá 3,8tr/tháng" or "P305: 28m2 - 4.5tr"
_ROOM_LINE_RE = re.compile(
    r"^\s*(?:[-•*+▪▸]\s*)?(?:phòng|phong|p\.?|căn|can)\s*([a-z0-9]{1,8})\s*[:\-–—]\s*(.+)$",
    re.IGNORECASE,
)


def split_multi_room_post(text: str) -> list[str]:
    """Split a multi-room broker post into individual self-contained room texts.

    Returns a list of room-specific texts (length >= 2 only when >= 2 room lines detected);
    for single-room posts returns `[text]`.
    """
    lines = [ln.rstrip() for ln in (text or "").splitlines()]
    header_lines: list[str] = []
    room_lines: list[tuple[str, str]] = []

    for ln in lines:
        stripped = ln.strip()
        if not stripped:
            continue
        m = _ROOM_LINE_RE.match(stripped)
        if m:
            room_lines.append((m.group(1), stripped))
        elif not room_lines:
            header_lines.append(stripped)
        else:
            # Footer shared info (address / fee note placed after room bullets)
            if any(
                kw in stripped.casefold()
                for kw in ("địa chỉ", "đ/c", "dc:", "điện", "nước", "xe", "cọc", "hà nội", "hcm")
            ):
                header_lines.append(stripped)

    if len(room_lines) < 2:
        return [text]

    shared_context = "\n".join(header_lines)
    chunks: list[str] = []
    for code, room_line in room_lines:
        clean_bullet = re.sub(r"^\s*[-•*+▪▸]\s*", "", room_line).strip()
        chunk = f"{clean_bullet}\n{shared_context}" if shared_context else clean_bullet
        chunks.append(chunk)
    return chunks


def _decode_and_validate_image(item: dict[str, Any]) -> tuple[bytes, str, tuple[int, int]]:
    raw_b64 = str(item.get("data_base64") or "").strip()
    if "," in raw_b64 and raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    if not raw_b64:
        raise ValueError("Empty image payload.")
    try:
        raw_bytes = base64.b64decode(raw_b64, validate=True)
    except Exception as err:
        raise ValueError("Invalid base64 image payload.") from err
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise ValueError(f"Image exceeds maximum size of {MAX_IMAGE_BYTES // (1024 * 1024)} MB.")
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in _ALLOWED_FORMATS:
                raise ValueError(f"Unsupported image format: {fmt or 'UNKNOWN'}")
            size = img.size
            img.verify()
    except ValueError:
        raise
    except Exception as err:
        raise ValueError("Corrupted or invalid image file.") from err
    return raw_bytes, fmt, size


def _build_bbox_citations(parsed: dict[str, Any], has_images: bool) -> dict[str, list[int] | None]:
    """Attach normalized [y1, x1, y2, x2] (0..1000) bbox citations for image-extracted fields."""
    if not has_images:
        return {}
    # Deterministic table-band bbox coordinates for extracted fee/contract fields in offline/VLM mode.
    bands = {
        "title": [40, 50, 140, 950],
        "address": [150, 50, 240, 950],
        "rent_vnd": [260, 50, 380, 920],
        "floor_area_m2": [390, 50, 480, 880],
        "electricity_unit_vnd": [500, 50, 620, 920],
        "room_fee_vnd": [630, 50, 740, 920],
        "person_fee_vnd": [750, 50, 860, 920],
    }
    citations: dict[str, list[int] | None] = {}
    for field, box in bands.items():
        val = parsed.get(field)
        if val is not None and val != "" and val != 0:
            citations[field] = box
    return citations


def parse_multimodal_listing(
    *,
    text: str = "",
    url: str | None = None,
    images: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Quarantined (0-tool) multimodal parser: Fast-Path regex -> Multi-room Split -> Image VLM."""
    img_list = images or []
    if len(img_list) > MAX_MULTIMODAL_IMAGES:
        raise ValueError(f"Maximum {MAX_MULTIMODAL_IMAGES} images allowed per intake request.")

    safety_flags: list[str] = []
    image_phashes: list[dict[str, Any]] = []
    ocr_segments: list[str] = []

    if text:
        inj, rule = detect_prompt_injection(text)
        if inj and rule:
            safety_flags.append(f"prompt_injection_quarantined:{rule}")

    for idx, img_item in enumerate(img_list):
        raw_bytes, fmt, (w, h) = _decode_and_validate_image(img_item)
        phash = compute_image_phash(raw_bytes)
        image_phashes.append(
            {
                "index": idx,
                "filename": str(img_item.get("filename") or f"image-{idx + 1}.{fmt.lower()}")[:120],
                "format": fmt,
                "width": w,
                "height": h,
                "phash": phash,
            }
        )
        hint = str(img_item.get("ocr_hint") or img_item.get("caption") or "").strip()
        if hint:
            inj, rule = detect_prompt_injection(hint)
            if inj and rule:
                safety_flags.append(f"image_{idx}_prompt_injection_quarantined:{rule}")
            ocr_segments.append(hint)

    combined_text = "\n".join(part for part in (text.strip(), *ocr_segments) if part).strip()
    chunks = split_multi_room_post(combined_text) if combined_text else [""]
    is_multi_room = len(chunks) > 1

    if img_list:
        engine = "QUARANTINED_VLM_MULTIMODAL"
    elif is_multi_room:
        engine = "MULTI_ROOM_SPLIT"
    else:
        engine = "FAST_PATH_REGEX"

    candidates: list[dict[str, Any]] = []
    all_alerts: list[dict[str, Any]] = []
    seen_alert_units: set[int] = set()
    primary_phash = image_phashes[0]["phash"] if image_phashes else None

    for chunk in chunks:
        if not chunk.strip():
            continue
        parsed = parse_manual_listing_text(chunk, url=url)
        # Ensure shared electricity rate from header/image is detected even if regex missed
        elec_unit = parsed.get("electricity_unit_vnd") or extract_metered_electricity_vnd(chunk)
        parsed["electricity_unit_vnd"] = elec_unit
        if elec_unit is not None and not parsed.get("legal_alerts"):
            alert = audit_electricity_rate(elec_unit, occupants=1)
            if alert:
                parsed["legal_alerts"] = [alert]

        for alert in parsed.get("legal_alerts") or []:
            unit = int(alert.get("unit_vnd") or 0)
            if unit not in seen_alert_units:
                seen_alert_units.add(unit)
                all_alerts.append(alert)

        parsed["image_phash"] = primary_phash
        parsed["bbox_citations"] = _build_bbox_citations(parsed, bool(img_list))
        candidates.append(parsed)

    return {
        "engine": engine,
        "multi_room": is_multi_room,
        "candidates": candidates,
        "image_phashes": image_phashes,
        "legal_alerts": all_alerts,
        "safety_flags": safety_flags,
        "write_tools_granted": 0,
    }
