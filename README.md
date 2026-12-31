# HomeMatch

**HomeMatch** là hệ thống trợ lý AI thu thập nhu cầu, tìm kiếm đối chiếu đa nguồn, quản lý kho phòng và hỗ trợ ra quyết định thuê nhà bằng tiếng Việt tự nhiên. Kiến trúc theo mô hình **Modular Monolith + Async Background Worker** trên **PostgreSQL 17**, tách bạch rạch ròi giữa suy luận ngôn ngữ (LLM) và nghiệp vụ tính toán xác định.

## 5 Phân hệ cốt lõi

| Phân hệ | Mô tả |
| --- | --- |
| **F01 · Preference Agent (P01)** | Hội thoại tiếng Việt qua LangChain/LangGraph + đúng 2 business MCP tools ký HMAC (`get_preferences`, `update_preferences`), hồ sơ 2 tầng (`CURRENT_SEARCH`, `PERSISTENT`), lịch sử/khôi phục và bộ nhớ dài hạn tùy chọn (Graphiti local hoặc Zep Cloud). |
| **F02 · Rental Research (P02)** | Bàn giao bất biến qua chuẩn **A2A 1.0 JSON-RPC** + `Snapshot`, hệ nguồn mở rộng qua `SourceRegistry`, lập lịch 2 pha (`discovery` + `detail`), đối chiếu từng tiêu chí `HARD`/`SOFT`, bản đồ lộ trình Photon/Valhalla và đề xuất thử `TRIAL`. |
| **F03 · Saved Offers & Quick-Paste** | Kho phòng cá nhân theo tài khoản/đợt tìm, **dán nhanh bài đăng Facebook/Zalo** tự trích xuất có trích dẫn nguyên văn (`POST /v1/saved-offers:parse-text`), cảnh báo nghi trùng không phá hủy và bảng so sánh chỉ hiện dòng khác nhau. |
| **F04 · Decision Workbench (VOI v2 & Minimax Regret)** | Tính dòng tiền đa kịch bản không gán phí thiếu bằng `0 ₫`, học khoảng bất định chuẩn hóa theo tỷ lệ giá thuê (`COHORT`/`PROPORTIONAL`), phát hiện rủi ro gộp vượt trần, **Minimax Regret**, mô phỏng What-If không sửa hồ sơ F01, câu hỏi ưu tiên H3, ghi phản hồi & hoàn tác. |
| **F05 · Scheduled Rental Catalog** | Danh mục phòng công khai khử trùng nguyên tử (`catalog_listings`, migration `0008_catalog_listings`), tự thu hoạch từ F02 + đồng bộ định kỳ ở worker, lọc động theo `facets` và đối chiếu sống với hồ sơ F01 trên giao diện chia đôi **Thẻ phòng + Bản đồ ghim giá**. |

## Chạy local bằng Docker Compose

Yêu cầu Docker Engine và Docker Compose. Từ thư mục gốc repo:

```powershell
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

Mở [http://localhost:3030](http://localhost:3030).

- **Chế độ mặc định (`MODEL_MODE=fixture`):** chạy offline bằng bộ kịch bản xác định, có 2 tài khoản thử nghiệm **An** và **Bình** (mật khẩu mặc định `homematch-demo`) hoặc tạo phiên khách (**Tiếp tục với tư cách khách** → đăng ký tài khoản cá nhân với mã khôi phục 1 lần trong **Tài khoản và phiên**).
- **Dừng container và giữ dữ liệu PostgreSQL:** `docker compose stop`.
- **Cổng DB mặc định:** `${POSTGRES_PORT:-55432}` (cấu hình được trong `.env`).

## Kiểm thử & Thực nghiệm đối chứng

### 1. Backend (offline, PostgreSQL 17, Corpus & A/B/C Benchmark)

Trong thư mục `backend` (dùng `uv sync --project backend --locked` trước nếu chạy trực tiếp trên máy):

```powershell
# Kiểm tra dependency, lint & format
uv pip check
uv run --no-sync ruff check app tests migrations ../tools/evals ../tools/ab_benchmark.py ../tools/homematch_v2_benchmark.py
uv run --no-sync ruff format --check app tests migrations ../tools/evals ../tools/ab_benchmark.py ../tools/homematch_v2_benchmark.py

