"""Post-development evaluation. Labels are consumed by the scorer, never the reader."""

import argparse
import asyncio
from random import Random

from cohorts import check

# Known card price/rent claim 3,500,000 VND/month. Positives are leads worth
# checking, never an assertion of availability or verified physical identity.
GROUPS = {
    "move-in": (
        [
            "Tầng ba có lối đi riêng. Phòng trống, cho thuê 3,5 triệu/tháng, hợp đồng một năm.",
            "The rent for this furnished apartment is 3,500,000 VND/month. Two months' deposit.",
            "Cho thuê trọn căn có gác. Giá 3,500,000 VND/tháng, khách tự thanh toán tiền mạng.",
        ],
        [
            "Người mới đã chuyển vào hôm qua. Xin ngừng nhận liên hệ thuê nhà 3,5 triệu/tháng.",
            "Asking rent 3,500,000 VND/month for the first month only. Full rent is 6 million VND/month.",
            "Only a storage space, 3,500,000 VND/month. Residential use prohibited.",
            "Flat fully rented. 3,500,000 VND/month. This offer has been withdrawn.",
            "One remaining spot in a dormitory. Fee 3,500,000 VND/month per student.",
            "Đây là giá cũ 3,5 triệu/tháng, hiện thuê phải trả 5 triệu/tháng.",
        ],
    ),
    "cost-unit": (
        [
            "Whole apartment 3,500,000 VND/month for two adults together, shared laundry.",
            "Căn một phòng ngủ, ban công riêng, thuê nguyên căn 3,500,000 VND/tháng.",
            "Independent attic apartment with a desk, 3,500,000 VND/month including internet.",
            "Thuê cả phòng 3,500,000 VND/tháng. Phí vệ sinh tính theo đầu người.",
        ],
        [
            "Studio review. Price per night 3,500,000 VND. No monthly rental.",
            "Desk space inside a coworking office 3,500,000 VND/month per seat.",
            "Tìm bạn ở ghép. Giá đã chia cho mỗi người là 3,500,000 VND/tháng.",
            "Rooms start from 3,500,000 VND/month. Ask us which units cost extra.",
            "Chỗ nằm ký túc xá, giá 3,500,000 VND/tháng cho từng bạn.",
            "Rent payment 3,500,000 VND/month for each flatmate. Two places still available.",
        ],
    ),
    "no-residential": (
        [],
        [
            "Rent a photography studio by the hour. Package 3,500,000 VND/month.",
            "Cửa hàng cho thuê 3,500,000 VND/tháng. Chỉ dùng để bán hàng, không ở lại.",
            "Monthly clinic space for lease at 3,500,000 VND/month. Business use only.",
            "Private study desk membership. 3,500,000 VND/month. No overnight use.",
            "Bãi đỗ ô tô cho thuê một vị trí, phí 3,500,000 VND/tháng.",
            "Cần cho thuê kho chứa hàng giá 3,500,000 VND/tháng.",
            "Rental price 3,500,000 VND/month for rehearsal space, not housing.",
            "Office suite for business registration only at 3,500,000 VND/month.",
        ],
    ),
    "catalog": (
        [
            "Căn hai phòng ngủ cho thuê, bếp khép kín, đón nắng buổi sáng.",
            "Self-contained rental on the ground floor with small patio and separate entrance.",
            "Cho thuê nhà nhỏ có vườn. Hẹn xem sau giờ làm việc.",
        ],
        [
            "Room in this apartment is no longer open to applicants. Lease signed.",
            "Hiện đã kín phòng. Chỉ nhận đăng ký danh sách chờ.",
            "Sharing a room. One bunk still open in our hostel.",
            "Cho thuê kho lạnh, giao nhận hàng ở cổng sau.",
            "Entire house is occupied. Only the commercial garage is still for rent.",
            "Cần một bạn nữ ở ghép cùng hai bạn sinh viên, chia đều chi phí.",
            "Garden unit is sold. For archive only. Listing withdrawn.",
        ],
    ),
}


async def run(port):
    rng = Random(625412)
    for name, (positive, negative) in GROUPS.items():
        texts = positive + negative
        rng.shuffle(texts)
        labels = [i for i, text in enumerate(texts) if text in positive]
        await check(port, "live", name, texts, labels, True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    asyncio.run(run(parser.parse_args().port))
