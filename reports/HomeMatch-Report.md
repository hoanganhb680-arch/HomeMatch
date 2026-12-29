# Báo cáo Kỹ thuật, Kiến trúc & Thực nghiệm Tổng hợp — HomeMatch

> **Bản tổng hợp mới nhất (30/12/2026)** · Bao phủ trọn vẹn 5 phân hệ **F01 → F05**, lược đồ PostgreSQL 17 (17 bảng, migration `0008_catalog_listings`), cơ chế **Preference Agent**, **Memory 3 tầng & Harness**, **Research Pipeline & `SourceRegistry`**, **Thuật toán VOI v2 + Minimax Regret**, **Kết quả Thực nghiệm Đối chứng A/B/C (H1–H3)**, bảo mật và kết quả kiểm thử toàn diện.

---

## 1. Tổng quan Hệ thống & Tech Stack

**HomeMatch** là hệ thống trợ lý AI hỗ trợ tìm kiếm và ra quyết định thuê nhà tiếng Việt theo kiến trúc **Modular Monolith + Async Background Worker**. Nguyên lý cốt lõi là **tách bạch tuyệt đối vai trò LLM và nghiệp vụ xác định**: LLM chỉ chịu trách nhiệm hiểu ngôn ngữ tự nhiên trong khuôn khổ hợp đồng có kiểm chứng trích dẫn; toàn bộ tính toán tiền tệ, đối chiếu tiêu chí, đo lộ trình, phát hiện trùng lặp, tối ưu câu hỏi và kiểm soát quyền sở hữu chạy bằng mã Python xác định trên PostgreSQL 17.

### 1.1. Năm phân hệ chức năng (F01–F05)

| Phân hệ | Vai trò | Thành phần mã nguồn chính |
| --- | --- | --- |
| **F01 · Preference Agent (P01)** | Thu thập & quản lý hồ sơ 12 nhóm tiêu chí ở 2 phạm vi (`CURRENT_SEARCH`, `PERSISTENT`), kiểm chứng trích dẫn nguyên văn, lịch sử & khôi phục | [chat.py](../backend/app/chat.py), [chat_model.py](../backend/app/chat_model.py), [mcp_tools.py](../backend/app/mcp_tools.py), [preferences.py](../backend/app/preferences.py), [domain.py](../backend/app/domain.py) |
| **F02 · Research Pipeline (P02)** | Bàn giao bất biến qua A2A 1.0 + `Snapshot`, lập lịch nguồn 2 pha qua `SourceRegistry`, đối chiếu tiêu chí `assess_leads`, bản đồ lộ trình Photon/Valhalla & phương án thử `TRIAL` | [coordinator.py](../backend/app/coordinator.py), [source_registry.py](../backend/app/source_registry.py), [research_scheduler.py](../backend/app/research_scheduler.py), [research_matching.py](../backend/app/research_matching.py), [research_a2a.py](../backend/app/research_a2a.py) |
| **F03 · Saved Offers & Quick-Paste** | Kho phòng cá nhân theo tài khoản/đợt tìm, dán nhanh bài đăng Facebook/Zalo $O(N)$ có trích dẫn nguyên văn, cảnh báo nghi trùng không phá hủy, bảng so sánh khác biệt | [saved_offers.py](../backend/app/saved_offers.py), [listing_intake.py](../backend/app/listing_intake.py), [saved-offers.tsx](../web/app/saved-offers.tsx), [saved-offer-card.tsx](../web/app/saved-offer-card.tsx) |
| **F04 · Decision Workbench (VOI v2)** | Dòng tiền đa kịch bản không gán phí thiếu bằng `0`, khoảng bất định chuẩn hóa tỷ lệ giá thuê (`COHORT`/`PROPORTIONAL`), rủi ro gộp vượt trần, cắt tỉa Pareto Top 2, **Minimax Regret**, What-If & H3 Mission Cards | [decision_support.py](../backend/app/decision_support.py), [decision-workbench.tsx](../web/app/decision-workbench.tsx), [decision-cards.tsx](../web/app/decision-cards.tsx) |
| **F05 · Scheduled Rental Catalog** | Kho phòng công khai khử trùng nguyên tử (`ON CONFLICT`), tự thu hoạch từ F02 + đồng bộ định kỳ ở worker, lọc động theo `facets`, đối chiếu sống với hồ sơ F01 trên Split-Screen **Thẻ phòng + Bản đồ ghim giá** | [catalog.py](../backend/app/catalog.py), [catalog_fixtures.py](../backend/app/catalog_fixtures.py), [catalog-panel.tsx](../web/app/catalog-panel.tsx), [journey-map.tsx](../web/app/journey-map.tsx) |

