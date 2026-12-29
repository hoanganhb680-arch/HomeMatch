# HANDOFF.md — HomeMatch

## 1. Hiện trạng — đọc đầu phiên

**30/12/2026 · Dọn rác toàn repo, Refactor gọn module Backend/Frontend & Hợp nhất Tài liệu.** Nhánh `codex/m1a-coordination` (nối sau `1009431`; không sửa `.env`, không chạm cổng `3030` hay volume `homematch`).

- **Kiến trúc hiện hữu hoàn chỉnh (F01–F05):**
  - **F01 (`PreferenceAgent`):** Hội thoại tiếng Việt qua `create_agent()`/LangGraph + đúng 2 business MCP tools ký HMAC (`get_preferences`, `update_preferences`), hồ sơ 2 tầng (`CURRENT_SEARCH` / `PERSISTENT`) với trích dẫn nguyên văn, lịch sử & khôi phục, bộ nhớ 3 tầng (Checkpointer + PostgreSQL JSONB + Outbox/Epoch cho Graphiti local hoặc Zep Cloud).
  - **F02 (`Rental Research Pipeline`):** Bàn giao bất biến qua A2A 1.0 JSON-RPC + `Snapshot`, `SourceRegistry` plugin không hardcode ([source_registry.py](backend/app/source_registry.py)), lập lịch 2 pha (`discovery` + `detail`), đối chiếu tiêu chí `assess_leads`, đo lộ trình Photon/Valhalla và phương án thử `TRIAL`.
  - **F03 (`Saved Offers & Quick-Paste`):** Kho phòng cá nhân bền trên PostgreSQL 17, trích xuất bài đăng Facebook/Zalo $O(N)$ có trích dẫn nguyên văn + lọc ký tự bidi ([listing_intake.py](backend/app/listing_intake.py)), cảnh báo nghi trùng không phá hủy, bảng so sánh khác biệt.
  - **F04 (`Decision Workbench & VOI v2`):** Dòng tiền đa kịch bản không gán khoản thiếu bằng `0`, khoảng bất định chuẩn hóa tỷ lệ theo giá thuê (`COHORT` / `PROPORTIONAL`), rủi ro gộp vượt trần, cắt tỉa Pareto Top 2, **Minimax Regret** (`max_regret_vnd`, `minimax_regret_id`, `regret_reduction_vnd`), giao diện Cost-Stack + What-If + H3 Mission Cards ([decision_support.py](backend/app/decision_support.py), [decision-workbench.tsx](web/app/decision-workbench.tsx), [decision-cards.tsx](web/app/decision-cards.tsx)).
  - **F05 (`Scheduled Rental Catalog`):** Bảng `catalog_listings` (migration `0008_catalog_listings`) upsert nguyên tử `ON CONFLICT (unit_fingerprint) DO UPDATE`, tự thu hoạch từ F02 + đồng bộ định kỳ ở worker, giao diện Split-Screen thẻ phòng + bản đồ ghim giá Airbnb `JourneyMap` và lọc động theo `facets` ([catalog.py](backend/app/catalog.py), [catalog_fixtures.py](backend/app/catalog_fixtures.py), [catalog-panel.tsx](web/app/catalog-panel.tsx)).
  - **Thực nghiệm A/B/C & Hardening:** Khung đối chứng H1–H3 xác định ([ab_eval.py](backend/app/ab_eval.py), [ab_eval_corpus.py](backend/app/ab_eval_corpus.py), [ab_benchmark.py](tools/ab_benchmark.py)), `SlidingWindowRateLimiter` cấu hình được cho Auth & `POST /v1/catalog/sync` (`429`), dọn phiên khách hết hạn bảo toàn tài khoản đăng ký, kiểm tra payload JSON lặp giới hạn độ sâu (`MAX_JSON_DEPTH=64` → `422`) & trần dung lượng (`MAX_REQUEST_BODY_BYTES=256KB` → `413`).
- **Dọn dẹp & Refactor lượt hiện tại:**
  - Tách gọn các module lớn không đổi public API: `web/app/decision-cards.tsx`, `web/app/saved-offer-card.tsx`, gom `isHttpUrl` / `formatObservedTime` / `parsedFieldLabels` vào [domain-labels.ts](web/app/domain-labels.ts); tách `backend/app/catalog_fixtures.py` và `backend/app/ab_eval_corpus.py`.
  - Xóa mã bản mẫu cũ không dùng (`prototype/`), các bản thảo kế hoạch đã hoàn tất (`docs/superpowers/`, `docs/roadmap-v5/`, `docs/next-phase-research-and-plan.md`) và toàn bộ báo cáo thử nghiệm cũ không còn test tham chiếu dưới `reports/` (giữ nguyên tài liệu đề tài `reports/de-tai/` và các tệp dữ liệu fixture cần cho `backend/tests/` & `tests/agent_evals/`).
  - Hợp nhất báo cáo mới nhất thành 2 tài liệu duy nhất: [Báo cáo Kỹ thuật & Thực nghiệm Tổng hợp](reports/HomeMatch-Report.md) và [Kịch bản Thuyết trình & Phản biện Giảng viên](reports/HomeMatch-Presentation-Guide.md).

