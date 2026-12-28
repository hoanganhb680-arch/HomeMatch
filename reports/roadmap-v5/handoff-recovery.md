# Bàn giao tìm trọ và thời hạn Gemini · 27/12/2026

[Số đo và danh sách tin](handoff-recovery.json) · [Đợt tối ưu bộ đọc trước đó](timeout-budget.md)

## Kết luận

Đã tái hiện và sửa các lỗi xử lý bằng chứng và thời hạn. Chưa nghiệm thu live trên bản cuối. Mỗi đợt Playwright có tám ca dùng Gemini được ghi riêng bên dưới. Không gộp các lần chạy khác nhau thành một kết quả đạt.

## Hai tình huống bàn giao

1. **Yêu cầu xem phòng ngay kèm câu hỏi do trợ lý đề xuất.** Khi cần phân biệt lời người thuê với câu hỏi của trợ lý, backend vẫn yêu cầu xác minh độc lập. Trước đây luôn chừa thời gian tương đương một lần gọi model dù phần còn lại chỉ cần ghi dữ liệu. Bây giờ bước xác minh phân bổ theo công việc còn lại và vẫn nằm trong hạn chung 10 giây. Khi cố tình treo lần xác minh đầu, đã có lần Gemini thật trả lời lần thử lại sau 672 ms và chỉ tạo một tác vụ. Cũng có lần cả hai yêu cầu không về kịp. Không tự cho phép tìm nếu thiếu xác nhận.
2. **Ngân sách có số tiền nhưng chưa rõ khoản phí.** Câu trích khớp nguyên văn có thể vẫn bị Gemini diễn giải sai thành tổng chi phí. Ngược lại, câu trích lại số tiền theo một cách viết khác từng chặn cả đợt tìm. Với một khoản tuyệt đối đang được xem xét, backend tách câu mang số tiền, kiểm tra lại số tiền, loại giới hạn và cụm từ mô tả khoản chi. Phần còn lại giúp nhận ra ý định có điều kiện hoặc bị sửa, không dùng làm bằng chứng cho phí. Không suy ra tổng phí từ nơi ở hay riêng con số. Khi xử lý đề xuất mâu thuẫn, bỏ trống câu trả lời không đủ để loại một tiêu chí. Cần dẫn chứng cho ngân sách chung. Mặc định kế thừa, đề xuất mâu thuẫn hoặc chưa chắc chắn phải được xử lý thận trọng.

Đường xác minh này áp dụng cho một giá trị tuyệt đối trong đợt tìm hiện tại. Không tự sửa giá tương đối, điều kiện nhiều mức giá hoặc quyền lưu mặc định. Bước kiểm tra chi phí trực tiếp dùng thêm một quyết định khi sau lần gọi đầu đã có đề xuất phạm vi phí. Không ép thêm lượt này cho mọi cuộc hội thoại. Tiêu chí được trích nguyên văn vẫn phụ thuộc vào cách model hiểu nghĩa. Cần kiểm tra thêm khi câu hỏi về thời điểm và về khoản phí cùng xuất hiện.

## Phân biệt timeout và hết hạn mức

Trong đợt này kiểm tra trực tiếp cả ba cấu hình khóa do người dùng cung cấp. Đã gặp 429 theo hạn mức ngày. Trên cấu hình dự phòng cuối, yêu cầu kiểm tra ngắn trả 200 nhưng khi chạy thực tế một yêu cầu sau đó trả 429. Khoảng chờ đọc từ Google là 52.040 giây. Không dùng lần kiểm tra ngắn làm bằng chứng cả luồng còn khả dụng.

