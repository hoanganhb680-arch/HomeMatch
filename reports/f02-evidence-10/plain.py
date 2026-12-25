"""Diagnostic control, no card, grouping, JSON grammar or voting. Synthetic ads only."""

import argparse
import json
from pathlib import Path

import httpx
from app.research_binding import indexed_packet
from app.research_linked import REVIEWS
from app.research_local import REVIEW_TOKEN_LIMIT, Loopback

QUESTION = (
    "Đọc mẩu tin sau và giải thích thật ngắn cho người đi thuê. "
    "Ai đang tìm hay cho thuê, hiện còn nhận khách không, giá đó thuê được gì, "
    "tiền thuê có giữ nguyên mỗi tháng không và khoản nào là phí riêng? "
    "Chỉ dựa vào bài, không suy đoán. Trả lời tối đa hai câu."
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--counterparty",
        action="store_true",
        help="Keep the final review messages and remove only response_format",
    )
    args = parser.parse_args()
    dataset = json.loads(Path(__file__).with_name("holdout.json").read_text("utf8"))
    with httpx.Client(
        base_url=Loopback(17827).base_url, trust_env=False, timeout=6
    ) as client:
        for group, ads in dataset.items():
            for i, (_, ad) in enumerate(ads):
                result = {"pool": group, "index": i}
                instruction = (
                    REVIEWS["local_counterparty"] if args.counterparty else QUESTION
                )
                body = (
                    json.dumps(indexed_packet({"1": ad}), ensure_ascii=False)
                    if args.counterparty
                    else ad
                )
                try:
                    response = client.post(
                        "/v1/chat/completions",
                        json={
                            "messages": [
                                {"role": "system", "content": instruction},
                                {"role": "user", "content": body},
                            ],
                            "temperature": 0,
                            "max_tokens": REVIEW_TOKEN_LIMIT,
                            "cache_prompt": False,
                        },
                    )
                    response.raise_for_status()
                    choice = response.json()["choices"][0]
                    result.update(
                        status=choice["finish_reason"],
                        text=choice["message"]["content"],
                    )
                except httpx.HTTPError as exc:
                    result.update(status=type(exc).__name__)
                print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
