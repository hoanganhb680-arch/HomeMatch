# HANDOFF.md — HomeMatch

## 1. Hiện trạng — đọc đầu phiên

**31/12/2026 · Dọn gọn & Refactor Cấu trúc Repository (Clean Repo, Bảo toàn 100% Hành vi & Số lượng Test):**
- **Loại bỏ rác/tệp chết & gọn thư mục gốc:** Xóa tệp báo cáo chết `reports/f01-single-write-baseline.json` (0 tham chiếu) và các thư mục cache sinh tự động; chuyển [DESIGN.md](docs/DESIGN.md) từ thư mục gốc vào `docs/` và đồng bộ lại toàn bộ liên kết trong `README.md`, `HANDOFF.md`, `LESSONS.md`, `reports/HomeMatch-Final-Report.md`.
- **Tách sạch mã eval offline khỏi runtime `backend/app/`:** Di chuyển 3 module đánh giá offline (`ab_eval.py`, `ab_eval_corpus.py`, `benchmark_v2.py` — ~1.490 dòng) sang `tools/evals/`, giữ `backend/app/` thuần túy mã chạy thật.
- **Gộp 4 helper rời rạc trong `backend/app/` vào đúng module miền:** `security_audit.py` → [auth.py](backend/app/auth.py), `shared_cache.py` → [rate_limit.py](backend/app/rate_limit.py) (xóa trùng lặp `_connect_redis`), `context_compaction.py` → [chat_prompts.py](backend/app/chat_prompts.py), `procedural_memory.py` → [memory.py](backend/app/memory.py).
- **Gom 20 tệp test nhỏ HomeMatch 2.0 thành 4 bộ kiểm thử mạch lạc (giữ nguyên 100% số lượng test `1901` trong `backend/tests` và `38` trong `tests/agent_evals`, 0 assertion bị bỏ/làm yếu):**
  1. [test_v2_security_and_infra.py](backend/tests/test_v2_security_and_infra.py) (Auth Argon2id, SSRF, Lock Concurrency, GCRA/Cache, KV-Cache/Injection, Memory Provenance/Procedural, OTel v0.1.0)
  2. [test_v2_agents_and_protocols.py](backend/tests/test_v2_agents_and_protocols.py) (AI Gateway, 5-Agent LangGraph/CaMeL, MCP 2026-07-28, A2A 1.0, Durable HITL)
  3. [test_v2_domain_engines.py](backend/tests/test_v2_domain_engines.py) (EVN/Cost Model v2, SMAA/EVSI, Geo/PostGIS, Hybrid Search, Multimodal/Dedup, Grounding/InfoGain)
  4. [test_v2_evals_and_benchmarks.py](backend/tests/test_v2_evals_and_benchmarks.py) (A/B/C H1–H3 & Benchmark `n=160` + Red-Team 100 ca)
  *(Giữ nguyên [test_audit_golden_40_and_mast.py](backend/tests/test_audit_golden_40_and_mast.py) cho CI gate.)*

