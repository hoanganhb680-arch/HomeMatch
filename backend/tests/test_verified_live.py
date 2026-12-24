"""Opt-in. Synthetic documents only, no third-party rental data or contact details."""

import os

import pytest

from app.listing_evidence import Lead
from app.research_intelligence import ResearchModel

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.getenv("F02_SYNTHETIC_LIVE") != "1", reason="explicit opt-in required"),
]


async def test_live_reader():
    model = ResearchModel(None, sources={"synthetic"})
    row = Lead(
        title="Studio",
        url="https://example.org/unit",
        source="synthetic",
        rent_vnd=4600000,
        price_quote="4600000",
        published_monthly_vnd=4600000,
        evidence="UNCERTAIN_DETAIL",
    )
    rows = await model.read(
        row,
        "Giá thuê nguyên căn 4,6 triệu/tháng. Phí dịch vụ bắt buộc 120 nghìn/người/tháng. Đặt cọc một tháng.",
    )
    print("reader", model.events)
    assert len(rows) == 1 and rows[0].evidence == "UNCERTAIN_DETAIL"
    assert "4,6" in rows[0].detail_price_quote
    assert rows[0].suggested_person_fee_vnd == 120000 and not rows[0].person_fee_vnd


async def test_live_planner():
    model = ResearchModel(None, planner=True)
    plan = await model.plan(
        {
            "criteria": ["property_type", "amenities.elevator"],
            "property_types": ["STUDIO"],
            "gaps": {"amenities.elevator": 3},
            "matched": 0,
        }
    )
    print("planner", model.events[-1], bool(plan))
    assert len(model.events) == 1 and model.events[-1]["status"] == "OK"