**Việc ưu tiên tiếp theo** — Đẩy chuỗi commit cục bộ trên nhánh `codex/m1a-coordination` lên remote khi người dùng yêu cầu (hoặc chạy đợt đánh giá live Gemini/FalkorDB mới nếu người dùng cung cấp phiên thử nghiệm).

## 2. Command registry

Mọi lệnh dưới đây đã được đối chiếu với `backend/pyproject.toml`, `web/package.json`, `compose.yaml` và `.github/workflows/offline.yml`. Không dùng database ứng dụng mặc định làm `TEST_DATABASE_URL`.

| Mục đích | Working directory | Command | Ghi chú / bằng chứng |
| --- | --- | --- | --- |
| Cài backend theo lockfile | Root | `uv sync --project backend --locked` | Python 3.11–3.13, khóa trong `backend/uv.lock` |
| Kiểm tra dependency, lint & format | `backend` | `uv pip check; uv run --no-sync ruff check app tests migrations ../tools/ab_benchmark.py; uv run --no-sync ruff format --check app tests migrations` | Chạy trong CI `offline.yml` |
| Backend unit & contract (offline) | `backend` | `uv run --no-sync pytest -q -m "not postgres and not live"` | Chạy hoàn toàn offline trên SQLite |
| Backend PostgreSQL 17 & Alembic | `backend` | `uv run --no-sync alembic upgrade head; uv run --no-sync alembic check; uv run --no-sync pytest -q -m postgres` | Cần `DATABASE_URL` / `TEST_DATABASE_URL` trỏ DB thử riêng |
| Evaluator corpus (offline) | `backend` | `uv run --no-sync pytest -q ../tests/agent_evals; uv run --no-sync python ../tools/f01_evaluate.py --validate-only --split all` | 111 hội thoại / 169 lượt |
| Thực nghiệm đối chứng A/B/C (H1–H3) | `backend` | `uv run --no-sync python ../tools/ab_benchmark.py` | Xuất kết quả H1–H3 xác định (0 API call) |
| Frontend cài đặt, typecheck & build | `web` | `npm ci; npm run typecheck; npm run build` | Node 24, Next.js 16, React 19, TS 5.9 |
| Playwright E2E (fixture stack) | `web` | `npm run test:e2e` | Cần Compose chạy tại `HOMEMATCH_TEST_URL` (mặc định `http://localhost:3030`) |
| Khởi động Docker Compose (cục bộ) | Root | `docker compose up -d --build --wait` | 5 service: `db`, `migrate`, `api`, `worker`, `web` (cổng `3030`) |
| Khởi động kèm Graphiti local | Root | `docker compose -f compose.yaml -f compose.graphiti.yaml up -d --build --wait` | Cần `GRAPHITI_GEMINI_API_KEY` trong `.env` |
| CI offline tự động | GitHub Actions | [offline.yml](.github/workflows/offline.yml) | Chạy backend + PG17 + eval + web Compose + Playwright |

## 3. Lược đồ dữ liệu & Bất biến cần bảo toàn

- **PostgreSQL 17 (17 bảng, migration head `0008_catalog_listings`):**
  - Auth & Session: `accounts`, `personal_access`, `login_sessions`.
  - Hội thoại & F01: `search_contexts`, `conversation_threads`, `messages`, `agent_runs`, `run_events`, `operation_receipts`, `preference_profiles`, `preference_revisions`, `profile_snapshots`.
  - Tìm kiếm F02: `research_jobs`, `research_bindings`.
  - Memory: `privacy_settings`, `outbox_events`.
  - Kho phòng F03–F05: `saved_offers`, `catalog_listings`.