Bản cũ bỏ qua chỉ dẫn nằm trong nội dung lỗi. Bản sửa đọc cả Retry-After và [google.rpc.RetryInfo](https://docs.cloud.google.com/php/docs/reference/common-protos/latest/Rpc.RetryInfo), chọn thời gian dài hơn, chỉ lưu số mili giây trong dấu vết HTTP. Khoảng chờ này thuộc tiến trình hiện tại. Chưa có đồng bộ hạn mức giữa các tiến trình hoặc lưu mốc chờ qua lần khởi động lại. Không tự xoay khóa trong ứng dụng hay thay đổi tệp môi trường.

## Kiểm chứng trên nguồn thật và khởi động lại

Playwright mở chat trên môi trường Docker tạm, đợi tác vụ bước vào READING sau ít nhất một lượt khám phá rồi chạy `docker restart -t 0 hm-six-live-api-1 hm-six-live-worker-1`. Lượt thứ hai dùng cặp API và worker của hm-six-fixture. Không dừng PostgreSQL.

| Đầu vào | Số job / lần nhận | Đánh giá | Đạt đủ bốn điều kiện | Giá thuê theo tháng |
| --- | --- | ---: | ---: | --- |
| Gemini thật trước điều chỉnh cuối | 1 / 2 | 20 | 4 | 3,3 · 4,6 · 4,6 · 4,8 triệu |
| Hồ sơ qua REST và hội thoại fixture trên bản cuối | 1 / 2 | 20 | 4 | 3,3 · 3,8 · 4,6 · 4,8 triệu |

Cả hai dùng nguồn công khai thật và bộ đọc cục bộ. Mỗi lần kiểm tra cùng snapshot, hai phiên bản, deadline, hạn đọc và số lượt đã tiêu. Cả hai hoàn tất với 8 lượt khám phá, 20 lượt chi tiết và 3 lượt phân tích. Trạng thái BUDGET_EXHAUSTED báo kết quả một phần. Ba liên kết trùng nhau giữa hai lần. Đã kiểm tra độc lập HTTP 200, giá theo tháng và địa chỉ trong dữ liệu có cấu trúc của các liên kết. Chưa xác minh còn phòng hoặc số căn riêng biệt.

## Nhật ký kiểm thử

Lượt web mặc định cuối trên bản sửa kiểm thử điều hướng qua 73 ca, bỏ qua 21 ca có điều kiện, 2,6 phút, exit 0. Trong phiên có chạy riêng 20 ca có điều kiện. Không phải cả 20 ca đều qua. Các kiểm tra tĩnh và phụ thuộc bên dưới đều exit 0.

- Backend Linux, mã nguồn gắn chỉ đọc, PostgreSQL tạm, thư mục tạm trong RAM. `python -m pytest -p no:cacheprovider -q --tb=short -rs tests ../tests/agent_evals -m "not live"` trên bản cuối qua 1.704, bỏ qua 3, tách 14 bài live, 152,38 giây, exit 0. Chạy riêng `tests/test_memory.py -m "not live"` với FalkorDB qua 22/22 gồm ba bài cần dịch vụ, exit 0. Có cảnh báo Pydantic của Graphiti.
- Backend live chạy theo cụm bằng `python -m pytest -p no:cacheprovider -m live --tb=short` với cờ riêng trước bản cuối. Tổng 10/14 qua, có cụm exit 1. Bốn bài trượt gồm bàn giao chi phí, hỗn hợp hai phạm vi, biểu diễn nhu cầu đợt đầu và kiểm tra ghi chi phí. Ghi nhận cả quá thời gian và bị trần yêu cầu của bộ thử chặn. Giữ nguyên trần.
- Web Gemini chạy một worker qua chat-research, cost-scope-live, live-audit và pending-search. Các lượt lần lượt 8/8, 6/8, 0/8, 0/8 và 0/8. Hai lượt giữa bị 429 và khoảng tạm ngừng. Lượt cuối yêu cầu xem ngay có tạo job nhưng mất phạm vi tiền thuê, yêu cầu kế tiếp nhận 429, sáu ca sau không gửi HTTP tới Gemini. Đã thêm kiểm thử hồi quy cho tình huống mất phạm vi và sửa sau đó. Chưa đo được lại với Gemini thật. Ca Stop riêng nhận FAILED trước khi kịp hủy trong thời gian tạm ngừng. Ca biểu mẫu và cô lập tài khoản qua. Ca bộ nhớ Graphiti qua khi tiếp tục từ cùng hội thoại sau lần đầu dùng phản hồi dự phòng. Chưa kiểm tra lại thứ tự ưu tiên loại nhà sau tải lại trang vì thiếu phiên live đủ dữ liệu.
- Web nguồn thật chạy chín bài qua evidence-stack, journey-live, listing-evidence-live, research-adversarial, research và tradeoff-live. Qua 8/9, exit 1. Lần đầu thiếu bằng chứng để gợi ý thay đổi ngân sách. Bài tradeoff-live chạy lại riêng qua 1/1, hai kết quả khớp phương án thử, giữ ngân sách gốc. Nguồn tin thay đổi nên không coi đây là bằng chứng loại bỏ mọi trường hợp thiếu dữ liệu.
- Web mặc định chạy `npx --no-install playwright test --trace off` với HOMEMATCH_TEST_URL trỏ tới stack fixture. Khi điều hướng, một tra cứu khu vực chỉ đọc dùng POST. Đợi đúng cuộc trò chuyện mới vẫn chưa đủ. Theo dõi đường dẫn tái hiện 4/4 lần. Sau khi kiểm tra chính xác request, body và response của tra cứu, vẫn từ chối mọi yêu cầu ngoài GET khác. Thử lại ca này bốn lần đều qua.
- Kiểm tra `git diff --check`, `uv run --no-sync ruff check app tests migrations`, `uv run --no-sync ruff format --check app tests migrations`, `uv pip check`, `npm run typecheck`. Không thay dependency. Không triển khai lên dịch vụ chính.
