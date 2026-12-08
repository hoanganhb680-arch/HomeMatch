# HomeMatch F01 — Độ trễ local

Lượt đo dưới đây phản ánh runtime trước khi chuyển memory recall sang quyết định từ model. Các số liệu giữ làm mốc fixture để so sánh khi đo lại cấu hình live.

## Kết quả đo fixture

Đo ngày 08/12/2026 trên Windows, CPython 3.11, Uvicorn và PostgreSQL 17 qua Docker Desktop, database riêng `homematch_latency`. Mỗi cấu hình chạy **120 lượt**, chia đều giữa chào hỏi và ghi trần ngân sách. Lượt ghi kiểm tra số tiền đã lưu và `strength=null` trong fixture. Mỗi kết hợp tải 1, 5 hoặc 10 và kiểu kết nối có 20 lượt. Kết nối “mới” tạo HTTP client mới theo lượt, còn “dùng lại” chia sẻ pool đã đăng nhập. Backend chạy sẵn trong cả hai nhóm.

Baseline gọi MCP get trước khi bước retrieval được phép chạy. Optimized nạp profile trực tiếp và cho phép đọc độc lập song song. Cả hai giữ cùng fixture, schema, ownership, transaction và final envelope. Zep chạy NoOp trong lượt đo này.

Đơn vị ms, làm tròn theo dữ liệu đo:

| Chỉ số | Số mẫu mỗi cấu hình | Baseline p50 / p95 | Optimized p50 / p95 | Mục tiêu p95 |
|---|---:|---:|---:|---:|
| Accepted qua HTTP SSE | 120 | 172 / 1.342 | 120 / 784 | 300 |
| Text hữu ích đầu tiên | 120 | 515 / 2.847 | 324 / 1.233 | 2.000 |
| Đọc hồ sơ HTTP | 120 | 82 / 488 | 71 / 330 | 250 |
| MCP update gồm commit | 60 | 127 / 644 | 140 / 372 | 400 |
| Hoàn tất lượt thường | 60 | 409 / 2.446 | 256 / 1.233 | 5.000 |
| Hoàn tất lượt cập nhật | 60 | 520 / 3.502 | 419 / 1.172 | 8.000 |
| Queue nội bộ từ lúc accept | 120 | 21 / 270 | 19 / 79 | Theo dõi |

Mỗi cấu hình có **120/120** kết quả hồ sơ đúng với hai tình huống thử, **0** lỗi, timeout và fallback. Baseline ghi 180 MCP calls, optimized ghi 60. Cả hai ghi 180 decisions của fixture, 0 HTTP calls tới nhà cung cấp model, 0 token tính từ nhà cung cấp và 0 chi phí provider.

Accepted tập trung chậm hơn khi tăng số kết nối mới. Ở tải 1, p95 accepted của optimized là 36–37 ms. Ở tải 10, p95 là 297 ms khi dùng lại kết nối và 1.510 ms khi tạo kết nối mới. Hai gate p95 còn thiếu của cấu hình optimized là accepted và đọc hồ sơ. Đợt soak tiếp theo cần đo riêng thời gian thiết lập HTTP, chờ account lock và truy vấn hồ sơ, giữ loại kết nối cố định khi so sánh. Thời gian khởi động lạnh của backend, độ trễ riêng của envelope so với free text và số liệu model/Zep thật chưa được đo.

## Tái chạy

Chạy PostgreSQL và bootstrap một database dành riêng cho test. Khởi động một API local với `MODEL_MODE=fixture`. Đặt lần lượt `F01_BENCHMARK_PATH=optimized` và `F01_BENCHMARK_PATH=baseline`, khởi động lại API trước mỗi cấu hình.

```powershell
backend/.venv/Scripts/python.exe tools/f01_benchmark.py --base-url http://127.0.0.1:18102 --path optimized --output optimized.json
backend/.venv/Scripts/python.exe tools/f01_benchmark.py --base-url http://127.0.0.1:18102 --path baseline --output baseline.json
```

Script lưu số liệu theo từng nhóm tải và từng lượt. Để đo model thật, dùng instance local riêng, cấu hình credential, xác minh tích hợp Zep và dùng cờ `--live`. Kết quả fixture có phạm vi kiểm chứng là local HTTP, SSE, MCP và PostgreSQL.
