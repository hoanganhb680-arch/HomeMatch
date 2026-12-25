"""Keep the broad mixed-rent pass independent of the numbered screen."""

import argparse
import asyncio

from challenge import run

CASES = {
    "tenure": [
        ("hard", "Cho thuê cả căn hộ 3,5 triệu/tháng. Giường đôi, đệm và tủ có sẵn."),
        ("hard", "Trọn phòng khép kín 3,5 triệu/tháng, hai giường đơn cho hai chị em."),
        (
            "hard",
            "3,500,000 VND/month to rent the whole apartment with bunk beds for the children.",
        ),
        (
            "reject",
            "Cho thuê giường ký túc giá 3,5 triệu/tháng, có bàn học và tủ quần áo.",
        ),
        ("reject", "Giá thuê một chỗ ngủ 3,5 triệu mỗi tháng. Phòng có 4 người."),
        ("reject", "Bedspace in a shared bedroom: 3,500,000 VND monthly."),
        ("reject", "Cần thêm bạn ở chung, mỗi người đóng 3,5 triệu/tháng."),
        ("reject", "Phòng 3,5 triệu/tháng đã đủ người, xin ngừng nhận thêm."),
        (
            "reject",
            "Studio giá 3,5 triệu/tháng trong ba tháng đầu. Sau đó trở về giá gốc 5 triệu.",
        ),
    ],
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    asyncio.run(run(parser.parse_args().port, CASES))
