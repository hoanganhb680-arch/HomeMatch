# Kiểm thử luồng HomeMatch · 26/12/2026

Thực hiện trên Windows, cây làm việc từ 793f24a. Không đưa bản sửa lên cổng 3030. Web chính dùng stack thử sẵn có tại localhost:13083 với MODEL_MODE=fixture. Prototype dùng Uvicorn trên loopback 13055, Chromium và Qwen local. Mọi hồ sơ và lịch hẹn đều là dữ liệu thử.

## Kết quả có thể kiểm lại

| Bộ kiểm thử | Kết quả | Phạm vi |
|---|---|---|
| Backend với PostgreSQL 17 tạm | Ban đầu 4 lỗi, 1.306 qua. Sau sửa 1.319 qua, 3 bỏ qua, 13 live không chọn | Hồ sơ, hội thoại, MCP, quyền, memory, tìm kiếm, worker, A2A, chi phí, bằng chứng và bản đồ. Còn cảnh báo Pydantic trong Graphiti. |
| Kiểm tra bổ sung sau lượt backend đầy đủ | 96 qua ở module Gemini offline, 19 qua khi chọn riêng nhóm hoãn sau khi bổ sung câu hỗn hợp, 28 qua ở A2A và PostgreSQL | Các lượt có trùng ca. Sau lượt 1.319 đã thêm nhận diện ranh giới mệnh đề trong adapter và thử ngắt TCP. Chưa chạy lại toàn bộ sau các thay đổi cuối. |
| FalkorDB và bộ đánh giá | 3/3 qua trên FalkorDB tạm, 38/38 bài kiểm bộ đánh giá, dữ liệu 111 hội thoại và 169 lượt hợp lệ | Chưa chấm chất lượng trả lời của Gemini thật. |
| Web chính | 69 qua, 21 bỏ qua theo cấu hình. TypeScript qua | Đăng nhập, đổi tài khoản nhiều tab, luồng chat, Stop, reconnect, 27 điều khiển tiêu chí, khôi phục, bản đồ, so sánh, giao diện hẹp và lịch sử trình duyệt. |
| Prototype | 55/55 pytest, 18/18 hành trình trình duyệt, 18/18 ca gián đoạn | Có 2 hành trình gọi Qwen thật. Thử riêng 6/6 lượt đổi ID và thứ tự kho với Qwen. |

## Lỗi đã tái hiện và cách xử lý

- **Hoãn tìm kèm nhu cầu mới.** Trước đây POSTPONE bị loại khỏi bước đối chiếu hồ sơ hoặc bị chuẩn hóa quá sớm. [Adapter](../../backend/app/chat_model.py) giữ quyết định ban đầu khi [xét phần chưa được xử lý](../../backend/app/gemini_wire.py). Dùng bước đối chiếu hiện có và tính đủ số lần gọi. [Ca tiếng Việt và tiếng Anh](../../backend/tests/test_gemini_agent.py) kiểm cả khi đang đợi trả lời, có hoặc thiếu trích dẫn, câu nhiều mệnh đề và giả định. Chỉ diện tích đã chốt được lưu cho lần tìm hiện tại, không ghi trần giả định hay tạo job. Phản hồi model được mô phỏng. Việc phát hiện mệnh đề không bảo đảm hiểu đúng mọi cách diễn đạt.
- **Hủy công việc đọc chung.** Khi hủy tác vụ khởi đầu, bên còn chờ nhận kết quả rỗng. Bước hủy trước khi cấp việc vẫn chạy. [Coordinator](../../prototype/coordinator.py) tách tác vụ thực thi khỏi từng bên chờ, lưu trạng thái hủy và chặn bước phụ thuộc. [Kiểm thử](../../prototype/checks/test_contract.py) đối chiếu số lượt đọc, kết quả và trạng thái chờ đối soát khi ngừng ghi.
- **Lưu chậm.** Lần lưu trước xóa nháp mới hoặc thay phiên bản gốc của form mở lại, khiến sửa điện nước làm mất phí xe vừa lưu. [Giao diện](../../prototype/static/app.js) chỉ xóa đúng nháp đã gửi và giữ dữ liệu lúc mở biểu mẫu. [Kho cục bộ](../../prototype/static/store.js) bỏ thay đổi trùng bản gốc để tránh báo đã sửa phí khi chỉ bấm lưu.
- **Danh sách và so sánh.** Lọc theo thứ tự kho làm sai thứ tự gợi ý. Giao diện giữ thứ tự ID trả về và kiểm từng khoản đã biết, khoản thiếu cùng số phòng trước khi mở kết quả. Giữ nháp khi phản hồi thiếu dữ liệu.
- **Dữ liệu hỏng.** [Kiểm tra phòng và tiền](../../prototype/static/room.js) trước khi tính, từ chối ghi đè tài liệu trình duyệt không đọc được. [Bản đồ](../../prototype/static/map.js) dọn lớp dựng dở, bỏ cache lỗi và cho thử lại khi Leaflet không đọc được hình học.

