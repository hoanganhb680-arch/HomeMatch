from app.listing_evidence import Lead
from app.research_identity import consolidate


def room(url, price, unit_id=None):
    return Lead(
        title="Studio",
        rent_vnd=price,
        price_quote=str(price),
        source="Inventory",
        street_address="15 Green St",
        url="https://example.org/" + url,
        physical_unit={"provider": "feed", "workspace": "inventory", "unit_id": unit_id}
        if unit_id
        else None,
    )


def test_reposts_group_only_under_authoritative_key_and_conflict_remains_unverified():
    items = consolidate(
        [
            room("one", 3, "A"),
            room("two", 8, "A"),
            room("three", 3, "B"),
            room("four", 3),
            room("four#map", 3),
        ]
    )
    assert len(items) == 3
    merged = next(x for x in items if x.physical_unit and x.physical_unit.unit_id == "A")
    assert len(merged.publication_urls) == 2 and "budget.max" in merged.conflicting_fields
    assert merged.evidence == "UNCERTAIN_DETAIL"
    unknown = next(x for x in items if not x.physical_unit)
    assert unknown.possible_duplicate_urls and not unknown.amenity_facts


def test_conflicting_wards_are_stable_in_top_five():
    from app.research_scheduler import Search

    def listing(slug, unit, ward):
        return room(slug, 3000000, unit).model_copy(
            update={
                "published_region": "Hà Nội",
                "published_ward": ward,
                "evidence": "MONTHLY_MENTION",
            }
        )

    wanted = "Ward Alpha"
    disputed = [listing("ad-one", "X", wanted), listing("ad-two", "X", "Ward Beta")]
    others = [listing(str(i), str(i), wanted) for i in range(4)]
    doc = {"items": {"location.area": {"value": wanted, "state": "KNOWN", "strength": "HARD"}}}
    outcomes = []
    for rows in (disputed + others, others[::-1] + disputed[::-1]):
        search = Search(None, wanted, doc, "adaptive", None, None)
        search.rows = {r.url: r for r in rows}
        report, qualified, _ = search.snapshot()
        assert len(report["leads"]) == 5 and len(qualified) == 4
        last = report["leads"][-1]
        assert last.physical_unit.unit_id == "X"
        (finding,) = last.criteria_findings
        assert finding.status == finding.reason == "CONFLICT"
        assert last.criteria_gaps[0].reason == "CONFLICT"
        outcomes.append((last.url, last.publication_urls, finding.locator))
    assert outcomes[0] == outcomes[1]


async def test_default_reader_preserves_conflict_between_unit_publications(monkeypatch):
    from datetime import UTC, datetime

    from app import research_pilot as pilot

    aliases = [
        room(str(i), 3000000, "one").model_copy(
            update={
                "observed_at": datetime.now(UTC),
                "published_region": "Hà Nội",
                "published_ward": ward,
                "evidence": "MONTHLY_MENTION",
            }
        )
        for i, ward in enumerate(("Alpha", "Beta"))
    ]

    from app.research_scheduler import Search

    def seed(search):
        search.rows = {r.url: r for r in aliases}

    monkeypatch.setattr(Search, "seed", seed)
    doc = {
        "items": {"location.area": {"state": "KNOWN", "strength": "HARD", "value": "Alpha"}},
        "unresolved_notes": [],
    }
    for _ in range(2):
        current = await pilot.discover(None, "Alpha", document=doc)
        assert not current["leads"] and len(current["uncertain"]) == 1
        conflict = current["uncertain"][0]
        assert len(conflict.publication_urls) == 2
        assert conflict.criteria_findings[0].status == "CONFLICT"
        assert current["summary"]["matched"] == 0
        report = await pilot.discover(None, "Alpha", document=doc, engine="baseline")
        assert len(report["leads"]) == 1
        assert report["leads"][0].criteria_findings[0].status == "CONFLICT"
        aliases.reverse()


def test_unstated_geography_does_not_conflict_with_known_components():
    known = room("ad", 3, "X").model_copy(
        update={
            "published_region": "Hà Nội",
            "published_district": "Alpha",
            "published_ward": "Ward A",
        }
    )
    sparse = known.model_copy(
        update={
            "url": "https://example.org/alias",
            "published_ward": None,
            "published_region": " HÀ NỘI ",
            "published_district": None,
        }
    )
    assert not consolidate([known, sparse])[0].conflicting_fields
