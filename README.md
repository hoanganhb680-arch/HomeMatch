# HomeMatch F01

HomeMatch ghi nhận nhu cầu thuê nhà bằng hội thoại tiếng Việt và cho phép người dùng quản lý hồ sơ theo từng đợt tìm hoặc làm mặc định. PostgreSQL giữ hồ sơ đã lưu. Chat, form chỉnh sửa và Coordinator dùng chung hợp đồng F01 v1.1.

## Chạy local

Yêu cầu Docker Engine và Docker Compose. Từ thư mục repo:

```powershell
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

Mở [HomeMatch](http://localhost:3030). Dùng tài khoản thử nghiệm **An** hoặc **Bình**, mật khẩu mặc định **homematch-demo**. Chọn **Đợt tìm mới** rồi gửi thử “Ngân sách tối đa 4 triệu”. Khi hồ sơ cập nhật, thử sửa giá, mở lịch sử, khôi phục và bật/tắt bộ nhớ. Hai tài khoản có hồ sơ riêng.

Demo mặc định chạy một tập câu mẫu cố định và chạy offline sau khi tải dependencies. Câu ngoài kịch bản được hướng về các gợi ý hoặc form. Fixture để mức cần thiết ở trạng thái chưa xác định. Người dùng có thể chọn mức trong form, còn chế độ live dùng model để hiểu hội thoại tự do. Môi trường dùng dữ liệu tổng hợp. Lần khởi tạo đầu tiên lấy mật khẩu demo từ cấu hình seed. PostgreSQL lưu dữ liệu local trong volume của Compose. Để dừng các container và giữ dữ liệu, chạy `docker compose stop`.

## Kiểm thử

Backend trong container:

```powershell
docker compose run --rm api python -m pytest -q -m "not postgres and not live"
docker compose exec -T db createdb -U homematch homematch_test
docker compose run --rm -e TEST_DATABASE_URL=postgresql+psycopg://homematch:homematch-local-only@db:5432/homematch_test api python -m pytest -q -m postgres
docker compose run --rm api alembic check
```

Lệnh `createdb` tạo database kiểm thử một lần. Dùng user và password của Compose nếu đã thay cấu hình. Với Python tại máy, có thể chạy `uv sync --project backend --frozen` rồi vào `backend` chạy `uv run pytest -q`. PostgreSQL Compose mở tại `127.0.0.1:55432` cho kiểm thử local.

Frontend, với Node 24 và Compose đang chạy:

```powershell
cd web
npm ci
npm run typecheck
npm run build
npx playwright install chromium
npm run test:e2e
```

Workflow [Offline checks](.github/workflows/offline.yml) chạy trên pull request và push vào main. Job backend kiểm tra dependency đã khóa, Ruff, PostgreSQL và bộ chấm eval. Job web build Compose ở chế độ fixture, kiểm tra kiểu TypeScript và chạy Playwright. Cài dependency và image cần mạng. Các bài test của workflow dùng dịch vụ local và dữ liệu thử, không cần khóa model hoặc nguồn tin thật.

Để thử Gemini với ngân sách nhỏ, chọn trước vài ID từ split holdout và chạy trên API live dùng DB thử riêng. Lệnh dưới đây có hai hội thoại, mỗi hội thoại một lượt. Báo cáo có số lần gửi HTTP thực tế, gồm retry.

```powershell
uv run --project backend python tools/f01_evaluate.py --url http://localhost:13035/api/v1 --mode live --split holdout --case F01-VI-009 --case F01-VI-013
```

## Model và Zep

Sao chép `.env.example` thành `.env`. Đặt `MODEL_MODE=live` và cấp `OPENAI_API_KEY` để dùng snapshot `gpt-5.4-mini-2026-03-17`. `OPENAI_STRATEGY=provider` là mặc định, `tool` là cấu hình smoke-test thứ hai. Tạo lại API sau khi đổi cấu hình. Các kết quả model thật cần nghiệm thu trên bộ eval tiếng Việt.

Với Gemini, đặt `MODEL_MODE=live`, `F01_MODEL_PROVIDER=gemini` và cấp `GEMINI_API_KEY` cho server. Mặc định dùng `gemini-3.1-flash-lite` qua SDK native. Có thể giới hạn bộ eval bằng `python tools/f01_evaluate.py --mode live --split holdout --limit 1`. Bộ eval kiểm tra chế độ live của server và dùng tài khoản demo để gọi ứng dụng.

### Graphiti local với Gemini

Đặt khóa Google dành cho memory ở `GRAPHITI_GEMINI_API_KEY` trong `.env`. Khóa cho Agent chat vẫn ở `GEMINI_API_KEY`. Worker dùng khóa memory để tạo dữ kiện và embedding khi ghi graph. Hạn mức Gemini áp dụng theo Google Cloud project, nên hai khóa cùng project dùng chung quota.

```powershell
docker compose -f compose.yaml -f compose.graphiti.yaml up -d --build --wait
```

FalkorDB lưu graph trong volume riêng của HomeMatch và chỉ nhận kết nối từ mạng Compose. Cấu hình này dùng Graphiti tự host, không cần khóa Zep Cloud. Bộ nhớ mặc định tắt. Khi người dùng bật, worker gửi nội dung cần ghi graph tới Gemini. Khi đọc, HomeMatch tìm toàn văn trên dữ kiện và tin gốc trong FalkorDB rồi đưa kết quả vào ngữ cảnh của Agent. Tắt chặn lượt ghi và đọc mới. Xóa áp dụng cho graph bộ nhớ, theo dõi kết quả trong mục Bộ nhớ.

Kiểm thử live tối thiểu với dữ liệu tổng hợp trên một project Compose riêng:

```powershell
docker compose -f compose.yaml -f compose.graphiti.yaml -p homematch-graph-check up -d --wait falkordb
docker compose -f compose.yaml -f compose.graphiti.yaml -p homematch-graph-check run --rm --no-deps --build -e HOMEMATCH_TEST_GRAPHITI=1 api python -m pytest -q -s tests/test_memory.py -k ingests_recalls_and_deletes
docker compose -f compose.yaml -f compose.graphiti.yaml -p homematch-graph-check down --volumes
```

Với Zep Cloud, dùng Compose mặc định và cấp `ZEP_API_KEY` cho API và worker. Trạng thái **Cần kiểm tra kết quả với dịch vụ bộ nhớ** cho biết worker chưa xác minh được kết quả ghi hoặc xóa. Kiểm tra bằng `docker compose logs worker`.

## Tài liệu

- [Đặc tả F01 v1.1](docs/f01-plan.md)
- [Hợp đồng hồ sơ, REST, MCP, SSE và Coordinator](docs/f01-contracts.md)
- [Quy tắc hội thoại, giao dịch và memory](docs/f01-policies.md)
- [Đánh giá hội thoại](reports/f01-evaluation.md) và [benchmark local](reports/f01-latency.md)
- [Bàn giao và bằng chứng](HANDOFF.md)