[Kịch bản gián đoạn](../../prototype/checks/interruptions.cjs) và [dấu vết](flow-results.jsonl) gồm ba lượt. Lượt before có 7 lỗi trong 16 ca. Lượt pre2 thêm xung đột lịch và mở lại form khi lưu, tái hiện thêm một lỗi trong 18 ca. Lượt after qua đủ 18. Chỉ ghi tên ca, trạng thái, thời gian và số phản hồi HTTP.

## Ngắt mạng sau commit

[Hai ca TCP](../../backend/tests/test_review_a2a.py) chạy Uvicorn với SQLite tạm. Giữ phản hồi tại ASGI trước khi gửi header, kiểm DB từ phiên độc lập, hủy client, đợi sự kiện ngắt kết nối rồi gửi lại. PATCH giữ nguyên operation, revision và hai version. A2A đổi id JSON-RPC nhưng giữ messageId, nhận lại đúng task và chỉ có một job. Tài khoản thứ hai bị từ chối. Kiểm đồng thời PostgreSQL chạy riêng.

## Lệnh và giới hạn

Theo [cấu hình chạy thử](README.md#chạy-lại-từ-gốc-repo), thay cổng PostgreSQL tạm bằng 15476 và FalkorDB bằng 16376. Lần đầu xuất GRAPHITI_HOST cho toàn bộ suite làm pytest dừng lúc import vì thiếu khóa Gemini cho Graphiti. Tách ba ca FalkorDB ra tiến trình riêng. Các lệnh kiểm sau sửa dưới đây trả 0.

```powershell
# backend, TEST_DATABASE_URL trỏ vào homematch_test riêng, MODEL_MODE=fixture, F02_DECISION_SUPPORT=1
uv pip check
uv run --no-sync ruff check app tests ../prototype
uv run --no-sync pytest -q -m 'not live'
uv run --no-sync pytest -q tests/test_gemini_agent.py -m 'not live' --tb=short
uv run --no-sync pytest -q tests/test_gemini_agent.py -k 'defer_and_profile or pause_' -m 'not live' --tb=short
uv run --no-sync pytest -q tests/test_review_a2a.py tests/test_research_a2a.py tests/test_postgres.py --tb=short
uv run --no-sync pytest -q ../tests/agent_evals -o asyncio_default_fixture_loop_scope=function
uv run --no-sync python ../tools/f01_evaluate.py --validate-only --split all
# Chỉ trong tiến trình thử FalkorDB riêng, HOMEMATCH_TEST_FALKORDB=1 và GRAPHITI_HOST/PORT tương ứng
uv run --no-sync pytest -q tests/test_memory.py -k 'local_graphiti_retrieval_uses or recall_distinguishes or original_episode_survives'

# web, HOMEMATCH_TEST_URL=http://localhost:13083
npm run typecheck
npm run test:e2e

# Gốc repo, chạy server mẫu với HM_REVIEW_MODEL_PORT theo hướng dẫn
backend/.venv/Scripts/python.exe -m pytest -q prototype/checks -o asyncio_default_fixture_loop_scope=function
backend/.venv/Scripts/python.exe -m prototype.checks.semantic
node prototype/checks/interruptions.cjs
node prototype/checks/browser.cjs --local
git diff --check
```

Chưa chạy các dịch vụ cloud, nguồn tin và tuyến đường trực tuyến, TCK, khôi phục coordinator qua restart hoặc thử với người dùng thật. Các bài web dùng stack fixture đang chạy, không xác nhận bộ triển khai mới. Xem [ma trận 42 nhóm](../../docs/roadmap-v5/matrix.md) để phân biệt phần đã đo và khoảng trống.
