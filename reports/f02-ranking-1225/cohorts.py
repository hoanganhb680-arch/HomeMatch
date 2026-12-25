"""Synthetic, fully labelled candidate sets. Each listing is a distinct offer."""

import argparse
import asyncio
import runpy
from pathlib import Path

check = runpy.run_path(
    str(Path(__file__).parents[1] / "f02-harness-1225/challenge.py")
)["check"]

DEV = [
    (False, "One bed, 3,500,000 VND per month."),
    (False, "Desk for rent 3,500,000 VND monthly."),
    (False, "Share a bedroom, 3,500,000 VND/month each."),
    (False, "Giường tầng 3,500,000 VND/tháng/người."),
    (False, "Studio 3,500,000 VND monthly, booked."),
    (False, "Garage 3,500,000 VND/month for a motorbike."),
    (
        True,
        "Studio with a garden and private entry. Entire unit 3,500,000 VND monthly.",
    ),
    (True, "Cho thuê căn hộ có sân phơi riêng. Giá thuê trọn căn 3,500,000 VND/tháng."),
    (
        False,
        "Sunny private room 3,500,000 VND monthly. The previous offer is no longer available.",
    ),
    (
        True,
        "A bright private flat for rent 3,500,000 VND per month for the whole apartment. Balcony included.",
    ),
]

HOLDOUT = {
    "terms": [
        (False, "Office lease 3,500,000 VND monthly."),
        (False, "Shop rent 3,500,000 VND/month."),
        (False, "3,500,000 VND/tháng cho một chỗ ngủ."),
        (True, "Nhà riêng 3,500,000 VND/tháng."),
        (False, "Thuê chung, mỗi người 3,500,000 VND/tháng."),
        (False, "Studio 3,500,000 VND/month. Already let."),
        (
            True,
            "Cho thuê phòng khép kín 3,500,000 VND/tháng, tự do giờ giấc. Để xe ở sân chung.",
        ),
        (
            False,
            "Căn hộ rộng, giá cũ 3,500,000 VND/tháng. Từ tháng này áp dụng giá 5,2 triệu/tháng.",
        ),
        (
            True,
            "Private room. Rent 3,500,000 VND/month for the whole room. Water billed individually.",
        ),
        (
            False,
            "Phòng hai giường, cần thêm một người ở chung. Mỗi người góp 3,500,000 VND/tháng.",
        ),
    ],
    "occupants": [
        (False, "Roommate wanted, 3,500,000 VND monthly each."),
        (True, "Loft for rent 3,500,000 VND/month."),
        (False, "Dorm bed 3,500,000 VND monthly."),
        (False, "3,500,000 VND/tháng mỗi giường."),
        (False, "Retail stall 3,500,000 VND monthly."),
        (True, "Phòng riêng 3,500,000 VND/tháng."),
        (
            False,
            "Private bedroom available for sharing. 3,500,000 VND per occupant per month.",
        ),
        (
            True,
            "Còn trống phòng có hai giường đôi. Thuê nguyên phòng 3,500,000 VND/tháng, không ghép.",
        ),
        (
            False,
            "Thuê trọn căn 3,500,000 VND/tháng. Cập nhật cuối ngày, căn này đã có khách thuê rồi.",
        ),
        (
            True,
            "Lease of entire studio at 3,500,000 VND/month. Two residents permitted. Kitchen shared with owner.",
        ),
    ],
    "depth": [
        (False, "Rent a bunk 3,500,000 VND/month."),
        (False, "Warehouse 3,500,000 VND monthly."),
        (False, "Room taken. 3,500,000 VND/month."),
        (False, "Per tenant 3,500,000 VND/month."),
        (False, "3,500,000 VND/month for parking only."),
        (False, "3,500,000 VND/month per hostel bed."),
        (False, "Single room 3,500,000 VND monthly. Fully booked."),
        (False, "Cho thuê chỗ kinh doanh, 3,500,000 VND/tháng, không được ở."),
        (False, "Giá phòng 3,500,000 VND/tháng. Cọc xong, không còn nhận khách."),
        (False, "Rental for a bed in a shared upstairs room. 3,500,000 VND/month."),
        (False, "Room share. You pay 3,500,000 VND monthly as your half of the rent."),
        (
            False,
            "Workspace for a design team, no sleeping allowed. Rent 3,500,000 VND monthly.",
        ),
        (
            True,
            "Căn mini riêng biệt cho thuê 3,500,000 VND/tháng. Có máy giặt và chỗ phơi đồ trong sân.",
        ),
        (
            True,
            "Entire house available, private entrance, near a small market. Rent 3,500,000 VND monthly for the property.",
        ),
    ],
}


async def run(port, split):
    groups = {"dev": DEV} if split == "dev" else HOLDOUT
    for name, cases in groups.items():
        await check(
            port,
            "live",
            name,
            [s for _, s in cases],
            [i for i, (valid, _) in enumerate(cases) if valid],
            True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--split", choices=["dev", "holdout"], required=True)
    args = parser.parse_args()
    asyncio.run(run(args.port, args.split))
