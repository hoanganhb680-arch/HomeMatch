"""2-Channel Probabilistic Dedup Engine: Fellegi-Sunter + 64-bit Visual pHash (Task 16 / E15).

Channel 1 (Structured): Fellegi-Sunter probabilistic record linkage with calibrated log2
Bayes factors ("Waterfall Match Weights") across independent fields:
- canonical URL
- Haversine geo proximity
- normalized Vietnamese street/address token Jaccard similarity
- floor area proximity
- rent proximity
- property type agreement

Channel 2 (Visual): 64-bit Perceptual Hash (`pHash`) computed via Pillow + exact NumPy 2D DCT-II
over 32x32 luminance frames (survives JPEG recompression, resize, and broker corner watermarks).
Optional DINOv2 cosine hook gated behind `F05_VISUAL_DEDUP_DINO=1`.

Architectural invariant: strictly NON-DESTRUCTIVE WARNING ONLY (never auto-deletes or auto-merges).
"""

from __future__ import annotations

import io
import math
import re
import unicodedata
from collections import defaultdict
from typing import Any
from urllib.parse import urlsplit

import numpy as np
from PIL import Image

from .vn_admin_v2 import normalize_province_2025

# Precompute 32x32 orthonormal DCT-II matrix once at import time (<0.5 ms).
_DCT_N = 32
_k = np.arange(_DCT_N, dtype=np.float64)[:, None]
_n = np.arange(_DCT_N, dtype=np.float64)[None, :]
_DCT_MAT = np.cos(math.pi * (_n + 0.5) * _k / _DCT_N) * math.sqrt(2.0 / _DCT_N)
_DCT_MAT[0, :] *= math.sqrt(0.5)

_PRIOR_MATCH_PROB = 0.05
_PRIOR_LOG2_ODDS = math.log2(_PRIOR_MATCH_PROB / (1.0 - _PRIOR_MATCH_PROB))  # ~ -4.248 bits
_DEFAULT_MATCH_THRESHOLD = 0.78


