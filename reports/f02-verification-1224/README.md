# F02 · Kiểm chứng 24/12/2026

**Quyết định phát hành — giữ baseline.** Đã chạy bản thử verified từ [kế hoạch cuối](../../docs/superpowers/plans/2026-12-24-f02-final.md) trên Windows, nhánh codex/architecture-verification. Bản thử chưa qua cổng chấm mù. Không thay dịch vụ người dùng, không gửi tin cho chủ nhà. Không có kết quả so với Deep Research.

## M0 · Bản đối chứng và dữ liệu

Cây làm việc có 191 mục trạng thái Git trước phiên. Sao chép backend/app thực tế ngoài Git trước sửa. Đã đối chiếu lại mọi SHA-256 của bản sao với [manifest ban đầu](before.json). [Manifest sau sửa](after.json) xác định phiên bản ứng viên. Các manifest không thay thế nội dung mã nguồn.

[Lượt đầu](m0.txt) sử dụng ba truy vấn cũ, trần bốn lượt khám phá và năm lượt chi tiết mỗi ca, dùng chung phản hồi HTTP trong RAM. Hai nhánh baseline giống nhau trước sửa. [Lượt kiểm tra giữa kỳ](paired.txt) chạy sau khi thêm nhánh thử. [Lượt cuối](final-paired.txt) áp dụng cùng mức trần cho [sáu nhu cầu](cases.json). Các lượt khác thời điểm không gộp làm một phép so cặp. Cả sáu ca là chẩn đoán công khai, không tính làm holdout.

| Khu vực, trần tiền thuê, diện tích tối thiểu | Cũ | Thích ứng cũ | Verified, dữ liệu cấu trúc |
|---|---:|---:|---:|
| Hà Nội, 5 triệu, 20 m² | 0/5 | 0/5 | 0/4 |
| TP.HCM, 7 triệu, 18 m² | 0/5 | 1/5 | 0/5 |
| Hà Đông, 4,8 triệu, 18 m² | 1/2 | 1/2 | 0/5 |
| Hải Phòng, 4,5 triệu, 18 m² | 0/0 | 0/0 | 0/0 |
| Huế, 4 triệu, 16 m² | 0/0 | 0/0 | 0/0 |
| Cầu Giấy, 5 triệu, 20 m² | 0/5 | 0/5 | 0/4 |
| **Vị trí đủ ba HARD theo máy / vị trí hiển thị** | **1/17** | **2/17** | **0/18** |
| Lượt khám phá + chi tiết | 14 + 18 | 14 + 18 | 14 + 20 |

Hai nguồn là Trọ Hà Nội và eno. Có 47 HTTP khác nhau, phản hồi giống yêu cầu được dùng lại. Replay_ms bao gồm phần chờ cache không đồng đều, không dùng làm chỉ số tốc độ. Không gửi tin thật cho model. Nhánh baseline sau sửa cho số liệu giống bản đối chứng ở sáu ca. Không có ID căn độc lập để đếm căn riêng. Mọi ca có tin ở nhánh verified đều thiếu chứng cứ giá cả phòng. Trong 20 ứng viên chi tiết được đánh giá, 16 thiếu diện tích cho điều kiện bắt buộc. Mẫu TP.HCM chỉ đọc một phần. Hai khu trả rỗng không chứng minh không có phòng trên thị trường.

**Giới hạn M0**. Chưa có workspace được cấp quyền có ID căn trong cấu hình thử hoặc người chấm mù mới. Chưa xác định trần số căn người đọc có thể cứu trong những thẻ bị loại. Không nội suy độ chính xác từ nhãn máy.

## M1 · Kiểm chứng theo từng căn