**Kiến trúc HomeMatch 2.0 hiện hữu (đã hoàn thiện 4 giai đoạn / 21 tasks + Kiểm toán Đối kháng 8 tầng + Live Docker QA):**
- **5 Tác tử LangGraph 1.2 (`backend/app/agents/`):** `Supervisor Router` (read-only) → `Preference Agent` (F01, 2 business MCP tools ký HMAC), `Research & Geo Agent` (F02, `SourceRegistry` + A2A 1.0 + PostGIS/Valhalla), `Quarantined Intake Agent` (0-tool CaMeL + Multimodal VLM + Fellegi-Sunter/`pHash`), `Decision & Negotiation Advisor` (F04, EVN 5 bậc QĐ 2892 + Empirical Bayes + SMAA 10k mẫu + Bundled EVSI + Durable HITL `interrupt()`), kèm `Guardrail Critic` (`ASI07` HMAC + `ASI09` chống giục cọc) và bộ phân tích ngữ nghĩa tổ hợp tiếng Việt [vn_semantics.py](backend/app/vn_semantics.py) (không dùng regex cứng).
- **Bảo mật, Hạ tầng & Quan sát:** Argon2id + `security_audit_logs` (`0009`), SSRF/DNS rebinding guard (`outbound_http.py`), Valkey 8 GCRA + Shared Cache (`rate_limit.py`), AI Gateway xoay vòng đa khóa Gemini + circuit breaker 3 trạng thái `CLOSED → OPEN → HALF_OPEN` (1 canary probe), MCP 2026-07-28 (`/mcp/v2`, OAuth 2.1 + PKCE + RFC 9728/8707 + `params._meta`), A2A 1.0 SSE (`0010`), PostGIS 17 + `pgvector` (`0011`–`0012`), Durable HITL (`0013`), OpenTelemetry GenAI `v0.1.0` (`telemetry.py` + `compose.obs.yaml`), và UI **Browse-First Kiểu 4 + Linh vật Miu Nhà** ([docs/DESIGN.md](docs/DESIGN.md)).
- **Bằng chứng kiểm thử đã xác minh hậu refactor (31/12/2026):**
  - Toàn vẹn số lượng test & chống gian lận: `backend/tests` giữ nguyên **`1901` tests** (`collected_before == collected_after == 1901`), `tests/agent_evals` giữ nguyên **`38` tests**, `ANTI_CHEAT_BAD: []`, `MD_FILES_SCANNED: 33` → **`0` liên kết hỏng**.
  - Lint/Build: `uv pip check` (`108` gói tương thích), `ruff check` (`0` lỗi), `ruff format --check` (`194` tệp), `web` `npm run typecheck` + `npm run build` (`0` lỗi).
  - Kiểm thử Backend & Benchmark: 4 bộ v2 hợp nhất + `test_audit_golden_40_and_mast.py` (**`123/123 passed`**), `test_memory.py` + `tests/agent_evals` (**`57 passed, 4 skipped`**), `f01_evaluate --validate-only` (`111` hội thoại / `169` lượt), `tools/ab_benchmark.py` (H1 100%), `tools/homematch_v2_benchmark.py --n 160` (MAPE **`5,01%`**, False-Feasible **`0,00%`**, SMAA Top-1 **`100,00%`**, Red-Team **`100/100`**).
  - Live Docker (PostGIS 3.5.2 + Valkey 8 + Next.js 16.5 + Worker · đã dọn container mồ côi `homematch-falkordb-1`): `alembic upgrade head` + `alembic check` (`No new upgrade operations detected.`), `pytest -m postgres` (**`27/27 passed`**), Live Docker Full QA + Chaos + 10x race (**`36/36 passed`**). Live Gemini upstream `gemini-3.1-flash-lite` trước đó trả `503` kích hoạt Circuit Breaker `OPEN` sạch (live `pass^3` giữ trạng thái `UNVERIFIED`).

**Việc ưu tiên tiếp theo** — Hoàn tất rà soát `git status` / diff sau lượt refactor và commit/push khi người dùng xác nhận; riêng các mục cần hạ tầng ngoài (`CI clean-checkout`, live Gemini `pass^5` khi upstream ổn định, hiệu chuẩn Cross-lab LLM-Judge 100 trace có nhãn $\ge 2$ người) vẫn giữ trạng thái `UNVERIFIED` trước mọi quyết định Go-Live thật.

## 2. Command registry

Mọi lệnh dưới đây đã được đối chiếu với `backend/pyproject.toml`, `web/package.json`, `compose.yaml` và `.github/workflows/offline.yml`. Không dùng database ứng dụng mặc định làm `TEST_DATABASE_URL`.

| Mục đích | Working directory | Command | Ghi chú / bằng chứng |
| --- | --- | --- | --- |
| Cài backend theo lockfile | Root | `uv sync --project backend --locked` | Python 3.11–3.13, khóa trong `backend/uv.lock` |
| Kiểm tra dependency, lint & format | `backend` | `uv pip check; uv run --no-sync ruff check app tests migrations ../tools/evals ../tools/ab_benchmark.py ../tools/homematch_v2_benchmark.py; uv run --no-sync ruff format --check app tests migrations ../tools/evals ../tools/ab_benchmark.py ../tools/homematch_v2_benchmark.py` | Chạy trong CI `offline.yml` |
| Backend unit & contract (offline) | `backend` | `uv run --no-sync pytest -q -m "not postgres and not live"` | Chạy hoàn toàn offline trên SQLite |
| Bộ 40 ca vàng VN, 14 MAST & PBT | `backend` | `uv run --no-sync pytest -q tests/test_audit_golden_40_and_mast.py` | Chạy trong CI `offline.yml` |
| Backend PostgreSQL 17 / PostGIS & Alembic | `backend` | `uv run --no-sync alembic upgrade head; uv run --no-sync alembic check; uv run --no-sync pytest -q -m postgres` | Cần `DATABASE_URL` / `TEST_DATABASE_URL` trỏ DB thử riêng |
| Evaluator corpus (offline) | `backend` | `uv run --no-sync pytest -q ../tests/agent_evals; uv run --no-sync python ../tools/f01_evaluate.py --validate-only --split all` | 111 hội thoại / 169 lượt |
| Thực nghiệm đối chứng A/B/C (H1–H3) | Root | `uv run --project backend python tools/ab_benchmark.py` | Mã nguồn tại `tools/evals/ab_eval.py` |
| Benchmark HomeMatch 2.0 (`n=160` + Red-Team 100 ca) | Root | `uv run --project backend python tools/homematch_v2_benchmark.py --n 160` | Mã nguồn tại `tools/evals/benchmark_v2.py`, cổng Red-Team $\ge 98\%$ |
| Frontend cài đặt, typecheck & build | `web` | `npm ci; npm run typecheck; npm run build` | Node 24, Next.js 16, React 19, TS 5.9 |
| Playwright E2E (fixture stack) | `web` | `npm run test:e2e` | Cần Compose chạy tại `HOMEMATCH_TEST_URL` (mặc định `http://localhost:3030`) |
| Khởi động Docker Compose (cục bộ) | Root | `docker compose up -d --build --wait --remove-orphans` | PostGIS 17 + Valkey 8 + `migrate` + `api` + `worker` + `web` (cổng `3030`) |
| Khởi động kèm Graphiti local / Observability | Root | `docker compose -f compose.yaml -f compose.graphiti.yaml up -d --build --wait` · `compose.obs.yaml` | Overlay tùy chọn cho máy 16 GB RAM |
| CI offline tự động | GitHub Actions | [offline.yml](.github/workflows/offline.yml) | Backend + PostGIS 17 + Valkey + anti-cheat + eval + Red-Team + Playwright |