### 1.2. Tech Stack

- **Backend (Python 3.11–3.13):** FastAPI, Uvicorn, Pydantic v2 (`extra="forbid"`), SQLAlchemy 2.0, PostgreSQL 17 (`psycopg[binary,pool]`, JSONB), Alembic (`0001_initial` → `0008_catalog_listings`), LangChain (`create_agent`), LangGraph (`AsyncPostgresSaver`), MCP Streamable HTTP (`/mcp`), Graphiti + FalkorDB hoặc Zep Cloud, httpx, BeautifulSoup4.
- **Frontend (Node 24):** Next.js 16.5 (App Router + BFF Proxy), React 19.2, TypeScript 5.9, TanStack React Query v5, MapLibre GL + Leaflet, Playwright 1.58.

```mermaid
flowchart TB
    User["Trình duyệt (Next.js 16 / React 19)"] -->|"Cookie session + Origin + BFF /api/v1/*"| BFF["Next.js Route Handler"]
    BFF -->|"Internal HTTP (no redirect)"| API["FastAPI Modular Monolith (api)"]

    subgraph Monolith ["Backend Services & Agents"]
        API -->|"SSE Stream / REST"| ChatRT["ChatRuntime + Harness"]
        ChatRT -->|"create_agent() + LangGraph"| P01["PreferenceAgent (Gemini / OpenAI / Fixture)"]
        P01 -->|"Streamable HTTP /mcp + HMAC"| MCP["MCPServer (2 tools)"]
        MCP --> PrefSvc["PreferenceService"]
        API --> PrefSvc
        API --> SavedSvc["SavedOfferService + DecisionSupport (F03/F04)"]
        API --> CatalogSvc["CatalogService + SourceRegistry (F05)"]
        ChatRT -->|"A2A 1.0 JSON-RPC + Snapshot"| Coord["HomeMatchCoordinator"]
        Coord -->|"ResearchJob Queue"| P02["ChatResearch / P02 Engine"]
        P02 -->|"Auto-harvest"| CatalogSvc
    end

    PrefSvc --> PG["PostgreSQL 17 (17 bảng + JSONB + Outbox)"]
    SavedSvc --> PG
    CatalogSvc --> PG
    P02 --> PG
    Worker["Background Worker (app.memory)"] -->|"pg_advisory_lock + Outbox + Catalog Sync + Guest Cleanup"| PG
    Worker -->|"Theo consent"| MemProvider["Graphiti + FalkorDB hoặc Zep Cloud"]
    P02 -->|"Bounded HTTP Reads"| Sources["Nguồn công khai / Photon / Valhalla"]
```

---

## 2. Cơ sở dữ liệu PostgreSQL 17 (17 bảng & Giao dịch)

Lược đồ [db.py](../backend/app/db.py) hỗ trợ chạy PostgreSQL 17 thật (JSONB) và SQLite cho unit test offline qua 8 phiên bản migration (`0001_initial` → `0008_catalog_listings`):

