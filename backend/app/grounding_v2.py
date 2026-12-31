"""F01 3-Tier Grounding, Structured Soft-Constraints & Inventory-Aware InfoGain Elicitation (Task 17 / E11).

1. 3-Tier Grounding:
   - Tier 1: Multi-turn exact verbatim span locator `(message_id, start, end)` across last 3 user turns.
   - Tier 2: Vietnamese colloquial slang & fraction arithmetic normalization
     ("4 củ rưỡi chia đôi" -> 2,250,000; "3tr8" -> 3,800,000; "một nửa của 6 triệu" -> 3,000,000)
     + multi-turn coreference resolution ("như chỗ vừa nói", "khu vực đó", "giữ mức giá đó").
   - Tier 3: Indirect paraphrase verification via semantic similarity returning
     `needs_one_tap_confirm=True` (never silently commits uncertain inferences or silently drops them).
2. Structured Soft-Constraints:
   - Transforms `unresolved_notes` into structured `{label, text, polarity, weight, category, embedding}`
     feeding F05 Hybrid Search and F04 SMAA `u_soft`.
3. Inventory-Aware Active Elicitation:
   - Computes Shannon Entropy / Expected Information Gain across active matching F05 inventory;
     skips near-constant fields (>= 95% identical, e.g. AC) and prioritizes ~50/50 splitters.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from typing import Any

import numpy as np

from .domain import contains_quote
from .hybrid_search import embed_text_768, fold_vi, tokenize_vi

_COREF_PATTERNS = (
    "khu vuc do",
    "cho vua noi",
    "nhu cho vua noi",
    "muc gia do",
    "giu muc gia do",
    "gia do",
    "phong hom truoc",
    "nhu luc nay",
    "nhu tren",
)

_NEGATIVE_MARKERS = (
    "tranh",
    "khong muon",
    "khong thich",
    "khong o",
    "khong lay",
    "ne ",
    "kieng",
    "dung ",
    "khong chung chu",
    "khong ngap",
)

_SOFT_CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("SUNLIGHT_VENTILATION", ("nang", "sang", "cua so", "thoang", "huong dong", "huong nam")),
    ("QUIET_REMOTE", ("yen tinh", "yen binh", "it on", "remote", "lam viec tai nha", "wfh")),
    ("FIRE_SAFETY_PCCC", ("pccc", "thoat hiem", "chua chay", "bao chay")),
    ("EV_CHARGING", ("sac xe dien", "xe may dien", "vinfast")),
    ("FLOOD_SAFETY", ("ngap", "cao rao", "thoat nuoc")),
    ("BASEMENT_AVOID", ("tang ham", "bi toi", "ham")),
    ("TRANSIT", ("tau dien", "metro", "buyt", "ben xe")),
    ("PETS", ("thu cung", "nuoi meo", "nuoi cho", "pet")),
)

_ENTROPY_SKIP_DOMINANCE = 0.95  # >= 95% identical in matching inventory -> skip asking!
_ENTROPY_MIN_BITS = 0.28


def _parse_base_million_amount(text: str) -> int | None:
    """Parse Vietnamese million-unit expressions: '4 củ rưỡi', '3tr8', '5m2', '6 triệu'."""
    folded = fold_vi(text)
    if not folded:
        return None

    # 1. "X cu/trieu/tr ruoi" -> (X + 0.5) * 1_000_000
    m_half = re.search(r"(\d+)\s*(?:cu|trieu|tr|m)\s*ruoi\b", folded)
    if m_half:
        return round((int(m_half.group(1)) + 0.5) * 1_000_000)

    # 2. Compact mixed notation: "3tr8", "4m5", "5cu2" -> 3_800_000
    m_compact = re.search(r"\b(\d+)\s*(?:tr|m|cu)\s*(\d)\b", folded)
    if m_compact:
        whole = int(m_compact.group(1))
        tenth = int(m_compact.group(2))
        return whole * 1_000_000 + tenth * 100_000

    # 3. Decimal / integer million: "4,5 triệu", "4.5 củ", "6 triệu", "5 tr"
    raw_lower = unicodedata.normalize("NFC", text).casefold()
    m_dec = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|tr\b|củ|cu\b)", raw_lower)
    if m_dec:
        val = float(m_dec.group(1).replace(",", "."))
        if 0.5 <= val <= 500.0:
            return round(val * 1_000_000)

    # 4. Thousand-unit Vietnamese slang: "3.500k quay đầu", "3,500k", "3500k", "4200 nghìn"
    m_k = re.search(
        r"(?<!\d)(\d{1,3}[.,]\d{3}|\d{4,6})\s*(?:k|nghìn|nghin|ngàn|ngan)\b",
        raw_lower,
    )
    if m_k:
        digits = int(m_k.group(1).replace(".", "").replace(",", ""))
        val_vnd = digits * 1_000
        if 500_000 <= val_vnd <= 500_000_000:
            return val_vnd

    return None


def normalize_vietnamese_budget_slang(text: str) -> int | None:
    """Normalize Vietnamese colloquial budget slang and roommate division arithmetic to VND."""
    if not text or not text.strip():
        return None
    base = _parse_base_million_amount(text)
    if base is None:
        return None

    folded = fold_vi(text)
    divisor = 1
    if any(k in folded for k in ("chia doi", "chia 2", "mot nua", "nua cua", "50 50")):
        divisor = 2
    else:
        m_div = re.search(r"chia\s*(\d+)", folded)
        if m_div:
            d = int(m_div.group(1))
            if 2 <= d <= 10:
                divisor = d

    return round(base / divisor)


def _locate_span(haystack: str, needle: str) -> tuple[int, int] | None:
    if not haystack or not needle:
        return None
    idx = haystack.find(needle)
    if idx >= 0:
        return idx, idx + len(needle)
    low_h = haystack.casefold()
    low_n = needle.casefold()
    idx = low_h.find(low_n)
    if idx >= 0:
        return idx, idx + len(needle)
    return None


def verify_grounded_claim(
    *,
    field: str,
    proposed_value: Any,
    quote: str,
    recent_user_turns: list[tuple[str, str]],
    window_size: int = 3,
) -> dict[str, Any]:
    """Verify a proposed preference mutation using the 3-Tier Grounding pipeline.

    `recent_user_turns` is ordered oldest -> newest as `[(message_id, text), ...]`.
    """
    window = recent_user_turns[-max(1, window_size) :]
    if not window or not quote or not quote.strip():
        return {
            "tier": 3,
            "verified": False,
            "needs_one_tap_confirm": False,
            "confidence": 0.0,
            "reason": "EMPTY_QUOTE_OR_WINDOW",
        }

    # Tier 2 fast-check for Vietnamese budget slang arithmetic & multi-turn coreference
    folded_q = fold_vi(quote)
    is_coref = any(pat in folded_q for pat in _COREF_PATTERNS)

    if field.startswith("budget.") and isinstance(proposed_value, int):
        for msg_id, msg_text in reversed(window):
            span = _locate_span(msg_text, quote)
            msg_slang_vnd = normalize_vietnamese_budget_slang(msg_text)
            quote_slang_vnd = normalize_vietnamese_budget_slang(quote) if span is not None else None
            slang_vnd = quote_slang_vnd if quote_slang_vnd is not None else msg_slang_vnd
            if slang_vnd is not None and abs(slang_vnd - proposed_value) <= 10_000:
                start, end = span if span else (0, len(msg_text))
                return {
                    "tier": 2,
                    "verified": True,
                    "needs_one_tap_confirm": False,
                    "confidence": 0.94,
                    "message_id": msg_id,
                    "start": start,
                    "end": end,
                    "normalized_value": slang_vnd,
                }

    if is_coref and len(window) >= 2:
        # Resolve coreference anchor against earlier turns in the 3-turn window
        target_str = fold_vi(str(proposed_value or ""))
        for msg_id, msg_text in reversed(window[:-1]):
            msg_folded = fold_vi(msg_text)
            matched_prior = (target_str and target_str in msg_folded) or (
                field.startswith("budget.")
                and isinstance(proposed_value, int)
                and normalize_vietnamese_budget_slang(msg_text) == proposed_value
            )
            if matched_prior:
                cur_msg_id, cur_text = window[-1]
                cur_span = _locate_span(cur_text, quote) or (0, len(cur_text))
                return {
                    "tier": 2,
                    "verified": True,
                    "needs_one_tap_confirm": False,
                    "confidence": 0.90,
                    "message_id": cur_msg_id,
                    "start": cur_span[0],
                    "end": cur_span[1],
                    "resolved_from_message_id": msg_id,
                    "normalized_value": proposed_value,
                }

    # Tier 1: Exact verbatim span locator across the rolling 3-turn window
    for msg_id, msg_text in reversed(window):
        if contains_quote(msg_text, quote):
            span = _locate_span(msg_text, quote) or (0, len(msg_text))
            return {
                "tier": 1,
                "verified": True,
                "needs_one_tap_confirm": False,
                "confidence": 1.0,
                "message_id": msg_id,
                "start": span[0],
                "end": span[1],
                "normalized_value": proposed_value,
            }

    # Tier 3: Semantic NLI-style verification with 1-tap confirm fallback
    q_vec = np.array(embed_text_768(quote), dtype=np.float32)
    q_concept = q_vec[:64]
    q_concept_norm = float(np.linalg.norm(q_concept))
    q_toks = set(tokenize_vi(quote))
    best_sim = 0.0
    best_msg_id = window[-1][0]

    for msg_id, msg_text in reversed(window):
        m_vec = np.array(embed_text_768(msg_text), dtype=np.float32)
        cos_sim = float(np.dot(q_vec, m_vec))
        m_concept = m_vec[:64]
        m_concept_norm = float(np.linalg.norm(m_concept))
        concept_sim = (
            float(np.dot(q_concept, m_concept)) / (q_concept_norm * m_concept_norm)
            if q_concept_norm > 1e-6 and m_concept_norm > 1e-6
            else 0.0
        )
        m_toks = set(tokenize_vi(msg_text))
        tok_overlap = len(q_toks & m_toks) / max(1, len(q_toks))
        combined = max(cos_sim, 0.7 * concept_sim, 0.5 * cos_sim + 0.5 * tok_overlap)
        if combined > best_sim:
            best_sim = combined
            best_msg_id = msg_id

    if best_sim >= 0.35:
        return {
            "tier": 3,
            "verified": False,
            "needs_one_tap_confirm": True,
            "confidence": round(best_sim, 3),
            "message_id": best_msg_id,
            "suggested_confirm_prompt": (
                f'Mình hiểu bạn muốn ưu tiên "{quote}" — bạn bấm xác nhận để lưu vào hồ sơ nhé?'
            ),
        }

    return {
        "tier": 3,
        "verified": False,
        "needs_one_tap_confirm": False,
        "confidence": round(best_sim, 3),
        "reason": "UNGROUNDED_CLAIM",
    }


def _classify_soft_category(folded_text: str) -> str:
    for cat, keywords in _SOFT_CATEGORY_RULES:
        if any(kw in folded_text for kw in keywords):
            return cat
    return "GENERAL_SOFT"


def extract_structured_soft_constraints(
    notes: list[dict[str, Any] | str],
) -> list[dict[str, Any]]:
    """Upgrade free-text `unresolved_notes` into structured polarized soft constraints with embeddings."""
    results: list[dict[str, Any]] = []
    for raw in notes:
        if isinstance(raw, str):
            text = raw.strip()
            strength = "SOFT"
        elif isinstance(raw, dict):
            text = str(raw.get("text") or "").strip()
            strength = str(raw.get("strength") or "SOFT").upper()
        else:
            continue
        if not text:
            continue

        folded = fold_vi(text)
        # Positive if safety/normal desire; negative if explicit avoidance ("tránh tầng hầm")
        is_avoidance = any(
            marker in folded
            for marker in ("tranh ", "khong muon", "khong thich", "khong o", "kieng")
        ) or folded.startswith(("tranh ", "ne "))
        polarity = "NEGATIVE" if is_avoidance else "POSITIVE"
        weight = 1.0 if strength == "HARD" else 0.65
        category = _classify_soft_category(folded)
        # Strip leading avoidance verb for embedding target so NEGATIVE penalizes matching the avoided trait
        embed_target = (
            re.sub(r"^(?:tranh|khong muon|khong thich|ne)\s+", "", folded).strip() or text
        )
        results.append(
            {
                "label": category,
                "text": text,
                "polarity": polarity,
                "weight": weight,
                "strength": strength,
                "embedding": embed_text_768(embed_target),
            }
        )
    return results


def score_listing_soft_match(
    listing_text: str,
    soft_constraints: list[dict[str, Any]],
) -> float:
    """Compute polarity-aware weighted soft-constraint match score in [0.0, 1.0] for SMAA u_soft."""
    if not soft_constraints:
        return 0.75
    if not listing_text or not listing_text.strip():
        return 0.50

    l_vec = np.array(embed_text_768(listing_text), dtype=np.float32)
    weighted_sum = 0.0
    total_w = 0.0

    for item in soft_constraints:
        w = float(item.get("weight") or 0.65)
        emb = item.get("embedding")
        c_vec = (
            np.array(emb, dtype=np.float32)
            if isinstance(emb, list) and len(emb) == len(l_vec)
            else np.array(embed_text_768(str(item.get("text") or "")), dtype=np.float32)
        )
        sim = max(0.0, min(1.0, float(np.dot(l_vec, c_vec))))
        if item.get("polarity") == "NEGATIVE":
            # Matching an avoided trait lowers score; NOT matching keeps score high
            axis = max(0.0, 1.0 - sim * 1.35)
        else:
            axis = min(1.0, 0.25 + sim * 0.95)
        weighted_sum += w * axis
        total_w += w

    return round(max(0.0, min(1.0, weighted_sum / max(1e-9, total_w))), 4)


def select_high_infogain_fields(
    candidate_fields: list[str],
    inventory_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Rank unresolved preference fields by Shannon Entropy (Expected Information Gain) over F05 inventory.

    Skips fields where >= 95% of active matching rooms share the same value (near-zero entropy).
    """
    n_total = len(inventory_rows)
    ranked: list[dict[str, Any]] = []

    for field in candidate_fields:
        if n_total == 0:
            ranked.append(
                {
                    "field": field,
                    "entropy_bits": 0.5,
                    "dominant_ratio": 0.5,
                    "low_infogain_skip": False,
                    "observed_count": 0,
                }
            )
            continue

        values = [row.get(field) for row in inventory_rows if row.get(field) is not None]
        n_obs = len(values)
        if n_obs == 0:
            ranked.append(
                {
                    "field": field,
                    "entropy_bits": 0.5,
                    "dominant_ratio": 0.0,
                    "low_infogain_skip": False,
                    "observed_count": 0,
                }
            )
            continue

        counts = Counter(values)
        dominant_ratio = counts.most_common(1)[0][1] / n_obs
        entropy = 0.0
        for cnt in counts.values():
            p = cnt / n_obs
            if p > 0:
                entropy -= p * math.log2(p)

        low_skip = dominant_ratio >= _ENTROPY_SKIP_DOMINANCE or entropy < _ENTROPY_MIN_BITS
        ranked.append(
            {
                "field": field,
                "entropy_bits": round(entropy, 4),
                "dominant_ratio": round(dominant_ratio, 4),
                "low_infogain_skip": low_skip,
                "observed_count": n_obs,
            }
        )

    ranked.sort(
        key=lambda r: (
            1 if r["low_infogain_skip"] else 0,
            -r["entropy_bits"],
            r["field"],
        )
    )
    return ranked
