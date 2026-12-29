# Rà soát Hardcode, Nghiên cứu Kiến trúc Tự nhiên & Kế hoạch Giai đoạn Tiếp theo — HomeMatch

> **Nguyên tắc xuyên suốt của bản kế hoạch mới:** **Không hardcode số ma thuật, không viết nhánh `if/elif` rẽ cứng theo từng nguồn hay từng từ lóng, không nhân bản danh mục giữa backend và frontend.** Mọi hành vi phải suy ra tự nhiên từ **dữ liệu thực tế (data-driven)**, **schema dùng chung (schema-driven)**, **cấu hình tập trung (`Settings`)** và **registry mở rộng được (plugin-driven)**.

---

## 1. Kết quả Rà soát Hardcode trong Codebase Hiện tại

Qua rà soát trực tiếp toàn bộ `backend/app/` và `web/app/`, đây là **6 điểm đang bị hardcode hoặc dễ bị hard cứng** cần khắc phục cùng lúc khi xây tính năng mới:

| # | Vị trí hiện tại | Vấn đề Hardcode phát hiện | Cách chuyển sang thiết kế Tự nhiên |
| --- | --- | --- | --- |
| **1** | [decision_support.py](file:///d:/homematch/backend/app/decision_support.py#L29-L33) | `_DEFAULT_BOUNDS_VND` đóng cứng `(250_000, 900_000)` cho điện nước và `(80_000, 200_000)` cho gửi xe — sai lệch giữa phòng trọ 2,5 triệu và căn hộ 15 triệu | **Ước lượng cận theo dữ liệu thực (Empirical Quantile / Cohort Borrowing):** ưu tiên lấy phân vị `[p10, p90]` từ chính các phòng có dữ liệu trong cùng đợt tìm/catalog; khi chưa đủ mẫu thì tính tỷ lệ co giãn theo `rent_vnd` + `occupants` thông qua policy cấu hình được (không đóng cứng VND chết) |
| **2** | [research_scheduler.py](file:///d:/homematch/backend/app/research_scheduler.py#L509-L561), [research_intelligence.py](file:///d:/homematch/backend/app/research_intelligence.py#L640) | `seed_sources()` rẽ nhánh `if` cứng cho từng tên nguồn (`Trọ Hà Nội`, `hausto`, `helprent`, `cantho_land`, `eno`, `GiayToNha`); `research_intelligence` so sánh cứng chuỗi `row.source == "Trọ Hà Nội"` | **Plugin Adapter Registry (`SourceAdapter` Protocol):** mỗi nguồn tự khai báo năng lực (`supports_region`, `supports_catalog`, `requires_env`), scheduler & catalog sync chỉ duyệt qua `SourceRegistry` — thêm nguồn mới không sửa 1 dòng logic lõi |
| **3** | [settings.py](file:///d:/homematch/backend/app/settings.py), [chat.py](file:///d:/homematch/backend/app/chat.py#L43-L46), [saved_offers.py](file:///d:/homematch/backend/app/saved_offers.py#L44), [research_runtime.py](file:///d:/homematch/backend/app/research_runtime.py#L14) | Các tham số vận hành (`DEADLINE_SECONDS`, `REPORT_TTL`, `LIMITS`, `MAX_SAVED_PER_SEARCH`, `_MAX_ANSWER_HISTORY`) nằm rải rác dạng hằng số toàn cục | Gom vào **Policy / `Settings`** có giá trị mặc định an toàn theo đặc tả, nhưng override được qua cấu hình khi chạy benchmark A/B hoặc triển khai thực tế |
| **4** | [saved-offers.tsx](file:///d:/homematch/web/app/saved-offers.tsx#L11-L22), [decision-workbench.tsx](file:///d:/homematch/web/app/decision-workbench.tsx#L10-L29), [manual-assessment.tsx](file:///d:/homematch/web/app/manual-assessment.tsx#L10-L35), [preference-model.ts](file:///d:/homematch/web/app/preference-model.ts#L3-L23) | Các bảng nhãn (`matchGroupLabels`, `groupLabels`, `optionLabels`, `sourceLabels`) bị nhân bản ở nhiều component khác nhau | Hợp nhất vào **1 nguồn metadata frontend** (`domain-labels.ts`) và đọc trực tiếp nhãn/đơn vị/biên (`label`, `unit`, `minimum`, `maximum`, `options`) từ API `/v1/preferences/catalog` |
| **5** | Bản thảo UI cũ cho F04 | Đề xuất hardcode quick-chips (`150k, 250k, 350k, 500k`) và bước nhảy slider cứng `100k` | **Scale-Adaptive UI:** bước nhảy slider, trục chi phí (`scaleMax`) và gợi ý nhập nhanh đều tự tính từ `probe_bounds_vnd`, `budget_cap_vnd` và phân bố giá thực tế của các phòng đang có |
| **6** | Bản thảo Quick-Paste cũ cho F03 | Dễ rơi vào bẫy viết hàng chục regex từ lóng cứng (`"ko chung chủ"`, `"free xe"`, `"ngõ ..."`) | **Schema-Driven Grounded Extraction:** dùng chính `FIELD_POLICIES` làm schema duy nhất + tái sử dụng `rent_evidence.read_prices` / `TITLE_AREA` (xác định) kết hợp LLM structured output (khi `live`), mọi trường đều phải qua `contains_quote` |

---

## 2. Hiện trạng Môi trường & Dọn dẹp Cục bộ (Đã xác minh sạch)

- **Toolchain & Code:** `uv pip check` (103 gói OK), `ruff check` & `ruff format --check` (145 tệp sạch), `npm run typecheck` (exit 0), `tools/f01_evaluate.py --validate-only --split all` (111 hội thoại / 169 lượt OK).
- **Cấu hình `.env`:** Đã có đủ khóa Gemini (chính + 3 dự phòng) và Graphiti; không sửa `.env`, không chạm dữ liệu stack chính `homematch`.
- **Dọn rác đã làm:** Đã xóa stack QA tạm mồ côi `hm-functional-qa` (5 containers + network + volume) và xóa sạch cache tạm (`__pycache__`, `.pytest_cache`, `.ruff_cache`, `test-results`, `tsconfig.tsbuildinfo`).

---

## 3. Nghiên cứu Thiết kế Tự nhiên: Thuật toán, Kiến trúc & UI/UX

### 3.1. Thuật toán F04 VOI v2 — Data-Driven, Không Đóng Cứng Hằng Số

Thay vì dùng 2 khoảng số cứng trong code, động cơ ra quyết định (`decision_support.py`) áp dụng mô hình **3 tầng suy luận tự nhiên** (100% deterministic, 0 LLM call, giữ nguyên tính đơn điệu & bất biến hoán vị):

1. **Ước lượng khoảng bất định từ dữ liệu thực (`resolve_uncertainty_bounds`):**
   - **Mức ưu tiên 1 (User Scenario Overrides / Policy):** Nếu kịch bản hoặc cấu hình truyền cận thăm dò tường minh, tôn trọng ngay.
   - **Mức ưu tiên 2 (Empirical Cohort Quantiles — Empirical Bayes nhẹ):** Khi trong cùng đợt tìm (hoặc danh mục phòng cùng khu vực/phân khúc) có ≥ 2 phòng đã biết khoản phí `f` (từ tin đăng hoặc phản hồi chủ nhà), tính trực tiếp khoảng phân vị `[Q_low, Q_high]` từ dữ liệu thực đó (có mở rộng biên nhẹ để không cắt cụt đuôi phân phối).
   - **Mức ưu tiên 3 (Scale-Proportional Prior theo `rent_vnd` & `occupants`):** Khi hoàn toàn chưa có mẫu quan sát nào, tính khoảng thăm dò tương đối theo quy mô tiền thuê (`rent_vnd`) và số người ở (`occupants`) dựa trên bộ tham số cấu hình (`UncertaintyPolicy`), tự động thích ứng cho cả phòng 2 triệu lẫn căn hộ 20 triệu.
2. **Đánh giá Rủi ro Cộng gộp (`Joint Over-Cap Sensitivity`):**
   - Với mỗi phòng, tính tự động `optimistic_floor` (cận dưới hiện tại), `combined_low_floor` (cộng cận thấp tất cả khoản thiếu) và `combined_high_floor` (cộng cận cao tất cả khoản thiếu).
   - Nhờ vậy phát hiện được các phòng mà **từng khoản phí nhỏ đứng riêng chưa vượt trần, nhưng cộng gộp lại chắc chắn vượt trần** — hiển thị trung thực trên thanh chi phí mà không cần luật `if` chắp vá.
3. **Loại bỏ Câu hỏi Thừa bằng Tính Áp đảo (`Dominated Pruning` — Minimax Regret):**
   - Nếu tồn tại một ứng viên `A` (đạt hết tiêu chí `HARD`) có `combined_high_floor(A) <= optimistic_floor(B)` và `A` ở hạng cao hơn `B` trong mọi kịch bản hợp lệ, thì `B` bị **áp đảo tuyệt đối** bởi `A`.
   - Câu hỏi của ứng viên bị áp đảo được tự động hạ ưu tiên (không hỏi lan man), còn câu hỏi trên nhóm **Pareto / Top-K cạnh tranh** được xếp theo thứ tự tự nhiên:
     `(loại vi phạm HARD & đảo Top 2) > (đảo Top 2) > (loại khỏi danh sách) > (mức giảm khoảng bất định chuẩn hóa theo ngân sách)`.

### 3.2. Nhập Tin Ngoài Tự Nhiên (`listing_intake.py` — Không Hardcode Từ Lóng)

Để giải quyết bài toán người dùng dán bài đăng Facebook / Zalo / Chợ Tốt vào F03:
- **Kiến trúc Schema-Driven 2 lớp dùng chung 1 nguồn chân lý:**
  - **Lớp 1 (Xác định — tái sử dụng parser đã kiểm chứng, 0 code lặp):** Dùng trực tiếp `rent_evidence.read_prices()` (tự loại bỏ đơn giá `k/kwh`, `k/m3` không nhầm với tiền thuê), `listing_evidence.TITLE_AREA` (diện tích `m²`), và `publisher_locality` (tách địa danh) để trích các dữ kiện số chắc chắn kèm đoạn trích nguyên văn.
  - **Lớp 2 (LLM Structured Output khi `MODEL_MODE=live`):** Truyền trực tiếp Pydantic Schema sinh từ **`FIELD_POLICIES`** (không viết danh sách trường thứ hai!). LLM trả về các `GroundedField(value, quote)` cho các trường ngữ nghĩa (tiêu đề gọn, địa chỉ, loại nhà, phí phòng/người/cọc nếu câu phức tạp).
  - **Cổng kiểm chứng chung:** Mọi trường từ cả 2 lớp đều bắt buộc vượt qua `contains_quote(source_text, quote)` trước khi trả về form xem trước. Người dùng thấy ngay câu trích gốc cạnh từng ô dữ liệu và chỉ cần bấm **Lưu vào kho phòng**.

### 3.3. Kiến trúc Adapter Registry & Kho Phòng Có Sẵn Quét Định Kỳ (`F05 Catalog`)

```mermaid
flowchart LR
    Reg["SourceRegistry (Plugin Adapters)"] --> F02["F02 Live Verification Search"]
    Reg --> Sync["F05 Scheduled Ingestion Worker"]
    Sync --> Norm["Lead Normalization + Unit Fingerprint"]
    Norm --> PG[("PostgreSQL: catalog_listings")]
    PG --> API["GET /v1/catalog/listings?search_id=..."]
    API --> Match["assess_leads() theo hồ sơ F01 hiện tại"]
    Match --> UI["Split-Screen Map + Cards UI"]
    UI -->|"1-click Lưu"| F03["F03 SavedOffers → F04 DecisionWorkbench"]
```

- **Tái cấu trúc không hardcode:** Tạo giao thức `SourceAdapter` và `SourceRegistry` để mọi adapter hiện có (`eno`, `hausto`, `trohanoi`, `helprent`, `giaytonha`, `cantholand`) tự đăng ký năng lực vùng miền & chế độ đọc. `research_scheduler` và `catalog_sync` dùng chung một registry duy nhất.
- **Khử trùng & Vòng đời tự nhiên:** Dùng `unit_fingerprint` chuẩn hóa và `expires_at` (cấu hình trong `Settings`), hiển thị rõ nguồn + thời điểm quan sát `observed_at`, không bao giờ giả mạo trạng thái "còn phòng chắc chắn".

### 3.4. Thiết kế UI/UX: Đặc biệt nhất, Dễ dùng nhất, Thẩm mỹ nhất (100% Data-Driven & Responsive)

Giữ trọn DNA thị giác **"Twilight Iris / Studio Calm"** (`studio.css`, font `Be Vietnam Pro`, Light + Night mode), nâng cấp tập trung vào **4 trải nghiệm đắt giá nhất**:

1. **Visual Cost-Stack Bar & Headroom Gauge (F04):**
   - Mỗi phòng hiển thị thanh chi phí xếp chồng theo tỷ lệ phần trăm thực (`calc(...)` thuần CSS, mượt 60fps, không cần thư viện chart cồng kềnh):
     - *Tím đậm:* Tiền thuê cơ bản · *Xanh ngọc:* Phí cố định đã biết · *Cam ấm:* Phí đã xác nhận · ***Vùng gạch chéo mờ (Hatched Pattern):* Khoản phí chưa rõ** (làm sống động nguyên tắc *"không giả định 0 ₫"*) · *Vạch đứt đỏ:* Trần ngân sách.
   - Trục `scaleMax` tự co giãn theo `max(budget_cap_vnd, max(combined_high_floor)) * 1.1` — phòng 2 triệu hay 25 triệu đều cân đối đẹp mắt.
   - Toàn bộ chữ số dùng `font-variant-numeric: tabular-nums` căn thẳng hàng.
2. **Tactile "What-If" Simulation Bar (F04):**
   - **Pills chọn nhanh số người** (tự nổi bật giá trị hồ sơ gốc) + **Slider kéo trần ngân sách** có `min`, `max`, `step` **tự tính theo thang giá của các phòng hiện có** (debounce `120ms`, đồng bộ 2 chiều với input số) + **Switch gạt `Tổng cả phí ↔ Riêng tiền thuê`** + huy hiệu *"Đang mô phỏng · Không đổi hồ sơ F01"*.
3. **H3 Mission Cards & Backend-Driven Quick Answers (F04):**
   - Mỗi câu hỏi ưu tiên là một thẻ hành động gọn gàng: badge tác động màu ngữ nghĩa, câu giải thích ngắn có tô đậm số liệu, nút **Chép câu nhắn hỏi chủ nhà** (tự ghép gọn các mục thiếu của phòng đó), và form **Ghi phản hồi** có **gợi ý chọn nhanh sinh động từ chính `[0, low, mid, high]` của `probe_bounds_vnd`** (không hardcode mảng số!).
   - Khi thứ hạng đổi → hiện banner giải thích mượt kèm nút **`↩ Hoàn tác`** ngay tại chỗ.
4. **Quick-Paste 1 Ô + Floating Compare Dock (F03) & Split-Screen Catalog (F05):**
   - F03: Mở `＋ Thêm tin ngoài` vào ngay ô dán bài đăng Facebook/Zalo 1 bước (tự điền kèm trích dẫn gốc), và khi tick ≥ 2 phòng hiện **Floating Compare Dock** dính đáy màn hình để mở bảng so sánh diff tức thì.
   - F05: **Split-Screen MapLibre + Lưới thẻ phòng** đồng bộ hover 2 chiều (hover thẻ → pin bản đồ nảy sáng), thanh filter chips 1 dòng sinh từ catalog backend, mobile `390px` tự chuyển sang toggle `Bản đồ / Danh sách` gọn gàng.

---

## 4. Kế hoạch Triển khai Chi tiết (Theo Lát cắt Độc lập — Zero Hardcode)

| Giai đoạn | Lát cắt | Phạm vi kỹ thuật | Kiểm chứng bắt buộc |
| --- | --- | --- | --- |
| **P0 · Lõi F04 Thông minh & UI Đột phá** *(Ưu tiên 1)* | **Slice 0.1 · Centralize Runtime Policies & Frontend Metadata** | Đưa các ngưỡng vận hành còn rải rác vào `Settings`/Policy dataclass (giữ nguyên mặc định cũ); hợp nhất nhãn dùng chung frontend về `web/app/domain-labels.ts` | Toàn bộ unit test cũ + `ruff` + `tsc` xanh 100% |
| | **Slice 0.2 · F04 Data-Driven VOI v2** | Cận bất định lấy từ empirical cohort quantiles + scale-proportional fallback; thêm `combined_low_floor`/`combined_high_floor`, `Dominated Pruning`, `voi_score` (trả `bounds_source`: `COHORT` / `PROPORTIONAL` / `SCENARIO` minh bạch ra API) | Property tests (hoán vị, đơn điệu, cô lập, tỷ lệ giá 2tr vs 20tr) + `test_f04_decision.py` & `test_adversarial_f03_f04.py` |
| | **Slice 0.3 · F04 Visual Decision Workbench UI** | Cost-Stack Bar + Hatched Uncertain Zone + Headroom Gauge + Scale-Adaptive What-If Slider/Pills + H3 Mission Cards (quick answers sinh từ `probe_bounds_vnd`) + Light/Night mode | `tsc`, `next build`, Playwright E2E desktop + `390px` mobile + chaos tests (`503`/`500`) |
| | **Slice 0.4 · F03 Schema-Driven Quick-Paste Intake & Floating Compare Dock** | `backend/app/listing_intake.py` + `POST /v1/saved-offers:parse-text` (dùng `FIELD_POLICIES` + `rent_evidence` + `contains_quote`) + UI 1 ô dán tin Facebook/Zalo có trích dẫn + Floating Compare Dock | Unit tests đa dạng bài đăng tiếng Việt + adversarial inputs (NUL, XSS, không giá) + Playwright E2E |
| **P1 · Plugin Registry & Kho Phòng Có Sẵn (F05)** *(Ưu tiên 2)* | **Slice 1.1 · `SourceAdapter` Registry Refactor** | Trích giao thức `SourceAdapter` + `SourceRegistry` thay thế nhánh `if` cứng trong `research_scheduler.py` / `research_actions.py` (bảo toàn 100% hành vi F02 hiện tại) | Toàn bộ test F02 offline + `research.spec.ts` & `discovery.spec.ts` xanh |
| | **Slice 1.2 · F05 Scheduled Catalog Backend (`0008`)** | Migration `0008_catalog_listings.py`, `catalog_sync.py` (duyệt qua `SourceRegistry`, khử trùng `unit_fingerprint`, TTL từ `Settings`), `GET /v1/catalog/listings` (lọc + đối chiếu `assess_leads` theo `search_id`), lưu 1 click sang F03 | Alembic `upgrade head` + `alembic check` + PostgreSQL 17 tests (trùng lặp, TTL, isolation) |
| | **Slice 1.3 · F05 Split-Screen Map + Cards UI** | `web/app/catalog-panel.tsx` (MapLibre + Cards đồng bộ hover 2 chiều, filter chips metadata-driven, mobile toggle Map/List) nối vào sidebar & màn chào | Playwright E2E desktop + `390px` mobile + lưu từ Catalog sang F03/F04 |
| **P2 · Đối chứng Học thuật & Hardening** *(Ưu tiên 3)* | **Slice 2.1 · Khung Thực nghiệm Đối chứng A/B/C (H1–H3)** | `tools/ab_benchmark.py` chạy HomeMatch (A) vs Single-Agent Baseline (B) vs Static/No-VOI Baseline (C) trên tập chấm mù, xuất bảng số liệu báo cáo | Chạy tái lập được, xuất báo cáo Markdown/JSON vào `reports/` |
| | **Slice 2.2 · Dọn phiên khách & Rate-limit Công cộng** | Worker cleanup phiên/tài khoản khách hết hạn (TTL từ `Settings`) + rate-limit cấu hình được cho `/v1/auth/guest` & `/v1/auth/login` | Unit + PostgreSQL 17 test bảo toàn tài khoản đã đăng ký |

---

## 5. Thứ tự Đề xuất Thực thi

- **Bắt đầu ngay từ P0 (`Slice 0.1 → 0.2 → 0.3 → 0.4`):** Sạch hardcode từ gốc, nâng thuật toán VOI v2 dựa trên dữ liệu thực, biến màn **F03 + F04** thành giao diện thẩm mỹ & trực quan nổi bật nhất của app, và giải quyết ngay nỗi đau dán bài đăng Facebook/Zalo 1 bước.
- Sau khi P0 chạy mượt & qua toàn bộ test PostgreSQL 17 + Playwright E2E, chuyển sang **P1** (Adapter Registry + Kho phòng có sẵn Split-Screen Map/Cards) rồi **P2** (Đối chứng A/B/C cho luận văn + Hardening).