| Nhóm | Các bảng (`__tablename__`) | Ràng buộc & Vai trò nổi bật |
| --- | --- | --- |
| **Xác thực & Phiên** | `accounts`, `personal_access`, `login_sessions` | Mật khẩu `scrypt`, khóa hàng tuần tự hóa `lock_account` (`FOR UPDATE`), phiên SHA-256 `12h`, mã khôi phục dùng 1 lần |
| **Hội thoại & F01** | `search_contexts`, `conversation_threads`, `messages`, `agent_runs`, `run_events`, `operation_receipts` | Partial unique index `one_running_run_per_thread`, chống ghi trùng `(run_id, role)`, chuỗi sự kiện SSE hỗ trợ reconnect |
| **Hồ sơ Sở thích** | `preference_profiles`, `preference_revisions`, `profile_snapshots` | JSONB theo `(owner_id, scope, scope_key)` có `version` tăng dần; nhật ký khôi phục; bản chụp bất biến cho F02 |
| **Tìm kiếm F02** | `research_jobs`, `research_bindings` | Lease + heartbeat + deadline + ngân sách `spent`; ánh xạ A2A `message_id` bất biến |
| **Memory & Outbox** | `privacy_settings`, `outbox_events` | `memory_epoch`, `consent_revision`, hàng đợi `ZEP_INGEST` ngoài critical path |
| **Kho phòng F03–F05** | `saved_offers`, `catalog_listings` | F03 theo `(owner_id, search_id, offer_key)`; F05 khử trùng nguyên tử theo SHA-256 `unit_fingerprint` & TTL |

**Nguyên tắc đồng thời:** (1) Không giữ DB lock khi chờ LLM/Zep/nguồn web; (2) Idempotency theo `(key, sha256_fingerprint)` cho mọi đường ghi; (3) `pg_advisory_lock` tuần tự hóa thao tác bộ nhớ giữa API và Worker; (4) `ON CONFLICT (unit_fingerprint) DO UPDATE` nguyên tử chống `UniqueViolation` ở F05.

---

## 3. Cơ chế Preference Agent (F01), Memory 3 tầng & Harness

### 3.1. Preference Agent & MCP ký HMAC
- Dựng bằng một `PreferenceAgent` duy nhất trên `create_agent()` + LangGraph, gọi đúng **2 business tool** qua MCP Streamable HTTP (`/mcp`): `get_preferences` và `update_preferences`.
- **HMAC Capability Token:** `HomeMatchCoordinator` ký `(run_id, operation_id, tool_name, arguments)` bằng HMAC-SHA256 trước khi gọi MCP. `McpTools.authorize()` xác thực chữ ký và trạng thái `RUNNING`/deadline của `Run` rồi tự suy ra `owner_id`, `search_id`, `message_id` từ DB — model không có quyền tự chọn tài khoản hay bỏ qua xác nhận.
- **Kiểm chứng trích dẫn nguyên văn:** mọi thao tác ghi hồ sơ (`SET`, `CLEAR`, `MARK_INDIFFERENT`, `RESET_TO_DEFAULT`) và ghi chú mở (`unresolved_notes`) đều bị đối chiếu nguyên văn trên tin nhắn người dùng, chặn câu giả định, lịch sử hoặc nhu cầu của người khác.

### 3.2. Bộ nhớ 3 tầng & Outbox
1. **Thread State & Checkpointer:** `conversation_threads.state` + `AsyncPostgresSaver` bảo toàn cặp `tool_call`/`tool_result` khi cắt gọn lịch sử.
2. **Structured Profile (PostgreSQL JSONB):** nguồn chân lý có version nguyên tử cho `CURRENT_SEARCH` và `PERSISTENT`.
3. **Long-Term Semantic Memory (tùy chọn theo consent):** hỗ trợ **Graphiti local (FalkorDB)** hoặc **Zep Cloud**. Ghi qua `outbox_events` trong cùng transaction lưu tin nhắn; đọc có timeout cứng `0.8s` (tối đa 5 facts, cắt 140 ký tự) đặt vào kênh dữ liệu tham khảo (không phải privileged instruction). Xóa bộ nhớ tăng `memory_epoch`, hủy hàng đợi cũ và chỉ báo `COMPLETED` khi provider xác nhận xong.

### 3.3. Agent Harness & Ngân sách
- Mỗi lượt F01 bị giới hạn cứng: `DEADLINE_SECONDS = 10s` (chừa `0.5s` finalization), tối đa `3` model decisions, `4` HTTP attempts (tính cả retry & review phụ), `3` logical tool calls (`get <= 1`, `update <= 2`), no-progress guard và kẹp dấu phẩy động trên đồng hồ monotonic.

---

## 4. Đường ống Tìm kiếm (F02), Kho phòng (F03/F05) & Thuật toán F04 SOTA

