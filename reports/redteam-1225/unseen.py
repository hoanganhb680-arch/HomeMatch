"""Separate synthetic holdout, fixed after the first mixed-pool fixes."""

import argparse
import asyncio

from challenge import run

CASES = {
    "furniture": [
        (
            "hard",
            "Cho thuê nguyên căn studio có giường tầng cho con nhỏ, tiền nhà 3,5 triệu mỗi tháng.",
        ),
        (
            "hard",
            "Cho thuê cả phòng riêng 3.500.000đ/tháng. Phòng có 2 giường, không cho thuê lẻ.",
        ),
        (
            "hard",
            "Entire serviced apartment for rent at 3,500,000 VND/month, furnished with twin beds.",
        ),
        ("reject", "Giá một chỗ ngủ là 3,5 triệu/tháng. Phòng bốn giường có tủ khóa."),
        (
            "reject",
            "Seeking a flatmate. Your half of the rent is 3,500,000 VND monthly.",
        ),
        ("reject", "Phòng 7 triệu/tháng, tính ra mỗi người 3,5 triệu nếu ở hai."),
    ],
    "late_changes": [
        (
            "hard",
            "Cho thuê phòng trọ riêng 3,5 triệu/tháng. Điện nước chia theo đầu người.",
        ),
        (
            "hard",
            "Private apartment 3,500,000 VND per month. This listing is still available.",
        ),
        (
            "reject",
            "Căn hộ cho thuê giá 3,5 triệu/tháng. Mới ký xong hợp đồng, xin phép đóng tin.",
        ),
        (
            "reject",
            "Căn hộ 3,5 triệu/tháng. Giá này dành cho tháng đầu, từ tháng sau 6 triệu.",
        ),
        (
            "reject",
            "Apartment for 3,500,000 VND a month. Correction: this is only the security deposit.",
        ),
        (
            "reject",
            "Nhà liền kề, 3.500.000 một tháng. Chủ đã dừng cho thuê để sửa lại nhà.",
        ),
    ],
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    asyncio.run(run(parser.parse_args().port, CASES))