## 3. Lược đồ dữ liệu & Bất biến cần bảo toàn

- **PostgreSQL 17 / PostGIS 3.5 / `pgvector` (21 bảng, migration head `0013_durable_hitl_approvals`):**
  - Auth & Security: `accounts`, `personal_access`, `login_sessions`, `security_audit_logs` (`0009`).
  - Hội thoại & F01: `search_contexts`, `conversation_threads`, `messages`, `agent_runs`, `run_events`, `operation_receipts`, `preference_profiles`, `preference_revisions`, `profile_snapshots`, `hitl_approvals` (`0013`).
  - Tìm kiếm F02 & A2A 1.0: `research_jobs`, `research_bindings`, `a2a_task_events` (`0010`), `geo_cache` (`0011`).
  - Memory: `privacy_settings`, `outbox_events`.
  - Kho phòng F03–F05: `saved_offers`, `catalog_listings` (có `ward_2025`, `embedding_json`, `image_phash`, `dedup_cluster_id`, cột PostGIS `geom` và `pgvector` `embedding`).
- **Bất biến cốt lõi (chi tiết tại [AGENTS.md](AGENTS.md), [docs/homematch-v2-plan.md](docs/homematch-v2-plan.md), [LESSONS.md](LESSONS.md)):**
  1. Kiến trúc 5 tác tử Least Agency; `PreferenceAgent` giữ đúng 2 business MCP tools ký HMAC, `QuarantinedIntakeAgent` tuyệt đối 0 write tools.
  2. REST và MCP dùng chung service nghiệp vụ xác định; mọi mutation kiểm tra trích dẫn nguyên văn, quyền sở hữu, version và idempotency ở backend.
  3. Không giữ DB lock khi chờ LLM/Zep/Graphiti/nguồn web; outbox + `memory_epoch` + `pg_advisory_lock` đảm bảo xóa bộ nhớ an toàn; mọi HTTP outbound đi qua SSRF/DNS guard.
  4. Khoản chi phí chưa xác minh luôn giữ `Chưa rõ` (không gán `0 ₫`); F04 mô phỏng What-If không bao giờ sửa hồ sơ F01; tuyệt đối không khuyến nghị chuyển cọc trước khi xem nhà.
  5. Toàn bộ tham số chính sách runtime nằm tập trung tại [settings.py](backend/app/settings.py), không hardcode rải rác.

## 4. Tóm tắt các cột mốc đã hoàn tất & kiểm chứng