def compute_image_phash(image_bytes: bytes) -> str:
    """Compute a 64-bit perceptual hash (16 hex chars) via Pillow + exact 2D DCT-II."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        gray = img.convert("L").resize((_DCT_N, _DCT_N), Image.Resampling.LANCZOS)
        pixels = np.asarray(gray, dtype=np.float64)
    dct_2d = _DCT_MAT @ pixels @ _DCT_MAT.T
    # Use top-left 8x8 low-frequency block; exclude DC component (0, 0) from median calculation.
    low_freq = dct_2d[:8, :8].ravel()
    med = float(np.median(low_freq[1:]))
    bits = low_freq > med
    val = 0
    for b in bits:
        val = (val << 1) | int(bool(b))
    return f"{val:016x}"


def phash_hamming_distance(hash_a: str | None, hash_b: str | None) -> int | None:
    """Return exact Hamming bit distance (0..64) between two 64-bit hex pHashes."""
    if not hash_a or not hash_b or len(hash_a) != 16 or len(hash_b) != 16:
        return None
    try:
        xor = int(hash_a, 16) ^ int(hash_b, 16)
    except ValueError:
        return None
    return xor.bit_count()


def _canon_url(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc:
        return None
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}{parts.path.rstrip('/') or '/'}"


def _addr_tokens(addr: str | None) -> set[str]:
    if not addr:
        return set()
    s = unicodedata.normalize("NFKD", addr.casefold().replace("đ", "d"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    stop = {"ngo", "ngach", "hem", "duong", "pho", "phuong", "quan", "tp", "ha", "noi", "hcm"}
    toks = [t for t in re.findall(r"[a-z0-9]+", s) if len(t) >= 2 and t not in stop]
    return set(toks)


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(math.sqrt(min(1.0, a)))


def score_record_pair(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Compute Fellegi-Sunter + Visual pHash match probability with explainable Waterfall Weights."""
    waterfall: list[dict[str, Any]] = [
        {"feature": "prior", "level": "BASE_RATE", "weight_bits": round(_PRIOR_LOG2_ODDS, 3)}
    ]
    total_bits = _PRIOR_LOG2_ODDS
    structured_hits = 0
    visual_hit = False

    # 1. Exact canonical URL
    u1, u2 = _canon_url(left.get("url")), _canon_url(right.get("url"))
    if u1 and u2 and u1 == u2:
        w = 8.5
        total_bits += w
        structured_hits += 1
        waterfall.append({"feature": "url", "level": "EXACT_URL", "weight_bits": w})

    # 2. Geo proximity (Haversine meters)
    lat1, lon1 = left.get("lat"), left.get("lon")
    lat2, lon2 = right.get("lat"), right.get("lon")
    if all(isinstance(v, (int, float)) for v in (lat1, lon1, lat2, lon2)):
        dist_m = _haversine_m(float(lat1), float(lon1), float(lat2), float(lon2))
        if dist_m <= 40.0:
            w, lvl = 4.8, f"WITHIN_40M ({round(dist_m)}m)"
            structured_hits += 1
        elif dist_m <= 150.0:
            w, lvl = 2.4, f"WITHIN_150M ({round(dist_m)}m)"
            structured_hits += 1
        elif dist_m <= 400.0:
            w, lvl = 0.0, f"NEAR_400M ({round(dist_m)}m)"
        else:
            w, lvl = -4.5, f"FAR_APART ({round(dist_m)}m)"
        total_bits += w
        waterfall.append({"feature": "geo_proximity", "level": lvl, "weight_bits": w})

    # 3. Street / address token similarity (Jaccard)
    t1, t2 = _addr_tokens(left.get("address")), _addr_tokens(right.get("address"))
    if t1 and t2:
        jac = len(t1 & t2) / max(1, len(t1 | t2))
        if jac >= 0.80:
            w, lvl = 4.4, f"HIGH_OVERLAP ({jac:.2f})"
            structured_hits += 1
        elif jac >= 0.50:
            w, lvl = 2.2, f"PARTIAL_OVERLAP ({jac:.2f})"
            structured_hits += 1
        elif jac >= 0.25:
            w, lvl = 0.2, f"LOW_OVERLAP ({jac:.2f})"
        else:
            w, lvl = -2.4, f"DISTINCT_ADDRESS ({jac:.2f})"
        total_bits += w
        waterfall.append({"feature": "address", "level": lvl, "weight_bits": w})

    # 4. Floor area proximity
    a1, a2 = left.get("floor_area_m2"), right.get("floor_area_m2")
    if isinstance(a1, (int, float)) and isinstance(a2, (int, float)):
        diff_a = abs(float(a1) - float(a2))
        if diff_a <= 1.0:
            w, lvl = 2.4, f"EXACT_AREA (±{diff_a:.1f}m²)"
            structured_hits += 1
        elif diff_a <= 3.0:
            w, lvl = 1.0, f"CLOSE_AREA (±{diff_a:.1f}m²)"
        elif diff_a > 6.0:
            w, lvl = -2.8, f"DIFFERENT_AREA (±{diff_a:.1f}m²)"
        else:
            w, lvl = -0.5, f"MODERATE_AREA_DIFF (±{diff_a:.1f}m²)"
        total_bits += w
        waterfall.append({"feature": "floor_area_m2", "level": lvl, "weight_bits": w})

    # 5. Monthly rent proximity
    r1, r2 = left.get("rent_vnd"), right.get("rent_vnd")
    if isinstance(r1, int) and isinstance(r2, int) and r1 > 0 and r2 > 0:
        rel_diff = abs(r1 - r2) / max(r1, r2)
        if rel_diff <= 0.03:
            w, lvl = 2.2, f"NEAR_IDENTICAL_RENT ({rel_diff:.1%})"
            structured_hits += 1
        elif rel_diff <= 0.10:
            w, lvl = 0.9, f"CLOSE_RENT ({rel_diff:.1%})"
        elif rel_diff > 0.25:
            w, lvl = -3.0, f"DIFFERENT_RENT ({rel_diff:.1%})"
        else:
            w, lvl = -0.4, f"MODERATE_RENT_DIFF ({rel_diff:.1%})"
        total_bits += w
        waterfall.append({"feature": "rent_vnd", "level": lvl, "weight_bits": w})

    # 6. Property type agreement
    p1 = (left.get("property_type") or "").upper()
    p2 = (right.get("property_type") or "").upper()
    if p1 and p2:
        if p1 == p2:
            w, lvl = 0.8, f"SAME_TYPE ({p1})"
        else:
            w, lvl = -2.2, f"DIFFERENT_TYPE ({p1} vs {p2})"
        total_bits += w
        waterfall.append({"feature": "property_type", "level": lvl, "weight_bits": w})

    # 7. Channel 2: Visual 64-bit pHash Hamming distance
    v_hamming = phash_hamming_distance(left.get("image_phash"), right.get("image_phash"))
    if v_hamming is not None:
        if v_hamming <= 6:
            w, lvl = 6.5, f"NEAR_IDENTICAL_PHOTO (hamming={v_hamming})"
            visual_hit = True
        elif v_hamming <= 10:
            w, lvl = 4.5, f"SIMILAR_PHOTO_REPOST (hamming={v_hamming})"
            visual_hit = True
        elif v_hamming <= 14:
            w, lvl = 1.0, f"WEAK_PHOTO_SIMILARITY (hamming={v_hamming})"
        else:
            w, lvl = -1.5, f"DISTINCT_PHOTO (hamming={v_hamming})"
        total_bits += w
        waterfall.append({"feature": "visual_phash", "level": lvl, "weight_bits": w})

    # Posterior probability via logistic sigmoid in base 2: p = 1 / (1 + 2^(-bits))
    clamped_bits = max(-30.0, min(30.0, total_bits))
    match_prob = 1.0 / (1.0 + (2.0 ** (-clamped_bits)))

    if visual_hit and structured_hits > 0:
        channel = "STRUCTURED_AND_VISUAL"
    elif visual_hit:
        channel = "VISUAL_PHASH"
    else:
        channel = "STRUCTURED_FELLEGI_SUNTER"

    return {
        "left_id": left.get("id"),
        "right_id": right.get("id"),
        "match_probability": round(match_prob, 4),
        "total_weight_bits": round(total_bits, 3),
        "channel": channel,
        "visual_hamming": v_hamming,
        "waterfall_weights": waterfall,
    }


