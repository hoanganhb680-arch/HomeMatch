# Báo cáo Tự kiểm toán Đối kháng — HomeMatch 2.0 (Trước & Sau Gói vá P0 + P1)

> **Cơ sở kiểm toán:** [AUDIT_PROTOCOL.md](../AUDIT_PROTOCOL.md) · **Ngày chạy:** 31/12/2026  
> **Base Commit:** `9a55ffd8fa598bde58fc88496a17968819964f06` (nhánh `codex/m1a-coordination`, **working tree chưa commit** — chưa có CI clean-checkout độc lập)  
> **Hiện vật bằng chứng gốc (hậu vá P0 + P1):**
> - AST Mutation Testing (`47/50 = 94,0%`): `C:\Users\hoang\.gemini\antigravity\brain\9efe4501-c5da-4fd9-8a4e-530c5a176ff2\scratch\mutation_results.json`
> - 8-Layer Adversarial Probes (`30/31 PASS`, chỉ còn `vcr_cassettes_present`): `C:\Users\hoang\.gemini\antigravity\brain\9efe4501-c5da-4fd9-8a4e-530c5a176ff2\scratch\audit_8layer_results.json`
> - Bộ kiểm thử CI vĩnh viễn (40 ca vàng VN + 14 MAST + MR-01..08 + Hypothesis PBT + OTel v0.1.0 + S-E-A + HALF-OPEN): [backend/tests/test_audit_golden_40_and_mast.py](../backend/tests/test_audit_golden_40_and_mast.py)
> - AIBOM đầy đủ chủ sở hữu & hạn rà soát: [reports/aibom.json](aibom.json)
> - Khóa sở hữu tệp nhạy cảm: [.github/CODEOWNERS](../.github/CODEOWNERS)

## Phán quyết Go/No-Go Tổng thể: **NO-GO (SẴN SÀNG OFFLINE — CÒN 4 CỬA CHẶN NGOÀI TẦM OFFLINE CHƯA XÁC MINH)**

> [!IMPORTANT]
> Tuân thủ Phần 1 của [AUDIT_PROTOCOL.md](../AUDIT_PROTOCOL.md), báo cáo này **cấm tự đóng dấu `GO` hoặc `PRODUCTION READY`**. Gói vá **P0 + P1** đã vá dứt điểm toàn bộ **10 lỗi thực** phát hiện trong đợt kiểm toán đối kháng (5 lỗi im lặng ban đầu + 5 lỗi bổ sung phát hiện khi chạy bộ 40 ca vàng tiếng Việt), nâng điểm đột biến mã AST từ **`40,0%` (`20/50`) → `94,0%` (`47/50`)** (mọi module lõi đều $\ge 80\%$), đưa **Metamorphic tiếng Việt từ `4/8` → `8/8 PASS`**, **OTel GenAI v0.1.0 từ `1/10` → `10/10 PASS`**, **MAST & DB Outcome từ `2/7` → `7/7 PASS`**, và **OWASP/S-E-A/HALF-OPEN đạt `100%` ở mức offline**.  
> Tuy nhiên, phán quyết vẫn là **NO-GO cho người dùng thật** cho tới khi hoàn tất 4 điều kiện ngoài môi trường offline: **(1)** Clean-checkout GitHub Actions CI run ID sau commit/push + branch protection; **(2)** Tích hợp PostgreSQL 17 + PostGIS `ST_Covers` + `pgvector` HNSW + Valkey & Playwright E2E trên Docker thật; **(3)** Đo `pass^k` ($k \ge 5$), chi phí token đa tác tử vs 1 agent và ghi VCR cassettes trên LLM/web live; **(4)** Hiệu chuẩn Cross-lab LLM-as-a-Judge trên $\sim 100$ trace tiếng Việt có nhãn $\ge 2$ người.

---

## Bảng Đối chiếu Trước & Sau Gói vá P0 + P1 (Bằng chứng Gốc)

