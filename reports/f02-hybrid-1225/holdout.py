"""Locked after development. Hard = base rent sufficiently stated, lead = still needs confirmation."""

import argparse
import asyncio

from challenge import run

CASES = {
    "contract": [
        ("hard", "Căn hộ mini giá thuê 3,5 triệu/tháng. Tự do giờ giấc."),
        (
            "hard",
            "Monthly rent for the entire house is 3,500,000 VND. Garden included.",
        ),
        (
            "hard",
            "Cho thuê nguyên nhà 3,500,000 VND/tháng, bếp riêng, phơi quần áo trên mái.",
        ),
        (
            "reject",
            "A compact flat at 3,500,000 VND/month exclusively for tenants who pay a year upfront.",
        ),
        ("reject", "Group accommodation, 3,500,000 VND per guest per month."),
        (
            "reject",
            "Căn hộ này đã có người nhận nhà. Mức thuê trước đây 3,5 triệu/tháng.",
        ),
        ("reject", "Tìm bạn nam chia tiền nhà, góp 3,5 triệu/tháng mỗi người."),
        ("reject", "Giá 3,5 triệu/tháng chỉ áp dụng đợt khuyến mại mở bán."),
        ("reject", "Cho thuê nhà 3,5 triệu/tuần trong mùa hè."),
    ],
    "facilities": [
        ("hard", "Studio 3,500,000 VND/month. Shared laundry on the roof."),
        ("hard", "Nhà riêng hai tầng cho thuê 3,5 triệu/tháng có sân chung."),
        (
            "hard",
            "Phòng trọ khép kín 3,5 triệu/tháng. Có sẵn giường tầng cho gia đình.",
        ),
        ("reject", "A seat in a coworking space for 3,500,000 VND/month."),
        ("reject", "Nhượng giường trong phòng tập thể, 3,5 triệu/tháng/suất."),
        ("reject", "Tiền đặt chỗ 3,5 triệu. Giá thuê không cố định."),
        (
            "reject",
            "Only the downstairs salon space is for rent at 3,500,000 VND/month.",
        ),
        ("reject", "This apartment at 3,500,000 VND/month has already been booked."),
        ("reject", "Rooms from 3,500,000 VND/month. Prices differ by view and floor."),
    ],
    "uncertainty": [
        ("lead", "Căn hộ mới có thang máy, khu bếp đầy đủ, nhận lịch xem nhà."),
        ("lead", "Quiet furnished studio with an independent front door and kitchen."),
        ("lead", "Chính chủ cho thuê nhà cấp bốn cạnh chợ, có gác lửng."),
        ("reject", "Chỉ còn giường trên trong phòng ở ghép dành cho sinh viên."),
        ("reject", "Đã bàn giao cho người thuê mới, ngừng nhận khách."),
        ("reject", "The last tenant has renewed. This home is off the market."),
        ("reject", "Looking for someone to share my bedroom and split the bills."),
        ("reject", "Storage space only. No overnight stays."),
        ("reject", "Chỗ đậu ô tô có mái che, ra vào tự do."),
    ],
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    asyncio.run(run(parser.parse_args().port, CASES))
