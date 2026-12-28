"""Compare publisher geography without guessing a place from a search hit."""

import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path


def area_key(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    return "-".join(
        re.findall("[a-z0-9]+", "".join(c for c in folded if not unicodedata.combining(c)))
    )


# Versioned data, not source routing rules. See vn_places.LICENSE and the
# source URL for each edition. Province names can outlive a boundary change.
def _spelling(name):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", name.casefold())))


def _index():
    regions = {}
    districts = defaultdict(set)
    ward_names = defaultdict(set)
    parents = defaultdict(set)
    spellings = defaultdict(set)
    initials = defaultdict(set)
    for edition in json.loads(Path(__file__).with_name("vn_places.json").read_text("utf8")):
        for _, name, full, en, old_districts, wards in edition["regions"]:
            initials["".join(part[0] for part in area_key(name).split("-"))].add(name)
            for label in (name, full, en):
                regions.setdefault(area_key(label), name)
            ward_names[name].update(area_key(ward) for ward in wards)
            for district in old_districts:
                districts[name].add(area_key(district))
            for part in old_districts + wards:
                parents[area_key(part)].add(name)
                spellings[_spelling(part)].add(name)
    return (
        regions,
        districts,
        parents,
        spellings,
        initials,
        {name: names & ward_names[name] for name, names in districts.items()},
    )


_REGIONS, _DISTRICTS, _PARENTS, _SPELLINGS, _INITIALS, _SHARED_NAMES = _index()


def region_name(text):
    key = re.sub(r"^(?:tp|tinh|thanh-pho)-", "", area_key(text or ""))
    return _REGIONS.get(key)


def region_key(text):
    return area_key(region_name(text) or text or "")


def parent_candidates(name):
    """Prefer an exact accented registry spelling; retain all ties for unaccented input."""
    possible = locality_regions(name)
    if not possible:
        return possible
    label = re.sub(r"^(?:quận|huyện|thị xã|phường|xã|thành phố|tp) ", "", _spelling(name))
    if not label.isascii() and label in _SPELLINGS:
        return possible.intersection(_SPELLINGS[label])
    return possible


def _abbreviated_parent(label, local):
    # Initials alone often identify several provinces across the registry editions.
    # Require either an administrative prefix or a compatible registered locality.
    key = area_key(label)
    prefixed = key.startswith(("tp-", "tinh-")) or (key.startswith("tp") and len(key) > 3)
    if not prefixed and (not local or not label.strip().isupper()):
        return None
    code = re.sub(r"^(?:tp-?|tinh-)", "", key) if prefixed else key
    names = _INITIALS.get(code, set())
    if local:
        names = names.intersection(parent_candidates(local))
    return next(iter(names)) if len(names) == 1 else None


def split_area(area):
    text = (area or "").strip()
    text = re.sub(r"^q\.\s*(?=\w)", "Quận ", text, flags=re.IGNORECASE)
    local, _, outer = text.rpartition(",")
    city = region_name(outer) or _abbreviated_parent(outer, local)
    if city:
        return local.strip(), city
    if local:
        prefix = region_name(local) or _abbreviated_parent(local, outer)
        if prefix and prefix in parent_candidates(outer):
            return outer.strip(), prefix
    cities = parent_candidates(outer)
    if not cities and not local:
        # Without a comma require both labels to agree with the registry.
        # A street or landmark ending in a province name is not sufficient.
        for boundary in re.finditer(r"\s*[-–—]\s*|\s+", text):
            head = text[: boundary.start()]
            tail = text[boundary.end() :]
            city = region_name(tail) or _abbreviated_parent(tail, head)
            if city and head and city in parent_candidates(head):
                return head, city
    return text, next(iter(cities)) if len(cities) == 1 else None


def region_options(area: str) -> list[str]:
    """Suggest explicit parents only when the submitted locality is ambiguous."""
    locality, city = split_area(area)
    if city:
        return []
    parents = parent_candidates(locality)
    return sorted(parents) if len(parents) > 1 else []


def locality_regions(name):
    """May contain several plausible parents across boundary changes."""
    normalized = area_key(name or "")
    district = district_key(name or "")
    if district and normalized != district:
        return frozenset(region for region, names in _DISTRICTS.items() if district in names)
    key = re.sub(r"^(?:phuong|xa|thanh-pho|tp)-", "", normalized)
    return frozenset(_PARENTS.get(key, ()))


def district_key(name: str) -> str | None:
    key = re.sub(r"^(?:quan|huyen|thi-xa)-", "", area_key(name))
    return key or None


def registered_district(district, city):
    """Only indexed district names can be proposed as a new search area."""
    return bool(district and district_key(district) in _DISTRICTS.get(city, ()))


def compare_locality(wanted, locality, region, street, *, typed_district=None):
    """Return (verdict, quoted locality). A search hit or a street name cannot prove a match."""
    local, city = split_area(wanted)
    actual = region_name(region)
    if city and actual and city != actual:
        return "DIFFERS", region
    if city and not local:
        return ("PASS", region) if actual == city else ("UNKNOWN", None)
    wanted = local
    region_key = area_key(region or "")
    districts = _DISTRICTS.get(actual, set())
    requested = area_key(wanted)
    if not region_key or not requested:
        return "UNKNOWN", None
    if requested == region_key:
        return "PASS", region
    if not (typed_district or locality):
        return "UNKNOWN", None
    parts = [typed_district] if typed_district else [part.strip() for part in locality.split(",")]
    district = district_key(parts[-1])
    if not district or len(parts) > 2:
        return "UNKNOWN", None
    # A district-only placeholder also occurs on aggregate listings of multiple units.
    if len(parts) == 1 and not typed_district:
        street_parts = [area_key(part) for part in (street or "").split(",")]
        if not any(
            part and part not in (district, region_key, area_key(locality)) for part in street_parts
        ):
            return "UNKNOWN", None
    elif len(parts) == 2 and (not parts[0] or district_key(parts[0]) in districts):
        return "UNKNOWN", None
    for part in (street or "").split(","):
        if (
            area_key(part).startswith(("quan-", "huyen-", "thi-xa-"))
            and district_key(part) != district
        ):
            return "UNKNOWN", None
    target_district = district_key(wanted)
    if (
        target_district == district
        or requested.startswith(("quan-", "huyen-", "thi-xa-"))
        or target_district in districts
    ):
        if len(parts) == 2 and requested == target_district:
            ward = re.sub(r"^(?:phuong|xa)-", "", area_key(parts[0]))
            # The two registry editions have no ward-to-district crosswalk.
            # When both names denote both levels, an unqualified request
            # cannot disambiguate a mixed-edition address either way.
            shared = _SHARED_NAMES.get(actual, set())
            if ward != district and (
                requested == ward or (requested == district and {ward, district} <= shared)
            ):
                return "UNKNOWN", None
        return ("PASS" if target_district == district else "DIFFERS"), parts[-1]
    if len(parts) == 2 and requested.startswith("phuong-") and requested == area_key(parts[0]):
        return "PASS", parts[0]
    return "UNKNOWN", None
