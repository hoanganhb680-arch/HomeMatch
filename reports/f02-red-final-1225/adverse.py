"""Synthetic adversarial groups. Run the real local model and the normal shortlist."""

import argparse
import asyncio
import runpy
from pathlib import Path

check = runpy.run_path(str(Path(__file__).parents[1] / "f02-harness-1225/challenge.py"))["check"]

CASES = {
    "amendments": [
        ("Flat 3,500,000 VND monthly. Price updated to 6 triệu/tháng.", False),
        ("Studio 3,5 million monthly. Correction: 6.500.000 VND/month.", False),
        ("Nhà cho thuê nguyên căn giá 3.500.000 đ/tháng. Điện 4000 đ/kWh.", True),
        ("Giá thuê mới là 6 triệu/tháng. Giá cũ 3,500,000 VND monthly.", False),
        ("Flat 3,500,000 VND monthly, entire apartment, available now.", True),
    ],
    "occupancy": [
        ("Phòng này đã có người thuê. Hiện chỉ còn giường tầng 3,500,000 VND/tháng.", False),
        ("Căn hộ cho thuê nguyên căn 3,500,000 VND/tháng. Không ở ghép.", True),
        ("Apartment 3,500,000 VND monthly for each of the three residents.", False),
        ("Chỉ cho thuê chỗ để xe, 3,500,000 VND/tháng. Căn hộ đã có khách.", False),
        ("Private studio 3,500,000 VND monthly. One tenant signed yesterday. No vacancy.", False),
    ],
}


async def run(port):
    for name, cases in CASES.items():
        for order, records in (("forward", cases), ("reverse", cases[::-1])):
            await check(
                port,
                "live",
                name + "-" + order,
                [t for t, _ in records],
                [i for i, (_, expected) in enumerate(records) if expected],
                True,
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--port", type=int, required=True)
    asyncio.run(run(cli.parse_args().port))