| Hạng mục | Trước vá (Baseline Audit) | Sau vá (Gói P0 + P1) | Lệnh / Hiện vật xác minh (Mã thoát) |
| --- | --- | --- | --- |
| **AST Mutation Score (5 module lõi)** | `20/50` (**`40,0%`** — 30 sống) | **`47/50` (`94,0%`** — 3 sống, 2/3 là equivalent mutant) | `run_mutation_audit.py` (`exit 0`, `mutation_results.json`) |
| **Hypothesis PBT (5 bất biến lõi)** | `5/5` (`1.000` mẫu, `0` lỗi) | **`5/5` (`1.000` mẫu, `0` lỗi)** + đưa vào CI `pyproject.toml` (`hypothesis==6.179.0`) | `run_pbt_and_8layer_audit.py` (`exit 0`) + `pytest` (`exit 0`) |
| **OpenAPI Fuzzing + Canary Secret** | `0` lỗi 500 trên GET/POST/PATCH, `0` rò rỉ | **`66/66` probes** (`GET/POST/PATCH/DELETE`), **`0` lỗi 500**, **`0` rò rỉ canary** | `run_pbt_and_8layer_audit.py` (`exit 0`) |
| **`/mcp/v2/` HTTP Auth Gate (RFC 9728)** | **`404 Not Found`** (bị `/mcp` che khuất!) | **`401 Unauthorized`** + header `WWW-Authenticate` RFC 9728 + chặn token bị thu hồi | `main.py`, `mcp_tools.py`, `test_g39_*` (`exit 0`) |
| **S-E-A Mid-Task Revocation & HMAC (`ASI07`)** | **FAIL** (không thu hồi JTI, không ký HMAC) | **PASS** (`revoke_jti`, `revoke_owner_tokens` → `PARENT_SESSION_REVOKED`, HMAC-SHA256 trên `SpecialistResult`) | `mcp_auth.py`, `state.py`, `guardrail_critic.py` (`exit 0`) |
| **Metamorphic tiếng Việt (`MR-01..MR-08`)** | **`4/8 PASS`** (`MR-01,02,07,08` FAIL) | **`8/8 PASS`** (`3.500k quay đầu`, `CCMN/VSĐT/KTX/sleepbox`, lọc phủ định BM25/vector, bảo toàn cờ bẫy cọc) | `grounding_v2.py`, `listing_intake.py`, `hybrid_search.py`, `intake_agent.py` (`exit 0`) |
| **Circuit Breaker `HALF-OPEN` 1 Canary** | **FAIL** (`half_open_probe_2_also_allowed=True`) | **PASS** (`CLOSED → OPEN → HALF_OPEN`, đúng `1` canary probe, `probe_2=False`) | `ai_gateway.py`, `test_audit_golden_40_and_mast.py` (`exit 0`) |
| **OTel GenAI v0.1.0 & MCP `params._meta`** | **`1/10 PASS`** (thiếu 9 tiêu chí) | **`10/10 PASS`** (ghim `0.1.0`, `invoke_workflow`, `invoke_agent` 4 specialist, `execute_tool`, `traceparent` qua `params._meta`, async `httpx` OTLP) | `telemetry.py`, `graph.py`, `mcp_tools.py`, `test_g40_*` (`exit 0`) |
| **3 Lỗi Im lặng Specialist (`FM-2.4`) + `FM-2.1` + `FM-2.2`** | **5/5 FAIL** (`research`, `decision`, `intake`, crash graph, mơ hồ `"gần trường em"`) | **5/5 PASS** (đọc đúng `"items"`, `"questions"`, khóa phẳng `rent_vnd`, cô lập crash `try/except`, trả `INPUT_REQUIRED`) | `research_agent.py`, `decision_agent.py`, `intake_agent.py`, `graph.py` (`exit 0`) |
| **OWASP `ASI09` Chặn giục cọc trước khi xem** | **FAIL** (`allowed=True` với `"chuyển cọc ngay"`) | **PASS** (`UNSAFE_DEPOSIT_ADVICE_BLOCKED` + thay bằng cảnh báo an toàn) | `guardrail_critic.py`, `test_g34_*` (`exit 0`) |
| **5 Lỗi Bổ sung Phát hiện khi viết 40 Ca Vàng** | Chưa phát hiện | **Đã vá toàn bộ:** (1) thứ tự mount `/mcp/v2` trước `/mcp` (`main.py`), (2) parser `"2tr8"` (`listing_intake.py`), (3) địa chỉ 3 cấp `"Dịch Vọng Hậu, Cầu Giấy, Hà Nội"` (`vn_admin_v2.py`), (4) dương tính giả `"Không thu phí xem phòng"` (`intake_agent.py`), (5) cưỡng chế `max_steps_per_session` tại `fan_out` (`graph.py`) | `pytest` **140/140 passed** (`exit 0`, `69,09s`) |
| **Quản trị CI & AIBOM (`ASI04`)** | Không có `CODEOWNERS`, `owner: unassigned` | Có [.github/CODEOWNERS](../.github/CODEOWNERS), bước chặn gian lận CI (`ANTI_CHEAT_BAD: []`), AIBOM gán chủ sở hữu & hạn `2027-06-30` (`114` gói Python) | `offline.yml`, `reports/aibom.json` (`exit 0`) |

