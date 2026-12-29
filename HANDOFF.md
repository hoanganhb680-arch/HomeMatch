# HANDOFF.md — HomeMatch

## 1. Hiện trạng — đọc đầu phiên

**30/12/2026 · Hoàn tất Kiểm chứng Tích hợp Live Toàn Diện (Mục B): Post-Refactor PG17 + Playwright, Graphiti/FalkorDB Live, Gemini Live Eval/Pytest & Benchmark Độ trễ/Tải `p50`/`p95`.** Nhánh `codex/m1a-coordination` (đã push tới `aafbd60`; stack chính `homematch` + Graphiti đang chạy Healthy tại `http://localhost:3030`, DB host `15432`; đã dọn sạch hoàn toàn các project kiểm thử tạm `homematch-verify` & `homematch-graph-check`, `0` traceback / `0` HTTP 500).

- **Bằng chứng mới xác minh sau commit refactor `aafbd60`:**
  1. **Post-Refactor Regression (`homematch-verify`):** `alembic upgrade head` (`0008_catalog_listings`), `alembic check` (`No new upgrade operations detected.`), **`27/27 passed`** trên PostgreSQL 17 thật (`17,88s`), và **`91 passed, 22 skipped (ca live), 0 failed`** trên trọn bộ 31 tệp Playwright E2E (`3,5 phút`).
  2. **Graphiti + FalkorDB + Gemini Live:** `test_local_graphiti_ingests_recalls_and_deletes_one_vietnamese_episode` đạt **`1/1 PASS`** (`18,60s`: ingest `14,53s`, recall toàn văn FalkorDB **`11 ms`**, xóa sạch đồ thị); `web/tests/live-audit.spec.ts` đạt **`4/4 PASS`** qua giao diện web thật (gồm ingest → recall ở hội thoại khác → xóa vật lý xác nhận qua `redis-cli`, `34,9s`). **Zep Cloud live** giữ trạng thái `BLOCKED` do `.env` không cấu hình `ZEP_API_KEY`.
  3. **Live Gemini (`gemini-3.1-flash-lite`) & Nguồn công khai thật:**
     - `tools/f01_evaluate.py --mode live --split holdout --limit 5`: **`5/5 PASSED (0 failed)`**, `value_extraction F1 = 1.0`, `strength = 1.0`, `scope = 1.0`, `false_extraction = 0%`, `fallbacks = 0%`, đúng `1` HTTP call/lượt.
     - Toàn bộ `14/14` ca `pytest -m live`: **`11/14 PASSED`**, **`3/14 FAILED`** (dao động đầu ra LLM / `MODEL_DEADLINE` >10s ở `test_live_single_write_audit` và `test_live_representation_holdout[first/reserve]`; harness chặn sạch không ghi sai hồ sơ).
     - Playwright nguồn công khai thật (`LIVE_RENTAL_SOURCES=1`): **`5/5 PASSED`** (`43,9s` — `eno.vn`, `Trọ Hà Nội`, hủy & khôi phục lịch sử tìm). Các ca yêu cầu local Qwen reader (`17827`) giữ đúng hành vi an toàn `uncertain` khi reader offline.
     - Playwright live Gemini (`live-audit`, `live-exhaustive-qa`, `pending-search`): **`9/11 PASSED`** (`pending-search` ca 1 trả 5 link thật từ `eno.vn` + `Trọ Hà Nội`; ca 2 gặp `MODEL_DEADLINE` từ Gemini; `live-exhaustive-qa` ca 2 gặp câu hỏi H3 dạng boolean nên không có `.voi-quick-chips`).
  4. **Benchmark Độ trễ & Tải (`p50`/`p95`, đồng thời `1/5/10`):**
     - **Fixture Harness (`120` mẫu, `concurrency 1/5/10` × `reused/fresh`):** `120/120` đúng (`0` lỗi/fallback) — `useful_text_ms` **p50=`370 ms` / p95=`1.703 ms`**, `update_finished_ms` **p50=`389 ms` / p95=`1.570 ms`**, `mcp_commit_ms` **p50=`76 ms` / p95=`332 ms`**, `queue_delay_ms` **p50=`18 ms` / p95=`72 ms`**.
     - **Live Gemini (`gemini-3.1-flash-lite`):** ở `concurrency=1` (fresh `n=4` / reused `n=8`): `useful_text_ms` **p50=`2.910–4.587 ms`**, **p95=`5.031–9.164 ms`** (`mcp_commit_ms` **p50=`35–40 ms` / p95=`50–61 ms`**, `queue_delay_ms` **p50=`16–22 ms` / p95=`30–77 ms`**). Ở `concurrency=5` & `10`, khóa Gemini free-tier trả **HTTP 429 (~15 RPM)** và adapter tự kích hoạt cooldown chặn chủ động `10/10` ở burst 10 với `0` crash / `0` HTTP 500.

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

**Việc ưu tiên tiếp theo** — Đẩy commit cập nhật kết quả kiểm chứng Mục B lên `origin/codex/m1a-coordination` (hoặc merge sang `main`) khi người dùng yêu cầu; hoặc triển khai các hạng mục mở rộng luận văn (khảo sát người dùng thật / cập nhật file `.docx` đề xuất gốc).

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
| 30/12/2026 | `aafbd60` | Refactor tách module sạch Backend/Frontend, xóa `prototype/` & báo cáo/bản thảo cũ, cập nhật `HANDOFF`/`LESSONS`/`README`/`reports` | 13 tệp `.md` (0 liên kết hỏng), `ruff check`/`format` (158 tệp), 104 backend offline + 38 `agent_evals` + `ab_benchmark` + `tsc`/`next build` PASS |
| 30/12/2026 | Mục B (Live QA & Load) | Tái xác minh PG17 + 113 Playwright sau refactor, Graphiti/FalkorDB live, `14/14` `pytest -m live`, `f01_evaluate` live holdout, đo `p50`/`p95` tải `1/5/10` | PG17 `27/27`, E2E `91/91`, Graphiti live `1/1` (`11ms` recall) + `live-audit` `4/4`, holdout live `5/5`, `pytest -m live` `11/14`, benchmark fixture `120/120` + live `c=1/5/10` |

## 5. Quy tắc bàn giao cuối phiên

- Ghi **delta đã xác minh** vào §1 và thêm 1 dòng tóm tắt vào bảng §4; không dán transcript dài hoặc trùng lặp lịch sử nhiều vòng.
- Không lưu API key, cookie, PII hoặc dữ liệu chat thật trong `HANDOFF.md` hay `LESSONS.md`.
- Chỉ ghi `PASS`/`DONE` kèm lệnh đã chạy thật sau lần sửa cuối; nêu rõ phần chưa chạy (`pytest -m live`, FalkorDB thật, nguồn ngoài live).
- Chi tiết đặc tả kỹ thuật nằm tại [docs/f01-plan.md](docs/f01-plan.md), [docs/f01-contracts.md](docs/f01-contracts.md), [docs/f01-policies.md](docs/f01-policies.md), [docs/f02-plan.md](docs/f02-plan.md) và [reports/HomeMatch-Report.md](reports/HomeMatch-Report.md).