### 4.1. `SourceRegistry` & Đường ống F02 (`P01 → SNAPSHOT → P02`)
- **Plugin Registry không hardcode ([source_registry.py](../backend/app/source_registry.py)):** mọi nguồn tin được đăng ký khai báo theo pha (`regional` / `national` / `inbound`) và năng lực (`supports_local_rent_audit`, `supports_catalog_sync`, `default_regions`). Thêm nguồn mới không cần sửa scheduler hay catalog.
- **Lập lịch 2 pha có trần ngân sách:** tối đa `8` trang discovery, `20` trang detail, `3` model reads, tự đối chiếu chéo trang danh sách và chi tiết (`CARD_DISAGREES`), phân nhóm rõ `MATCHES_LISTING` / `NEEDS_VERIFICATION` / `SUGGESTION` / `EXCLUDED`, tính tuyến đường thực tế qua **Photon + Valhalla**.

### 4.2. F03 Quick-Paste Intake ($O(N)$) & F05 Scheduled Rental Catalog
- **Quick-Paste Facebook/Zalo ([listing_intake.py](../backend/app/listing_intake.py)):** lọc ký tự điều khiển bidi/zero-width, tái sử dụng bộ đọc `rent_evidence` (miễn nhiễm đơn giá điện/nước `k/số`, `k/khối`), `TITLE_AREA`, `TYPE_LABELS` và `vn_places.json`; kiểm tra trích dẫn nguyên văn $O(N)$ và không tự bịa mục thiếu thành `0`.
- **F05 Catalog ([catalog.py](../backend/app/catalog.py), [catalog-panel.tsx](../web/app/catalog-panel.tsx)):** tự thu hoạch tin từ F02 hoàn tất + hỗ trợ đồng bộ định kỳ ở worker; trả bộ lọc `facets` sinh động 100% từ DB và chạy `assess_leads()` trực tiếp theo hồ sơ F01 hiện tại; giao diện Split-Screen thẻ phòng + bản đồ ghim giá Airbnb `JourneyMap` tự căn khung theo vùng lọc.

### 4.3. Thuật toán F04 Decision Support: Scale-Invariant VOI v2 & Minimax Regret
Hoàn toàn xác định (**0 LLM call**), mọi tham số cấu hình qua [settings.py](../backend/app/settings.py):

1. **Dòng tiền bảo thủ (`project_cashflow`):** tính cận dưới tháng, chia đều đầu người, khoảng dư trần và tiền lúc nhận phòng (tháng đầu + cọc). Khoản thiếu luôn giữ `None` (`Chưa rõ`), tuyệt đối không gán bằng `0 ₫`.
2. **Ước lượng khoảng bất định bất biến quy mô (`resolve_uncertainty_bounds`):**
   - Nếu nhóm phòng đã lưu có $\ge 2$ phòng đã biết khoản phí $f$, chuẩn hóa mẫu về tỷ lệ giá thuê mục tiêu:
     $$v_i^{\text{scaled}} = v_i \cdot \frac{\text{rent}_{\text{target}}}{\text{rent}_i}$$
     rồi lấy phân vị thực nghiệm $[p_{10}, p_{90}]$ (`COHORT`).
   - Khi chưa đủ mẫu, lùi về tỷ lệ theo giá thuê và số người ở (`PROPORTIONAL`) từ `Settings`.
3. **Bất định đồng thời & Cắt tỉa Pareto Top 2:** tính cận cao nhất khi gộp đồng thời các khoản thiếu (`combined_high_floor_vnd`, `joint_exceeds_cap`) để phát hiện sớm bẫy vượt trần cộng gộp; đánh dấu ứng viên bị chi phối mạnh bởi $\ge 2$ phòng tốt hơn để không lãng phí câu hỏi.
4. **Minimax Regret & Ưu tiên câu hỏi H3 (`prioritize_questions`):**
   - Với mỗi ứng viên $i$, tính rủi ro hớ tối đa (`max_regret_vnd`) gồm chênh lệch xấu nhất so với đối thủ tốt nhất cộng mức phạt vượt trần nếu có; đề cử lựa chọn **`An toàn nhất (Minimax Regret)`** (`minimax_regret_id`).
   - Mô phỏng giải quyết từng khoản thiếu / tiêu chí `HARD` còn `UNKNOWN` để đo mức tác động (`EXCLUDES_AND_FLIPS_TOP2` > `FLIPS_TOP2` > `EXCLUDES_CANDIDATE` > `CLARIFIES_COST`) và độ giảm rủi ro `regret_reduction_vnd`.