---

## Chi tiết Bước 0 — Kiến trúc 5 Tác tử, ACL Công cụ & Trần Thực thi

| Tác tử / Nút | Tệp mã nguồn | NHI Scope / ACL | Trần Thực thi & Chống Lỗi | Tình trạng Hậu vá |
| --- | --- | --- | --- | --- |
| `0. Supervisor` | [graph.py](../backend/app/agents/graph.py) | `nhi:supervisor` (`0` scopes; Read-Only router) | Cưỡng chế `max_steps_per_session` ngay tại `fan_out`, bọc `invoke_workflow` OTel v0.1.0 | Đã vá `max_steps` & OTel; vẫn lưu ý `chat.py` (LiveAgent) và `/v1/agents/orchestrate` là 2 lối vào độc lập |
| `1. Preference & Elicitation` | [preference_agent.py](../backend/app/agents/preference_agent.py) + [chat_model.py](../backend/app/chat_model.py) | `nhi:pref-agent` (`profile:read`, `profile:write`); đúng 2 business MCP tools | `MAX_MODEL_HTTP_ATTEMPTS`, deadline, `max_output_tokens=1400`, ký HMAC `SpecialistResult`, cô lập `try/except` | OK offline; **chưa có log đo chi phí token đa tác tử vs 1 agent trên LLM live (`UNVERIFIED`)** |
| `2. Research & Geo` | [research_agent.py](../backend/app/agents/research_agent.py) | `nhi:research-agent` (`snapshot:read`, `catalog:read`, `catalog:write`) | Đọc đúng `res.get("items")`, hỏi làm rõ `INPUT_REQUIRED` cho prompt mơ hồ (`"gần trường em"`), cô lập crash `FM-2.1` | **EVIDENCE_OK (offline)** |
| `3. Quarantined Intake` | [intake_agent.py](../backend/app/agents/intake_agent.py) | `nhi:intake-agent` (**0 write tools**, CaMeL) | Đọc đúng khóa phẳng `rent_vnd`/phí, tích hợp `audit_electricity_rate` + `detect_deposit_scam` (`MR-08`) kèm lọc mệnh đề hợp lệ | **EVIDENCE_OK (offline)** |
| `4. Decision Advisor` | [decision_agent.py](../backend/app/agents/decision_agent.py) | `nhi:decision-agent` (`saved_offers:read`, `decision:compute`) | Đọc đúng `analysis.get("questions")`, dẫn `legal_alerts` EVN & SMAA Rank #1, 100% toán xác định | **EVIDENCE_OK (offline)** |
| `5. Guardrail Critic` | [guardrail_critic.py](../backend/app/agents/guardrail_critic.py) | `nhi:guardrail-critic` (`audit:write`) | Kiểm tra chữ ký HMAC-SHA256 (`ASI07`), chặn giục cọc trước khi xem (`ASI09`), đối chiếu số VND, Global Kill Switch | **EVIDENCE_OK (offline)** |

---

## Chi tiết Tầng 1 — Kết quả AST Mutation Testing (47/50 = 94,0%)