- **Bất biến cốt lõi (chi tiết tại [AGENTS.md](AGENTS.md), [docs/f01-plan.md](docs/f01-plan.md), [LESSONS.md](LESSONS.md)):**
  1. Một `PreferenceAgent` duy nhất, đúng 2 business MCP tools ký HMAC; không đẩy search/ranking vào F01.
  2. REST và MCP dùng chung `PreferenceService`; mọi mutation kiểm tra trích dẫn nguyên văn, quyền sở hữu, version và idempotency ở backend.
  3. Không giữ DB lock khi gọi LLM/Zep/Graphiti/nguồn web; outbox + `memory_epoch` + `pg_advisory_lock` đảm bảo xóa bộ nhớ an toàn.
  4. Khoản chi phí chưa xác minh luôn giữ là `Chưa rõ` (không gán `0 ₫`); F04 mô phỏng What-If không bao giờ sửa hồ sơ F01.
  5. Toàn bộ tham số chính sách runtime (giới hạn lưu, hệ số VOI, TTL/chu kỳ catalog, rate-limit, trần JSON/body) nằm tập trung tại [settings.py](backend/app/settings.py), không hardcode rải rác.

## 4. Tóm tắt các cột mốc đã hoàn tất & kiểm chứng

| Ngày | Mốc / Commit | Phạm vi chính | Bằng chứng kiểm chứng chính |
| --- | --- | --- | --- |
| 28/12/2026 | `616e336` → `5ccad1a` | Xây F03/F04, kiểm thử bất lợi vòng 1–2 (NUL byte, đua luồng auth/recovery, hỏng `sessionStorage`, SSE CRLF) | Offline pytest + PG17 (24/24) + Playwright E2E `adversarial-chaos`, `adversarial-platform` |
| 29/12/2026 | `15f70fe` (P0) | Data-Driven VOI v2 (`COHORT`/`PROPORTIONAL`, joint risk, Pareto Top-2), Quick-Paste F03, Cost-Stack & What-If UI | Ruff + typecheck + build + 30 offline + 24 PG17 + 17 E2E |
| 29/12/2026 | `ffae629` (P1) | `SourceRegistry` plugin & F05 Scheduled Rental Catalog (`0008_catalog_listings`, Split-Screen Map + Cards UI) | 438 F02 tests + 32 F03–F05 tests + 25 PG17 + Playwright `catalog.spec.ts` |
| 29/12/2026 | `b21e2bc` (P2) | Khung thực nghiệm đối chứng A/B/C (H1–H3), `SlidingWindowRateLimiter`, dọn phiên khách hết hạn | H1 100%, H2 false-feasible 0 vs 10, H3 giảm 24,2% câu hỏi (3,88 vs 5,12) + 26 PG17 |
| 29/12/2026 | `fbfba7c` (SOTA R3) | Minimax Regret, Scale-Invariant Cohort, Airbnb Price Pill Map, atomic `ON CONFLICT`, JSON depth/body guards, $O(N)$ `listing_intake` | 1.732 backend offline + 27/27 PG17 + 86/86 Playwright (30 specs, 0 HTTP 500) |
| 30/12/2026 | `1009431` (Live QA) | Kiểm thử Live Web trực tiếp (`MODEL_MODE=live` Gemini + `fixture`), vá 5 lỗi thị giác/bó cột/sticky & React Query offline | 5/5 Live Gemini QA + 48/48 E2E core + soi ảnh 1440px Light/Night & 390px Mobile |
| 30/12/2026 | Lượt hiện tại | Refactor tách module sạch Backend/Frontend, xóa `prototype/` & báo cáo/bản thảo cũ, cập nhật `HANDOFF`/`LESSONS`/`README`/`reports` | 13 tệp `.md` (0 liên kết hỏng), `ruff check`/`format` (158 tệp), 104 backend offline + 38 `agent_evals` + `ab_benchmark` + `tsc`/`next build` đều PASS |

## 5. Quy tắc bàn giao cuối phiên

- Ghi **delta đã xác minh** vào §1 và thêm 1 dòng tóm tắt vào bảng §4; không dán transcript dài hoặc trùng lặp lịch sử nhiều vòng.
- Không lưu API key, cookie, PII hoặc dữ liệu chat thật trong `HANDOFF.md` hay `LESSONS.md`.
- Chỉ ghi `PASS`/`DONE` kèm lệnh đã chạy thật sau lần sửa cuối; nêu rõ phần chưa chạy (`pytest -m live`, FalkorDB thật, nguồn ngoài live).
- Chi tiết đặc tả kỹ thuật nằm tại [docs/f01-plan.md](docs/f01-plan.md), [docs/f01-contracts.md](docs/f01-contracts.md), [docs/f01-policies.md](docs/f01-policies.md), [docs/f02-plan.md](docs/f02-plan.md) và [reports/HomeMatch-Report.md](reports/HomeMatch-Report.md).