| Ngày | Mốc / Commit | Phạm vi chính | Bằng chứng kiểm chứng chính |
| --- | --- | --- | --- |
| 28/12/2026 | `616e336` → `5ccad1a` | Xây F03/F04, kiểm thử bất lợi vòng 1–2 (NUL byte, đua luồng auth/recovery, hỏng `sessionStorage`, SSE CRLF) | Offline pytest + PG17 (24/24) + Playwright E2E `adversarial-chaos`, `adversarial-platform` |
| 29/12/2026 | `15f70fe` → `fbfba7c` | VOI v2, Quick-Paste F03, `SourceRegistry` & F05 Catalog (`0008`), A/B/C H1–H3, Minimax Regret, Airbnb Map, Rate Limiter, JSON depth/body guards | 1.732 backend offline + 27/27 PG17 + 86/86 Playwright (0 HTTP 500) |
| 30/12/2026 | `1009431` → `9a55ffd` | Live QA Gemini, Refactor tách module gọn, Mục B Live QA & Load (Graphiti/FalkorDB live, `14/14` live tests, `p50/p95` concurrency 1/5/10) | PG17 `27/27`, E2E `91/91`, Graphiti live `1/1` (`11ms` recall), holdout live `5/5`, benchmark `120/120` |
| 30/12/2026 | UI Atelier Hybrid + Browse-First | [docs/DESIGN.md](docs/DESIGN.md), Browse-First Kiểu 4 mặc định, Linh vật Miu Nhà, WCAG Login Pause, `Giảm độ trong suốt`, Valhalla `/isochrone`, HITL Preview | `ruff` + `pytest` (`13/13`), `next build` + TS `0` lỗi, Playwright + 6 ảnh Visual QA Light/Night/Mobile `0` overflow |
| 31/12/2026 | HomeMatch 2.0 (GĐ 0–3 · Tasks 1–21) | Argon2id + Audit (`0009`), SSRF Guard, Valkey GCRA, 5-Agent LangGraph/CaMeL, AI Gateway, MCP 2026-07-28, A2A 1.0 SSE (`0010`), EVN 5 bậc + Empirical Bayes, SMAA/EVSI, PostGIS + `pgvector` (`0011`–`0012`), Durable HITL (`0013`), OTel GenAI + Phoenix, Benchmark `n=160` + Red-Team 100 ca | ~`1.840` offline tests (`0 failed`), `n=160` MAPE `5,01%` / SMAA `100%` / Red-Team `100/100`, `web` build `0` lỗi |
| 31/12/2026 | Adversarial Audit + P0/P1 Remediation | Tự kiểm toán 8 tầng ([AUDIT_PROTOCOL.md](AUDIT_PROTOCOL.md)), vá 10 lỗi thực, thêm 40 ca vàng VN + 14 MAST + Hypothesis PBT + `CODEOWNERS` + CI anti-cheat + AIBOM | AST Mutation **`47/50 = 94,0%`**, 8-Layer Audit **`30/31 PASS`**, 15 bộ pytest (`140/140`), `ANTI_CHEAT_BAD: []` |
| 31/12/2026 | Live Docker Full QA + Compositional VN Semantics | Thay regex cứng bằng [vn_semantics.py](backend/app/vn_semantics.py), vá 7 lỗi chỉ lộ trên live Docker (`alembic check` PostGIS, Next.js proxy RFC 9728 & `/api/mcp/v2`, PostGIS `SAVEPOINT`/`geom`, `.voi-item` collision) | `alembic check` (`0` diff), `pytest -m postgres` (**`27/27`**), Live Docker QA + Chaos + 10x race (**`36/36`**), Playwright E2E (**`93/93`**) |
| 31/12/2026 | Repo Refactor & Cleanup | Xóa tệp chết/cache, chuyển `DESIGN.md` → `docs/`, tách `ab_eval`/`benchmark_v2` → `tools/evals/`, gộp 4 helper backend, gom 20 test v2 → 4 bộ sạch, thu gọn `HANDOFF.md` (`46 KB → 13 KB`), gỡ orphan `homematch-falkordb-1` | `1901` backend + `38` eval tests giữ nguyên 100%, `0/33` broken MD links, `ANTI_CHEAT_BAD: []`, `ruff`/`web build` `0` lỗi, `123/123` v2+audit, `57` memory+eval, `n=160` + `100/100` Red-Team, Live Docker `alembic check` (`0` diff) + PG17 `27/27` + Live QA `36/36` |

## 5. Quy tắc bàn giao cuối phiên

- Ghi **delta đã xác minh** vào §1 và thêm 1 dòng tóm tắt vào bảng §4; không dán transcript dài hoặc trùng lặp lịch sử nhiều vòng.
- Không lưu API key, cookie, PII hoặc dữ liệu chat thật trong `HANDOFF.md` hay `LESSONS.md`.
- Chỉ ghi `PASS`/`DONE` kèm lệnh đã chạy thật sau lần sửa cuối; nêu rõ phần chưa chạy (`pytest -m live`, FalkorDB thật, nguồn ngoài live).
- Chi tiết đặc tả kỹ thuật nằm tại [docs/homematch-v2-plan.md](docs/homematch-v2-plan.md), [docs/f01-plan.md](docs/f01-plan.md), [docs/f02-plan.md](docs/f02-plan.md) và [reports/HomeMatch-Final-Report.md](reports/HomeMatch-Final-Report.md).