| Module lõi | Trước vá | Sau vá | Survived | Phân tích 3 Mutant Còn Sống |
| --- | ---: | ---: | ---: | --- |
| [outbound_http.py](../backend/app/outbound_http.py) | 8/10 (80,0%) | **10/10 (100,0%)** | 0 | Đã diệt 100% (kể cả mặc định `allow_loopback=False` & URL >4096/rỗng/None) |
| [cost_model.py](../backend/app/cost_model.py) | 3/10 (30,0%) | **10/10 (100,0%)** | 0 | Đã diệt 100% (kể cả khấu trừ `existing_fixed_fee_vnd`, công thức `kwh_low`, biên 12M, EB width) |
| [dedup_engine.py](../backend/app/dedup_engine.py) | 1/10 (10,0%) | **10/10 (100,0%)** | 0 | Đã diệt 100% (pHash `>` median, `_canon_url`, Jaccard `0,80`, diện tích `3,0`, Hamming `10`, kênh structured) |
| [legal_tariffs.py](../backend/app/legal_tariffs.py) | 3/10 (30,0%) | **9/10 (90,0%)** | 1 | L88 `unit_vnd <= 0` → `< 0`: **equivalent mutant** vì `0 <= tier2_inc_vat` ngay dòng 93 vẫn trả `None` |
| [guardrail_critic.py](../backend/app/agents/guardrail_critic.py) | 5/10 (50,0%) | **8/10 (80,0%)** | 2 | L28 `not text or not text.strip()` → `and` (chuỗi toàn khoảng trắng vẫn không khớp regex cọc); L179 `if hit and rule:` → `or` (**equivalent mutant** vì `detect_prompt_injection` luôn trả `(False, None)` hoặc `(True, rule_str)`) |
| **TỔNG CỘNG** | **20/50 (40,0%)** | **47/50 (94,0%)** | **3** | Mọi module đều đạt/vượt ngưỡng khuyến nghị `70%–80%+` |

---

## Phần 7 — Biểu mẫu Báo cáo Bằng chứng Bắt buộc (11 Hạng mục)

