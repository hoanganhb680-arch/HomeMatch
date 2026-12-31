# HomeMatch 2.0 — Architecture & Rollout Specification (Direction C)

> **Trạng thái:** Đã được người dùng phê duyệt ngày 31/12/2026. Mở rộng chính thức từ baseline F01 v1.1 sang kiến trúc đa tác tử chuyên biệt chuẩn 2026, đồng thời giữ nguyên 100% tính xác định của lõi tính toán và khả năng vận hành gọn trên máy phát triển 16 GB RAM.

## 1. Mục tiêu kiến trúc

1. **5 Tác tử chuyên biệt + Least Agency (LangGraph 1.2):**
   - `0. Supervisor & Persona Router` (Read-Only): định tuyến ý định, phối hợp song song bằng `Send` API, tổng hợp câu trả lời tự nhiên.
   - `1. Preference & Elicitation Agent` (`nhi:pref-agent`): 3-Tier Grounding, Structured Soft-Constraints, Inventory-Aware Information Gain Elicitation trên kho F05.
   - `2. Adaptive Research & Geo Agent` (`nhi:research-agent`): Hybrid Search (BM25 + `pgvector` + RRF) + PostGIS `ST_Covers` + `SourceRegistry` chống SSRF + A2A 1.0 Streaming/`INPUT_REQUIRED`.
   - `3. Quarantined Multimodal Intake & Scam Verifier` (`Q-LLM`, **0 write tools**, chuẩn **CaMeL**): Fast-Path $O(N)$ regex + Gemini Flash Multimodal VLM (kèm `bbox`) + khử trùng 2 kênh (`Splink` + `pHash`/`DINOv2`) + kiểm tra giá điện EVN 5 bậc.
   - `4. Decision & Negotiation Advisor` (`nhi:decision-agent`, Read-Only): diễn giải lõi toán học xác định **Component-Based Cost + Empirical Bayes + MCDA/SMAA + Correlated Bundled EVSI** và soạn gói tin Zalo kèm HITL.
   - `5. Guardrail Critic & Policy Auditor`: cổng bảo vệ song song chống Prompt Injection, kiểm chứng chéo 100% số liệu tài chính với đầu ra F04, Circuit Breaker và Kill Switch.

2. **Chuẩn mở & Bảo mật OWASP ASVS 5.0 + Agentic Top 10 (2026):**
   - Auth: `Argon2id` + transparent rehash + weak-password denylist + `security_audit_logs`.
   - Outbound HTTP: chặn SSRF & DNS rebinding (`outbound_http.py`), `follow_redirects=False`.
   - MCP 2026-07-28: OAuth 2.1 + PKCE + RFC 9728/8707 + `ToolAnnotations` + `MCP Resources`.
   - A2A 1.0: `SendStreamingMessage`, `SubscribeToTask`, `INPUT_REQUIRED`, Signed Agent Card.
   - Chống đầu độc bộ nhớ (`ASI06`): gắn `provenance` cho từng tin nhắn, cấm nạp văn bản ngoài (`attached_listing_id` / bài dán) vào Graphiti/Zep.

3. **Ngân sách hạ tầng gọn (16 GB RAM, \$0 phí API mặc định):**
   - `compose.yaml` lõi: PostgreSQL 17 (PostGIS + `pgvector`), `Valkey` (GCRA Rate Limit, Isochrone Cache, AI Gateway Cache), `api`, `worker`, `web`.
   - Overlay tùy chọn: `compose.graphiti.yaml`, `compose.obs.yaml` (Arize Phoenix / Langfuse), `compose.hatchet.yaml`, `compose.searxng.yaml`.

## 2. Lộ trình 4 Giai đoạn (21 Tasks)

| Giai đoạn | Phạm vi chính | Cổng nghiệm thu bắt buộc |
| --- | --- | --- |
| **Giai đoạn 0** *(Tasks 1–6)* | `AGENTS.md` v2.0, Argon2id + Audit Log (`0009`), SSRF Guard, Lock Decomposition + `SKIP LOCKED`, Valkey GCRA/Cache, Fix `✦ Hỏi Miu AI` Injection + KV-Cache Prefix | `0` SSRF pass, `0` indirect injection write, F04 không nghẽn `lock_account`, toàn bộ backend/web tests xanh |
| **Giai đoạn 1** *(Tasks 7–11)* | AI Gateway (4 Gemini keys pool + failover), 5-Agent LangGraph 1.2 + CaMeL + Critic, MCP 2026-07-28 OAuth 2.1 (`0010`), A2A 1.0 Streaming + Signed Card, Memory Provenance (`ASI06`) | `0` đóng băng 429 ở `c=10`, NHI scope isolation 100%, A2A SSE + `INPUT_REQUIRED` PASS |
| **Giai đoạn 2** *(Tasks 12–17)* | F04 Component Cost (EVN 5 bậc) + Empirical Bayes + MCDA/SMAA + Bundled EVSI, Bi-Temporal VN 2-Tier + PostGIS `ST_Covers` + Hybrid Search (`0011`), F03 Multimodal VLM + Splink/pHash (`0012`), F01 3-Tier Grounding & InfoGain | Sai số chi phí `<15%` trên 5 phân khúc VN, SMAA đảo đúng bẫy phòng rẻ xa 38p, `ST_Covers` + Hybrid Search PASS |
| **Giai đoạn 3** *(Tasks 18–21)* | Durable HITL (`interrupt()` + `SKIP LOCKED`), OpenTelemetry GenAI (`compose.obs.yaml`), Benchmark thống kê cỡ mẫu lớn (`n=150–200`, 95% CI + p-value, Red-Team 100 ca), CI PostGIS/pgvector & Regression Gate | `95% CI ≤ ±5%`, Red-Team block `≥ 98%`, toàn bộ regression & E2E xanh 100% |
