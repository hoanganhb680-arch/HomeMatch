"""Bi-Temporal Vietnam 2025 2-Tier Administrative Alias Graph (Task 14 / E04).

Builds on `vn_places.json` (Edition 0 = 34 post-2025 2-tier provinces & new wards;
Edition 1 = 63 legacy provinces & old districts) by adding an explicit bidirectional
crosswalk between:
- Merged provinces (63 legacy -> 34 post-2025 provinces, e.g. Bình Dương -> Hồ Chí Minh)
- Legacy urban/suburban districts <-> 2025 post-merger wards (e.g. Cầu Giấy <-> Cầu Giấy / Nghĩa Đô / Yên Hòa)
- Legacy ward names -> 2025 post-merger wards (e.g. Dịch Vọng Hậu -> Cầu Giấy)

Pure deterministic in-memory graph, 0 external calls.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .publisher_locality import area_key, split_area

# 63 legacy provinces -> 34 post-2025 canonical province names (Resolution 202/2025/QH15)
_PROVINCE_MERGER_2025: dict[str, str] = {
    "ha-giang": "Tuyên Quang",
    "yen-bai": "Lào Cai",
    "bac-kan": "Thái Nguyên",
    "vinh-phuc": "Phú Thọ",
    "hoa-binh": "Phú Thọ",
    "bac-giang": "Bắc Ninh",
    "hai-duong": "Hải Phòng",
    "thai-binh": "Hưng Yên",
    "ha-nam": "Ninh Bình",
    "nam-dinh": "Ninh Bình",
    "quang-binh": "Quảng Trị",
    "quang-nam": "Đà Nẵng",
    "kon-tum": "Quảng Ngãi",
    "binh-dinh": "Gia Lai",
    "ninh-thuan": "Khánh Hoà",
    "phu-yen": "Đắk Lắk",
    "dak-nong": "Lâm Đồng",
    "binh-thuan": "Lâm Đồng",
    "binh-phuoc": "Đồng Nai",
    "binh-duong": "Hồ Chí Minh",
    "ba-ria-vung-tau": "Hồ Chí Minh",
    "long-an": "Tây Ninh",
    "tien-giang": "Đồng Tháp",
    "ben-tre": "Vĩnh Long",
    "tra-vinh": "Vĩnh Long",
    "kien-giang": "An Giang",
    "hau-giang": "Cần Thơ",
    "soc-trang": "Cần Thơ",
    "bac-lieu": "Cà Mau",
    "thua-thien-hue": "Huế",
}

# Bi-Temporal District -> 2025 Wards crosswalk for major rental hubs (Hà Nội, TP.HCM, Đà Nẵng, Cần Thơ)
_LEGACY_DISTRICT_TO_WARDS_2025: dict[str, dict[str, tuple[str, ...]]] = {
    "Hà Nội": {
        "Cầu Giấy": ("Cầu Giấy", "Nghĩa Đô", "Yên Hòa"),
        "Đống Đa": ("Đống Đa", "Kim Liên", "Văn Miếu - Quốc Tử Giám", "Láng", "Ô Chợ Dừa"),
        "Ba Đình": ("Ba Đình", "Ngọc Hà", "Giảng Võ"),
        "Hoàn Kiếm": ("Hoàn Kiếm", "Cửa Nam"),
        "Hai Bà Trưng": ("Hai Bà Trưng", "Bạch Mai", "Vĩnh Tuy"),
        "Tây Hồ": ("Tây Hồ", "Phú Thượng"),
        "Thanh Xuân": ("Thanh Xuân", "Khương Đình", "Phương Liệt"),
        "Hoàng Mai": (
            "Hoàng Mai",
            "Định Công",
            "Hoàng Liệt",
            "Lĩnh Nam",
            "Tương Mai",
            "Vĩnh Hưng",
            "Yên Sở",
        ),
        "Long Biên": ("Long Biên", "Bồ Đề", "Phúc Lợi", "Việt Hưng"),
        "Nam Từ Liêm": ("Từ Liêm", "Đại Mỗ", "Tây Mỗ", "Xuân Phương"),
        "Bắc Từ Liêm": ("Đông Ngạc", "Phú Diễn", "Tây Tựu", "Thượng Cát", "Xuân Đỉnh"),
        "Hà Đông": ("Hà Đông", "Dương Nội", "Kiến Hưng", "Phú Lương", "Yên Nghĩa"),
        "Gia Lâm": ("Gia Lâm", "Bát Tràng", "Phù Đổng", "Thuận An"),
        "Đông Anh": ("Đông Anh", "Phúc Thịnh", "Thiên Lộc", "Thư Lâm", "Vĩnh Thanh"),
        "Hoài Đức": ("Hoài Đức", "An Khánh", "Dương Hòa", "Sơn Đồng"),
        "Thanh Trì": ("Thanh Trì", "Đại Thanh", "Nam Phù", "Ngọc Hồi", "Thanh Liệt"),
    },
    "Hồ Chí Minh": {
        "Quận 1": ("Sài Gòn", "Tân Định", "Bến Thành", "Cầu Ông Lãnh"),
        "Quận 3": ("Bàn Cờ", "Xuân Hòa", "Nhiêu Lộc"),
        "Quận 4": ("Xóm Chiếu", "Khánh Hội", "Vĩnh Hội"),
        "Quận 5": ("Chợ Quán", "An Đông", "Chợ Lớn"),
        "Quận 7": ("Tân Thuận", "Phú Thuận", "Tân Mỹ", "Tân Hưng"),
        "Quận 10": ("Diên Hồng", "Vườn Lài", "Hòa Hưng"),
        "Bình Thạnh": ("Gia Định", "Bình Thạnh", "Bình Lợi Trung", "Thạnh Mỹ Tây", "Bình Quới"),
        "Phú Nhuận": ("Đức Nhuận", "Cầu Kiệu", "Phú Nhuận"),
        "Tân Bình": ("Tân Sơn Hòa", "Tân Sơn Nhất", "Tân Hòa", "Bảy Hiền", "Tân Bình", "Tân Sơn"),
        "Gò Vấp": ("Hạnh Thông", "An Nhơn", "Gò Vấp", "An Hội Đông", "Thông Tây Hội", "An Hội Tây"),
        "Thủ Đức": (
            "Hiệp Bình",
            "Thủ Đức",
            "Tam Bình",
            "Linh Xuân",
            "Tăng Nhơn Phú",
            "Long Bình",
            "Long Phước",
            "Long Trường",
            "Cát Lái",
            "Bình Trưng",
            "Phước Long",
            "An Khánh",
        ),
        "Dĩ An": ("Dĩ An", "Đông Hòa", "Tân Đông Hiệp"),
        "Thuận An": ("Thuận An", "An Phú", "Bình Hòa", "Lái Thiêu", "Thuận Giao"),
    },
    "Đà Nẵng": {
        "Hải Châu": ("Hải Châu", "Hòa Cường"),
        "Thanh Khê": ("Thanh Khê", "An Khê"),
        "Sơn Trà": ("An Hải", "Sơn Trà"),
        "Ngũ Hành Sơn": ("Ngũ Hành Sơn",),
        "Liên Chiểu": ("Hòa Khánh", "Liên Chiểu", "Hải Vân"),
        "Cẩm Lệ": ("Cẩm Lệ", "Hòa Xuân"),
        "Hội An": ("Hội An", "Hội An Đông", "Hội An Tây"),
    },
    "Cần Thơ": {
        "Ninh Kiều": ("Ninh Kiều", "Cái Khế", "Tân An", "An Bình"),
        "Bình Thủy": ("Bình Thủy", "Long Tuyền", "Thới An Đông"),
        "Cái Răng": ("Cái Răng", "Hưng Phú"),
    },
}

# Common legacy pre-2025 ward names -> canonical 2025 ward names
_LEGACY_WARD_TO_2025: dict[str, dict[str, str]] = {
    "Hà Nội": {
        "dich-vong": "Cầu Giấy",
        "dich-vong-hau": "Cầu Giấy",
        "quan-hoa": "Cầu Giấy",
        "mai-dich": "Cầu Giấy",
        "nghia-tan": "Nghĩa Đô",
        "co-nhue-1": "Nghĩa Đô",
        "trung-hoa": "Yên Hòa",
        "yen-hoa": "Yên Hòa",
        "my-dinh-1": "Từ Liêm",
        "my-dinh-2": "Từ Liêm",
        "me-tri": "Từ Liêm",
        "xuan-la": "Tây Hồ",
        "buoi": "Tây Hồ",
        "quang-an": "Tây Hồ",
        "lang-thuong": "Láng",
        "lang-ha": "Láng",
        "trung-liet": "Đống Đa",
        "khuong-trung": "Khương Đình",
        "thanh-xuan-trung": "Thanh Xuân",
        "bach-khoa": "Bạch Mai",
        "minh-khai": "Vĩnh Tuy",
    },
}


@dataclass(frozen=True)
class BiTemporalArea:
    query: str
    province_2025: str | None
    wards_2025: tuple[str, ...]
    legacy_provinces: tuple[str, ...]
    legacy_districts: tuple[str, ...]
    is_legacy_query: bool
    matched_level: str  # "WARD_2025" | "LEGACY_DISTRICT" | "PROVINCE" | "UNKNOWN"


def _load_editions():
    raw = json.loads(Path(__file__).with_name("vn_places.json").read_text("utf8"))
    ed_2025 = raw[0]["regions"]
    ed_legacy = raw[1]["regions"]

    prov_2025_by_key: dict[str, str] = {}
    wards_2025_by_prov: dict[str, dict[str, str]] = defaultdict(dict)
    ward_to_provs_2025: dict[str, set[str]] = defaultdict(set)

    for _, name, full, en, _, wards in ed_2025:
        for lbl in (name, full, en):
            k = re.sub(r"^(?:tp|tinh|thanh-pho)-", "", area_key(lbl))
            prov_2025_by_key[k] = name
        for w in wards:
            wk = re.sub(r"^(?:phuong|xa|dac-khu)-", "", area_key(w))
            wards_2025_by_prov[name][wk] = w
            ward_to_provs_2025[wk].add(name)

    legacy_prov_to_2025: dict[str, str] = {}
    provs_merged_into: dict[str, list[str]] = defaultdict(list)
    for _, name, full, en, _, _ in ed_legacy:
        base_k = re.sub(r"^(?:tp|tinh|thanh-pho)-", "", area_key(name))
        target = _PROVINCE_MERGER_2025.get(base_k) or prov_2025_by_key.get(base_k)
        if target:
            for lbl in (name, full, en):
                k = re.sub(r"^(?:tp|tinh|thanh-pho)-", "", area_key(lbl))
                legacy_prov_to_2025[k] = target
            if name != target and name not in provs_merged_into[target]:
                provs_merged_into[target].append(name)

    # Reverse index: (province_2025, ward_key) -> legacy districts
    ward_to_legacy_dist: dict[tuple[str, str], list[str]] = defaultdict(list)
    dist_to_wards_key: dict[tuple[str, str], tuple[str, ...]] = {}
    dist_to_prov: dict[str, set[str]] = defaultdict(set)
    for prov, mapping in _LEGACY_DISTRICT_TO_WARDS_2025.items():
        for dist_name, w_list in mapping.items():
            dk = re.sub(r"^(?:quan|huyen|thi-xa|tp|thanh-pho)-", "", area_key(dist_name))
            dist_to_wards_key[(prov, dk)] = w_list
            dist_to_prov[dk].add(prov)
            for w in w_list:
                wk = re.sub(r"^(?:phuong|xa)-", "", area_key(w))
                if dist_name not in ward_to_legacy_dist[(prov, wk)]:
                    ward_to_legacy_dist[(prov, wk)].append(dist_name)

    return (
        prov_2025_by_key,
        wards_2025_by_prov,
        ward_to_provs_2025,
        legacy_prov_to_2025,
        provs_merged_into,
        ward_to_legacy_dist,
        dist_to_wards_key,
        dist_to_prov,
    )


(
    _PROV_2025_BY_KEY,
    _WARDS_2025_BY_PROV,
    _WARD_TO_PROVS_2025,
    _LEGACY_PROV_TO_2025,
    _PROVS_MERGED_INTO,
    _WARD_TO_LEGACY_DIST,
    _DIST_TO_WARDS,
    _DIST_TO_PROV,
) = _load_editions()


def normalize_province_2025(name: str | None) -> str | None:
    if not name:
        return None
    k = re.sub(r"^(?:tp|tinh|thanh-pho)-", "", area_key(name))
    return _PROV_2025_BY_KEY.get(k) or _LEGACY_PROV_TO_2025.get(k)


def _strip_local_prefix(text: str) -> tuple[str, bool, bool]:
    k = area_key(text)
    is_dist_prefix = k.startswith(("quan-", "huyen-", "thi-xa-"))
    is_ward_prefix = k.startswith(("phuong-", "xa-"))
    stripped = re.sub(r"^(?:quan|huyen|thi-xa|phuong|xa|tp|thanh-pho)-", "", k)
    return stripped, is_dist_prefix, is_ward_prefix


def resolve_vn_area(query: str) -> BiTemporalArea:
    """Resolve any legacy or 2025 Vietnamese administrative query into a BiTemporalArea."""
    raw = (query or "").strip()
    if not raw:
        return BiTemporalArea(raw, None, (), (), (), False, "UNKNOWN")

    local, city_raw = split_area(raw)
    prov_2025 = normalize_province_2025(city_raw) if city_raw else None
    is_legacy_prov = bool(
        city_raw
        and prov_2025
        and re.sub(r"^(?:tp|tinh|thanh-pho)-", "", area_key(city_raw)) in _PROVINCE_MERGER_2025
    )

    if not local and prov_2025:
        merged = tuple(_PROVS_MERGED_INTO.get(prov_2025, ()))
        return BiTemporalArea(raw, prov_2025, (), merged, (), is_legacy_prov, "PROVINCE")

    # Handle 3-tier comma-separated Vietnamese addresses ("Dịch Vọng Hậu, Cầu Giấy, Hà Nội"):
    # resolve from finest unit (ward) to coarser unit (district) within the parsed province.
    if local and "," in local:
        for seg in (part.strip() for part in local.split(",") if part.strip()):
            sub_query = f"{seg}, {prov_2025}" if prov_2025 else seg
            sub_res = resolve_vn_area(sub_query)
            if sub_res.matched_level != "UNKNOWN":
                return BiTemporalArea(
                    raw,
                    sub_res.province_2025 or prov_2025,
                    sub_res.wards_2025,
                    sub_res.legacy_provinces,
                    sub_res.legacy_districts,
                    sub_res.is_legacy_query or is_legacy_prov,
                    sub_res.matched_level,
                )

    local_key, is_dist_prefix, is_ward_prefix = _strip_local_prefix(local or raw)
    # Check if the raw string itself is a province
    if not city_raw and not is_dist_prefix and not is_ward_prefix:
        direct_prov = normalize_province_2025(raw)
        if direct_prov:
            merged = tuple(_PROVS_MERGED_INTO.get(direct_prov, ()))
            is_leg = re.sub(r"^(?:tp|tinh|thanh-pho)-", "", area_key(raw)) in _PROVINCE_MERGER_2025
            return BiTemporalArea(raw, direct_prov, (), merged, (), is_leg, "PROVINCE")

    # Infer province if unambiguous
    if prov_2025 is None:
        cand_provs = set()
        if not is_ward_prefix:
            cand_provs.update(_DIST_TO_PROV.get(local_key, ()))
        if not is_dist_prefix:
            cand_provs.update(_WARD_TO_PROVS_2025.get(local_key, ()))
        if len(cand_provs) == 1:
            prov_2025 = next(iter(cand_provs))

    merged_provs = tuple(_PROVS_MERGED_INTO.get(prov_2025 or "", ()))

    # 1. Explicit ward prefix OR known 2025 ward (not explicitly prefixed as district)
    if prov_2025 and not is_dist_prefix:
        # Check legacy ward redirect first (e.g. "Phường Dịch Vọng Hậu" -> "Cầu Giấy")
        redirect_w = _LEGACY_WARD_TO_2025.get(prov_2025, {}).get(local_key)
        if redirect_w:
            wk = area_key(redirect_w)
            leg_dists = tuple(_WARD_TO_LEGACY_DIST.get((prov_2025, wk), ()))
            return BiTemporalArea(
                raw, prov_2025, (redirect_w,), merged_provs, leg_dists, True, "WARD_2025"
            )
        if is_ward_prefix or (prov_2025, local_key) not in _DIST_TO_WARDS:
            w25 = _WARDS_2025_BY_PROV.get(prov_2025, {}).get(local_key)
            if w25:
                leg_dists = tuple(_WARD_TO_LEGACY_DIST.get((prov_2025, local_key), ()))
                return BiTemporalArea(
                    raw, prov_2025, (w25,), merged_provs, leg_dists, is_legacy_prov, "WARD_2025"
                )

    # 2. Legacy district crosswalk (e.g., "Quận Cầu Giấy" or "Cầu Giấy")
    if prov_2025 and (prov_2025, local_key) in _DIST_TO_WARDS:
        wards = _DIST_TO_WARDS[(prov_2025, local_key)]
        # Find canonical legacy district spelling
        dist_label = next(
            (
                d
                for d in _LEGACY_DISTRICT_TO_WARDS_2025.get(prov_2025, {})
                if re.sub(r"^(?:quan|huyen|thi-xa|tp|thanh-pho)-", "", area_key(d)) == local_key
            ),
            local or raw,
        )
        return BiTemporalArea(
            raw, prov_2025, wards, merged_provs, (dist_label,), True, "LEGACY_DISTRICT"
        )

    # 3. Fallback: ward without explicit province if unique across 2025 registry
    if prov_2025:
        w25 = _WARDS_2025_BY_PROV.get(prov_2025, {}).get(local_key)
        if w25:
            leg_dists = tuple(_WARD_TO_LEGACY_DIST.get((prov_2025, local_key), ()))
            return BiTemporalArea(
                raw, prov_2025, (w25,), merged_provs, leg_dists, is_legacy_prov, "WARD_2025"
            )

    return BiTemporalArea(raw, prov_2025, (), merged_provs, (), is_legacy_prov, "UNKNOWN")


def canonical_ward_2025(
    region: str | None,
    district: str | None,
    ward: str | None,
    address: str | None = None,
) -> tuple[str | None, str | None]:
    """Derive canonical (province_2025, ward_2025) from listing administrative fields."""
    prov = normalize_province_2025(region)
    if ward:
        res = resolve_vn_area(f"{ward}, {prov}" if prov else ward)
        if res.wards_2025:
            return res.province_2025 or prov, res.wards_2025[0]
    if district:
        res = resolve_vn_area(f"{district}, {prov}" if prov else district)
        if res.wards_2025:
            # If the district itself shares a name with one of its 2025 wards, return it;
            # otherwise keep the first canonical ward only when unique (1-to-1).
            dk, _, _ = _strip_local_prefix(district)
            for w in res.wards_2025:
                if area_key(w) == dk:
                    return res.province_2025 or prov, w
            if len(res.wards_2025) == 1:
                return res.province_2025 or prov, res.wards_2025[0]
    if address and prov:
        for token in re.split(r"[,;\-|]+", address):
            tok = token.strip()
            if not tok:
                continue
            res = resolve_vn_area(f"{tok}, {prov}")
            if res.matched_level == "WARD_2025" and res.wards_2025:
                return prov, res.wards_2025[0]
    return prov, None


def matches_bitemporal_area(
    query: str,
    *,
    region: str | None,
    district: str | None,
    ward: str | None,
    ward_2025: str | None = None,
) -> bool:
    """Return True if a listing matches a query across legacy 3-tier OR 2025 2-tier naming."""
    if not query or not query.strip():
        return True
    q_area = resolve_vn_area(query)
    row_prov = normalize_province_2025(region)

    if q_area.province_2025 and row_prov and q_area.province_2025 != row_prov:
        return False

    if q_area.matched_level == "PROVINCE":
        return bool(q_area.province_2025 and row_prov == q_area.province_2025)

    # Normalize listing's own ward / district keys
    row_wards: set[str] = set()
    for raw_w in (ward_2025, ward):
        if raw_w:
            wk, _, _ = _strip_local_prefix(raw_w)
            if wk:
                row_wards.add(wk)
                if row_prov and wk in _LEGACY_WARD_TO_2025.get(row_prov, {}):
                    row_wards.add(area_key(_LEGACY_WARD_TO_2025[row_prov][wk]))

    row_dist_key = _strip_local_prefix(district)[0] if district else ""

    q_ward_keys = {area_key(w) for w in q_area.wards_2025}
    q_dist_keys = {_strip_local_prefix(d)[0] for d in q_area.legacy_districts}

    if q_ward_keys and (row_wards & q_ward_keys):
        return True
    if q_dist_keys and row_dist_key and row_dist_key in q_dist_keys:
        # If user queried a specific 2025 ward (not a whole legacy district), require either
        # matching ward or absent ward on the legacy row (don't match a different explicit ward).
        if q_area.matched_level == "WARD_2025" and row_wards:
            return bool(row_wards & q_ward_keys)
        return True

    # Fallback direct substring equality on stripped keys
    q_raw_key = _strip_local_prefix(query)[0]
    return bool(q_raw_key and (q_raw_key in row_wards or q_raw_key == row_dist_key))