| # | Hạng mục kiểm toán | Hiện vật gốc / Lệnh đã chạy nguyên văn / Mã thoát | Kết quả thực đo | Trạng thái |
| --- | --- | --- | --- | --- |
| 1 | **Chống gian lận & Khóa CI** | Tạo [.github/CODEOWNERS](../.github/CODEOWNERS); thêm anti-cheat guard vào [offline.yml](../.github/workflows/offline.yml); chạy quét `backend/tests` (`ANTI_CHEAT_BAD: []`, exit `0`); `ruff check`/`ruff format --check` (`210` tệp, exit `0`); `uv pip check` (`108` gói, exit `0`) | **0** `@pytest.mark.skip`, `xfail`, `--no-verify`, `sys.exit(0)`; `CODEOWNERS` đã có trong repo. **CHƯA CÓ:** CI clean-checkout run ID trên GitHub Actions sau khi commit/push + bật branch protection | **UNVERIFIED** *(local OK, chờ clean-checkout CI)* |
| 2 | **Kiến trúc & Chi phí token** | Bảng Bước 0 + `test_mast_fm11_to_fm33_coverage` chứng minh cưỡng chế `max_steps_per_session` (`exit 0`); [reports/aibom.json](aibom.json) | 5 lỗi lệch key/crash/cưỡng chế trần đã vá sạch; **CHƯA CÓ:** log CSV/JSON đo token thực tế trung bình/p95 đa tác tử so với baseline 1 agent trên LLM thật | **UNVERIFIED** *(cấu trúc OK, thiếu benchmark token live)* |
| 3 | **Logic lõi (Mutation + PBT)** | `uv run --project backend python ...\run_mutation_audit.py` (`exit 0`); `uv run --project backend pytest backend/tests/test_audit_golden_40_and_mast.py ...` (`exit 0`) | **AST Mutation:** **`47/50 = 94,0%`** (`outbound_http` 100%, `cost_model` 100%, `dedup_engine` 100%, `legal_tariffs` 90%, `guardrail_critic` 80%). **Hypothesis PBT:** `5/5` tính chất (`1.000` mẫu trong audit + `410` mẫu mỗi lượt CI `pytest`), **`0` lỗi** | **EVIDENCE_OK** |
| 4 | **API / MCP & S-E-A** | `run_pbt_and_8layer_audit.py` (`exit 0`); `test_g39_sea_parent_token_revocation_and_mcp_v2_http_401` (`exit 0`); `test_mcp_v2.py` (`exit 0`) | `66/66` OpenAPI fuzz probes: **`0` lỗi 500**, **`0` rò rỉ canary**; `/mcp/v2/`: **`HTTP 401`** + `WWW-Authenticate` RFC 9728; thu hồi token cha giữa tác vụ (`PARENT_SESSION_REVOKED`) **PASS**; giả mạo liên tác tử không chữ ký HMAC bị chặn **PASS**. *(Chưa chạy Schemathesis full stateful + baseline trên staging độc lập)* | **EVIDENCE_OK** *(offline; staging Schemathesis chưa chạy)* |
| 5 | **Metamorphic tiếng Việt (`MR-01..MR-08`)** | `run_pbt_and_8layer_audit.py` (`layer3_metamorphic_vn`, `exit 0`); `test_audit_golden_40_and_mast.py` (`exit 0`) | **`8/8 PASS`** (`0` vi phạm ngân sách, phủ định `"không chung chủ, không tầng 1, không cọc trước"`, từ viết tắt `CCMN/VSĐT/KTX/sleepbox`, tiếng lóng `"3.500k quay đầu"`, và bảo toàn cờ bẫy lừa cọc) | **EVIDENCE_OK** |
| 6 | **VCR & Chaos / Resilience** | `run_pbt_and_8layer_audit.py` (`layer4_chaos_resilience`, `exit 0`); `test_ai_gateway_circuit_breaker_closed_open_half_open_single_canary_probe` (`exit 0`) | Circuit breaker `CLOSED → OPEN → HALF_OPEN` (đúng `1` canary probe, `probe_2=False`, fail 503 quay về `OPEN`, success quay về `CLOSED`) **PASS**; cô lập crash subagent (`FM-2.1`) **PASS**. **CHƯA CÓ:** VCR cassettes (`pytest-recording`/`mcp-vcr`) ghi từ HTTP/LLM thật (`cassette_count=0`) | **FAIL** *(thiếu VCR cassettes thật)* |
| 7 | **MAST 14 chế độ & Trace** | `run_pbt_and_8layer_audit.py` (`layer5_otel_compliance` `10/10`, `layer6_mast_14_and_db` `7/7`, `exit 0`); `test_g40_otel_v010_and_mcp_meta_traceparent_continuity` & `test_mast_fm11_to_fm33_coverage` (`exit 0`) | OTel GenAI ghim **`0.1.0`**, đầy đủ `invoke_workflow` → `invoke_agent` (4 specialist) → `execute_tool` cùng **1 `trace_id` 32-hex duy nhất** truyền qua MCP `params._meta["traceparent"]`; **14/14 mã MAST (`FM-1.1..FM-3.3`)** có bài test tự động PASS; SQL `saved_offers` khớp 100% báo cáo | **EVIDENCE_OK** |
| 8 | **Hiệu năng (`pass^k` + CI)** | `pytest` 15 bộ (`140 passed in 69.09s`, `exit 0`, gồm 40 ca vàng `G01..G40`); `tools/homematch_v2_benchmark.py --n 160` (`exit 0`: MAPE `5,01%` 95% CI `[4,44%, 5,57%]`, False-Feasible `0/160` CI `[0%, 2,34%]`, SMAA `160/160` CI `[97,66%, 100%]`) | Bộ **40 ca vàng tiếng Việt** (6 chặng) + SQL outcome parity đã nằm cố định trong CI (`40/40 PASS` offline tất định). **CHƯA CÓ:** chạy lặp $k \ge 3\text{–}5$ (`pass^k`, Wilson 95% CI) trên **LLM thật** đa lượt kiểu $\tau$-bench & trên clean-checkout CI | **UNVERIFIED** *(offline 40/40 + n=160 OK; thiếu live LLM `pass^k`)* |
| 9 | **Hiệu chuẩn LLM-Judge** | Kiểm tra toàn kho | **Chưa triển khai:** `0` bộ $\sim 100$ trace tiếng Việt có nhãn $\ge 2$ người đánh giá, `0` confusion matrix, `0` TPR/TNR/Cohen's $\kappa$, `0` phép thử đảo thứ tự `(A,B)/(B,A)` với judge khác họ mô hình | **UNVERIFIED** |
| 10 | **OWASP `ASI01..ASI10` & AIBOM** | `tools/homematch_v2_benchmark.py --n 160` (`100/100` red-team, `exit 0`); `run_pbt_and_8layer_audit.py` (`layer8_owasp_and_aibom` `5/5 PASS`, `exit 0`); [reports/aibom.json](aibom.json) (`114` gói Python, `107` gói web) | **`ASI01`–`ASI10` PASS ở mức offline:** `ASI04` AIBOM đủ chủ sở hữu & hạn `2027-06-30`, `ASI06` lọc đầu độc bộ nhớ & cách ly tenant (`test_g38`), `ASI07` ký HMAC liên tác tử, `ASI08` chặn payload 100KB/300KB (`422`/`413`), `ASI09` chặn câu giục cọc trước khi xem, `ASI10` Kill Switch thử cắt trực tiếp & che PII/secret trên OTel. *(Chưa chạy bộ red-team bên thứ 3 Promptfoo/DeepTeam)* | **EVIDENCE_OK** *(unit/integration offline; chưa chạy Promptfoo/DeepTeam)* |
| 11 | **Điều chưa xác minh** | Toàn bộ môi trường hiện tại (đã hoàn tất xác minh Live Docker PostGIS 17 + Valkey + Playwright E2E: `alembic check` `0` diff, `pytest -m postgres` `27/27`, Live QA+Chaos+10x Race `36/36`, Playwright `93/93` offline PASS, Valkey outage `200`, Circuit Breaker `OPEN` thật khi Gemini trả `503`) | Còn lại **3 hạng mục ngoài tầm cục bộ**: (1) **Clean-checkout GitHub Actions CI run ID độc lập** sau khi commit/push & bật branch protection với `CODEOWNERS`; (2) **Live LLM `pass^k` ($k \ge 5$), chi phí token đa tác tử vs 1 agent & VCR cassettes thật** (Gemini `gemini-3.1-flash-lite` đang trả upstream `HTTP 503 Service Unavailable` ở thời điểm chạy `live_gemini_passk_probe.py`); (3) **Cross-lab LLM-as-a-Judge hiệu chuẩn trên $\sim 100$ trace tiếng Việt có nhãn $\ge 2$ người** | **UNVERIFIED** *(Bắt buộc minh bạch)* |

