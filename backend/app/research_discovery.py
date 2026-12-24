"""Search hints are not evidence. Only the publisher can expand its own directory."""

import os

from bs4 import BeautifulSoup

from .publisher_locality import area_key, district_key

# Rendering of catalogue values for public search only. Never classify user text.
TYPE_LABELS = {
    "ROOM": "phòng trọ",
    "APARTMENT": "căn hộ",
    "STUDIO": "studio",
    "HOUSE": "nhà",
    "SHARED_ROOM": "phòng ở ghép",
}


def web_engines():
    engines = dict.fromkeys(
        item.strip() for item in os.getenv("F02_WEB_ENGINES", "mwmbl").split(",") if item.strip()
    )
    return tuple(engines)


def search_phrases(area, document):
    item = document["items"].get("property_type", {})
    codes = (
        (item.get("option_order") or item.get("value") or [])
        if item.get("state") == "KNOWN"
        else []
    )
    # Alternatives are separate queries. Requiring every kind on one page loses recall.
    for code in dict.fromkeys(codes):
        if code in TYPE_LABELS:
            yield f"thuê {TYPE_LABELS[code]} {area}"
    yield f"thuê {area}"


def directory_paths(html, locality):
    """Follow only indexed local paths and require independent location proof on every hit."""
    wanted = district_key(locality)
    if not wanted:
        return []
    paths = {}
    for tr in BeautifulSoup(html, "html.parser").select("main table tbody tr"):
        cols = tr.find_all("td", recursive=False)
        if len(cols) < 3:
            continue
        link = cols[0].select_one("a[href]")
        if not link:
            continue
        path = link["href"]
        slug = path.removeprefix("/ha-noi/")
        if not slug or slug != area_key(slug) or path != "/ha-noi/" + slug:
            continue
        aliases = (
            label.strip() for col in cols[:3] for label in col.get_text(" ", strip=True).split(",")
        )
        if any(district_key(label) == wanted for label in aliases):
            paths[path] = None
    return list(paths)
