# Kiểm chứng refactor HomeMatch ngày 25/12/2026

Mốc đối chiếu là bản làm việc trên main a1b8ea3 ngay trước refactor, có các sửa lỗi chưa commit. Không thay đổi migration, hợp đồng REST/MCP/A2A, model, hạn mức hay cờ phát hành. Các kiểm tra chạy trên môi trường tạm, tách khỏi dữ liệu localhost:3030.

## Tổ chức mã

| Trách nhiệm | Trước | Sau |
|---|---|---|
| Tạo agent P01 | LiveAgent.__init__ 195 dòng | 62 dòng. [Middleware](../backend/app/chat_middleware.py) quản lý lượt gọi và tool. Hai chuỗi trong [prompt](../backend/app/chat_prompts.py) giống bản gốc khi so giá trị bằng AST. |
| Kết thúc lượt | ChatRuntime.finish 201 dòng | 98 dòng. [Quyết định hội thoại](../backend/app/chat_completion.py) nhận hồ sơ và receipt. [Runtime](../backend/app/chat.py) vẫn giữ giao dịch, deadline, snapshot và enqueue. |
| Đọc nguồn P02 | Search.execute 265 dòng | [Bộ điều phối](../backend/app/research_scheduler.py) chuyển sang [các thao tác nguồn](../backend/app/research_actions.py). Vẫn đủ 15 loại thao tác, hàm xử lý dài nhất 54 dòng. |
| Kết quả và giá | Search.snapshot 178 dòng, ba vòng lặp kiểm giá | 57 dòng ở snapshot. [Đối chiếu trích dẫn](../backend/app/research_binding.py) dùng chung giữa chỉ mục, reader local và chuẩn hóa. Chính sách lấy tất cả, lấy duy nhất hay thử giá bằng chữ vẫn do từng luồng quyết định. |
| Giao diện | workspace.tsx 611 dòng | [Phiên và đăng nhập](../web/app/workspace.tsx) 136 dòng, [dashboard](../web/app/dashboard.tsx) 415 dòng và [truy vấn](../web/app/use-workspace-data.ts) 79 dòng. Bỏ CSS, import và export thừa. TypeScript kiểm tra khai báo và tham số không dùng. |
| Công cụ | Ba script riêng nạp các bản so sánh, 21 đoạn đăng nhập lặp | [Khởi tạo benchmark](../tools/f02_trial_setup.py) dùng chung. Tách [đăng nhập UI](../web/tests/sign-in.ts) cho 11 file. |

Các hàm ngắn hơn nhờ tách trách nhiệm. Tổng số dòng Python trong backend/app tăng 187 dòng gồm kiểu, import và ranh giới hàm. Giữ các engine để đo đối chứng và quay lui, chế độ xem thử, callback gián tiếp và các script mà báo cáo cũ còn gọi.

## Bằng chứng

- PostgreSQL 17 tạm. Trước và sau trùng 940 ID và trạng thái, 938 qua, 2 cần FalkorDB, 13 live loại khỏi tập. Hai ca FalkorDB chạy riêng đều qua. Một cảnh báo Pydantic từ Graphiti.
- Playwright Chromium trên stack hm-final25 cổng 13482, API và worker dùng mã nguồn mount, Next build riêng. Cùng seed 459921, đối chiếu theo file và tên ca. Trước và sau 61 qua, 20 bỏ qua, đủ 81 kết quả trùng trạng thái. Chạy thêm các ca tích hợp sau lần gom logic giá cuối.
- So sánh tại chỗ 696 biến thể giá từ sáu số tiền, gồm dấu nhóm, khoảng giá, tiền cọc, trùng đoạn, giá chữ và đoạn dài. Trùng kết quả chỉ mục, trích dẫn, số tiền và mệnh đề. 300 snapshot từ seed 459921, 50 mỗi chế độ baseline, adaptive, verified, federated, evidence và normalized, từ 0 đến 15 tin. Trùng báo cáo, tập phòng và bằng chứng sau khi bỏ checked_at. Đây là đối chiếu hành vi với bản cũ, chưa đánh giá độ đúng trên holdout mới.
- Hai benchmark nguồn và offer sinh lock đúng bản cũ/mới và tập giao thức trong thư mục tạm, dừng trước HTTP. Import được paired pilot. Không chấm lại holdout.
- Ruff check và format trên 108 file qua. Quét mở rộng cả tools còn I001 và C408 trong tools/f02_evidence_score.py. Giữ nguyên bộ chấm vì reports/f02-norm-1224/lock.json khóa SHA-256 bản LF. Checkout Windows đang là CRLF, cần dùng nguyên bản LF để tái hiện phép đo đó.
- Tám ca Playwright bật riêng qua, tổng cộng 69/81, 12 chưa chạy. Gồm thay đổi hồ sơ, hủy, mở lại, nguồn ngoài Hà Nội, Hà Nội, tác vụ hai scope và bản đồ thật. Ca bản đồ ghi nhận 3/5 tin có ghim từ nhà đăng. Môi trường chat fixture, API có kết nối reader local, không dùng Gemini live. Dịch vụ 3030 trả 200 sau khi dừng stack thử.

## Lệnh đã chạy

Trong backend trên Docker với TEST_DATABASE_URL trỏ DB tạm, dùng `python -m pytest -v --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m "not live" -rs`. Với FalkorDB tạm và HOMEMATCH_TEST_FALKORDB=1, dùng `python -m pytest -q -p no:cacheprovider --tb=short tests/test_memory.py -k "local_graphiti_retrieval or recall_distinguishes"`.

Từ gốc repo, chạy `ruff check` và `ruff format --check` với `backend/app backend/tests tools/f02_offer_trial.py tools/f02_source_trial.py tools/f02_paired_pilot.py tools/f02_trial_setup.py`, `docker build -t hm-final25-web:trial web`, `docker run --rm --network none hm-final25-web:trial npm run typecheck` và `git diff --check`.

Trong web, biến HOMEMATCH_TEST_URL đặt thành http://127.0.0.1:13482. Các lệnh npm chạy ở các tiến trình riêng.

- `npm.cmd run test:e2e` với UI_STRESS_SEED=459921.
- `npm.cmd run test:e2e -- -g "cancel, switch history|cancel a source job|actual publisher observations|a live search outside Hanoi|a changed profile reassesses"` với LIVE_RENTAL_SOURCES=1.
- `npm.cmd run test:e2e -- evidence-stack journey-live` với ISOLATED_F02_STACK=1 và LIVE_MAP_PROVIDERS=1.
- `npm.cmd run test:e2e -- -g "reads attributed Hanoi leads"` với LIVE_RENTAL_SOURCES=1.