# Test unit & contract offline (không cần PostgreSQL hay API key)
uv run --no-sync pytest -q -m "not postgres and not live"

# Test PostgreSQL 17 thật & kiểm tra đồng bộ migration Alembic (dùng DB thử riêng)
$env:DATABASE_URL="postgresql+psycopg://homematch:homematch-local-only@127.0.0.1:55432/homematch_test"
$env:TEST_DATABASE_URL=$env:DATABASE_URL
uv run --no-sync alembic upgrade head
uv run --no-sync alembic check
uv run --no-sync pytest -q -m postgres

# Kiểm tra bộ chấm F01/F02 offline (111 hội thoại / 169 lượt)
uv run --no-sync pytest -q ../tests/agent_evals
uv run --no-sync python ../tools/f01_evaluate.py --validate-only --split all

# Chạy thực nghiệm đối chứng A/B/C (H1–H3) & HomeMatch 2.0 Benchmark (n=160 + Red-Team 100 ca)
uv run --no-sync python ../tools/ab_benchmark.py
uv run --no-sync python ../tools/homematch_v2_benchmark.py --n 160
```

### 2. Frontend (Node 24 + Playwright E2E)

Trong thư mục `web` (khi Docker Compose đang chạy ở `http://localhost:3030` hoặc truyền `HOMEMATCH_TEST_URL`):

```powershell
npm ci
npm run typecheck
npm run build
npx playwright install chromium
npm run test:e2e
```

Workflow CI tự động tại [Offline checks](.github/workflows/offline.yml) chạy toàn bộ kiểm tra backend, PostgreSQL 17, evaluator corpus, build Docker Compose và Playwright E2E.

## Cấu hình Model, Bộ nhớ dài hạn & Chính sách Runtime

Sao chép `.env.example` thành `.env` rồi tái tạo service `api` và `worker` sau khi đổi cấu hình.

### Model LLM (F01)
- **Gemini:** đặt `MODEL_MODE=live`, `F01_MODEL_PROVIDER=gemini`, `GEMINI_API_KEY=...` (mặc định `GEMINI_MODEL=gemini-3.1-flash-lite`).
- **OpenAI:** đặt `MODEL_MODE=live`, `F01_MODEL_PROVIDER=openai`, `OPENAI_API_KEY=...` (mặc định `OPENAI_MODEL=gpt-5.4-mini-2026-03-17`, `OPENAI_STRATEGY=provider`).
- **Đánh giá mẫu nhỏ trên live API:** `uv run --project backend python tools/f01_evaluate.py --url http://localhost:13035/api/v1 --mode live --split holdout --limit 1`.

### Bộ nhớ dài hạn (`MEMORY_PROVIDER`: `none` | `graphiti` | `zep`)
- **Graphiti local (FalkorDB + Gemini):** đặt `MEMORY_PROVIDER=graphiti`, `GRAPHITI_GEMINI_API_KEY=...` và chạy:
  ```powershell
  docker compose -f compose.yaml -f compose.graphiti.yaml up -d --build --wait
  ```
- **Zep Cloud:** đặt `MEMORY_PROVIDER=zep`, `ZEP_API_KEY=...`.
- Bộ nhớ mặc định tắt. Mọi thao tác ingest/delete chạy qua PostgreSQL Outbox (`worker`), cô lập theo `memory_epoch` và không chặn giao dịch lưu hồ sơ. Khi chuyển provider, xóa bộ nhớ tài khoản cũ đến khi thấy `COMPLETED` trước khi bật provider mới.