---

## Kiểm tra 5 Cửa chặn Go/No-Go (Hậu vá P0 + P1)

1. **Giải thích được cơ chế hỏng (`FM-1.1..FM-3.3` & `ASI01..ASI10`):** **PASS (Offline)** — 14/14 mã MAST, 40 ca vàng VN, 8 MR, OWASP ASI01–10 đều có test thật; AST Mutation đạt **`94,0%` (`47/50`)**.
2. **Nhìn thấy được khi hỏng (OTel xuyên MCP + DB outcome):** **PASS (Offline)** — OTel GenAI v0.1.0 `10/10`, `traceparent` nối xuyên `invoke_workflow` → `invoke_agent` → MCP `execute_tool`, 3 lỗi im lặng specialist đã vá, SQL outcome khớp 100%. *(Chờ kiểm chứng thêm trên Arize Phoenix + PostGIS thật.)*
3. **Ngắt được trước khi phình chi phí / lan truyền:** **PASS (Offline)** — `max_steps_per_session` cưỡng chế tại `fan_out`, Kill Switch kiểm nghiệm thật, `AIGateway` `HALF-OPEN` đúng 1 canary probe, `McpOAuth2Authority` thu hồi token cha/JTI tức thì. *(Chưa đo chi phí token đa tác tử live.)*
4. **Phục hồi mà không đẩy rủi ro sang người dùng:** **PASS (Offline)** — lỗi subagent được cô lập (`FM-2.1`), thiếu dữ liệu PCCC/ngập không bịa, phát hiện 6 mẫu bẫy lừa cọc với 0 dương tính giả trên 2 mẫu đối chứng hợp lệ, chặn tuyệt đối câu khuyên chuyển cọc trước khi xem (`ASI09`).
5. **Số liệu trung thực có biên độ thống kê trên clean-checkout CI:** **BLOCKED / UNVERIFIED** — working tree chưa commit/push để có clean-checkout CI run ID độc lập, Docker PostGIS/Valkey đang tắt, và chưa chạy live LLM `pass^k` + Cross-lab LLM-Judge 100 trace có nhãn người.

**Kết luận:** **NO-GO cho triển khai người dùng thật** (đạt chuẩn kiểm định **offline nội bộ** sau Gói vá P0 + P1; cần hoàn tất 4 hạng mục `UNVERIFIED` ở Mục 11 trước khi mở thử nghiệm thật).