---

## 5. Kết quả Thực nghiệm Đối chứng A/B/C (Giả thuyết H1–H3)

Tái lập 100% không cần khóa API bằng lệnh: `uv run --no-sync python ../tools/ab_benchmark.py` (trong `backend`, mã nguồn [ab_eval.py](../backend/app/ab_eval.py) & [ab_eval_corpus.py](../backend/app/ab_eval_corpus.py)).

### 5.1. Giả thuyết H1 — Trích xuất có trích dẫn gốc & Chống nhầm đơn giá công tơ
- Tập kiểm thử: **5 bài đăng tiếng Việt đa phân khúc** (`1,8tr`–`18tr`, có bẫy điện `3,8k/số`, nước `30k/khối`, thiếu giá thuê).
- `quote_grounding_rate` = **100.0%** · `metered_non_confusion_rate` = **100.0%** · `exact_numeric_extraction_rate` = **100.0%** · `zero_fabrication_rate` = **100.0%**.

### 5.2. Giả thuyết H2 & H3 — Đối chứng A (HomeMatch VOI v2) vs B (Naive) vs C (Static No-VOI)

| Chỉ số đo lường (8 kịch bản chấm mù đa phân khúc 2,5tr–23tr, 1–4 người) | A · HomeMatch Full (VOI v2) | B · Naive Single-Agent (`unknown=0`) | C · Static No-VOI |
| --- | ---: | ---: | ---: |
| Số phòng vượt trần bị gắn nhầm khả thi *(thấp hơn tốt hơn)* | **0** | 10 | 0 |
| Số kịch bản phát hiện sớm rủi ro gộp vượt trần | **7 / 8** | 0 / 8 | 7 / 8 |
| Số câu hỏi TB để chốt đúng Top-2 *(thấp hơn tốt hơn)* | **3.88** *(−24,2% vs C)* | 4.75 | 5.12 |
| Tỷ lệ hỏi trúng câu đổi quyết định ngay lượt #1 | **87.5%** | 0.0% | 25.0% |
| Câu hỏi lãng phí vào phòng bị chi phối Top-2 *(thấp hơn tốt hơn)* | **0** | 4 | 0 |
| Độ chính xác chốt đúng Top-2 khả thi | **100.0%** | 100.0% | 100.0% |

---

## 6. Bảo mật, Hardening & Kết quả Kiểm thử Toàn diện

### 6.1. Cơ chế bảo vệ lớp API, Auth & BFF
- **Xác thực & Đa thiết bị:** `scrypt` + cookie `HttpOnly`/`SameSite=Strict`, đăng ký tài khoản cá nhân mật khẩu $\ge 15$ ký tự + mã khôi phục 1 lần tiêu thụ nguyên tử, thu hồi phiên thiết bị khác (`401`), dọn phiên khách hết hạn ở worker bảo toàn tuyệt đối tài khoản đã đăng ký.
- **Chống tấn công đầu vào & DoS:** CSRF `Origin` check + `X-HomeMatch-Account` (`409`), Next.js BFF chặn path traversal & HTTP redirect, chặn NUL byte (`422`), kiểm tra độ sâu JSON lặp (`MAX_JSON_DEPTH=64` → `422`), trần dung lượng thân request (`256 KB` → `413`), `SlidingWindowRateLimiter` (`429` + `Retry-After`) trên Auth & `POST /v1/catalog/sync`, React Query `networkMode: "always"` tránh treo offline.