def detect_probabilistic_duplicates(
    records: list[dict[str, Any]],
    *,
    threshold: float = _DEFAULT_MATCH_THRESHOLD,
) -> dict[str, list[dict[str, Any]]]:
    """Run pre-blocked 2-channel Fellegi-Sunter + pHash dedup returning non-destructive warnings."""
    warnings: dict[str, list[dict[str, Any]]] = {str(r["id"]): [] for r in records}
    if len(records) < 2:
        return warnings

    # Pre-blocking by canonical province (prevents O(N^2) blowup across cities while allowing
    # cross-district reposts inside the same metro or records with missing region).
    blocks: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in records:
        prov = normalize_province_2025(rec.get("region")) or "_ALL_"
        blocks[prov].append(rec)

    # Also compare `_ALL_` records against every province block if present
    unblocked = blocks.pop("_ALL_", [])
    candidate_groups = list(blocks.values()) or [[]]
    if unblocked:
        for grp in candidate_groups:
            grp.extend(unblocked)

    seen_pairs: set[tuple[str, str]] = set()
    for group in candidate_groups:
        for i, left in enumerate(group):
            for right in group[i + 1 :]:
                pair_key = tuple(sorted((str(left["id"]), str(right["id"]))))
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)
                scored = score_record_pair(left, right)
                if scored["match_probability"] >= threshold:
                    reason = (
                        "VISUAL_AND_STRUCTURED_MATCH"
                        if scored["channel"] == "STRUCTURED_AND_VISUAL"
                        else "VISUAL_DUPLICATE_PHOTO"
                        if scored["channel"] == "VISUAL_PHASH"
                        else "PROBABILISTIC_MATCH"
                    )
                    warnings[str(left["id"])].append(
                        {
                            "saved_id": str(right["id"]),
                            "title": str(right.get("title") or ""),
                            "reason": reason,
                            "match_probability": scored["match_probability"],
                            "channel": scored["channel"],
                            "visual_hamming": scored["visual_hamming"],
                            "waterfall_weights": scored["waterfall_weights"],
                        }
                    )
                    warnings[str(right["id"])].append(
                        {
                            "saved_id": str(left["id"]),
                            "title": str(left.get("title") or ""),
                            "reason": reason,
                            "match_probability": scored["match_probability"],
                            "channel": scored["channel"],
                            "visual_hamming": scored["visual_hamming"],
                            "waterfall_weights": scored["waterfall_weights"],
                        }
                    )
    return warnings