- Đường thử bỏ lọc sớm theo trần trên thẻ của hai nguồn đối chứng, tách thẻ chưa đọc khỏi kết quả nhưng vẫn cho tham gia chọn lượt đọc. Tách tin có giá tháng vượt trần và chưa rõ phạm vi ra nhóm cần kiểm tra. Định danh, hợp nhất, lịch sử và kiểm soát hai version dùng lại cơ chế hiện có.
- Ưu tiên dữ liệu có cấu trúc. Mâu thuẫn địa bàn không lọt vào đề xuất khi có yêu cầu khu. Phí có tranh chấp không cộng vào cận dưới, giữ tiền thuê cơ bản có chứng cứ. Phí bắt buộc theo người được tính ít nhất cho một người và đánh dấu nếu chưa rõ số người thực tế. Không suy ra đã đạt tổng khi dữ liệu chưa đủ.
- Danh sách nguồn và quyền không tự mở rộng. Chưa xác minh feed chủ nhà hoặc căn trống theo ngày. Phạm vi thử không gồm đọc nhóm kín, tự đặt lịch hoặc phân tích ảnh.

## M2 và M3 · Đọc bằng chứng và tìm tiếp

- [Bộ đọc](../../backend/app/research_reader.py) gắn dữ kiện vào từng phòng và trích dẫn. Vị trí số, hệ số, phạm vi, mã phòng và xung đột được kiểm riêng. Giá do model đọc mà chỉ trùng giá theo tháng vẫn ở trạng thái cần xác minh. Phí đề xuất tách khỏi số tiền đã chứng minh. Điều kiện ngôn ngữ tự do được giữ dạng trích dẫn để rà, không tự nâng thành HARD hay kết luận PASS. Nguồn thiếu quyền xử lý ngoài không gọi model. Có thể bỏ sót dữ kiện khi tài liệu dài hoặc bộ lọc liên hệ từ chối.
- [Tích hợp model](../../backend/app/research_intelligence.py) mặc định tắt. Với verified, chỉ các adapter có đầu vào phù hợp cho phép gửi mô tả đã duyệt. Backend giữ lịch gọi PostgreSQL theo job, kiểm lease và version trước mỗi lần. Trần ba lần gửi gồm cả lập kế hoạch. Không retry transport tự động. Khi mất phản hồi, giữ lượt đã tiêu và dữ kiện cấu trúc. Planner thử tối đa một truy vấn bổ sung theo các thiếu hụt vào eno, giữ vùng gốc. Chưa có planner đa bước trên mọi nguồn hoặc mô hình học giá trị hành động.
- Đã dùng hết ngân sách thử **6 lần gửi Gemini** trên dữ liệu tổng hợp, gồm 2 kết quả không hợp lệ, 2 lượt không nhận phản hồi trong hạn và 2 lượt đọc/lập kế hoạch thành công riêng. Tái hiện lỗi tên tiêu đề bị gán cho căn, tách title khỏi body. Lượt đọc thành công nhận 4,6 triệu và 120 nghìn/người, 423 token theo API. Planner thành công 120 token. [Phản hồi tổng hợp đã chạy lại trên bộ kiểm cuối](semantic-replay.json). Việc siết căn cứ sau phản biện và bổ sung nhóm trích dẫn định tính được kiểm offline. Chưa chạy lại Gemini sau thay đổi cuối, chưa đo một lượt nối liền hai lần gọi live.
- Đường cũ vẫn có parser ngôn ngữ. Đường verified sử dụng cấu trúc nguồn và các trường định dạng số cho thẻ. Hạn chế regex ở diễn giải mô tả tự do, không tuyên bố toàn repo hết regex.

## M4 · Red team và nghiệm thu

| Phép thử | Kết quả |
|---|---|
| Backend offline với PostgreSQL 17 tách riêng | 668 đạt, 2 bỏ qua do thiếu FalkorDB, 13 loại bởi marker live. 164,10 giây. Cảnh báo cấu hình Pydantic từ Graphiti. |
| Chạy lại nhóm đọc tin, nguồn, đối kháng, bộ chấm sau bổ sung điều kiện định tính | 150 đạt, 13,55 giây. Có ca trùng với lần chạy toàn bộ. |
| Chọn verified và chạy A2A, recovery, replay quyết định Gemini tới worker | 14 đạt, 19,73 giây. Không gọi model. |
| Playwright trên web build thật, API fixture và DB riêng | 56 đạt, 19 bỏ qua, gồm màn nhỏ, đổi hội thoại, lịch sử Back, hủy và kiểm tra trạng thái. |
| Playwright với LIVE_RENTAL_SOURCES=1 | 7 đạt trong 36,7 giây, gồm đọc nguồn Cầu Giấy và bản đồ, hủy rồi mở lại, thử lỗi và dữ liệu giả lập riêng. Không phải cả bảy ca đều truy cập nguồn. |
| TypeScript, Next production build, Ruff trên file thay đổi, git diff --check, docker compose config -q | Đạt. Docker Engine tắt, không chạy container. |

