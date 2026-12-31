"""Deterministic Vietnam Electricity Legal Tariff & Audit Engine (Task 12 / E21).

Implements:
- QĐ 2892/QĐ-BCT (effective 01/11/2026): 5-tier residential electricity tariff (ex-VAT + 8% VAT).
- Thông tư 60/2025/TT-BCT: Renter electricity billing rules (4 renters = 1 household quota;
  unverified headcount or lease < 12 months applies Tier 2 = 2,289 VND/kWh ex-VAT, ~2,472 VND/kWh inc 8% VAT).
- Nghị định 133/2026/NĐ-CP: Administrative penalty reference (20–30 million VND) for landlords
  overcharging residential electricity rates.

Pure deterministic Python — zero LLM calls, zero network I/O.
"""

from __future__ import annotations

import math

# QĐ 2892/QĐ-BCT (effective 01/11/2026): (tier_kwh_limit_or_None, unit_vnd_ex_vat)
EVN_5_TIER_RATES_EX_VAT: tuple[tuple[int | None, int], ...] = (
    (100, 1_901),  # Bậc 1: 0 - 100 kWh
    (100, 2_289),  # Bậc 2: 101 - 200 kWh
    (200, 2_894),  # Bậc 3: 201 - 400 kWh
    (300, 3_456),  # Bậc 4: 401 - 700 kWh
    (None, 3_844),  # Bậc 5: > 700 kWh
)

EVN_TIER_2_EX_VAT: int = 2_289
EVN_TIER_5_EX_VAT: int = 3_844
DEFAULT_VAT_RATE: float = 0.08


def compute_evn_bill(
    kwh: float,
    *,
    households: float = 1.0,
    vat_rate: float = DEFAULT_VAT_RATE,
) -> dict:
    """Compute exact 5-tier residential electricity bill under QĐ 2892/QĐ-BCT."""
    remaining = max(0.0, float(kwh))
    scale = max(0.25, float(households))
    tiers: list[dict] = []
    subtotal = 0.0

    for idx, (limit, rate) in enumerate(EVN_5_TIER_RATES_EX_VAT, start=1):
        if remaining <= 0:
            break
        cap = float(limit) * scale if limit is not None else remaining
        used = min(remaining, cap)
        cost = used * rate
        subtotal += cost
        tiers.append(
            {
                "tier": idx,
                "kwh": round(used, 2),
                "unit_vnd_ex_vat": rate,
                "cost_vnd_ex_vat": round(cost),
            }
        )
        remaining -= used

    subtotal_vnd = round(subtotal)
    vat_vnd = round(subtotal * vat_rate)
    total_vnd = round(subtotal * (1.0 + vat_rate))
    eff_unit = round(total_vnd / kwh) if kwh > 0 else 0
    return {
        "kwh": round(max(0.0, float(kwh)), 2),
        "households": scale,
        "vat_rate": vat_rate,
        "subtotal_vnd": subtotal_vnd,
        "vat_vnd": vat_vnd,
        "total_vnd": total_vnd,
        "effective_unit_vnd": eff_unit,
        "tiers": tiers,
    }


