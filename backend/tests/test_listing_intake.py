"""Unit and API tests for schema-driven, quote-grounded F03 Quick-Paste intake."""

from fastapi.testclient import TestClient

from app.domain import contains_quote
from app.listing_intake import parse_manual_listing_text

pytest_plugins = ["test_api"]


def test_parse_manual_listing_text_messy_vietnamese_post():
    text = (
        "Cho thuê căn hộ studio full đồ ban công thoáng\n"
        "Địa chỉ: Ngõ 12 Xuân La, Tây Hồ, Hà Nội\n"
        "Diện tích 28m2, giá thuê 3,8tr/tháng\n"
        "Điện 3,8k/số, nước 100k/người, wifi 100k/phòng, dịch vụ 50k/người\n"
        "Gửi xe 120k/tháng, cọc 1 tháng."
    )
    parsed = parse_manual_listing_text(text, url="https://example.com/fb/post/123")

    assert parsed["title"] == "Cho thuê căn hộ studio full đồ ban công thoáng"
    assert parsed["url"] == "https://example.com/fb/post/123"
    assert parsed["property_type"] in {"APARTMENT", "STUDIO"}
    assert parsed["address"] == "Ngõ 12 Xuân La, Tây Hồ, Hà Nội"
    assert parsed["floor_area_m2"] == 28.0
    assert parsed["rent_vnd"] == 3_800_000
    assert parsed["room_fee_vnd"] == 100_000
    assert parsed["person_fee_vnd"] == 150_000
    assert parsed["missing_fields"] == []
    # Every returned quote must be verbatim in the source text.
    for quote in parsed["quotes"].values():
        for part in quote.split("; "):
            assert contains_quote(text, part)


def test_parse_manual_listing_text_never_mistakes_metered_rates_for_rent_or_fixed_fees():
    text = (
        "Phòng trọ sinh viên gần trường\n"
        "Điện 3.8k/số, nước 30k/khối\n"
        "Liên hệ trực tiếp để biết giá."
    )
    parsed = parse_manual_listing_text(text)

    assert parsed["property_type"] == "ROOM"
    assert parsed["rent_vnd"] is None
    assert parsed["room_fee_vnd"] == 0
    assert parsed["person_fee_vnd"] == 0
    assert "rent_vnd" in parsed["missing_fields"]
    assert "address" in parsed["missing_fields"]
    assert "floor_area_m2" in parsed["missing_fields"]


def test_parse_text_endpoint_auth_validation_and_grounding(clients):
    alice, _, _ = clients
    anon = TestClient(alice.app)

    assert anon.post("/v1/saved-offers:parse-text", json={"text": "Phòng 3.5tr"}).status_code == 401
    assert alice.post("/v1/saved-offers:parse-text", json={"text": "   "}).status_code == 422
    assert (
        alice.post(
            "/v1/saved-offers:parse-text",
            json={"text": "Phòng 3.5tr", "url": "https://user:pass@example.com/1"},
        ).status_code
        == 422
    )
    assert (
        alice.post(
            "/v1/saved-offers:parse-text",
            json={"text": "Phòng\x003.5tr"},
        ).status_code
        == 422
    )

    resp = alice.post(
        "/v1/saved-offers:parse-text",
        json={
            "text": (
                "Phòng trọ khép kín Cầu Giấy\n"
                "Đ/c: Trần Thái Tông, Cầu Giấy, Hà Nội\n"
                "25 m2 - 4,2 triệu/tháng - mạng 100k/phòng"
            ),
            "url": "https://example.com/zalo/456",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["rent_vnd"] == 4_200_000
    assert body["floor_area_m2"] == 25.0
    assert body["room_fee_vnd"] == 100_000
    assert body["property_type"] == "ROOM"
    assert body["address"] == "Trần Thái Tông, Cầu Giấy, Hà Nội"
    assert body["url"] == "https://example.com/zalo/456"
    assert body["missing_fields"] == []