### 6.2. Bằng chứng kiểm thử & Benchmark Độ trễ/Tải (`p50`/`p95`)
- **Phân tích tĩnh & Build:** `ruff check`, `ruff format --check` (`158` tệp), `npm run typecheck`, `npm run build`, `alembic check` (`0008_catalog_listings`), `f01_evaluate.py --validate-only --split all` (`111` hội thoại / `169` lượt), `13` tệp `.md` (`0` liên kết hỏng).
- **Backend tự động & PostgreSQL 17:** **1.732 ca** offline + **27/27 ca** trực tiếp trên **PostgreSQL 17 thật** (tái xác minh sau commit refactor `aafbd60` với `0` lỗi).
- **Playwright E2E:** **91 passed, 22 skipped (ca live), 0 failed** trên trọn bộ 31 tệp spec sau refactor `aafbd60`; **5/5 ca** nguồn tin công khai live (`eno.vn`, `Trọ Hà Nội`); **4/4 ca** `live-audit.spec.ts` gồm luồng đầy đủ Graphiti + FalkorDB + Gemini qua giao diện web (ingest → recall ở hội thoại khác → xóa vật lý xác nhận bằng `redis-cli`, `34,9s`).
- **Tích hợp Live Gemini (`gemini-3.1-flash-lite`) & Graphiti:**
  - **Graphiti + FalkorDB + Gemini live (`HOMEMATCH_TEST_GRAPHITI=1`):** **PASS (`18,60s`)** — ingest `14,53s`, truy hồi toàn văn FalkorDB **`11 ms`** (xa dưới trần `800 ms`), xóa đồ thị sạch hoàn toàn. *(Zep Cloud live giữ `BLOCKED` do không cấu hình `ZEP_API_KEY`).*
  - **F01 Holdout Live (`tools/f01_evaluate.py --mode live --split holdout --limit 5`):** **`5/5 PASSED (0 failed)`**, `value_extraction F1 = 1.0`, `strength = 1.0`, `scope = 1.0`, `false_extraction = 0%`, `fallbacks = 0%`, đúng `1` HTTP call/lượt.
  - **Toàn bộ `14/14` ca `pytest -m live`:** **`11/14 PASSED`**, `3/14 FAILED` (do dao động đầu ra / `MODEL_DEADLINE` >10s của Gemini 3.1 Flash-Lite; harness chặn sạch không ghi sai hồ sơ).
- **Benchmark Độ trễ & Tải thực tế (`concurrency 1 / 5 / 10`):**

| Môi trường / Tải | Mẫu (`n`) | `useful_text_ms` (`p50` / `p95`) | `update_finished_ms` (`p50` / `p95`) | `mcp_commit_ms` (`p50` / `p95`) | `queue_delay_ms` (`p50` / `p95`) | Lỗi / Ghi chú |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| **Fixture Harness (`c=1/5/10`, reused+fresh)** | 120 | **370 ms / 1.703 ms** | **389 ms / 1.570 ms** | **76 ms / 332 ms** | **18 ms / 72 ms** | `0` lỗi, `120/120` đúng hồ sơ (đạt toàn bộ SLO nội bộ) |
| **Live Gemini (`c=1`, fresh)** | 4 | **2.910 ms / 5.031 ms** | **2.084 ms / 5.031 ms** | **35 ms / 50 ms** | **22 ms / 30 ms** | `0` lỗi, `0` fallback, 1 HTTP 200/lượt |
| **Live Gemini (`c=1`, reused)** | 8 | **4.587 ms / 9.164 ms** | **3.791 ms / 9.164 ms** | **40 ms / 61 ms** | **16 ms / 77 ms** | `8/8` đúng hồ sơ, `1` fallback (4 lần retry header) |
| **Live Gemini (`c=5` & `c=10` burst)** | 6 + 10 | `3.468 ms` (mẫu 200) | — | — | **41–65 ms / 42–81 ms** | Chạm giới hạn ~15 RPM khóa Gemini (`HTTP 429`); cooldown adapter chặn chủ động ở `c=10` (`0` HTTP 500) |

*(Kết luận đo tải: nút thắt cổ chai ở chế độ live nằm ở độ trễ suy luận mạng Gemini `~2,1–4,6s/lượt` và hạn mức `~15 RPM` của API key, không nằm ở HomeMatch backend/PostgreSQL vì `mcp_commit_ms` chỉ `35–61 ms` và `queue_delay_ms` chỉ `16–81 ms`.)*