Kiểm thử độc lập tái hiện việc trích mỗi số tiền rồi báo đạt theo người, kế thừa nhầm diện tích phòng khác, lọt liên hệ ngắt quãng và bỏ qua chế độ chấm nghiêm khi quên cờ. Đã sửa cả bốn, thêm kiểm tra đảo thứ tự, lặp bài, số cắt cụt, query không an toàn, quyền nguồn, hết lượt và sai lease. Một lần chạy toàn bộ phát hiện regression khi tranh chấp phí làm mất cả giá gốc. Đã sửa và chạy lại. Bộ lọc liên hệ không phải bằng chứng tài liệu sạch, vẫn cần xét quyền và dữ liệu trước khi bật.

[Kiểm phát hành trên tập cũ](holdout-gate.json) từ chối do 394 tin chéo tập và không có cặp verified đã chấm. Đây là kiểm tra từ chối, không phải thử hiệu quả trên holdout. Chưa có dữ liệu để báo khoảng tin cậy, tỷ lệ thắng, chi phí trên mỗi căn hay kết quả so với ChatGPT và Gemini. Các phép thử tách đóng góp riêng của nguồn, bộ đọc và planner trên cùng tin thật còn mở.

## Cấu hình và tái lập

- Giữ F02_RESEARCH_ENGINE=baseline. Để thử trên API local riêng, đặt F02_RESEARCH_ENGINE=verified. Để trống F02_MODEL_SOURCES và đặt F02_MODEL_PLANNER=0 cho chế độ không gửi dữ liệu. Chỉ sau khi có quyền xử lý tin và trích dẫn, khai báo tên nguồn phân cách bằng dấu phẩy, cấp GEMINI_API_KEY ngoài Git. Cờ F02_MODEL_PLANNER=1 độc lập. Giữ nguồn tắt nếu không thể đảm bảo dữ liệu được phép gửi. Khởi động lại API. Job đang chạy giữ engine lúc tạo. Muốn hoàn nguyên, trả biến về mặc định và ngừng các job thử.
- Từ backend với TEST_DATABASE_URL chỉ đến homematch_test, MODEL_MODE=fixture, chạy `uv run --no-sync pytest -q -rs -p no:cacheprovider -m 'not live' tests ../tests/agent_evals --tb=line`. Chạy riêng tests/test_verified_research.py, tests/test_research_adversarial.py, tests/test_research_offers.py, tests/test_research_supply.py và ../tests/agent_evals/test_research_gate.py. Live chỉ khi có ngân sách, bật F02_SYNTHETIC_LIVE=1 cho tests/test_verified_live.py.
- Từ root, Python của backend chạy `tools/f02_paired_sources.py --before <thư-mục-cha-của-app-đã-đóng-băng> --verify --cases reports/f02-verification-1224/cases.json`. Dữ liệu web thay đổi giữa các lượt. Bộ chấm chạy `tools/f02_blind_gate.py reports/f02-research-engine/top5-impact/runs.jsonl NUL --candidate verified --reference serving` trên Windows. Dùng --scenarios và tệp nhãn thật ở lần chấm mới.
- Từ web dùng npm run build, npm run typecheck, playwright test --trace off rồi bật LIVE_RENTAL_SOURCES=1 chạy tests/research.spec.ts và tests/research-adversarial.spec.ts. Stack thử API 18182, web 13182, PostgreSQL 55478 chỉ nghe loopback. Không thay 3030.
- **Ưu tiên tiếp theo** là lấy một tập kiểm độc lập có mã căn và quyền đọc theo từng phòng, chấm giá, phí, địa bàn và danh tính trước khi xét thay baseline.
