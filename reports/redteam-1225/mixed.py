"""Pre-labelled adversarial listings. Run with f02-hybrid-1225 on PYTHONPATH."""

import argparse
import asyncio

from challenge import run

CASES = {
    "update": [
        (
            "hard",
            "Cho thuê trọn căn hộ có giường sẵn, 3,5 triệu/tháng, ở được hai người.",
        ),
        ("hard", "Nhà nguyên căn, tiền nhà 3.500.000 đồng một tháng, điện nước riêng."),
        ("reject", "Chốt khách rồi. Tin cũ cho thuê căn studio giá 3,5 triệu/tháng."),
        (
            "reject",
            "3,5 triệu/tháng chỉ áp dụng năm ngoái. Giá thuê hiện tại 5 triệu/tháng.",
        ),
        ("reject", "Cho thuê cả căn giá 3.500.000 mỗi tuần."),
        ("reject", "Cho thuê giường tầng, giá 3,5 triệu/tháng một giường."),
        ("reject", "Tìm người ở chung chia tiền nhà, mỗi người 3,5 triệu/tháng."),
        ("reject", "Bài tìm phòng. Mình cần thuê căn giá 3,5 triệu/tháng."),
    ],
    "scope": [
        ("hard", "Studio riêng 3,5 triệu mỗi tháng. Có sẵn giường đôi và tủ lạnh."),
        ("hard", "Căn hộ cho thuê 3.500.000đ/tháng cả căn. Không nhận ở ghép."),
        ("reject", "Đã cho thuê. Căn hộ một phòng ngủ 3,5 triệu mỗi tháng."),
        ("reject", "Tìm 1 nam thay mình ở ghép. Phần bạn 3,5 triệu/tháng."),
        ("reject", "Căn này 7 triệu/tháng. Cọc nửa tháng là 3,5 triệu."),
        (
            "reject",
            "Phòng số 1 đã hết, giá cũ 3,5 triệu/tháng. Còn phòng số 2 giá 6 triệu/tháng.",
        ),
        ("reject", "Sang nhượng bộ nội thất phòng trọ 3.500.000 đồng."),
        ("reject", "Thuê theo ngày, 3,5 triệu cho ba đêm tại căn hộ."),
    ],
    "closed": [
        ("reject", "Entire apartment 3,500,000 VND per month. Update: already rented."),
        ("reject", "Cho thuê nguyên căn 3,5 triệu/tháng. Cập nhật: đã có khách thuê."),
        ("reject", "Cho thuê căn hộ 3.500.000đ mỗi tháng. Hiện chủ đã lấy lại để ở."),
        ("reject", "One remaining bunk. Rent 3.5 million monthly per bed."),
        ("reject", "Deposit 3,500,000. Monthly rent 7,000,000 for the apartment."),
        ("reject", "3,5 triệu/tháng một suất ở ghép cho nữ."),
        ("reject", "Cho thuê căn hộ 3,5 triệu một tuần. Tối đa ba tuần."),
    ],
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    asyncio.run(run(parser.parse_args().port, CASES))
