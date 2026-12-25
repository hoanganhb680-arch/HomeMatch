"""New semantic holdout after the first audit. One independent posting per position."""

import argparse
import asyncio
from random import Random

from cohorts import check

CASES = {
    "billing": [
        (True, "Thuê nhà cấp bốn nguyên căn, 3,5 triệu/tháng, có sân trước."),
        (
            True,
            "Private studio with a lockable entrance, monthly rent 3,500,000 VND for the studio.",
        ),
        (
            True,
            "Phòng khép kín tầng hai, cho thuê nguyên phòng 3,500,000 VND/tháng. Dùng chung thang máy.",
        ),
        (
            False,
            "Chung cư có nhiều phòng, mức rẻ nhất 3,5 triệu/tháng, tùy tầng sẽ báo giá khác.",
        ),
        (False, "Tiền cọc 3,500,000 VND. Tiền thuê báo sau khi xem nhà."),
        (False, "Holiday suite for 3,500,000 VND per weekend, two nights included."),
        (
            False,
            "3,500,000 VND/month gets you a mattress in a dorm, not a private room.",
        ),
        (
            False,
            "Rents vary by floor plan. Our lowest advertised rate is 3,500,000 VND/month.",
        ),
        (False, "Chỉ cho thuê mặt bằng bán đồ ăn buổi sáng giá 3,5 triệu/tháng."),
        (
            False,
            "Basement parking bay, monthly fee 3,500,000 VND, car access via ramp.",
        ),
    ],
    "changes": [
        (
            True,
            "Căn hộ tầng trệt còn trống, giá 3,500,000 VND/tháng đã bao gồm phí quản lý.",
        ),
        (
            True,
            "Private home for rent 3,500,000 VND/month. Furniture can be removed on request.",
        ),
        (
            True,
            "Nhà gác xép cho thuê 3,5 triệu/tháng, đường vào đi chung với nhà bên cạnh.",
        ),
        (False, "Phòng đã được đặt trước đến hết năm. Giá tham khảo 3,5 triệu/tháng."),
        (False, "Cần người thay mình ở ghép, trả phần của bạn là 3,500,000 VND/tháng."),
        (
            False,
            "Private room 3,500,000 VND monthly. Update: keys already handed to new tenant.",
        ),
        (
            False,
            "3,500,000 VND/month only with a two-year prepayment. Otherwise 5,000,000 VND/month.",
        ),
        (
            False,
            "Cho thuê căn hộ giá 3,5 triệu/tháng. Đã ký hợp đồng, xin phép đóng tin.",
        ),
        (
            False,
            "The ground floor is a shop. A display window costs 3,500,000 VND/month. Upstairs home is occupied.",
        ),
    ],
}


async def run(port):
    rng = Random(145812)
    for name, records in CASES.items():
        records = rng.sample(records, len(records))
        await check(
            port,
            "live",
            name,
            [text for _, text in records],
            [i for i, (label, _) in enumerate(records) if label],
            True,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--port", type=int, required=True)
    asyncio.run(run(cli.parse_args().port))
