"""Deterministic fixture corpus and row-to-Lead helpers for F05 Scheduled Rental Catalog."""

from __future__ import annotations

from datetime import UTC, datetime

from .db import CatalogListing
from .listing_evidence import Lead, Point
from .source_registry import SourceRegistry


def fixture_catalog_leads(registry: SourceRegistry) -> list[Lead]:
    """Deterministic multi-source fixture corpus used strictly when MODEL_MODE=fixture."""
    source_names = [a.display_name for a in registry.catalog_adapters()]
    src_a = source_names[0] if len(source_names) > 0 else "Trọ Hà Nội"
    src_b = source_names[1] if len(source_names) > 1 else "eno.vn"
    src_c = source_names[2] if len(source_names) > 2 else src_a
    now_iso = datetime.now(UTC).isoformat()
    return [
        Lead(
            offer_id="cat-hn-xuanla-1",
            url="https://trohanoi.com/ha-noi/tay-ho/phong-studio-ngo-12-xuan-la",
            title="Phòng studio ban công thoáng ngõ 12 Xuân La",
            source=src_a,
            price_quote="3,6 triệu/tháng",
            rent_vnd=3_600_000,
            published_monthly_vnd=3_600_000,
            room_fee_vnd=100_000,
            person_fee_vnd=150_000,
            evidence="MONTHLY_MENTION",
            street_address="Ngõ 12 Xuân La",
            published_ward="Xuân La",
            published_district="Tây Hồ",
            published_locality="Tây Hồ",
            published_region="Hà Nội",
            floor_area_m2=25.0,
            published_property_type="STUDIO",
            published_point=Point(lat=21.0644, lon=105.8058),
            availability="PUBLISHED_VACANT",
            observed_at=now_iso,
        ),
        Lead(
            offer_id="cat-hn-caugiay-2",
            url="https://eno.vn/ha-noi/cau-giay/phong-tro-khep-kin-tran-thai-tong",
            title="Phòng trọ khép kín full đồ Trần Thái Tông",
            source=src_b,
            price_quote="4,2 triệu/tháng",
            rent_vnd=4_200_000,
            published_monthly_vnd=4_200_000,
            room_fee_vnd=200_000,
            person_fee_vnd=0,
            evidence="MONTHLY_MENTION",
            street_address="88 Trần Thái Tông",
            published_ward="Dịch Vọng Hậu",
            published_district="Cầu Giấy",
            published_locality="Cầu Giấy",
            published_region="Hà Nội",
            floor_area_m2=28.0,
            published_property_type="ROOM",
            published_point=Point(lat=21.0315, lon=105.7885),
            availability="PUBLISHED_VACANT",
            observed_at=now_iso,
        ),
        Lead(
            offer_id="cat-hn-dongda-3",
            url="https://trohanoi.com/ha-noi/dong-da/can-ho-mini-chua-lang",
            title="Căn hộ mini cửa sổ rộng Chùa Láng",
            source=src_a,
            price_quote="4,8 triệu/tháng",
            rent_vnd=4_800_000,
            published_monthly_vnd=4_800_000,
            room_fee_vnd=150_000,
            person_fee_vnd=100_000,
            evidence="MONTHLY_MENTION",
            street_address="Ngõ 91 Chùa Láng",
            published_ward="Láng Thượng",
            published_district="Đống Đa",
            published_locality="Đống Đa",
            published_region="Hà Nội",
            floor_area_m2=30.0,
            published_property_type="APARTMENT",
            published_point=Point(lat=21.0235, lon=105.8049),
            availability="UNCONFIRMED",
            observed_at=now_iso,
        ),
        Lead(
            offer_id="cat-hn-hadong-4",
            url="https://eno.vn/ha-noi/ha-dong/phong-sinh-vien-nguyen-trai-ptit",
            title="Phòng trọ thoáng gần Học viện Bưu chính Nguyễn Trãi",
            source=src_c,
            price_quote="2,9 triệu/tháng",
            rent_vnd=2_900_000,
            published_monthly_vnd=2_900_000,
            room_fee_vnd=100_000,
            person_fee_vnd=0,
            evidence="MONTHLY_MENTION",
            street_address="Ngõ 4 Ao Sen, Nguyễn Trãi",
            published_ward="Mộ Lao",
            published_district="Hà Đông",
            published_locality="Hà Đông",
            published_region="Hà Nội",
            floor_area_m2=22.0,
            published_property_type="ROOM",
            published_point=Point(lat=20.9806, lon=105.7875),
            availability="PUBLISHED_VACANT",
            observed_at=now_iso,
        ),
        Lead(
            offer_id="cat-hcm-binhthanh-5",
            url="https://eno.vn/ho-chi-minh/binh-thanh/studio-dien-bien-phu",
            title="Studio có gác máy lạnh đường Điện Biên Phủ",
            source=src_b,
            price_quote="5,2 triệu/tháng",
            rent_vnd=5_200_000,
            published_monthly_vnd=5_200_000,
            room_fee_vnd=200_000,
            person_fee_vnd=0,
            evidence="MONTHLY_MENTION",
            street_address="210 Điện Biên Phủ",
            published_ward="Phường 17",
            published_district="Bình Thạnh",
            published_locality="Bình Thạnh",
            published_region="TP. Hồ Chí Minh",
            floor_area_m2=26.0,
            published_property_type="STUDIO",
            published_point=Point(lat=10.7992, lon=106.7098),
            availability="PUBLISHED_VACANT",
            observed_at=now_iso,
        ),
    ]


def lead_from_catalog_row(row: CatalogListing) -> Lead:
    """Rehydrate a persisted `CatalogListing` into a typed `Lead` for live F01 matching."""
    try:
        return Lead.model_validate(row.lead_snapshot)
    except Exception:  # noqa: BLE001
        return Lead(
            offer_id=row.offer_key,
            url=row.url,
            title=row.title,
            source=row.source,
            price_quote=f"{row.rent_vnd:,} ₫/tháng" if row.rent_vnd else "",
            rent_vnd=row.rent_vnd or 0,
            room_fee_vnd=row.room_fee_vnd,
            person_fee_vnd=row.person_fee_vnd,
            evidence="MONTHLY_MENTION" if row.rent_vnd else "UNCERTAIN_DETAIL",
            street_address=row.address,
            published_ward=row.ward,
            published_district=row.district,
            published_region=row.region,
            floor_area_m2=row.floor_area_m2,
            published_property_type=row.property_type,
            published_point=(
                Point(lat=row.lat, lon=row.lon)
                if row.lat is not None and row.lon is not None
                else None
            ),
            availability=row.availability,
        )