### Tham số chính sách runtime (`backend/app/settings.py`)
- **F03/F04 VOI:** `F03_MAX_SAVED_PER_SEARCH` (`100`), `F04_MAX_ANSWER_HISTORY` (`20`), `F04_VOI_UTILITIES_LOW_RATIO` (`0.06`), `F04_VOI_UTILITIES_HIGH_RATIO` (`0.22`), `F04_VOI_UTILITIES_OCCUPANT_STEP` (`0.03`), `F04_VOI_PARKING_LOW_RATIO` (`0.02`), `F04_VOI_PARKING_HIGH_RATIO` (`0.06`).
- **F05 Catalog:** `F05_CATALOG_SYNC_ENABLED` (`0`/`1`), `F05_CATALOG_TTL_SECONDS` (`86400`), `F05_CATALOG_SYNC_INTERVAL_SECONDS` (`1800`), `F05_CATALOG_PAGE_LIMIT` (`60`), `CATALOG_SYNC_RATE_LIMIT_MAX` (`30`).
- **Bảo vệ công cộng & Dọn phiên:** `AUTH_RATE_LIMIT_MAX` (`120`), `AUTH_RATE_LIMIT_WINDOW_SECONDS` (`60`), `GUEST_CLEANUP_ENABLED` (`1`), `GUEST_RETENTION_SECONDS` (`604800`), `CLEANUP_INTERVAL_SECONDS` (`3600`), `MAX_REQUEST_BODY_BYTES` (`262144`), `MAX_JSON_DEPTH` (`64`).
- **F02 Local Reader (Windows + Vulkan llama.cpp):** dùng `.\tools\start-homematch.ps1 -EnvFile .\.env -Build` để khởi động bộ đọc Qwen local tại `127.0.0.1:17827` cùng Docker Compose.

## Bàn giao A2A 1.0

Endpoint Agent Card công khai tại `/.well-known/agent-card.json` (theo `AUTH_ORIGIN`). Client dùng cookie phiên HomeMatch kèm header `A2A-Version: 1.0` gửi JSON-RPC tới `/api/v1/a2a/research` với 3 thao tác chuẩn [A2A 1.0.1](https://a2a-protocol.org/v1.0.1/specification/): `SendMessage`, `GetTask`, `CancelTask`.

## Cấu trúc thư mục

```text
homematch/
├── backend/              # FastAPI Modular Monolith, 5-Agent LangGraph, MCP 2026-07-28, A2A 1.0, Alembic (0001–0013), tests/
├── web/                  # Next.js 16.5 App Router + BFF Proxy, Browse-First UI, Miu Nhà, Playwright tests/
├── tools/                # 5 CLI vận hành/benchmark (start-homematch.ps1, ab_benchmark, homematch_v2_benchmark, f01_evaluate, f01_benchmark)
│   ├── evals/            # Bộ thực nghiệm đối chứng & benchmark thống kê offline (ab_eval, benchmark_v2)
│   └── f02_eval/         # Bộ thư viện chấm điểm nội bộ F02 dùng cho backend/tests & tests/agent_evals
├── tests/agent_evals/    # Bộ kiểm thử corpus offline F01/F02 (111 hội thoại / 169 lượt)
├── docs/                 # Đặc tả kiến trúc & thiết kế (HomeMatch 2.0, F01–F02, DESIGN.md)
├── reports/              # HomeMatch-Final-Report.md, ADVERSARIAL-AUDIT-REPORT.md, aibom.json, đề xuất (de-tai/) & fixture eval
├── ops/searxng/          # Cấu hình tùy chọn cho compose.searxng.yaml
└── compose*.yaml         # Docker Compose: lõi (PostGIS 17 + Valkey + API + Worker + Web), Graphiti, Obs (Phoenix), SearXNG
```

## Tài liệu chính trong repository

- [Hướng dẫn coding agent & bất biến kiến trúc](AGENTS.md)
- [Kiến trúc HomeMatch 2.0](docs/homematch-v2-plan.md) · [Hệ thống thiết kế UI/UX & Linh vật Miu Nhà](docs/DESIGN.md)
- [Bàn giao hiện trạng & Command Registry](HANDOFF.md) · [Bài học thiết kế & lỗi thực chiến đã vá](LESSONS.md)
- [Giao thức Tự kiểm toán Đối kháng](AUDIT_PROTOCOL.md) · [Báo cáo Kiểm toán Đối kháng](reports/ADVERSARIAL-AUDIT-REPORT.md)
- [Báo cáo Kỹ thuật, Kiến trúc, Thuật toán & Hướng dẫn Bảo vệ Tổng hợp (Final Report)](reports/HomeMatch-Final-Report.md)
- Đặc tả cốt lõi: [F01 Plan v1.1](docs/f01-plan.md) · [F01 Contracts](docs/f01-contracts.md) · [F01 Policies](docs/f01-policies.md) · [F02 Plan](docs/f02-plan.md) · [F02 UI](docs/f02-research-ui.md) · [F02 Source Permissions](docs/f02-source-permissions.md)