def audit_electricity_rate(
    unit_vnd: int | None,
    *,
    lease_months: int | None = None,
    occupants: int = 1,
    vat_rate: float = DEFAULT_VAT_RATE,
) -> dict | None:
    """Check landlord electricity unit price against Thông tư 60/2025/TT-BCT & QĐ 2892/QĐ-BCT.

    Returns a structured LegalAlert dict if the rate exceeds the legal Tier 2 renter cap
    (2,289 VND/kWh ex-VAT, ~2,472 VND/kWh inc 8% VAT), else None.
    """
    if unit_vnd is None or unit_vnd <= 0:
        return None

    tier2_inc_vat = round(EVN_TIER_2_EX_VAT * (1.0 + vat_rate))
    tier5_inc_vat = round(EVN_TIER_5_EX_VAT * (1.0 + vat_rate))
    if unit_vnd <= tier2_inc_vat:
        return None

    occ = max(1, int(occupants))
    est_kwh = 120 + (occ - 1) * 75
    overcharge_per_kwh = unit_vnd - tier2_inc_vat
    est_monthly_overcharge = round(overcharge_per_kwh * est_kwh)
    exceeds_tier5 = unit_vnd > tier5_inc_vat

    # High severity if >= 3,500 đ/kWh (typical overcharge trap) or >35% above Tier 2 inc-VAT.
    pct_above_tier2 = (unit_vnd - tier2_inc_vat) / tier2_inc_vat
    severity = "HIGH" if (unit_vnd >= 3_500 or pct_above_tier2 >= 0.35) else "WARNING"

    lease_note = (
        "Hợp đồng dưới 12 tháng hoặc chưa khai báo đủ định mức người thuê áp dụng giá Bậc 2"
        if (lease_months is None or lease_months < 12)
        else "Hợp đồng từ 12 tháng trở lên được đăng ký định mức 4 người thuê = 1 hộ sinh hoạt"
    )
    summary = (
        f"Giá điện chủ nhà báo {unit_vnd:,} đ/kWh vượt trần pháp lý Bậc 2 "
        f"({EVN_TIER_2_EX_VAT:,} đ/kWh chưa VAT ≈ {tier2_inc_vat:,} đ/kWh gồm 8% VAT) "
        f"thêm +{overcharge_per_kwh:,} đ/kWh (~+{est_monthly_overcharge:,} đ/tháng cho {occ} người)."
    ).replace(",", ".")

    if exceeds_tier5:
        summary += (
            f" Mức này thậm chí cao hơn cả Bậc 5 cao nhất của EVN "
            f"({tier5_inc_vat:,} đ/kWh gồm VAT)."
        ).replace(",", ".")

    return {
        "code": "EVN_ELECTRICITY_OVERCHARGE",
        "severity": severity,
        "unit_vnd": int(unit_vnd),
        "legal_tier2_ex_vat_vnd": EVN_TIER_2_EX_VAT,
        "legal_tier2_inc_vat_vnd": tier2_inc_vat,
        "legal_tier5_inc_vat_vnd": tier5_inc_vat,
        "exceeds_tier5_cap": exceeds_tier5,
        "overcharge_per_kwh_vnd": overcharge_per_kwh,
        "estimated_monthly_kwh": est_kwh,
        "estimated_monthly_overcharge_vnd": est_monthly_overcharge,
        "legal_basis": (
            "QĐ 2892/QĐ-BCT (biểu giá điện sinh hoạt 5 bậc, hiệu lực 01/11/2026) & "
            f"Thông tư 60/2025/TT-BCT ({lease_note})."
        ),
        "penalty_reference": (
            "Nghị định 133/2026/NĐ-CP: hành vi chủ nhà thu tiền điện cao hơn giá quy định "
            "có thể bị phạt hành chính từ 20–30 triệu đồng."
        ),
        "summary": summary,
        "negotiation_tip": (
            "Đề nghị chủ nhà chốt rõ trong hợp đồng việc tính điện theo hóa đơn EVN 5 bậc "
            "hoặc áp dụng đúng đơn giá Bậc 2 theo Thông tư 60/2025/TT-BCT."
        ),
    }


def extract_metered_electricity_vnd(text: str) -> int | None:
    """Extract metered electricity price in VND/kWh from Vietnamese listing text safely."""
    import re
    import unicodedata

    folded = unicodedata.normalize("NFC", text).casefold()
    # Patterns like: "điện 3.8k/số", "điện 4k/kwh", "điện 3.500đ/số", "giá điện: 3,800/số"
    patterns = (
        r"(?:giá\s+)?điện\s*[:\-]?\s*(\d+(?:[.,]\d+)?)\s*k(?:\s*/\s*(?:số|so|kwh|kw|chữ|chu))?",
        r"(?:giá\s+)?điện\s*[:\-]?\s*(\d[.,]\d{3})\s*(?:đ|vnd|d)?\s*/?\s*(?:số|so|kwh|kw|chữ|chu)?",
        r"(?:giá\s+)?điện\s*[:\-]?\s*(\d{4})\s*(?:đ|vnd|d)?\s*/\s*(?:số|so|kwh|kw|chữ|chu)",
    )
    for idx, pat in enumerate(patterns):
        m = re.search(pat, folded)
        if not m:
            continue
        raw = m.group(1)
        if idx == 0:
            val = round(float(raw.replace(",", ".")) * 1_000)
        else:
            val = int(raw.replace(".", "").replace(",", ""))
        if 1_500 <= val <= 10_000:
            return val
    return None


def round_vnd(value: float, unit: int = 10_000) -> int:
    if unit <= 1:
        return max(0, round(value))
    return max(0, int(math.floor(value / unit + 0.5) * unit))
