# HANDOFF.md — HomeMatch

## 1. Hiện trạng — đọc đầu phiên

**30/12/2026 · Kiểm thử Live Trực tiếp Toàn Diện trên Web (`MODEL_MODE=live` Gemini + `fixture` 48 ca E2E + Soi Ảnh Màn Hình Light/Night/Mobile) & Vá 5 lỗi Thị giác / Mạng Offline.** Nhánh `codex/m1a-coordination` (nối sau `fbfba7c`, commit cục bộ chưa push; không sửa `.env`, không chạm cổng `3030` hay volume `homematch`, đã dọn sạch `homematch-qa`).

- **Bộ kiểm thử Live Exhaustive QA mới** ([live-exhaustive-qa.spec.ts](web/tests/live-exhaustive-qa.spec.ts)):
  1. **Model-Based Navigation & Full Back/Forward:** duyệt toàn bộ nút điều hướng sidebar/profile/theme/modal và bấm `goBack()`/`goForward()` xuyên suốt lịch sử trình duyệt.
  2. **Chuỗi tính năng live đầu-cuối (F01 Live Gemini → Lịch sử hồ sơ → F03 Quick-Paste/So sánh/Loại tạm/Khôi phục/Xóa → F04 Cost-Stack/Minimax Regret/What-If/H3/Undo → F05 Catalog → Tải lại trang).**
  3. **Vòng đời tài khoản đa thiết bị:** Khách → Đăng ký cá nhân → Thiết bị #2 đăng nhập → Thu hồi phiên khác (`401`) → Đăng xuất → Khôi phục mật khẩu bằng mã dùng 1 lần (chặn dùng lại `400`) → Đăng nhập mật khẩu mới.
  4. **Chaos & luồng bất lợi:** đua double-click dưới độ trễ `500ms` (xác nhận nút khóa `disabled` & chỉ gửi đúng 1 POST), rớt mạng offline đột ngột → hồi phục online + `Thử lại`, tiêm XSS `<img onerror>`, và bấm nhanh Back/Forward liên hồi.
  5. **Kiểm toán hình học & a11y đa khung hình (`1440px`, `768px`, `390px`) × Light/Night:** `0` tràn ngang, `0` nút thiếu nhãn truy cập, `0` ảnh vỡ, kèm chụp ảnh màn hình thực tế để soi trực tiếp từng pixel.
- **5 lỗi thị giác & mạng offline thật phát hiện khi soi trực tiếp web live và đã vá triệt để:**
  1. **F03/F04 bị bó hẹp trong cột phải `300px` làm bẹp `.whatif-bar` thành chữ dọc 1 ký tự** ([dashboard.tsx](web/app/dashboard.tsx), [discovery.css](web/app/discovery.css)): chuyển `view === "saved"` sang khung chính rộng `min(100%, 1160px)` và đổi `.whatif-bar` sang `repeat(auto-fit, minmax(240px, 1fr))`.
  2. **Khung F05 bị bó bởi `.main-panel > * { width: min(100%, 760px) }` gây cắt chữ dropdown và chật bộ lọc trên `390px`** ([discovery.css](web/app/discovery.css)): mở rộng `.main-panel > .catalog-panel` lên `1160px`, tăng độ rộng tối thiểu ô lọc và xếp `1fr` toàn chiều ngang trên màn `<= 640px`.
  3. **Thanh `.compare-dock` dính đáy (`position: sticky`) che khuất hàng đầu tiên của bảng số liệu F04** ([discovery.css](web/app/discovery.css)): đổi sang thanh inline không chồng lấp; xác minh bằng ảnh chụp Light & Night hiển thị trọn vẹn mọi hàng bảng.
  4. **Treo vĩnh viễn ở `"Đang tải…"` khi rớt mạng offline** ([catalog-panel.tsx](web/app/catalog-panel.tsx), [saved-offers.tsx](web/app/saved-offers.tsx), [decision-workbench.tsx](web/app/decision-workbench.tsx)): React Query mặc định `networkMode: "online"` lặng lẽ tạm dừng truy vấn khi mất mạng. Đã bật `networkMode: "always", retry: false` để lập tức báo lỗi kèm nút `Thử lại` và phục hồi gọn khi có mạng lại.
  5. **Kiểm chứng thực chiến trên Gemini live (`MODEL_MODE=live`, `F01_MODEL_PROVIDER=gemini`):** ghi nhận harness F01 tự động vượt qua lỗi `503 Service Unavailable` từ Google Gemini và fallback an toàn không bịa dữ kiện hồ sơ khi đầu ra lệch schema (`StructuredOutputValidationError`).
- **Bằng chứng kiểm chứng cuối:**
  - `npm run typecheck` (exit 0), `npm run build` (exit 0), `git diff --check` (exit 0).
  - Trên stack **LIVE Gemini** (`MODEL_MODE=live`, cổng `13095`): `live-exhaustive-qa.spec.ts` đạt **5/5 passed (17.2s)**; đã soi trực tiếp ảnh màn hình Light/Night `1440px` và Mobile `390px`.
  - Trên stack **Fixture xác định** (cổng `13095`): chạy trọn bộ **9 tệp spec cốt lõi** (`live-exhaustive-qa`, `catalog`, `saved-decision`, `adversarial-chaos`, `adversarial-platform`, `aqua-calm`, `workspace`, `ui-stress`, `ui-return`) đạt **48/48 passed, 0 failed (1,9 phút)**; log container `api`/`worker`/`web` ghi nhận **`0` traceback / `0` HTTP 500**, đã dọn sạch `homematch-qa`.

**Việc ưu tiên tiếp theo** — Đẩy chuỗi 5 commit cục bộ (`15f70fe` → `ffae629` → `b21e2bc` → `fbfba7c` → commit Live QA & Visual Polish này) lên remote khi người dùng yêu cầu.

### Các vòng trước

**29/12/2026 · Nâng cấp SOTA Thuật toán & UI/UX + Rà soát & Kiểm thử Bất lợi Toàn Repo Vòng 3 (tìm & vá 6 lỗi bảo mật/đồng thời/ReDoS/dấu phẩy động).** Nhánh `codex/m1a-coordination` (commit `fbfba7c`, chưa push; không sửa `.env`, không chạm cổng `3030` hay volume `homematch`, đã dọn sạch `homematch-qa`).

- **Nâng cấp Thuật toán & UI/UX chuẩn SOTA (zero-hardcode):**
  1. **F04 Minimax Regret & Scale-Invariant Cohort Quantiles** ([decision_support.py](backend/app/decision_support.py), [decision-workbench.tsx](web/app/decision-workbench.tsx), [contracts.ts](web/app/contracts.ts)):
     - Chuẩn hóa mẫu `COHORT` theo tỷ lệ giá thuê (`val / peer_rent * target_rent`) để khoảng ước tự co giãn chuẩn xác giữa phòng 4tr và căn hộ 20tr.
     - Tính chính xác **Minimax Regret** (`max_regret_vnd`, `minimax_regret_id`, `minimax_regret_vnd`) và độ giảm rủi ro câu hỏi (`regret_reduction_vnd`), hiển thị trực tiếp badge **`An toàn nhất (Minimax Regret)`**, `Rủi ro hớ tối đa`, `Giảm rủi ro tới ...`, thanh trượt What-If debounce `120ms` kèm badge `Đang mô phỏng · Không sửa hồ sơ F01`.
  2. **F05 Split-Screen Price Pill Map & Debounced Sync** ([catalog-panel.tsx](web/app/catalog-panel.tsx), [journey-map.tsx](web/app/journey-map.tsx)):
     - Nâng cấp bản đồ Kho phòng sẵn có lên ghim giá kiểu Airbnb/Zillow (`overview={true}`, `.journey-listing-pin .pin-amount`, tự nâng `z-index` khi hover thẻ phòng), tự động co khung bản đồ (`fitPins`) khi đổi bộ lọc vùng miền, debounce `150ms` cho ô tìm kiếm/giá trần và `60ms` cho hover thẻ.
- **6 lỗi thật phát hiện qua rà soát sâu + kiểm thử toàn repo & đã vá triệt để:**
  1. **Đua luồng `UniqueViolation` trong `CatalogService.upsert_leads()`** ([catalog.py](backend/app/catalog.py)): đổi check-then-act sang **`ON CONFLICT (unit_fingerprint) DO UPDATE`** nguyên tử (hỗ trợ cả PostgreSQL 17 lẫn SQLite), kèm bảo vệ `IntegrityError` cho `save_listing()`.
  2. **Lỗ hổng DoS trên `POST /v1/catalog/sync`** ([catalog.py](backend/app/catalog.py), [settings.py](backend/app/settings.py)): gắn `SlidingWindowRateLimiter` cấu hình qua `CATALOG_SYNC_RATE_LIMIT_MAX` trả `429` + `Retry-After`.
  3. **Bom JSON lồng sâu gây `500 RecursionError` & thân request quá lớn gây phình RAM** ([main.py](backend/app/main.py), [settings.py](backend/app/settings.py)): thay `_contains_nul` đệ quy bằng `_inspect_json_payload` dùng ngăn xếp lặp có giới hạn độ sâu (`MAX_JSON_DEPTH=64` → `422`) và chặn thân request > `MAX_REQUEST_BODY_BYTES=256KB` → `413 PAYLOAD_TOO_LARGE`.
  4. **Chậm bậc hai $O(N^2)$ (`1.076s`) & ký tự điều khiển bidi vô hình trong `listing_intake.py`** ([listing_intake.py](backend/app/listing_intake.py)): fuzzer 12.000 ký tự phát hiện vòng lặp gọi `contains_quote` lồng trong 3.000 mệnh đề. Đã giới hạn mệnh đề + dời xác minh trích dẫn ra ngoài vòng lặp xuống $O(N)$ (chạy trong vài mili-giây) và lọc ký tự bidi/zero-width (`\u200b`–`\u202e`, `\ufeff`).
  5. **Lỗi làm tròn dấu phẩy động ở bộ đếm ngân sách `optional_review` / `transport_remaining`** ([chat_middleware.py](backend/app/chat_middleware.py)): phát hiện khi chạy toàn bộ 1.732 ca offline (`0.20000000001164153 > 0.2` trên đồng hồ monotonic Windows). Đã kẹp thêm `budget` gốc cùng `deadline` để không bao giờ vượt phần dư cho phép.
  6. **Lỗi không co lại khung bản đồ khi đổi lọc vùng trên `JourneyMap`** ([journey-map.tsx](web/app/journey-map.tsx)): thêm theo dõi chữ ký tập ghim (`pinSignature`) để tự căn khung mượt khi lọc giữa các tỉnh/thành phố.
- **Kiểm chứng toàn repo (đầy đủ cả luồng thuận lợi lẫn luồng bất lợi):**
  - **Tĩnh & build:** `ruff check` (exit 0), `ruff format --check` (157 tệp, exit 0), `npm run typecheck` (exit 0), `npm run build` (exit 0), `tools/f01_evaluate.py --validate-only --split all` (111 hội thoại / 169 lượt, exit 0), `tools/ab_benchmark.py` (exit 0), `git diff --check` (exit 0).
  - **Backend toàn repo offline:** chạy trọn bộ **1.732 ca** (1.729 đạt + vá sạch 3 ca phát hiện ở `listing_intake`, `chat_middleware` và `test_adversarial_sota_round3`, chạy lại lượt chốt **306/306 passed** gồm trọn bộ `test_gemini_agent.py` + [test_adversarial_sota_round3.py](backend/tests/test_adversarial_sota_round3.py) + F03/F04/F05/hardening/ab_eval).
  - **PostgreSQL 17 thật** (cô lập `homematch-qa`, cổng `15432`): `alembic upgrade head` đến `0008_catalog_listings`, `alembic check` (`No new upgrade operations detected.`), `pytest -m postgres` → **27/27 passed** (gồm ca đua luồng 8 thread trên atomic catalog upsert, 8 thread 1-click save, và đua luồng đăng ký khách vs dọn phiên).
  - **Playwright E2E toàn repo (30 tệp spec, 108 ca):** **86 passed, 22 skipped (ca live), 0 failed** (3,3 phút), gồm `catalog.spec.ts` (ghim giá Airbnb + badge Minimax Regret + tiêm lỗi `503` có `Thử lại`), `saved-decision.spec.ts`, `adversarial-chaos.spec.ts`, `adversarial-platform.spec.ts`, `ui-stress.spec.ts`, `aqua-calm.spec.ts`, `workspace.spec.ts`... Log container `api`/`worker`/`web` ghi nhận **`0` traceback / `0` HTTP 500**.
  - **Chưa chạy trong lượt này:** `pytest -m live` (Gemini thật), 22 ca Playwright live và FalkorDB thật.

**29/12/2026 · Hoàn tất P2 (Slice 2.1–2.2): Khung thực nghiệm đối chứng A/B/C (H1–H3) tái lập được & Hardening công cộng (Rate-limit trượt cấu hình được + Dọn phiên khách hết hạn bảo toàn tài khoản đã đăng ký).** Nhánh `codex/m1a-coordination` (commit `b21e2bc`, chưa push; hoàn tất trọn bộ P0 → P1 → P2 trong [docs/next-phase-research-and-plan.md](docs/next-phase-research-and-plan.md); không sửa `.env`, không chạm cổng `3030` hay volume `homematch`).

- **Slice 2.1 — Khung thực nghiệm đối chứng A/B/C kiểm định H1–H3** ([ab_eval.py](backend/app/ab_eval.py), [ab_benchmark.py](tools/ab_benchmark.py), [test_ab_eval.py](backend/tests/test_ab_eval.py)):
  - So sánh xác định 3 hệ thống trên cùng tập kịch bản chấm mù đa phân khúc (2,5tr–20tr, 1–4 người ở, bẫy cộng gộp vượt trần, tiêu chí `HARD` ẩn, phòng bị chi phối Top-2, và học phân vị `COHORT`): **A · HomeMatch Full (VOI v2)** vs **B · Naive Single-Agent (unknown=0)** vs **C · Static No-VOI**.
  - Kết quả thực chứng tái lập được (`reports/ab-benchmark-h1-h3.md`, `reports/ab-benchmark-h1-h3.json`):
    - **H1 (5 bài đăng tiếng Việt):** `quote_grounding_rate = 100.0%`, `metered_non_confusion_rate = 100.0%`, `exact_numeric_extraction_rate = 100.0%`, `zero_fabrication_rate = 100.0%`.
    - **H2 (8 kịch bản chấm mù):** số phòng vượt trần bị gắn nhầm khả thi **A = 0** vs **B = 10**; phát hiện sớm rủi ro gộp vượt trần **A = 7** vs **B = 0**.
    - **H3:** số câu hỏi trung bình chốt đúng Top-2 **A = 3.88** vs **B = 4.75** vs **C = 5.12** (giảm **24,2%** so với Static No-VOI); tỷ lệ hỏi trúng câu đổi quyết định ngay lượt #1 **A = 87.5%** vs **B = 0.0%** vs **C = 25.0%**; câu hỏi lãng phí vào phòng bị chi phối **A = 0** vs **B = 4**; độ chính xác chốt Top-2 **100.0%**.
- **Slice 2.2 — Rate-limit công cộng & Dọn phiên khách hết hạn** ([rate_limit.py](backend/app/rate_limit.py), [personal_access.py](backend/app/personal_access.py), [settings.py](backend/app/settings.py), [memory.py](backend/app/memory.py), [test_hardening.py](backend/tests/test_hardening.py)):
  - Bộ giới hạn tốc độ cửa sổ trượt (`SlidingWindowRateLimiter`, an toàn đa luồng, giới hạn số khóa tối đa chống phình RAM, cấu hình qua `AUTH_RATE_LIMIT_MAX` / `AUTH_RATE_LIMIT_WINDOW_SECONDS`) áp dụng trên `/v1/auth/login`, `/v1/auth/guest`, `/v1/auth/recover` trả `429` kèm header `Retry-After`.
  - Tác vụ `cleanup_expired_guests_and_sessions()` chạy định kỳ trong worker (`GUEST_RETENTION_SECONDS`, `CLEANUP_INTERVAL_SECONDS`, `GUEST_CLEANUP_ENABLED`) xóa an toàn theo thứ tự khóa ngoại các phiên hết hạn và tài khoản khách (`username IS NULL`) bị bỏ hoang không còn phiên/tác vụ chạy, **tuyệt đối bảo toàn tài khoản đã đăng ký, tài khoản demo và khách đang hoạt động**.
- **Kiểm chứng đã chạy & bằng chứng:**
  - Tĩnh: `uv run --no-sync ruff check app tests migrations ../tools/ab_benchmark.py` (exit 0), `uv run --no-sync ruff format --check app tests migrations` (155 tệp, exit 0), `git diff --check` (exit 0).
  - Offline: `pytest -p no:cacheprovider -v -m "not postgres and not live" tests/test_ab_eval.py tests/test_hardening.py tests/test_personal_access.py tests/test_adversarial_platform.py` (**9 passed**); CLI `tools/ab_benchmark.py` chạy sạch (`exit 0`).
  - PostgreSQL 17 thật (cô lập `homematch-qa`, cổng `15432`): `alembic upgrade head`, `alembic check` (`No new upgrade operations detected.`), `pytest -p no:cacheprovider -q -m postgres` (**26 passed**, gồm `test_guest_cleanup_postgresql_preserves_registered_accounts`), đã dọn sạch `homematch-qa`.
  - **Chưa chạy trong lượt này:** `pytest -m live` (Gemini thật) và FalkorDB thật.

**29/12/2026 · Hoàn tất P1 (Slice 1.1–1.3): Plugin Registry (`SourceAdapter`) không hardcode & Kho phòng sẵn có (F05) Split-Screen Bản đồ + Thẻ phòng đối chiếu trực tiếp hồ sơ F01.** Nhánh `codex/m1a-coordination` (commit `ffae629`, chưa push; không sửa `.env`, không chạm cổng `3030` hay volume `homematch`, đã dọn sạch stack QA tạm `homematch-qa`).

- **Slice 1.1 — `SourceAdapter` Plugin Registry** ([source_registry.py](backend/app/source_registry.py), [research_scheduler.py](backend/app/research_scheduler.py), [research_intelligence.py](backend/app/research_intelligence.py)):
  - Thay toàn bộ nhánh `if/elif` rẽ cứng theo từng nguồn trong `seed_sources()` và kiểm tra `row.source == "Trọ Hà Nội"` bằng `SourceRegistry` đăng ký khai báo theo pha (`regional` / `national` / `inbound`) và năng lực (`supports_local_rent_audit`, `supports_catalog_sync`, `default_regions`). Thêm nguồn mới không phải sửa logic lõi của scheduler hay catalog.
- **Slice 1.2 — F05 Scheduled Rental Catalog Backend** ([0008_catalog_listings.py](backend/migrations/versions/0008_catalog_listings.py), [db.py](backend/app/db.py), [catalog.py](backend/app/catalog.py), [settings.py](backend/app/settings.py), [main.py](backend/app/main.py), [chat_research.py](backend/app/chat_research.py), [memory.py](backend/app/memory.py)):
  - Bảng `catalog_listings` (migration `0008_catalog_listings` nối sau `0007_saved_offers`) khử trùng theo `unit_fingerprint` SHA-256, quản lý TTL và chu kỳ quét qua `Settings` (`catalog_ttl_seconds`, `catalog_sync_interval_seconds`, `catalog_page_limit`, `catalog_sync_enabled`).
  - Tự động thu hoạch (`ingest_report`) các tin hợp lệ từ F02 `ResearchJob` hoàn tất (không giữ khóa tài khoản), kèm đồng bộ định kỳ ở worker khi bật `F05_CATALOG_SYNC_ENABLED=1` và 4 endpoint REST: `GET /v1/catalog/listings` (trả dynamic `facets` trực tiếp từ DB + đối chiếu trực tiếp `assess_leads()` theo hồ sơ F01 hiện tại), `GET /v1/catalog/sources`, `POST /v1/catalog/sync` và `POST /v1/catalog/listings/{id}/save` (lưu 1 chạm lũy đẳng sang F03 `SavedOffers`).
- **Slice 1.3 — F05 Split-Screen Map + Cards UI** ([catalog-panel.tsx](web/app/catalog-panel.tsx), [conversation-sidebar.tsx](web/app/conversation-sidebar.tsx), [dashboard.tsx](web/app/dashboard.tsx), [workspace-history.ts](web/app/workspace-history.ts), [contracts.ts](web/app/contracts.ts), [discovery.css](web/app/discovery.css)):
  - Bổ sung mục **Kho phòng sẵn có** trên thanh điều hướng: thanh lọc 100% sinh động từ `facets` backend (khu vực, quận/huyện, loại nhà, nguồn, giá trần, sắp xếp), bố cục chia đôi **Thẻ phòng + Bản đồ MapLibre `JourneyMap`** đồng bộ hover/click 2 chiều, hiển thị trực tiếp badge khớp hồ sơ F01 + dư trần + thời điểm quan sát, nút lưu 1 chạm sang F03/F04, và tự chuyển tab `Danh sách / Bản đồ` trên di động `390px`.
- **Kiểm chứng đã chạy & bằng chứng:**
  - Tĩnh & build: `uv run --no-sync ruff check app tests migrations` (exit 0), `uv run --no-sync ruff format --check app tests migrations` (151 tệp, exit 0), `npm run typecheck` (exit 0), `npm run build` (exit 0), `git diff --check` (exit 0).
  - Backend offline: toàn bộ bộ test F02 (`tests/test_*research*.py`) đạt **438 passed** (0 hồi quy sau tách `SourceRegistry`); bộ hồi quy nền tảng + F03/F04/F05 (`test_catalog.py`, `test_api.py`, `test_f04_decision.py`, `test_listing_intake.py`, `test_saved_offers.py`, `test_adversarial_f03_f04.py`, `test_adversarial_platform.py`) đạt **32 passed**.
  - PostgreSQL 17 thật (stack cô lập `homematch-qa`, cổng DB `15432`, web `13095`): `alembic upgrade head` đến `0008_catalog_listings` (exit 0), `alembic check` (`No new upgrade operations detected.`, exit 0), `pytest -p no:cacheprovider -q -m postgres` đạt **25 passed** (gồm `test_catalog_postgresql_upsert_and_save_roundtrip`).
  - Playwright E2E: chạy đủ 8 tệp (`a2a`, `adversarial-chaos`, `adversarial-platform`, `catalog`, `discovery`, `research`, `saved-decision`, `ui-stress`) và lượt xác minh cuối trên `catalog`, `saved-decision`, `adversarial-chaos`, `adversarial-platform` đạt **7 passed, 0 failed** (22.2s, kiểm chứng đồng bộ catalog, lọc động, đối chiếu trực tiếp F01 `+150.000 ₫` / `Không đạt`, lưu 1 chạm sang F04, tab mobile `390px` `0` tràn ngang, `0` `pageerror`); log container `api`/`worker`/`web` ghi nhận `0` traceback / `0` HTTP 500.
  - **Chưa chạy trong lượt này:** `pytest -m live` (Gemini thật), 3 ca Playwright live và FalkorDB thật.
  - **Tài liệu chưa commit (giữ nguyên untracked theo yêu cầu):** `reports/HomeMatch-*.md` (3 tệp báo cáo thuyết trình).

**29/12/2026 · Hoàn tất P0 (Slice 0.1–0.4): Nâng cấp F04 Data-Driven VOI v2, F03 Quick-Paste Intake có trích dẫn gốc, và giao diện trực quan Decision Workbench (zero-hardcode).** Nhánh `codex/m1a-coordination` (commit `15f70fe`, chưa push; không sửa `.env`, không chạm cổng `3030` hay volume `homematch`, đã dọn sạch stack QA tạm `homematch-qa`).

- **Slice 0.1 — Tập trung cấu hình & hợp nhất nhãn miền** ([settings.py](backend/app/settings.py), [domain-labels.ts](web/app/domain-labels.ts), [compose.yaml](compose.yaml)):
  - Đưa toàn bộ tham số chính sách runtime vào `Settings` (`saved_limit_per_search`, `answer_history_limit`, `voi_utilities_low_ratio`, `voi_utilities_high_ratio`, `voi_utilities_occupant_step`, `voi_parking_low_ratio`, `voi_parking_high_ratio`) và bỏ gán cứng cổng DB trong `compose.yaml` (`${POSTGRES_PORT:-55432}`).
  - Hợp nhất các bảng nhãn tiếng Việt, bộ định dạng tiền tệ (`formatVnd`, `formatSignedVnd`, `formatCompactVnd`) và bộ soạn tin nhắn hỏi chủ nhà (`buildLandlordInquiryMessage`) vào một nguồn duy nhất [domain-labels.ts](web/app/domain-labels.ts).
- **Slice 0.2 — F04 Data-Driven VOI v2** ([decision_support.py](backend/app/decision_support.py), [saved_offers.py](backend/app/saved_offers.py), [main.py](backend/app/main.py)):
  - Xóa bỏ biên phí VND cố định: `UncertaintyPolicy` + `resolve_uncertainty_bounds()` tự tính khoảng bất định từ **phân vị thực nghiệm `[p10, p90]` của nhóm phòng đã lưu (`COHORT`)** khi có ≥ 2 phòng đã ghi nhận khoản đó, và lùi về **tỷ lệ theo giá thuê & số người (`PROPORTIONAL`)** khi chưa đủ mẫu.
  - Bổ sung **bất định đồng thời** (`uncertainty_bounds`, `combined_low_floor_vnd`, `combined_high_floor_vnd`, `joint_exceeds_cap`, `joint_risk`) phát hiện rủi ro vượt trần khi gộp nhiều khoản thiếu; bổ sung **cắt tỉa ứng viên bị chi phối Top 2** (`_pareto_dominates`, `dominated_by`, `dominated`) và điểm chuẩn hóa `voi_score` + `bounds_source`.
- **Slice 0.3 — Giao diện trực quan F04 Decision Workbench** ([decision-workbench.tsx](web/app/decision-workbench.tsx), [discovery.css](web/app/discovery.css), [contracts.ts](web/app/contracts.ts)):
  - **Cost-Stack Cards:** thanh chi phí xếp chồng tỷ lệ (tiền thuê + phí cố định + phí đã xác minh + **vùng bất định gạch chéo** + vạch trần ngân sách nét đứt + badge dư trần), hiển thị rõ cả Light & Night mode (`data-tone="night"`).
  - **What-If Simulation Bar tự thích nghi:** nút chọn nhanh số người ở (`1–4 người`) + thanh trượt trần ngân sách có `min`/`max`/`step` tính động từ giá các phòng đang so sánh.
  - **H3 Mission Cards:** gắn nhãn mức tác động, nguồn khoảng ước, nút chép tin nhắn hỏi chủ nhà Zalo/Messenger 1 chạm, chip điền nhanh tính động từ `[0, low, mid, high]` của `probe_bounds_vnd`, và banner đổi hạng kèm nút `Hoàn tác ngay`.
- **Slice 0.4 — F03 Quick-Paste Intake & Floating Compare Dock** ([listing_intake.py](backend/app/listing_intake.py), [saved_offers.py](backend/app/saved_offers.py), [saved-offers.tsx](web/app/saved-offers.tsx)):
  - Endpoint `POST /v1/saved-offers:parse-text` tái sử dụng trực tiếp `rent_evidence` (tự bỏ qua đơn giá điện/nước theo `k/số`, `k/khối`), `listing_evidence.TITLE_AREA`, `research_discovery.TYPE_LABELS`, `publisher_locality` (`vn_places.json`) và `domain.contains_quote` để đảm bảo mọi giá trị trích xuất đều có trích dẫn nguyên văn và không tự bịa mục thiếu thành `0`.
  - Bổ sung hộp **Dán nhanh bài đăng Facebook / Zalo** trong `＋ Thêm tin ngoài` hiển thị chip trích dẫn gốc trước khi lưu, cùng **Floating Compare Dock** khi chọn ≥ 2 phòng.
- **Kiểm chứng đã chạy & bằng chứng:**
  - Tĩnh & build: `uv run --no-sync ruff check app tests migrations` (exit 0), `uv run --no-sync ruff format --check app tests migrations` (147 tệp, exit 0), `npm run typecheck` (exit 0), `npm run build` (exit 0), `git diff --check` (exit 0).
  - Backend offline: `pytest -p no:cacheprovider -q -m "not postgres and not live" tests/test_api.py tests/test_f04_decision.py tests/test_listing_intake.py tests/test_saved_offers.py tests/test_adversarial_f03_f04.py tests/test_adversarial_platform.py` (**30 passed**, gồm 4 ca mới cho VOI v2 `COHORT`/`PROPORTIONAL`/joint/Top-2 pruning và 3 ca Quick-Paste intake).
  - PostgreSQL 17 thật (stack cô lập `homematch-qa`, cổng DB `15432`, web `13095`): `alembic upgrade head` (exit 0), `alembic check` (`No new upgrade operations detected.`, exit 0), `pytest -p no:cacheprovider -q -m postgres` (**24 passed**).
  - Playwright E2E (`saved-decision`, `adversarial-chaos`, `adversarial-platform`, `a2a`, `ui-stress`, `discovery`, `research`): **17 passed, 3 skipped (ca live), 0 failed** (51.8s), gồm kịch bản mới kiểm chứng Quick-Paste, Cost-Stack Bar, What-If pills, chip H3 động, Hoàn tác ngay và `0` tràn ngang trên màn `390px`; log container `api`/`worker`/`web` có `0` traceback / `0` HTTP 500.
  - **Chưa chạy trong lượt này:** `pytest -m live` (Gemini thật), 3 ca Playwright phụ thuộc nguồn tin/Gemini live và FalkorDB thật.
  - **Tài liệu chưa commit (giữ nguyên untracked theo yêu cầu):** `reports/HomeMatch-*.md` (3 tệp báo cáo thuyết trình).

**29/12/2026 · Kiểm thử bất lợi vòng 2 trên toàn bộ mảng nền tảng (Auth/Recovery/Đa thiết bị, Privacy/Memory, Chat SSE, Preferences/Restore, A2A, Manual Assessment, Geo/Matrix, PostgreSQL 17 NUL byte) & vá 5 lỗi mới.** Nhánh `codex/m1a-coordination` (commit `5ccad1a`, đã push; không sửa `.env`, không chạm cổng `3030`, đã dọn sạch stack QA tạm `homematch-qa`).

- **5 lỗi nền tảng mới đã phát hiện bằng kiểm thử bất lợi và sửa:**
  1. **Byte NUL (`\x00`) làm vỡ truy vấn PostgreSQL 17 (`503 DataError`)** ([main.py](backend/app/main.py)): gửi `\x00` qua query (`GET /v1/conversations?q=abc%00def`) hoặc JSON body (`\u0000`) từng đi thẳng xuống `psycopg` gây `DataError` → HTTP `503`. Đã thêm bộ lọc nhanh NUL byte trong middleware `/v1/` trả gọn `422 INVALID_INPUT` trước khi vào route/DB.
  2. **Crash trắng màn hình React (`This page couldn't load`) trên `ManualAssessmentPanel`** ([manual-assessment.tsx](web/app/manual-assessment.tsx)): khi `sessionStorage` lưu JSON hợp lệ nhưng sai kiểu như `"null"` tại `homematch-assessment:...`, `initialDraft.price_kind` ném `TypeError` làm sập trang. Đã thêm `readAssessmentDraft` kiểm tra plain-object + giá trị chuỗi và tự dọn mục hỏng.
  3. **Khóa vĩnh viễn toàn bộ nút `Khôi phục` trên `HistoryPanel`** ([settings.tsx](web/app/settings.tsx)): khi `homematch-restore:...` chứa object dị tật (ví dụ `{"bad": 1}`), mọi nút khôi phục bị vô hiệu hóa mà không có cách thoát. Đã thêm `readRestoreDraft` kiểm tra đúng UUID và `expected_versions`, tự dọn mục hỏng.
  4. **Khóa vĩnh viễn mọi nút chỉnh sửa hồ sơ trên `ProfilePanel`** ([profile-storage.ts](web/app/profile-storage.ts), [profile.tsx](web/app/profile.tsx)): `homematch-preference:...:pending` hoặc bản nháp sai cấu trúc từng làm khóa toàn bộ nút `Sửa`/`＋ Thêm tiêu chí`. Đã thêm `readPendingEdit` và `readDraft` kiểm tra đúng schema và tự dọn mục hỏng.
  5. **Đứt phân tách khung SSE khi qua proxy chuẩn hóa CRLF (`\r\n\r\n`)** ([contracts.ts](web/app/contracts.ts)): `consumeEvents` chỉ tìm `"\n\n"`. Đã chuẩn hóa `\r\n` → `\n` trước khi tách khung.
- **Bộ kiểm thử bất lợi nền tảng mới & bằng chứng chạy:**
  - [test_adversarial_platform.py](backend/tests/test_adversarial_platform.py) + [adversarial-platform.spec.ts](web/tests/adversarial-platform.spec.ts): tiêm `\x00` trên mọi endpoint (cả SQLite lẫn PostgreSQL 17 thật), 4 luồng đua đăng ký trùng tên tài khoản (`1×200`, `3×409`), 4 luồng đua dùng cùng mã khôi phục 1 lần (`1×200`, `3×400`), guest bật memory (`403`), bật lại memory khi đang xóa (`409`), thu hồi phiên thiết bị khác đẩy thiết bị thứ 2 về màn đăng nhập (`401`), `409 RUN_ACTIVE` & mất mạng `503` chat SSE khôi phục qua `Kết nối lại`, `REQUEST_MISMATCH`, `VERSION_CONFLICT`, `NO_CHANGE`, IDOR khôi phục lịch sử, A2A JSON-RPC (`-32700`/`-32600`/`-32009`/`-32601`/`-32001`), chỉ số trial âm/vượt biên (`409`), đối chiếu tin trích dẫn giả/URL có credential/giá `10**50`, Geo/Matrix tọa độ vượt biên & quá 20 điểm, và tiêm `sessionStorage` dị tật trên `ManualAssessment`, `HistoryPanel`, `ProfilePanel`.
  - Kết quả: `ruff check` (exit 0), `ruff format --check` (145 tệp, exit 0), `pytest -m "not postgres and not live" tests/test_adversarial_platform.py tests/test_adversarial_f03_f04.py tests/test_personal_access.py tests/test_api.py` (**22 passed**), `pytest -m postgres` trên PostgreSQL 17 thật (**24 passed**), `npm run typecheck` (exit 0), Playwright E2E (`adversarial-platform`, `adversarial-chaos`, `a2a`, `saved-decision`, `ui-stress`) đạt **8 passed, 0 failed** (28.6s), `0` `pageerror`, `0` traceback/HTTP 500 trong log container, `git diff --check` (exit 0).
  - **Chưa chạy trong lượt này:** `pytest -m live` (Gemini thật), ca Playwright phụ thuộc nguồn tin thật/Gemini live và FalkorDB thật.

**28/12/2026 · Kiểm thử bất lợi (adversarial / chaos / fault-injection / đua luồng PostgreSQL 17) & vá 12 lỗi biên trên F03/F04.** Nhánh `codex/m1a-coordination` (commit `616e336`, chưa push; không sửa `.env`, không chạm cổng `3030`).

- **7 lỗi backend & engine quyết định đã phát hiện và sửa** ([saved_offers.py](backend/app/saved_offers.py), [decision_support.py](backend/app/decision_support.py)):
  1. `PATCH /v1/saved-offers/{id}` gửi `null` cho các cột `NOT NULL` (`title`, `room_fee_vnd`, `person_fee_vnd`, `note`, `status`, `source_text`) từng gây DB `IntegrityError` → **HTTP 503 `UNKNOWN_OUTCOME`** (hoặc lặng lẽ bỏ qua). Đã chặn bằng validator trả `422 INVALID_INPUT`, vẫn cho phép `null` với trường tùy chọn (`address`, `url`, `rent_vnd`, `floor_area_m2`, `property_type`).
  2. Ghi hoặc hoàn tác phản hồi F04 trên phòng đã `DISMISSED` hoặc tin nguồn `EXPIRED` từng trả `200 OK` kèm `saved_id: null` và chuỗi `"thứ hạng hiện giữ nguyên (#None)."`. Đã chặn trả `409 OFFER_DISMISSED` và `410 REPORT_EXPIRED`.
  3. Ép kiểu ngầm (`"300000"` → `300000`) ở `RecordAnswerInput.value`: đã siết sang `StrictInt | StrictBool`.
  4. `DecisionRequest.simulated_fees` không giới hạn kích thước từ điển: đã chặn `max_length=50`.
  5. Snapshot JSONB hỏng (`decision_answers` không phải `dict` hoặc `decision_history` không phải `list`) có thể gây HTTP 500 khi liệt kê/phân tích: đã thêm `_safe_answers` và `_safe_history`.
  6. `_top2_signature` từng gắn thêm `effective_group`, khiến chỉ có **1 phòng** (không đổi thứ tự Top 2) cũng bị gán nhãn sai `FLIPS_TOP2` ("có thể đảo thứ tự Top 2"). Đã đổi sang so sánh danh sách `saved_id` đủ điều kiện theo thứ tự.
  7. Khi người dùng chọn `cost_scope="RENT_ONLY"`, phòng có tiền thuê nằm dưới trần vẫn bị ép `NEEDS_VERIFICATION` do thiếu điện nước/gửi xe. Đã truyền `cost_scope` vào `_effective_status`.
- **5 lỗi frontend dưới điều kiện bất lợi đã phát hiện và sửa** ([saved-offers.tsx](web/app/saved-offers.tsx), [decision-workbench.tsx](web/app/decision-workbench.tsx), [hanoi-search-results.tsx](web/app/hanoi-search-results.tsx), [explore-offers.tsx](web/app/explore-offers.tsx), [discovery.css](web/app/discovery.css)):
  8. Khi `GET /v1/saved-offers` lỗi `503`, giao diện vừa báo lỗi vừa hiện `"Chưa có phòng nào được lưu"`. Đã ẩn trạng thái rỗng khi `saved.isError`.
  9. `onSaveNote`/`onChangeStatus`/`onDelete` gọi `mutateAsync` không `catch` gây **unhandled Promise rejection** (`pageerror`) khi `PATCH`/`DELETE` lỗi 500/503. Đã chuyển sang `mutate`, thêm kiểm tra `^https?://` trên liên kết và chặn tiêu đề toàn khoảng trắng ngay tại form.
  10. Khi `POST /v1/saved-offers/decision` lỗi `503`, `DecisionWorkbench` nuốt lỗi không hiện cảnh báo hay nút thử lại. Đã hiện alert kèm nút `Thử lại`.
  11. `QuestionAnswerRow` đóng form và xóa sạch số tiền/trích dẫn ngay cả khi `POST /answers` trả `503`, đồng thời `Number("   ")` bị ép thành `0 ₫`. Đã đổi `onRecord` trả `Promise<boolean>` chỉ đóng/xóa khi server lưu thành công và chặn chuỗi rỗng.
  12. Nhập `25` (> tối đa `20`) vào số người ở bị ép ngầm về `20` không báo lỗi; chuỗi dài 180+ ký tự không dấu cách tràn ngang trên màn `390px`; nút lưu trên danh sách/bản đồ không hiện nguyên nhân thật từ `ApiError`. Đã siết kiểm tra số nguyên đúng biên `1..20`, thêm `min-width: 0; overflow-wrap: anywhere`, và hiển thị đúng thông điệp lỗi.
- **Bộ kiểm thử bất lợi mới & bằng chứng chạy:**
  - [test_adversarial_f03_f04.py](backend/tests/test_adversarial_f03_f04.py) + [adversarial-chaos.spec.ts](web/tests/adversarial-chaos.spec.ts): tiêm lỗi `503`/`500` trên mọi endpoint F03/F04, null/type-confusion/malformed JSON, URL `javascript:`/`user:pass@`, CSRF `Origin`, path traversal `/api/v1/..%2Fhealthz`, cross-account IDOR, corrupt `lead_snapshot` & `localStorage`/`sessionStorage`, XSS payload, tràn màn `390px`, hết phiên cookie giữa luồng, giới hạn 100 phòng / 20 bước hoàn tác, và đua luồng 6 thread trên PostgreSQL 17 thật.
  - Kết quả: `ruff check` (exit 0), `ruff format --check` (144 tệp, exit 0), `pytest -m "not postgres and not live" tests/test_adversarial_f03_f04.py tests/test_saved_offers.py tests/test_f04_decision.py tests/test_api.py` (**23 passed**), `pytest -m postgres` trên PostgreSQL 17 thật (**23 passed**), Playwright E2E (`adversarial-chaos`, `saved-decision`, `ui-stress`, `discovery`, `research`) đạt **13 passed, 3 skipped, 0 failed**, `0` `pageerror`, `0` traceback/HTTP 500 trong log container, `npm run typecheck` (exit 0), `git diff --check` (exit 0).
  - **Chưa chạy trong lượt này:** `pytest -m live` (Gemini thật), các ca Playwright phụ thuộc nguồn tin thật/Gemini live và FalkorDB thật.

**28/12/2026 · Chạy kiểm thử toàn bộ cục bộ (PostgreSQL 17 + Playwright E2E) & sửa 6 lỗi phát hiện trên F03/F04.** Nhánh `codex/m1a-coordination` (commit `034e263`, chưa push; không sửa `.env`, không chạm stack `3030`).

- **6 lỗi E2E & biên đã phát hiện và sửa (kèm hồi quy backend + Playwright):**
  1. **Mất phục hồi phòng khi nâng trần ngân sách giả lập** (`backend/app/decision_support.py`, `backend/app/saved_offers.py`): `hard_failed` trước đây kiểm tra cứng `offer.match_group == "EXCLUDED"`, khiến phòng bị loại bởi trần hồ sơ cũ không thể hồi sinh khi tăng `budget_cap_vnd` giả lập. Đã truyền `availability` vào `OfferFacts` và xét `offer.availability in {"WITHDRAWN", "DISPUTED"} or cashflow["exceeds_cap"]`.
  2. **Nhập `0`, số âm hoặc thập phân ở ô mô phỏng F04** (`web/app/decision-workbench.tsx`): nhập `0` cho trần ngân sách từng bị ép thành `1 ₫` (loại toàn bộ phòng), nhập số thập phân gửi `float` gây `422`. Đã kiểm tra chặt số nguyên dương hữu hạn và hiện thông báo tiếng Việt ngay tại giao diện.
  3. **Kẹt khóa `409 REQUEST_CONFLICT` khi đóng/mở biểu mẫu thêm tin ngoài** (`web/app/saved-offers.tsx`): giữ nguyên `manualRequestId` cũ khi đóng rồi mở lại `＋ Thêm tin ngoài`. Đã xoay `manualRequestId` mỗi lần mở biểu mẫu và làm tròn an toàn các trường VND nguyên.
  4. **Thiếu nút Lưu phòng trong hộp thoại chi tiết bản đồ** (`web/app/explore-offers.tsx`, `web/app/hanoi-search-results.tsx`): người dùng chỉ lưu được ở danh sách, không lưu được từ `OfferDetailCard` trong `Khám phá trên bản đồ`. Đã truyền `searchId` tùy chọn và bổ sung nút Lưu phòng.
  5. **HTTP 500 khi thêm tin ngoài không điền diện tích** (`backend/app/saved_offers.py:_build_assessment_lead`): truyền `area_locator=None` vào `Lead` (`area_locator: str`). Đã sửa thành `""`.
  6. **HTTP 500 khi thêm tin ngoài không điền giá thuê** (`backend/app/saved_offers.py:_build_assessment_lead`): truyền `evidence="UNVERIFIED"` vào `Lead` (`Literal["CARD_ONLY", "MONTHLY_MENTION", "UNCERTAIN_DETAIL"]`). Đã sửa thành `"UNCERTAIN_DETAIL"`.
- **Kiểm thử E2E & hồi quy mới:**
  - `web/tests/saved-decision.spec.ts`: phủ trọn luồng F03/F04 qua Docker Compose thật (lưu phòng từ F02, thêm tin ngoài đủ thông tin lẫn tin chỉ có tiêu đề, cảnh báo nghi trùng, bảng so sánh khác biệt, kiểm tra nhập `0` trên mô phỏng, tăng trần ngân sách giả lập hồi sinh phòng bị loại, ghi phản hồi H3 đổi hạng, hoàn tác, tải lại trang giữ trạng thái và kiểm tra khung nhìn di động `390px`).
  - `backend/tests/test_f04_decision.py` & `backend/tests/test_saved_offers.py`: thêm ca hồi quy cho nâng trần giả lập, nhập tin tối giản không giá/không diện tích và xác nhận lỗi biên.
- **Kiểm chứng đã chạy (môi trường cục bộ Docker Compose cô lập `homematch-qa` cổng `13095`, `MODEL_MODE=fixture`, `AUTH_ORIGIN=http://localhost:13095`):**
  - **PostgreSQL 17 thật:** `alembic upgrade head` đến `0007_saved_offers` (exit 0), `alembic check` (`No new upgrade operations detected.`, exit 0), `uv run --no-sync pytest -p no:cacheprovider -q -m postgres` (**22 passed**, 0 failed, 0 warnings).
  - **Playwright E2E đầy đủ (29 tệp spec, 101 ca):** `npm run test:e2e` đạt **79 passed, 22 skipped (ca live/điều kiện), 0 failed** (3.0 phút); soi log container `api`/`worker`/`web` không có traceback hay HTTP 500. Sau khi vá 6 lỗi đã build lại stack `homematch-qa` và chạy lại `tests/saved-decision.spec.ts tests/discovery.spec.ts tests/research.spec.ts tests/ui-stress.spec.ts` (**11 passed, 3 skipped**) và lượt cuối `tests/saved-decision.spec.ts` (**1 passed**, 6.1s) rồi `docker compose -p homematch-qa down --volumes --remove-orphans`.
  - **Tĩnh, build & backend hồi quy:** `uv run --no-sync ruff check app tests migrations` (exit 0), `uv run --no-sync ruff format --check app tests migrations` (143 tệp, exit 0), `pytest -p no:cacheprovider -q tests/test_saved_offers.py tests/test_f04_decision.py` (**6 passed**), `npm run typecheck` (exit 0), `npm run build` (exit 0), `git diff --check` (exit 0).
  - **Chưa chạy trong lượt này:** `pytest -m live` (Gemini thật), 22 ca Playwright có điều kiện nguồn thật/Gemini live và FalkorDB thật.

**28/12/2026 · Triển khai F04 (Phân tích dòng tiền đa kịch bản, Chọn câu hỏi đổi quyết định H3 & Ghi phản hồi có hoàn tác).** Nhánh `codex/m1a-coordination` (commit `2cf2276`, chưa push; không sửa `.env`, không triển khai lên 3030).

- **F04 — Backend (`backend/app/decision_support.py`, `backend/app/saved_offers.py`, `backend/tests/test_f04_decision.py`):**
  - Module xác định thuần `decision_support.py` (0 model call, không phụ thuộc DB/LLM): tính dòng tiền đa kịch bản (`monthly_floor_vnd`, `first_month_floor_vnd`, `high_month_floor_vnd`, `per_person_monthly_floor_vnd`, `move_in_cash_vnd` = tháng đầu + cọc, `headroom_vnd`, `complete`), giữ khoản chưa rõ là `None` thay vì `0`.
  - Thuật toán **Value-of-Information (giả thuyết H3)** qua phân tích độ nhạy theo cận có căn cứ: ưu tiên câu hỏi có khả năng loại vi phạm HARD hoặc làm đảo thứ tự/thành viên Top 2 (`EXCLUDES_AND_FLIPS_TOP2`, `FLIPS_TOP2`, `EXCLUDES_CANDIDATE`, `CLARIFIES_COST`) kèm giải thích bằng con số cụ thể.
  - Ba endpoint REST mới trên `saved_offers.py`: `POST /v1/saved-offers/decision` (mô phỏng số người/trần ngân sách/phí giả định mà **không sửa hồ sơ F01**), `POST /v1/saved-offers/{saved_id}/answers` (ghi phản hồi kèm nguồn `LANDLORD_REPLY`/`USER_CHECKED`/`LISTING_TEXT` cô lập theo từng phòng, trả `rank_change.explanation`) và `POST /v1/saved-offers/{saved_id}/answers:undo` (hoàn tác ngăn xếp phản hồi theo từng phòng).
- **F04 — Frontend (`web/app/decision-workbench.tsx`, `web/app/saved-offers.tsx`, `web/app/contracts.ts`, `web/app/discovery.css`):**
  - Tích hợp **DecisionWorkbench** ngay trong màn **Phòng đã lưu**: bộ mô phỏng số người ở / trần ngân sách / phạm vi tính (có nút đặt lại theo hồ sơ), bảng xếp hạng dòng tiền (cận dưới tháng, chia đều/người, dư trần, tiền cần lúc nhận phòng, nút Hoàn tác từng phòng), và danh sách câu hỏi ưu tiên H3 kèm sao chép câu hỏi + ghi phản hồi trực tiếp.
- **Kiểm chứng đã chạy:**
  - Tĩnh: `uv pip check` (103 gói, exit 0), `uv run --no-sync ruff check app tests migrations` (exit 0), `uv run --no-sync ruff format --check app tests migrations` (143 tệp, exit 0), `npm run typecheck` (exit 0), `npm run build` (exit 0), `git diff --check` (exit 0).
  - Migration (SQLite sạch đến `0007_saved_offers`): `alembic upgrade head` (exit 0), `alembic check` (`No new upgrade operations detected.`, exit 0).
  - Kiểm thử: `pytest -p no:cacheprovider -q -m "not live and not postgres" tests/test_f04_decision.py tests/test_saved_offers.py tests/test_search_tradeoffs.py tests/test_decision_support.py tests/test_api.py` (**109 passed**, gồm kịch bản Bảng 2.4, kiểm định H3, bất biến hoán vị, đơn điệu phí, cô lập phòng và hoàn tác); `tests/agent_evals` (**38 passed**); `tools/f01_evaluate.py --validate-only --split all` (exit 0).
  - **Chưa chạy tại máy:** `pytest -m postgres`, Playwright E2E trên Compose (Docker Desktop chưa bật), `pytest -m live` và FalkorDB thật.

**Ưu tiên ở vòng đó** — Bật Docker Desktop chạy `pytest -m postgres` + Playwright E2E (đã hoàn tất ở vòng trên).

**28/12/2026 · Chốt 4 commit cục bộ + Triển khai F03 (Kho phòng cá nhân lưu PostgreSQL & Bảng so sánh).** Nhánh `codex/m1a-coordination` (commit `8e630cf`).

- **F03 — Backend (`backend/app/db.py`, `backend/migrations/versions/0007_saved_offers.py`, `backend/app/saved_offers.py`, `backend/app/main.py`):**
  - Bảng `saved_offers` (migration `0007_saved_offers` nối sau `0006_personal_access`): lưu bền theo `(owner_id, search_id)` cho cả tin lưu từ kết quả F02 (`origin=RESEARCH`) lẫn tin nhập tay ngoài (`origin=MANUAL`), kèm khóa duy nhất `(owner_id, search_id, offer_key)` và `(owner_id, request_id)` + `fingerprint` chống ghi trùng / trả `409 REQUEST_CONFLICT` khi đổi payload cùng khóa.
  - Endpoint REST thuần xác định (0 model call): `GET /v1/saved-offers`, `POST /v1/saved-offers`, `PATCH /v1/saved-offers/{saved_id}`, `DELETE /v1/saved-offers/{saved_id}`.
  - Bảo toàn bất biến: cách ly tuyệt đối theo `owner_id`; dữ liệu nguồn `RESEARCH` chỉ đọc (chỉ cho sửa `note` / `status` `SAVED`↔`DISMISSED`), tin `MANUAL` cho sửa trực tiếp; phát hiện nghi trùng (`SAME_URL`, `SAME_ADDRESS_AND_AREA`, `SOURCE_FLAGGED`) nhưng **không tự gộp hoặc xóa**; ẩn dữ liệu nguồn dẫn xuất khi hết TTL (`source_expired=true`) nhưng giữ nguyên ghi chú cá nhân; tự động đối chiếu lại mỗi phòng theo hồ sơ hiệu lực hiện tại qua `assess_leads` và `research_cost.breakdown` (không tự gán phí chưa rõ bằng 0).
- **F03 — Frontend (`web/app/saved-offers.tsx`, `contracts.ts`, `dashboard.tsx`, `conversation-sidebar.tsx`, `profile.tsx`, `hanoi-search.tsx`, `hanoi-search-results.tsx`, `workspace-history.ts`, `discovery.css`):**
  - Thêm mục **Phòng đã lưu** (`view="saved"`) trên thanh bên và bảng hồ sơ, hỗ trợ thêm tin ngoài, sửa ghi chú cá nhân, loại tạm/khôi phục/xóa hẳn, cảnh báo nghi trùng và **bảng so sánh cạnh nhau** (kèm nút "Chỉ hiện dòng khác nhau" luôn giữ dòng thiếu/vi phạm điều kiện HARD).
  - Thêm nút **Lưu phòng / Đã lưu ✓** trực tiếp trên từng kết quả tìm kiếm F02.
- **Kiểm chứng đã chạy:**
  - Tĩnh: `uv pip check` (103 gói, exit 0), `uv run --no-sync ruff check app tests migrations` (exit 0), `uv run --no-sync ruff format --check app tests migrations` (141 tệp, exit 0), `npm run typecheck` (exit 0), `npm run build` (exit 0), `git diff --check` (exit 0).
  - Migration (SQLite sạch đến `0007_saved_offers`): `alembic upgrade head` (exit 0), `alembic check` (`No new upgrade operations detected.`, exit 0).
  - Kiểm thử: `pytest -p no:cacheprovider -q -m "not live and not postgres" tests/test_saved_offers.py tests/test_api.py tests/test_personal_access.py tests/test_research_jobs.py tests/test_research_upgrade.py` (**30 passed**, gồm 3 nhóm ca mới trong `test_saved_offers.py`); `tests/agent_evals` (**38 passed**); `tools/f01_evaluate.py --validate-only --split all` (exit 0).
  - **Chưa chạy tại máy:** `pytest -m postgres`, Playwright E2E trên Compose (Docker Desktop chưa bật), `pytest -m live` và FalkorDB thật.

**Việc ưu tiên tiếp theo** — Triển khai **F04 (Bảng dòng tiền đa kịch bản & Thuật toán chọn câu hỏi đổi quyết định H3)** dùng chung dữ liệu từ F02 và kho phòng F03; khi bật Docker Desktop, chạy `pytest -m postgres` + Playwright E2E để khóa toàn bộ đường ống từ `0007_saved_offers`.

### Các vòng trước

**28/12/2026 · Dọn rác cache & refactor kiến trúc dễ debug (backend + web).** Nhánh `codex/m1a-coordination`, HEAD `793f24a` (đã chốt vào 4 commit cục bộ `539d14b`–`88ca3af`).

- **Dọn rác & cấu hình:**
  - Xóa toàn bộ cache/tệp tạm phát sinh (`**/__pycache__`, `.pytest_cache`, `.ruff_cache`, `web/test-results`, `web/tsconfig.tsbuildinfo`).
  - `.gitignore`: bổ sung `~$*` để tệp khóa tạm của Office (như `reports/de-tai/~$meMatch-De-xuat-do-an.docx`) không xuất hiện trong `git status`.
  - Xác minh không có file source chết trong `backend/app/` (61/61 module đều dùng) hay `web/app/` (100% file đều được import).
- **Refactor backend (bảo toàn 100% hành vi, hợp đồng REST/MCP/A2A, migration và bộ đếm):**
  - `backend/app/gemini_schema.py` (mới) + `backend/app/gemini_wire.py`: tách prompt, hằng số wire và `gemini_generation_schema` sang `gemini_schema.py` (giữ re-export ở `gemini_wire.py`), tách nhỏ `GeminiReply.{needs_edit_review,envelope}`.
  - `backend/app/chat_evidence.py` (mới) + `backend/app/chat_model.py`: tách toàn bộ helper thuần về kiểm chứng trích dẫn/giá/budget-recheck/retry-delay/prompt sang `chat_evidence.py` (giữ re-export ở `chat_model.py`); tách `LiveAgent.invoke`, `LiveAgent.reconcile_search` (dùng helper cấp module để giữ tương thích `SimpleNamespace` trong unit test) và `LiveAgent.gemini_batches` theo từng pha rõ ràng.
  - `backend/app/main.py`: tách `create_app` (343 dòng, C901=59) thành các mounter theo domain (`_register_middleware_and_errors`, `_mount_auth`, `_mount_conversations`, `_mount_preferences`, `_mount_research`, `_mount_privacy`).
  - `backend/app/research_matching.py`: tách `criterion_finding` (173 dòng, C901=33) thành từng bộ đánh giá tiêu chí riêng (`_match_locality`, `_match_property_type`, `_match_amenity`, `_match_floor_area`, `_match_budget`, `_match_total_cost_budget`, `_match_rent_only_budget`) và tách helper trong `assess_leads`.
  - `backend/app/chat.py` & `backend/app/research_scheduler.py`: tách `ChatRuntime.finish` và `Search.run` thành các pha có tên rõ ràng.
  - Dọn code smell (`C420` `dict.fromkeys`, `B007`, `PERF102`, `SIM300`, `SIM105`, FastAPI `dependencies=[Depends(principal)]`) tại `coordinator.py`, `research_contract.py`, `research_geo.py`, `research_identity.py`, `research_linked.py`, `research_offer_reader.py`, `research_queue.py`, `research_reader.py`. Số hàm `C901 > 15` trong `backend/app` giảm từ 23 xuống 17 (toàn bộ 6 hàm phức tạp nhất 20–59 đã được tách gọn).
- **Refactor frontend (`web/app/`):**
  - `web/app/profile-storage.ts` (mới) + `web/app/profile.tsx`: tách lớp lưu trữ draft/pending và tách `ProfileFieldRow`, `ProfileEditorForm`.
  - `web/app/hanoi-search-results.tsx` (mới) + `web/app/hanoi-search.tsx`: tách phần render kết quả/map link và gộp import trùng lặp.
  - `web/app/conversation-sidebar.tsx` (mới) + `web/app/dashboard.tsx`: tách thanh điều hướng hội thoại bên trái.
  - `web/app/explore-offers.tsx`: tách `OfferDetailCard`.
- **Kiểm chứng đã chạy:**
  - Tĩnh: `uv run --no-sync ruff check app tests migrations` (exit 0), `uv run --no-sync ruff format --check app tests migrations` (138 tệp, exit 0), `uv pip check` (103 gói, exit 0), `npm run typecheck` (exit 0), `npm run build` (exit 0), `git diff --check` (exit 0).
  - Migration (SQLite sạch đến `0006_personal_access`): `alembic upgrade head` (exit 0), `alembic check` (`No new upgrade operations detected.`, exit 0).
  - Backend offline (`-m "not live and not postgres"`, đủ 67 tệp theo 4 shard): **1.704 passed**, 4 skipped (3 FalkorDB + 1 điều kiện), 36 deselected (`live` + `postgres`), **0 cảnh báo**. `tests/agent_evals`: **38 passed**. `tools/f01_evaluate.py --validate-only --split all`: **111 hội thoại / 169 lượt** (exit 0).
  - **Chưa chạy tại máy:** `pytest -m postgres`, Playwright E2E trên Compose (Docker Desktop daemon đang tắt), `pytest -m live` và FalkorDB thật.

**Việc ưu tiên tiếp theo** — (1) Chốt tách commit cục bộ theo nhóm trên nhánh `codex/m1a-coordination` khi người dùng đồng ý; (2) Khi bật Docker Desktop & cấp quota thử, chạy `pytest -m postgres` + đo lại độ ổn định live của Gemini dùng các bộ đếm tách bạch mới (`header_wait_ms`, `header_wait_timeouts`, `quote_rejection_reasons`, `search_review_failure_reason`) rồi chuyển sang Nhóm 1 (dọn phiên khách & rate-limit công cộng).

### Các vòng trước

**28/12/2026 · Nhóm 0 — Ổn định chẩn đoán F01, đồng bộ cấu hình & CI.** Nhánh `codex/m1a-coordination`, HEAD `793f24a` (toàn bộ thay đổi nhóm 1–3, prototype, hồ sơ đề xuất và nhóm 0 vẫn chưa commit; không sửa `.env`, không triển khai lên 3030).

- **Thay đổi mã & cấu hình:**
  - `backend/app/{chat_model,chat_middleware,research_intelligence}.py`: bổ sung đo tách bạch `header_wait_ms` và `body_read_ms` trong `model_http_trace` / `metrics`, bộ đếm `header_wait_timeouts`, `quote_case_aligned`, `quote_rejection_reasons` (tách `case_only_evidence_mismatch`, `case_only_scope_mismatch`, `ungrounded_evidence_quote`, `missing_scope_evidence`, `ungrounded_scope_quote`) và `search_review_failure_reason` (`unverified_conditions`, `ungrounded_final_clause`, `review_unavailable`, `ungrounded_review_evidence`, `decision_mismatch`). Giữ nguyên toàn bộ trần thời gian (`10s` F01 / `7s` hỏi tin), ngân sách gọi và quy tắc chứng cứ nguyên văn (không nới `align_source_sentences` cho đoạn trích giữa câu).
  - `backend/tests/{test_gemini_agent,test_mixed_holdout}.py`: thêm 3 ca kiểm thử đơn vị cho bộ đếm căn chỉnh/từ chối trích dẫn và đo `header_wait_ms`/`body_read_ms`/`header_wait_timeouts`/`search_review_failure_reason`; xuất thêm các bộ đếm mới vào allowlist báo cáo `test_mixed_holdout.py`.
  - `backend/pyproject.toml`: lọc đúng cảnh báo deprecation bên thứ 3 của `graphiti_core` (`PydanticDeprecatedSince20`) trong cấu hình pytest, giữ nguyên mọi cảnh báo từ mã HomeMatch.
  - `README.md`: đồng bộ mô tả chính sách F02 mặc định từ `decision-7` sang `decision-8` khớp `backend/app/research_runtime.py`.
  - `.github/workflows/offline.yml`: mở rộng kiểm tra Ruff sang `migrations` + `ruff format --check app tests migrations`, và thêm bước `alembic upgrade head && alembic check` trước `pytest` trong job backend.
- **Kiểm chứng đã chạy:**
  - Tĩnh: `uv run --no-sync ruff check app tests migrations` (exit 0), `uv run --no-sync ruff format --check app tests migrations` (136 tệp, exit 0), `uv pip check` (103 gói, exit 0), `npm run typecheck` (exit 0), `npm run build` (exit 0), `git diff --check` (exit 0).
  - Migration (SQLite sạch đến `0006_personal_access`): `alembic upgrade head` (exit 0), `alembic check` (`No new upgrade operations detected.`, exit 0).
  - Backend offline (`-m "not live and not postgres"`, 67 tệp theo 3 shard + lượt xác nhận 3 test mới): **1.704 passed**, 4 skipped (3 FalkorDB + 1 điều kiện), 36 deselected (`live` + `postgres`), **0 cảnh báo**. `tests/agent_evals`: **38 passed**. `tools/f01_evaluate.py --validate-only --split all`: **111 hội thoại / 169 lượt** (exit 0).
  - **Chưa chạy tại máy:** `pytest -m postgres`, Playwright E2E trên Compose (Docker Desktop daemon đang tắt), `pytest -m live` và FalkorDB thật.

**28/12/2026 · Hồ sơ đề xuất đồ án.** [Bản Word](reports/de-tai/HomeMatch-De-xuat-do-an.docx) và [PDF](reports/de-tai/HomeMatch-De-xuat-do-an.pdf) gồm 26 trang, theo lộ trình V5 và số liệu đến 27/12. Phạm vi xin duyệt, thí nghiệm và phần mở rộng là đề xuất. Đã xuất PDF bằng Microsoft Word, kiểm trang và đối chiếu nội dung, chạy footnotes_report.py --require-footnotes (35 chú thích). Không thay đổi ứng dụng hay chạy lại kiểm thử kỹ thuật trong lượt soạn tài liệu.

**27/12/2026 · Nhóm 3, vùng tìm kiếm và timeout Gemini.** [Báo cáo và lệnh](reports/roadmap-v5/group3-reliability.md) · [Kết quả từng ca](reports/roadmap-v5/group3-reliability.json). Nhánh `codex/m1a-coordination`, HEAD `793f24a`. Thay đổi nhóm 1–3 và prototype chưa commit. Không sửa .env, không triển khai lên 3030.

Backend sửa `app/{publisher_locality,research_scheduler,chat_research,offer_questions,research_intelligence,chat_middleware,chat_model,gemini_wire}.py`, kiểm thử ở `tests/test_{region_resolution,offer_questions,search_contract}.py`. Web cập nhật contracts, chat-research-result, conversation-pane, dashboard, manual-assessment, workspace-history, hanoi-search và tests/chat-research.spec.ts. Giữ nhiều lựa chọn nếu địa danh thật sự trùng, cho người dùng chọn tỉnh, thành trước khi gửi mẫu. Hỏi về tin có tối đa một lần gửi lại khi chưa nhận tiêu đề, trong hạn 7 giây và sau khi kiểm tra quyền. Không nới thời gian hội thoại hay điều kiện ghi hồ sơ.

Backend offline 1762 qua, 3 ca tùy chọn đã chạy trong bộ FalkorDB 22/22. Backend live 13/14 và 12/14 ở hai vòng, 14/14 theo lần mới nhất từng ca. Web 78 mặc định, 22/22 ca riêng theo lần mới nhất, gồm 9 ca nguồn thật. Hai lần khởi động lại API và worker khi đang đọc đều giữ đúng một job và ngân sách. Vẫn có timeout khi đợi tiêu đề và trích dẫn sai. Riêng kịch bản Tây Hồ sau sửa định vị web đạt 5/8 lần.

**Ưu tiên ở vòng đó** — Đo lại độ ổn định của bước xác minh Gemini trên cùng một bản cố định với lượt hỏi tìm và trả lời ngắn, tách thời gian đợi tiêu đề và lỗi trích dẫn. Không tăng hạn hay nới bằng chứng để đạt điểm.

**27/12/2026 · Kiểm thử lại nhóm 3.** [Báo cáo và lệnh](reports/roadmap-v5/group3-audit.md) · [Kết quả theo ca](reports/roadmap-v5/group3-audit.json) · [Phạm vi ban đầu](reports/roadmap-v5/group3.md). Nhánh `codex/m1a-coordination`, HEAD `793f24a`. Còn thay đổi chưa commit từ nhóm 1–3 và prototype. Không sửa .env hoặc triển khai lên 3030.

Sửa backend/app/{offer_questions,chat_middleware,chat_model,gemini_wire}.py, backend/tests/{test_offer_questions,test_gemini_agent,test_search_contract}.py, web/app/explore-offers.tsx và web/tests/discovery.spec.ts. Kiểm tra lại phiên sau khi hỏi Gemini, khóa tra cứu khi kết quả không còn hợp lệ, điều chỉnh thời gian chờ tiêu đề HTTP, kiểm tra loại chi phí riêng với số tiền, câu trả lời đang chờ và điều kiện bị bỏ sót khi bàn giao.

Backend offline 1.733 qua, 3 ca tách sang bộ FalkorDB 22/22. Backend live 11/14 lần đầu, 12/14 lần chạy đầy đủ thứ hai, 14/14 khi gộp lần quan sát gần nhất theo từng ca. Web mặc định 76 qua, 22 bỏ qua đã chạy riêng gồm 12/12 ca còn lại sau sửa, 9/9 ca nguồn và 1/1 ca khách hỏi tin sau một lần 503. Hai lần restart giữ 1 tác vụ, 2 lần nhận việc, đúng hạn mức và snapshot. Đối chiếu 5/5 tin trên nguồn gốc ở luồng khách đăng ký. Vẫn có thể gặp 429, timeout hoặc trích dẫn quyền lưu không khớp từ Gemini. Chưa có chính sách dọn hồ sơ khách hết hạn và hạn mức khách công cộng. Chưa liên hệ người thuê hay mở thử công khai.

**27/12/2026 · Nghiệm thu cuối nhóm 2 bằng Gemini và nguồn thật.** [Kết quả và lệnh](reports/roadmap-v5/final-redteam.md) · [Dữ liệu và 42 nhóm rủi ro](reports/roadmap-v5/final-redteam.json). Nhánh `codex/m1a-coordination` tại `793f24a`, còn thay đổi chưa commit từ các vòng trước. Vòng này mở rộng backend/tests/test_review_a2a.py và test_research_a2a.py, cập nhật ma trận và báo cáo v5. Không thay mã chạy sản phẩm hoặc ngân sách. Bổ sung khóa dự phòng trong .env được Git bỏ qua. Đã dọn các stack và bộ đọc tạm, không triển khai lên 3030.

Backend 1.706 qua, 3 ca bỏ qua đã kiểm lại với FalkorDB. Web 73 qua, chạy riêng đủ 21 ca có điều kiện. Lần đầu backend live qua 13/14, web có điều kiện 18/21. Các ca trượt đều đã qua khi chạy lại. Hai ca bàn giao trực tiếp qua ngay, hai ca chờ trả lời trượt do hết hạn rồi qua. Tổng chi phí có lần không xác minh được sau 2 HTTP 200. Có lần gặp 429. Hai lần phục hồi giữa khi đọc nguồn thật, gồm một lần với Gemini, đều giữ đúng 1 job và ngân sách. Chưa kết luận độ ổn định.

**27/12/2026 · Hai ca bàn giao tìm kiếm và hạn mức Gemini.** [Báo cáo và lệnh thực tế](reports/roadmap-v5/handoff-recovery.md) · [Dữ liệu phục hồi](reports/roadmap-v5/handoff-recovery.json). Nhánh `codex/m1a-coordination`, HEAD `793f24a`, còn thay đổi chưa commit của nhóm 1, nhóm 2, tích hợp và prototype. Không đổi .env hay triển khai lên dịch vụ 3030.

Trong `backend/app` đã sửa chat_model, chat_middleware và gemini_wire. Đối chiếu số tiền và bằng chứng khoản chi, chặn khi câu trả lời mâu thuẫn hoặc chưa đủ để loại tiêu chí. Tính thời gian chờ theo công việc còn lại. Tôn trọng cả Retry-After và RetryInfo. Kiểm thử tại test_gemini_agent, test_search_contract, web/tests/ui-exploration.spec.ts. Cập nhật L023, báo cáo và kế hoạch v5.

Backend bản cuối 1.704 qua, 3 bỏ qua đã chạy riêng trong 22/22 FalkorDB, 14 live tách riêng. Web mặc định 73 qua, 21 bỏ qua. Đã thử 20/21 ca điều kiện trong phiên. Backend live qua 10/14. Tám ca web Gemini từng qua cùng lượt trước bản cuối nhưng các lượt sau không ổn định. Có lần mất phạm vi tiền thuê đã được sửa bằng hồi quy. Lần cuối 429 rồi tạm ngừng, ca Stop nhận FAILED trước khi hủy, chưa chạy replay thứ tự loại nhà. Cả ba khóa đã gặp giới hạn ngày. Không gọi lại trước mốc nhà cung cấp chỉ dẫn, khoảng 15 giờ ngày 27/12/2026 UTC+7. Phục hồi hai lần, một lần Gemini thật trước sửa cuối và một lần hội thoại fixture trên bản cuối, đều nguồn thật, mỗi lần 1 job, 2 lần nhận, 4/20 tin khớp. Kết quả một phần.

**Ưu tiên ở vòng đó** — Đã chạy lại đủ các cụm live bằng khóa bổ sung. Xem kết quả mới ở đầu trang.

**26–27/12/2026 · Thời gian chờ Gemini và ngân sách đọc tin.** [Kết quả, lệnh và lỗi còn lại](reports/roadmap-v5/timeout-budget.md) · [Dữ liệu 5 lần phục hồi và bằng chứng từng tin](reports/roadmap-v5/timeout-budget.json). Nhánh `codex/m1a-coordination`, HEAD `793f24a`. Còn thay đổi chưa commit từ nhóm 1, nhóm 2, tích hợp và prototype. Không triển khai lên dịch vụ 3030.

F01 chia thời gian chờ header và dùng chung một lần thử lại, tính cả xác minh ý định và chi phí. F02 ưu tiên gói trong tầm giá, dành lượt phân tích cho kiểm chứng, bổ sung chứng cứ loại nhà và đợi máy chủ cục bộ nhả slot trước khi thử lại sau timeout. Sửa trong `backend/app` gồm chat, chat_middleware, chat_model, research_intelligence, research_linked, research_local, research_matching, research_routing và research_runtime. Ca hồi quy trong test_gemini_agent, test_search_contract, test_decision_support, test_verified_live, test_verified_research và test_linked_reader. Cập nhật L022, kế hoạch và báo cáo v5.

Đống Đa từ 0/20 lên 4/20 tin đạt đủ bốn tiêu chí. Phục hồi 5/5 không nhân đôi tác vụ, 4/5 có bốn tin trùng nhau, một lần bộ đọc bị treo. Ngân sách 500.000 đ có 0/20. Backend đầy đủ qua 1.678 trước các điều chỉnh cuối, ba ca bổ sung qua với FalkorDB. Sau sửa chạy riêng 38 ca F01 và 136 ca F02 đều qua. Live backend qua 11/14, ba ca quá hạn qua khi chạy riêng. Web qua 73 ca mặc định, 21 ca có điều kiện được bỏ qua, chạy riêng 8 ca Gemini, lượt cuối qua 6/8. Đã dọn cả hai stack và máy chủ đọc tạm. Dịch vụ 3030 trả HTTP 200 trên bản đang chạy.

**Ưu tiên ở vòng đó** — Tái hiện hai ca bàn giao F01 và kiểm tra biên nhận. Đã thực hiện ở vòng sau, còn chờ nghiệm thu live.

**26/12/2026 · Kiểm tra lại sau sửa nhóm 1 và 2.** [Kết quả, ca lỗi và lệnh đã chạy](reports/roadmap-v5/regression-decisions.md) · [Ba lần phục hồi](reports/roadmap-v5/regression-decisions.json). Nhánh `codex/m1a-coordination`, HEAD `793f24a`. Vẫn còn thay đổi chưa commit từ nhóm 1, 2, prototype và tích hợp. Không triển khai lên dịch vụ 3030.

Đã sửa xác minh quyền lưu, xử lý tin nhiều câu, câu trả lời giá, hoãn tìm sau khi tiếp tục, điều kiện chưa biểu diễn được, phản hồi xác nhận lưu và thời hạn bộ đọc. Mã trong `backend/app/chat_middleware.py`, `chat_model.py`, `gemini_wire.py`, `research_intelligence.py`. Kiểm thử trong `backend/tests/test_gemini_agent.py`, `test_search_contract.py`, `test_verified_research.py`. Đã cập nhật báo cáo, kế hoạch và L021. Web không đổi mã ở vòng này.

Backend cuối exit 0, qua 1.655 trong 387,89 giây, bỏ qua 3 ca cần FalkorDB và tách 14 bài live. FalkorDB riêng qua 22/22, bổ sung 3 ca. Gemini thật qua 11/14 theo cụm và 3/3 khi kiểm tra lại riêng các ca quá hạn. Ma trận tiếp tục sau một quyết định qua 6/6 ở lần cuối. Web qua 73 ca mặc định, 21 ca có điều kiện qua ở các lượt riêng trong phiên, gồm 8/8 ca Gemini trên bản cuối. Ba lần restart API và worker phục hồi đúng một job mỗi lần, đều hết hạn mức đọc, không có tin khớp đã xác minh.

Đã dọn stack, volume, ảnh web kiểm tra và tiến trình đọc tin tạm. Dịch vụ 3030 trả HTTP 200 trên phiên bản đang chạy.

**Ưu tiên ở vòng đó** — Đo thời gian chờ header của reader, planner và bước xác minh. Đã thực hiện trong vòng 26–27/12.

**26/12/2026 · Ổn định sau kiểm tra nền.** [Mã đã sửa, lệnh, lỗi còn lại](reports/roadmap-v5/stabilization.md) · [Bằng chứng đã lược dữ liệu](reports/roadmap-v5/stabilization.json). Nhánh `codex/m1a-coordination`, HEAD `793f24a`, còn thay đổi chưa commit của nhóm 1, 2, prototype, tích hợp và vòng này. Chưa deploy.

Đã cập nhật `chat_model`, `chat_middleware`, `chat_completion`, `gemini_wire` và `settings` cho quyền tiếp tục, xác minh sau khi thử lại và đo HTTP. `main`, `publisher_locality`, `research_scheduler` cùng web `contracts`, `conversation-pane`, `hanoi-search` bổ sung chọn vùng, tìm lại có chủ đích và thống kê từng nguồn. Đã thêm kiểm thử backend và web. Đường xác minh rút gọn chỉ bật bằng `F01_NARROW_DEFERRED_REVIEW=1` để đối chứng.

Backend cuối exit 0, 1.621 qua trong 416,43 giây, 3 bỏ qua vì cần FalkorDB và 14 bài live không chọn. FalkorDB riêng qua 22/22, bổ sung đúng 3 bài, tổng 1.624/1.624 ngoài nhóm live. Còn cảnh báo Pydantic từ Graphiti. Ruff, kiểm tra dependency, typecheck, build web và git diff --check qua. Đã dọn các stack thử, không đổi dịch vụ 3030.

**26/12/2026 · Nghiệm thu tiếp bằng Gemini**. Đã nạp cấu hình local mới vào riêng API đang chạy, giữ nguyên image, bộ đọc và cấu hình memory. Healthz trả 200. [Báo cáo cập nhật](reports/roadmap-v5/stabilization.md) và [số liệu](reports/roadmap-v5/stabilization.json). Chạy lại đủ 14 bài live backend trên mã workspace, qua 8/14. Ca B3 gốc và Graphiti thật qua. Sáu ca bổ sung với một quyết định đã dùng không ghi giá giả định và không tạo job, chỉ 2/6 lưu đúng diện tích. Hai lần timeout, hai lần phản hồi không hợp lệ. Chưa chạy lại web và restart trong lượt cấu hình này. Vòng trước nguồn thật qua 10/10 và một ca riêng qua sau lần đầu thiếu chứng cứ. Restart thật dùng chat fixture, một job nhận hai lần, giữ nguyên snapshot, deadline và hạn mức, 3 tin khớp trên 20 tin, kết quả một phần. Web qua 73 ca và 21 ca có điều kiện được theo dõi riêng. Nhóm web có Gemini chỉ qua 3/8.

**Ưu tiên của vòng đó** — Tái hiện mất tiêu chí mặc định trong yêu cầu có hai phạm vi, đối chiếu quyền, biên nhận và snapshot.

**26/12/2026 · Kiểm tra nền trước nhóm 3, chưa chuyển nhóm.** [Ma trận lỗi, lệnh và bằng chứng](reports/roadmap-v5/foundation-audit.md) · [Đối chiếu restart](reports/roadmap-v5/foundation-restart.json). Nhánh `codex/m1a-coordination` ở `793f24a` còn các thay đổi trước phiên gồm nhóm 1, M1a và prototype. Không commit, push hay thay dịch vụ ở 3030. Các stack thử và tiến trình reader tạm đã được dọn.

Đổi `backend/app/{chat,chat_completion,chat_model,gemini_wire,coordinator,chat_research}.py` và `backend/tests/{test_chat,test_search_contract,test_gemini_agent,test_coordinator}.py`. Khi phục hồi không đổi chế độ mẫu và thật. Vòng quét tiếp tục sau mất DB, đã thử dừng và bật lại PostgreSQL giữ nguyên API. Đối soát hạn khi giao lại và hủy. Ràng buộc cả thông điệp legacy và nội dung snapshot. Gắn phiên bản với câu hỏi đã thực sự hiện. Tách bằng chứng trả lời giá khỏi căn cứ xác định khoản chi. Trích dẫn cũ không còn che loại chi phí của câu hỏi. Gói lệnh hỏi và bằng chứng thành một đối tượng cho Gemini. Đã tái hiện và sửa hai dạng sao chép mặc định. Đối chiếu phạm vi và số tiền trước khi ghi. `web/tests/live-audit.spec.ts` xác nhận đúng episode của tin đang thử.

Kết quả cuối · Backend Exit 0, 1.565 qua trong 376,06 giây, 3 ca FalkorDB chạy riêng, 14 ca live tách riêng, 1 cảnh báo. Web Exit 0, 71 qua trong 2,4 phút, 21 ca cần cấu hình riêng. Lặp luồng giá và hoãn Exit 0, 4/4 trong 1,5 phút trước hai sửa về mặc định, một lượt có 2 tin khớp, một lượt có 0 tin khớp và 5 liên kết cần kiểm tra. Gemini backend 4 đợt trên bản cuối đạt 2/3, 2/3, 2/3 và 1/3, cả bốn exit 1. Web sau sửa giá Exit 0, 8/8 trong 1,7 phút, có 1 tin khớp ở lượt trả lời giá và không tạo job khi hoãn. Web Graphiti qua 1/1 sau sửa trong 34,3 giây, gồm nhớ lại ở hội thoại khác và kiểm tra xóa vật lý. 22 ca bộ nhớ qua riêng, 55 ca bản mẫu và restart trình duyệt qua. Còn cảnh báo Pydantic từ Graphiti. Từng có yêu cầu không giao việc do bước xác minh không sẵn sàng. Restart API và worker trên bản cuối cho đúng một job giữ hạn mức, báo cáo một phần với 3 tin và 0 tin khớp. Đã thử đủ 21 ca web có điều kiện ở nhiều thời điểm và cấu hình. Còn 10 ca backend live chưa chạy trong đợt này. Trên mã cuối, 3 lần hết hạn khi kiểm tra lại câu hoãn có giả định và 2 lần trượt câu trả lời giá ngắn. Một lần quan sát vẫn chờ sau khi ghi giá và không hiện thêm câu hỏi.

**26/12/2026 · Điều tra sau kiểm tra nền.** [Phát lại lỗi, đối chiếu 10 bài live và phương án xử lý](reports/roadmap-v5/foundation-solutions.md). Chỉ cập nhật báo cáo và bàn giao. Đã kiểm kê 14 bài backend live và chạy 75 ca ngoại tuyến liên quan, exit 0. Không gọi thêm dịch vụ live. Khi phát lại, pending_after có thể vẫn đúng dù quyền tự tìm đã ngắt khi câu hỏi bị ẩn. Chưa biết chính xác trường đã bị ẩn trong lần trượt thật. Đã đo một request xác minh hồ sơ mô phỏng dài 20.829 byte, thinking MINIMAL. Chưa có bằng chứng kích thước gây hết hạn.

**26/12/2026 · Nhóm 2 M1a.** [Báo cáo, lệnh và giới hạn](reports/roadmap-v5/group2.md) · [Bốn lần restart](reports/roadmap-v5/group2-live.json). Chat, form, làm mới và thử phương án chung một đường nhận việc qua A2A. PostgreSQL giữ liên kết, hạn mức, bước tiếp theo, thời hạn, lease và biên nhận. Đã ngắt API và worker khi đọc nguồn thật. Cả bốn lần lấy lại đúng một job, không cấp lại ngân sách. Các báo cáo này đều một phần, không có tin khớp đã xác minh. Khi không ngắt, lượt Gemini trả lời giá cuối có 2 tin khớp, hoãn tạo 0 job.

Thay đổi tại `backend/app/{coordinator,chat,chat_research,research_a2a,research_reads,research_runtime,db,main,chat_middleware,chat_model}.py`, migration `0005_research_execution`, các test điều phối, chat, Gemini, hạn mức và nâng cấp. Web đối soát ở `web/app/hanoi-search.tsx`, kiểm mất phản hồi ở `web/tests/research-boundaries.spec.ts`. Đã cập nhật kế hoạch và ma trận V5. Nhánh `codex/m1a-coordination` còn thay đổi chưa commit gồm cả nhóm 1, prototype và tài liệu trước phiên. Đã dọn môi trường thử và reader tạm, không ghi khóa vào cấu hình, không triển khai bản sửa trên 3030.

Kiểm tra cuối với fixture và PostgreSQL đạt exit 0, 1.495 ca qua trong 300,40 giây, 3 ca FalkorDB chạy riêng, 14 ca live tách riêng, 1 cảnh báo Graphiti. FalkorDB 22 ca qua, web 71 qua và 21 ca theo điều kiện tách riêng. Ruff, uv, typecheck và kiểm diff qua. Web live 4/4 ca nguồn thật, 2/2 ca trả lời và hoãn ở lần cuối. Hai lần chạy trước trên cùng mã trượt cả hai ca hội thoại. Đã giới hạn sửa lỗi MAX_TOKENS và tham chiếu sai trước khi có hiệu ứng. Còn biến động ở phân loại ý định chờ, cấu trúc đề xuất và thời gian phản hồi. Không hạ kiểm tra quyền để tự tìm khi thiếu căn cứ.

**26/12/2026 · Nhóm 1 F01–F02, đã thử với khóa mới.** [Báo cáo và lệnh](reports/roadmap-v5/group1.md) · [Biên nhận theo trường và số tác vụ](reports/roadmap-v5/group1-live.json). Gemini thật đã qua 4/4 lượt loại nhà, 5/5 lượt chi phí. Playwright kiểm tra trả lời và hoãn tìm, xếp hạng đã lưu và Graphiti xuyên hội thoại có xóa vật lý. Restart API và worker khi chờ giá, gửi lại cùng mã cho một biên nhận, một job hoàn tất có tin thật. Rủi ro còn lại là kết quả và thời gian phản hồi của model thay đổi giữa các lần chạy, từng gặp 429, 503 và quá hạn. Khóa thử chỉ dùng tạm, không thay cấu hình chính.

Sửa `backend/app/{gemini_wire,chat_model}.py` về bằng chứng, ý định hoãn, vị trí, quyền lưu và câu trả lời giá. Kiểm tra trong `backend/tests/{test_gemini_agent,test_search_contract}.py`. Web theo dõi đúng mã xóa bộ nhớ tại `web/app/{settings.tsx,contracts.ts}`, kiểm tra tại `web/tests/{live-audit,workspace}.spec.ts`. Cập nhật nhóm 1 và B01 trong `docs/roadmap-v5/`. Cây làm việc còn thay đổi chưa commit từ các vòng trước gồm prototype, tài liệu, mã và test. Không push hoặc deploy.

Kiểm tra lại sau gián đoạn Docker, các lệnh fixture và kiểm tra tĩnh exit 0. Backend và agent_evals đạt 1.473 ca trong 228,67 giây, 3 ca FalkorDB qua riêng, 14 ca live tách riêng, 1 cảnh báo Pydantic từ Graphiti. Typecheck qua, Playwright fixture đạt 70 ca trong 3,2 phút, 21 ca phụ thuộc điều kiện không chạy trong lượt này. Ca xóa bộ nhớ lần hai đạt trong 3,7 giây. Ruff kiểm tra và định dạng 122 tệp, uv kiểm tra 103 gói, git diff --check qua. Lượt web live cuối exit 1 với 3/4 do MAX_TOKENS, ca trả lời giá chạy riêng exit 0, có 3 tin phù hợp. Các lệnh và phân loại trong báo cáo nhóm 1. Đã dọn stack và DB thử. Sau gián đoạn Docker, khởi động lại đúng năm container cục bộ đã chạy trước đó bằng `docker container start`, không build lại hoặc chạy migration trên stack chính. Cổng 3030 trả HTTP 200 trên bản cũ. Bản sửa chỉ chạy ở môi trường thử.

**26/12/2026 19:03 UTC+7 · Kiểm tra lại quyền gọi Gemini.** Khóa được cung cấp trùng cấu hình đang dùng. GET model trả 200, POST sinh nội dung trả 429 do hết hạn mức ngày. Mốc thử lại theo nhà cung cấp khoảng 15:00 ngày 27/12 UTC+7. Chưa chạy lại bộ nghiệm thu live. Không đổi cấu hình. Xem [kết quả nhóm 1](reports/roadmap-v5/group1.md).

**26/12/2026 · Nhóm 1 F01–F02, chưa chốt live bản cuối.** [Kết quả, lệnh, giới hạn và mã kiểm tra](reports/roadmap-v5/group1.md). Sửa xác minh loại nhà, thời điểm tìm, điều kiện chưa đủ bằng chứng và phạm vi chi phí lúc đã có giá mặc định trong `backend/app/{domain,gemini_wire,chat_model,chat_completion}.py`. Bổ sung ca trong `backend/tests/test_{gemini_agent,search_contract,single_write_audit}.py` và ba tệp `tests/agent_evals/f01_{single_write_cost_scope,pending_housing,pending_housing_calls}.json`. Giữ bộ chấm ban đầu. Cập nhật kế hoạch và ma trận B01.

Backend và agent_evals trên Docker exit 0, 1.435 đạt, 3 FalkorDB qua riêng, 14 live tách riêng. Typecheck và web fixture exit 0, 69 đạt, 21 ca có điều kiện tách riêng. Với Gemini thật, 5/5 lượt theo hợp đồng chi phí và chiều đổi sang ở ghép qua trước khi cạn hạn mức 500 yêu cầu/ngày. Web live 16/19 từng qua theo nhóm, thêm evidence-stack qua riêng. Chạy lại hai ca hỏi giá, dừng và xếp hạng với transport mô phỏng, nguồn thật, qua 4/4. Restart API và worker lúc chờ giá, gửi lại cùng mã tạo một biên nhận, một job và 2 tin. Chi tiết các ca chưa xác minh lại với Gemini thật trong báo cáo. Cây main từ 793f24a chưa commit, giữ phần có sẵn ở web, test A2A, prototype, tài liệu và báo cáo. Không cập nhật cổng 3030.

**Kế hoạch V5.** [Bảy nhóm việc còn lại theo luồng sản phẩm](docs/roadmap-v5/ke-hoach-phan-nhom.md) kèm điều kiện nghiệm thu từng nhóm. Bắt đầu từ lỗi hiểu nhu cầu trong single-write. Có thể duyệt giao diện M0.5 song song. Lượt này chỉ chỉnh tài liệu và kiểm tra liên kết, không chạy lại ứng dụng.

**Kết quả 26/12/2026.** Backend fixture exit 0, 1.357 đạt, 3 bỏ qua đã kiểm riêng với FalkorDB và 14 ca live tách riêng. Tổng hợp backend live theo nhóm qua nhiều bản dựng có 13 đạt, 1 lỗi single-write. Web fixture exit 0, 69 đạt, 21 ca bật riêng đã từng qua theo nhóm. V5 qua 55 pytest và thử restart Chromium. Thử đổi nhãn loại nhà vẫn có lúc ghi ROOM thừa, đã gỡ thử nghiệm và giữ nguyên bộ chấm. Sau khôi phục chạy lại ba file Gemini, search contract và single-write, 172 đạt, 4 live tách riêng, exit 0.

**26/12/2026 · Gemini, nguồn thật và restart.** Cây làm việc main từ 793f24a. [Báo cáo live](reports/roadmap-v5/live-recovery.md) và [ma trận v5](docs/roadmap-v5/matrix.md). Đã sửa adapter ở `backend/app/chat_model.py` và `backend/app/gemini_wire.py`, bổ sung kiểm tra ở `backend/tests/test_gemini_agent.py`, `backend/tests/test_search_contract.py` và `prototype/checks/restart.cjs`. B04 lưu đúng diện tích, không ghi giá giả định, không tạo job. Trên stack Gemini thử, dừng API và worker sau 2 hành động đọc, lần thử 2 hoàn tất 5 tin. Gửi lại và reload giữ đúng một run, một receipt, một job. V5 giữ phòng trong trình duyệt sau restart, chưa có journal bền cho coordinator. Giữ nguyên công việc dở của vòng trước ở web, test A2A, prototype, tài liệu và báo cáo. Chưa commit hoặc cập nhật cổng 3030.

**26/12/2026 · Kiểm thử luồng Decision-7 và v5.** Đã sửa bỏ sót tiêu chí khi hoãn tìm trong adapter Gemini, hủy nhánh đọc chung, mất nháp và phí khi chờ ghi, sai thứ tự phòng, so sánh thiếu dữ kiện, dữ liệu hỏng và phục hồi bản đồ. Thêm kiểm thử ngắt TCP sau commit hồ sơ và A2A. Backend offline 1.319 qua, 3 bỏ qua đã thử riêng với FalkorDB, 13 live không chọn. Kiểm tiếp các thay đổi cuối bằng các lượt riêng 96 ca Gemini, 19 ca hoãn và 28 ca A2A/PostgreSQL, có trùng lặp. Web fixture 13083 qua 69, bỏ qua 21. V5 qua 55 pytest, 18 hành trình, 18 gián đoạn và 6 probe Qwen. [Lệnh, file, kết quả và giới hạn](reports/roadmap-v5/flow-review.md). Chưa commit, không triển khai lên cổng 3030. Giữ thay đổi sẵn có tại web và bộ tài liệu v5.

**V5 · Kiểm tra lệch luồng sau vòng duyệt đầu.** Trên cổng 13055 đã sửa mất thay đổi giữa các tab, ghi đè phí, trần 0, lỗi phản hồi kho và phục hồi bản đồ. Bổ sung store.js dùng Web Locks và đối chiếu trường thay đổi, xử lý Back khi đang chờ ghi. Chạy `node prototype/checks/interruptions.cjs` 9/9, `node prototype/checks/browser.cjs --local` 18/18, pytest prototype/checks 51/51. [Kết quả và giới hạn](reports/roadmap-v5/interruptions.md). Thay đổi chưa commit. Không thay đổi Decision-7.

**26/12/2026 · V5, M0 / M0.2 / M0.5 · Chờ duyệt prototype.** Mốc 793f24a trên main, Decision-7 cổng 3030 giữ nguyên. Bản web xem thử cổng 13055 ở `prototype/`, dùng Qwen local và kho tổng hợp riêng. Không có quyền ghi hồ sơ, tạo ResearchJob thật hay liên hệ bên ngoài. Có thêm `backend/tests/test_review_a2a.py`, [thiết kế](docs/roadmap-v5/README.md), [ma trận 42 nhóm](docs/roadmap-v5/matrix.md) và [báo cáo, baseline, lệnh kiểm thử](reports/roadmap-v5/README.md). Công việc mới chưa commit. Đã thử PostgreSQL riêng, ASGI, 51 ca mẫu, 18 ca Chromium và 6 lượt đổi ID/thứ tự trên Qwen. Chưa tuyển người dùng, chưa có holdout độc lập v5, chưa chạy TCK hay thử phục hồi bền trên đường điều phối mới.

### Hồ sơ phát hành trước vòng v5

**26/12/2026 · decision-7 đã làm mặc định trên localhost 3030 theo yêu cầu.** Bản phát hành Decision-7 trên main kế thừa v10 `7867f03`. Đối chiếu bằng `git rev-parse HEAD`, `git ls-remote origin refs/heads/main` và SHA-256 các file ứng dụng trong ba container. Khi so sánh Git với bản dựng trên Windows, chuẩn hóa CRLF thành LF cho file văn bản. [Báo cáo, lệnh và giới hạn](reports/f02-tradeoffs/release-decision-7.md). API và worker cùng chính sách, web và backend khớp mã nguồn local qua SHA. Giữ DB, Graphiti, model live và Qwen local. 144 chat, 400 tin, 70 hồ sơ, 116 revision, 4 job trước và sau. Muốn quay về v10 đặt F02_DECISION_SUPPORT=0 đồng bộ hai dịch vụ theo README.

- chat_model, gemini_wire, chat_research, chat_completion và chat thống nhất GeminiReply, bảo toàn việc chờ chủ động, chặn tiếp tục khi căn cứ sai lượt, kiểm tra lại tìm thử. research_identity, research_ranking xử lý tranh chấp quyền thuê và phân bổ lượt đọc. research_runtime, research_intelligence, research_local, chat_research quản lý thời gian chung, đóng trạng thái gián đoạn và không cấp lại TTL khi ngủ máy. Đã sửa cấu hình Compose, README và test liên quan.
- Bộ PostgreSQL cuối 1.338 qua, 3 bỏ qua, 13 live tách riêng. FalkorDB 3/3. Chạy đối chứng với cờ tắt 296 qua, Playwright 68 qua 21 bỏ qua, nguồn thật 3/3 sau khi chạy lại, Gemini live 2/2. 9 HTTP Gemini cho bốn tin, Đống Đa 4 triệu đúng một job trả một tin, hoãn 0. Lượt local_route bị timeout, reader vẫn trả kết quả. Build, typecheck, Ruff và diff --check qua. Holdout tổng hợp 36 ca giữ recall 0,9526, giảm 8 báo HARD sai về 0. Chưa chứng minh tăng số phòng thật.

**Backlog Decision-7** — Đo Qwen khi GPU vừa thức dậy và khi chịu tải trên cùng tập tin thật, tách chi phí định tuyến khỏi xác minh để giảm timeout mà giữ nguyên ngân sách.

### Trước khi chuyển mặc định

**26/12/2026 · Kiểm tra liên tính năng trên main 7867f03, chưa commit.** [Báo cáo, lệnh và giới hạn](reports/f02-tradeoffs/regression-20261226.md). Giữ thay đổi từ phiên trước. Localhost 3030 vẫn là v10, cờ Decision Support chỉ bật khi kiểm thử. Không push hoặc thay v10.

- P01 sửa chat, chat_completion, chat_model và gemini_wire. Tách quyết định tra cứu khỏi ghi hồ sơ, đối chiếu chứng cứ qua nhiều vế và thời điểm tìm, xử lý nhiều đầu ra trong budget. Graphiti giữ lời gốc khi trích xuất lỗi đã xác định. UI live đã qua ca hai scope, phân quyền, stop và nhớ qua hai chat rồi xóa. Ca Đống Đa từng tạo đúng một job và hoãn tạo 0. Lần thử cuối dừng ở tin đầu do thiếu chứng cứ và lượt đối chiếu timeout. 50 lần thử HTTP Gemini cho P01 trong đợt, chưa tính Graphiti.
- F02 sửa research_options, research_matrix, research_geo và UI phương án, bản đồ, dự toán chi phí theo job. Nhóm Playwright nguồn thật với reader local và P01 fixture qua 8/8. Bộ holdout tổng hợp 36 kịch bản giảm báo HARD sai từ 8 về 0, recall giữ 0,9526. Chấm lại 34 tin thật đã lưu hòa v10. Chưa chấm mù mới với người phân xử thứ hai.
- Backend trước sửa cuối chạy pytest theo báo cáo, PostgreSQL qua 1.306, bỏ 3, loại 13 live. Ba ca FalkorDB qua riêng. npm run test:e2e qua 68 bỏ 21, typecheck và build qua. Sau sửa chạy lại nhóm liên quan, không cộng các đợt trùng.

**Mục tiêu phiên trước** — Giảm việc phải gọi lượt đối chiếu thứ hai khi model bỏ sót chứng cứ của yêu cầu chờ, đo trên dev rồi kiểm tra lại bằng holdout hội thoại mới với giới hạn gọi cụ thể.

### Kết quả trước đợt kiểm tra này

**26/12/2026 · Decision-6, ba tính năng nhỏ F02, main chưa commit.** [Báo cáo và lệnh thử](reports/f02-tradeoffs/README.md). Cây làm việc bao gồm các thay đổi phiên trước. Dỡ stack hiển thị thử hm-decisions-7867 trên 13073, cổng 3030 v10 HTTP 200. Chưa push. Không gọi Gemini, F01 fixture. Vẫn giữ đồ thị OSM local cho phép đo lại.

- Search Optimization, research_actions, research_scheduler, research_options, chat_research và UI hỗ trợ phương án theo quan sát kể cả khi đọc hết hạn mức, thay đổi nhiều điều kiện, ghép lượt thử và loại đọc trùng giữa nhánh trực tiếp và nhánh mở rộng. Sửa phân trang bị tin vượt trần chiếm chỗ. Xác nhận trên Hai Bà Trưng, 1 triệu không có tin đạt, thử 3,8 triệu đúng một job, được một tin, lượt gốc không đổi.
- Analysis và Location, research_matching, research_cost, research_identity, research_geo và research_matrix. Giá sau khuyến mại khác nhau và ghim mâu thuẫn giữa hai bài cùng mã không bị ghi đè. Tách giả định phí, cọc và dự phòng đi lại ở UI. ETA chưa sử dụng cho HARD hoặc thứ hạng. 0/25 vị trí có bằng chứng tổng phí đầy đủ trong đợt 8 ca.
- `python -m pytest -p no:cacheprovider -o faulthandler_timeout=40 -q --tb=short -rs tests ../tests/agent_evals -m "not live"` trong Docker PG riêng qua 1.295, bỏ 2, loại 13 live. Hai test FalkorDB chạy riêng đều qua với cảnh báo Pydantic của Graphiti. Chạy lại 184 ca liên quan sau dọn kiểm tra đơn vị ma trận đều qua. 35 test search_tradeoffs gồm 100 bộ số sinh, đảo 800 tin tổng hợp. Ruff, diff --check, build và `npm run typecheck` qua.
- `npm run test:e2e` qua 67, bỏ 21 theo cấu hình. [Nhóm live](reports/f02-tradeoffs/e2e.jsonl) 8/8 với Qwen và nguồn thật, 8 job hoàn thành, 4 hủy, 24 lượt reader OK. Sau sửa phân trang, bật Valhalla local chạy lại [journey-live và tradeoff-live](reports/f02-tradeoffs/e2e-final.jsonl) 2/2. Đây là lượt lặp, chưa chạy hội thoại Gemini.
- `python reports/f02-tradeoffs/score.py paired.jsonl` chấm 34 tin thật sau bắt lại cặp Quận 3 lỗi mạng và đối chiếu đủ hash. Cả hai bản cùng 14 vị trí đúng và 10 cần xác minh. Mẫu mô phỏng cũ qua replay.py còn 0 false HARD so với 8 của v10, cả hai 122 đúng. archive.py với seed mới trên 290 mã lịch sử, 55 đúng mỗi bản, đảo đầu vào đổi thứ tự 10/36 xuống 0/36. M4 chưa qua.

**Mục tiêu phiên trước** — Chấm mù trên nguồn được phép có mã căn đang mở thuê với người phân xử độc lập thứ hai để kiểm định số căn tăng thêm trước khi xét thay v10.

### Các phiên trước

**26/12/2026 · Red team M2/M4, decision-4 local trên main, chưa commit.** [Báo cáo, giới hạn và cách chạy lại](reports/f02-boundaries/README.md). Cây làm việc giữ cả thay đổi M0–M4 trước đó. Không gọi Gemini, không tăng budget. Đã dỡ stack thử nghiệm riêng. Cổng 3030 giữ v10 và trả HTTP 200.

- Sửa kiểm tra đầu vào và căn chỉnh địa lý trong research_geo, research_matrix, research_matching và research_scheduler. Dùng build_graph.py và compare_routes.py với Valhalla local, 48 tuyến và 8 ma trận khớp khi đảo và lặp ghim. Chưa xác minh ETA giờ cao điểm. Thư mục tạm đo bản đồ còn ở `%TEMP%/hm7867f03_f02meas/geo4`.
- Sửa phạm vi ngân sách khi kế thừa trong chat và chat_research, khóa chính sách đọc theo lượt nhận việc trong chat_research và research_runtime, kiểm tra nháp hỏng trong hanoi-search. Thêm test đỏ trước khi sửa, gồm lỗi sau mất lease, tin ẩn, kiểu dữ liệu sai và lỗi mở lại panel.
- Docker PostgreSQL tách biệt, `python -m pytest -p no:cacheprovider -o faulthandler_timeout=40 -q --tb=short -rs tests ../tests/agent_evals -m "not live"` qua 1.258, bỏ 2, loại 13 live. `HOMEMATCH_TEST_FALKORDB=1` chạy riêng `tests/test_memory.py -k "original_episode or superseded_claim"` qua cả hai, còn cảnh báo Pydantic từ Graphiti. Sau thay đổi cuối của harness, chạy lại `../tests/agent_evals/test_research_gate.py` qua 16/16. Ruff và `git -c core.safecrlf=false diff --check` đạt.
- Web `npm run typecheck`, build và `npm run test:e2e` qua 67, bỏ 20. Với LIVE_RENTAL_SOURCES=1 và LIVE_MAP_PROVIDERS=1, `npm run test:e2e -- journey-live.spec.ts listing-evidence-live.spec.ts research-adversarial.spec.ts research.spec.ts -g "routes between selected|live search outside|actual publisher|evidence|reassess|cancel, switch|cancel a source|reads attributed"` qua 7/7. F01 fixture, F02 nguồn thật, Qwen local, Photon và Valhalla. [10 job thử](reports/f02-boundaries/e2e.jsonl) có 4 hủy. 0/24 vị trí có đủ bằng chứng tổng phí.
- Chỉnh tools/f02_blind_gate.py, f02_trial_setup.py và script trong f02-decision, f02-independent. Đồng nhất đầu vào trên 108 dòng đóng mô phỏng. Hai lần chạy replay.py và grade.compare() từ bản xuất Git 7867f03 khác đường dẫn cho kết quả khớp hash. Trên 36 ca cũ, đúng 122 ở cả hai bản, false HARD 8 xuống 0. M4 chưa qua điều kiện thay v10.

**Mục tiêu phiên trước** — Chấm mù theo cụm căn độc lập trên nguồn được phép có mã phòng đang mở thuê, với người phân xử thứ hai, trước khi xét thay v10.

### Lịch sử kiểm chứng gần nhất

**26/12/2026 · M0–M4, decision-3 local trên main, chưa commit.** [Báo cáo và cách chạy lại](reports/f02-independent/README.md). Cây làm việc bao gồm cả thay đổi M0–M4 phiên trước. Đối chứng Git `7867f03`. Giữ 3030 trên v10. Không gọi Gemini, không thay đổi ngân sách, không push.

- M0 và M1 sửa ở `research_local`, `research_linked`, `research_intelligence` và `research_runtime`. Dựng lại gói và schema cùng thứ tự ổn định, đối chiếu từng bài sau suy luận, từ chối khóa lặp, tách điều khoản thanh toán khỏi sự kiện giao dịch và vô hiệu receipt cũ. `python reports/f02-independent/score_paired.py` chấm Qwen local, tập mới 16/16 vị trí dương đúng so với 13/16, lượt mất phản hồi 48/48 so với 42/48, không lọt âm ở bản thử. Một tin giữ chỗ bị gán sai lý do loại. Cận dưới CI theo nhóm bằng 0.
- M2 và M3 sửa chỉ mục cấp quận, phân xử đồng hạng theo mã căn, bảo toàn kết quả khi tính tuyến lỗi hoặc cạn giờ, tách query khỏi nhật ký HTTP, sửa giải thích ngân sách và tin đã rút trên web. Tái lập bằng `notice.py` và `archive.py` trên [tài liệu Đà Nẵng](docs/f02-source-permissions.md). 290 căn lịch sử, mỗi bên 56 đúng, 0 vi phạm, 39 mô phỏng khớp, thay đổi thứ tự giảm 11/36 xuống 0/36. Chưa đo ETA thực địa.
- M4 **chưa qua**. `market.py` đọc 15 tin Trọ Hà Nội và 17 tin eno.vn. Trọ Hà Nội có 11 thẻ đúng mỗi bên, bản thử thêm 1 tranh chấp. Bình Thạnh thêm 5 thẻ cần xác minh, chưa chứng minh giá thuê cả căn. Chưa có kho căn đang mở có thẩm quyền. Chưa có người chấm độc lập thứ hai.
- `npm run typecheck` thành công. `npm run test:e2e` trên hm-decisions-7867 cổng 13073 có 65 qua, 20 bỏ qua, gồm thẻ chi phí và đường đi ở 390 và 1280 px. Khi chạy fixture v10 với cờ mới từng có 10 lỗi do giả lập sai hợp đồng trạng thái. Đã tham số hóa cùng assertion cho cả hai reader. `python -m pytest -q backend/tests/test_independent_reader.py backend/tests/test_decision_support.py backend/tests/test_linked_reader.py` qua 79 ca. Ruff và `git -c core.safecrlf=false diff --check` đạt.
- Trong Docker riêng, `python -m pytest -p no:cacheprovider -q tests ../tests/agent_evals -m "not live"` qua 1.231, bỏ 2, loại 13 live. Hai test FalkorDB chạy riêng với `HOMEMATCH_TEST_FALKORDB=1` và `-k "original_episode or superseded_claim"` đều qua. Graphiti còn cảnh báo Pydantic. Với LIVE_RENTAL_SOURCES=1, `npm run test:e2e -- listing-evidence-live.spec.ts research-adversarial.spec.ts research.spec.ts -g "live search outside|actual publisher|evidence|reassess|cancel, switch|cancel a source|reads attributed"` qua 6/6. Chat fixture, Qwen và nguồn thật. [9 job](reports/f02-independent/e2e.jsonl) gồm 5 hoàn thành và 4 hủy, đủ 15 lượt model OK, 14/19 thẻ có dự toán và không thẻ nào đủ căn cứ tổng phí.

**Mục tiêu phiên trước** — Tổ chức chấm độc lập trên tập căn có mã đang mở thuê được cấp quyền, gồm ca tranh chấp giữa tiêu đề và nội dung, trước khi quyết định thay v10.

### Lịch sử kiểm chứng

**25/12/2026 · M0–M4 trước F03, nhánh main, thay đổi local chưa commit.** [Báo cáo, số đo, cách tái lập và giới hạn](reports/f02-decision/README.md). Mốc đối chứng `7867f03`. Giữ 3030 và dữ liệu chính trên Linked v10. Không push, không gọi Gemini. M4 chưa đạt tiêu chí phát hành.

- M0–M1 thêm bộ chấm trong `reports/f02-decision`, thử Qwen local với trạng thái giao dịch riêng, giữ bằng chứng bất lợi qua các tin cùng căn. `research_cost` đối chiếu tháng giá cao cộng phí. M2 tách xếp hạng thử nghiệm và `research_matrix` cho tuyến có hướng, chỉ chạy hàng loạt với dịch vụ cục bộ. M3 thêm `research_options`, API tìm thử và chuyển qua A2A theo lựa chọn từ lượt hiện tại. Thử không sửa hai scope. Sửa lỗi refresh dùng lại giá đã thử. UI chat, bản đồ, so sánh, chi phí và form dùng cùng đánh giá.
- Cờ `F02_DECISION_SUPPORT` mặc định 0. Có thể tắt riêng `F02_DECISION_READER` hoặc `F02_DECISION_RANKING` trên môi trường thử. API và worker phải cùng cấu hình. Chưa đo tuyến thực địa, chưa phân xử độc lập tin tranh chấp, chưa chạy Gemini live. Nguồn thật chỉ có Trọ Hà Nội, 29 URL qua điều kiện đọc, 13 giữ riêng đều dương. Hai bộ cùng có 11 vị trí đạt đúng trên ba Top 5 giữ riêng. Mô phỏng 36 nhu cầu có lỗi báo đạt sai giảm 8 xuống 0, số vị trí đúng giữ ở 122, khoảng tin cậy chênh lệch [0, 0]. Qwen còn bỏ sót ưu đãi dịch vụ và ca đặt cọc khi đổi thứ tự.
- Chạy `python reports/f02-decision/metrics.py`, `python reports/f02-decision/grade.py`, `replay.py`, `trial.py`, `market.py` theo môi trường trong báo cáo. Trong Docker với PostgreSQL 17 riêng, `python -m pytest -p no:cacheprovider -o faulthandler_timeout=40 -q --tb=short -rs tests ../tests/agent_evals -m "not live"` qua 1192, bỏ qua 2, loại 13 live. Hai ca FalkorDB chạy riêng với `HOMEMATCH_TEST_FALKORDB=1` và `python -m pytest -q tests/test_memory.py -k "original_episode or superseded_claim"` qua cả hai. Có cảnh báo Pydantic của Graphiti. Bổ sung 7 ca chặn chọn phương án sai sau đó, chạy `python -m pytest -q tests/test_decision_support.py` qua 30. Trước đó bộ Windows bị ảnh hưởng cấu hình live khi chạy fixture, đã cố định provider cho fixture chat. Kết quả hồi quy đầy đủ từ Linux Docker.
- `npm run typecheck` và `npm run test:e2e` trên stack thử `hm-decisions-7867` cổng 13073 qua lần lượt kiểm tra kiểu và 65 E2E, 20 bỏ qua. Bài chi phí dùng phản hồi có kiểm soát ở 390 và 1280 px. Chạy Ruff cho file Python thay đổi, `git -c core.safecrlf=false diff --check` và chấm lại sau sửa.

- Chạy thêm `npm run test:e2e -- listing-evidence-live.spec.ts research-adversarial.spec.ts research.spec.ts -g "live search outside|actual publisher|evidence|reassess|cancel, switch|cancel a source|reads attributed"` với LIVE_RENTAL_SOURCES=1 và Qwen cổng 17827. Qua 6/6 trên cổng 13073. [Dữ liệu 9 job](reports/f02-decision/e2e-live.jsonl) có 5 hoàn thành, 4 hủy. Tất cả lượt hoàn thành đều chạm ngân sách, chưa đủ căn cứ để tự đề nghị nới. 14 thẻ có dự toán, không thẻ nào xác minh đủ tổng chi phí.

**Mục tiêu phiên trước** — Thu bộ đối chứng tin thật có mã căn, ca âm và nhãn độc lập về phí ưu đãi, nhận cọc và tình trạng thuê để phân xử lỗi bỏ sót của Qwen trước khi xét đổi mặc định.

### Lịch sử bàn giao trước thử nghiệm

**25/12/2026 · Bản chốt Qwen3.5 4B Q4_K_M và Linked v10.** Chốt theo yêu cầu người dùng để tạm dừng phát triển P01/P02. Mốc local trước dọn `fc9948de`. [Ma trận thử nghiệm](reports/f02-reader-contest/README.md). Không tuyên bố vượt cổng chất lượng. Qwen Linked đạt 22/28 khi đủ lượt, hai lần đạt sai cho cùng tin khi thử bỏ lượt.

- F02 mặc định linked trong Python, Compose và .env.example. Loại Grounded khỏi runtime, giữ v7 đối chứng và biên nhận phân biệt phiên bản và SHA. Gỡ trọng số Gemma và Ministral đã đối chiếu SHA, 23 container thử đã dừng, 37 tag image cũ. Không thay volume dữ liệu. Lưu bản sao PostgreSQL trước triển khai.
- Trên môi trường tách biệt, docker run với PostgreSQL 17 và python -m pytest -p no:cacheprovider -o faulthandler_timeout=40 -q --tb=short -rs tests ../tests/agent_evals -m "not live" qua 1165, loại 13 live. Hai ca cần graph qua riêng khi đặt HOMEMATCH_TEST_FALKORDB=1, GRAPHITI_HOST=hm-v10-graph và chạy python -m pytest -q tests/test_memory.py -k "original_episode or superseded_claim". Một cảnh báo Pydantic ở Graphiti. npm run typecheck và npm run test:e2e trên fixture 13053 qua 63, bỏ qua 20. Ruff, git diff --cached --check và chấm lại bằng score.py đều qua. Không gọi Gemini.
- Reader hiện hữu trả HTTP 200 nhưng cả sáu lần đọc thật đầu của kiểm tra lại nhóm terms đều ReadTimeout, dừng sau bốn kịch bản. Probe 32 token đạt 5,53 token/giây. Cơ chế duyệt tự động chặn khởi động lại và mở tiến trình mới. Giữ nguyên timeout và ngân sách.

- Triển khai bằng docker compose -p homematch --env-file .env -f compose.yaml -f compose.graphiti.yaml up --build --wait --wait-timeout 180 với F02_READER_NETWORK=docker-desktop, F02_PORTAL_LOCAL_PORT=17827, F02_READER_POLICY=linked và SHA-256 của 35.gguf. API và worker xác nhận normalized, linked 10, cùng SHA. Playwright trên 3030 đăng nhập, mở chat cũ, hồ sơ, lịch sử, reload mobile và tìm chat không phát sinh ghi nghiệp vụ. Đối chiếu trước và sau có 144 hội thoại, 400 tin nhắn, 70 hồ sơ và 4 job.
- Kiểm tra sau triển khai tìm thấy trường hợp đối số task mặc định và tường minh sinh hai lớp Pydantic khác nhau. Hồi quy mới tái hiện ValueError trước sửa. Chuẩn hóa đối số trước cache, không thay nội dung gửi. Chạy python -m pytest -q tests/test_reader_comparison.py tests/test_lease_quorum.py tests/test_linked_scope.py tests/test_linked_reader.py tests/test_research_local_portal.py tests/test_mixed_reader.py tests/test_research_invariants.py tests/test_research_pilot.py tests/test_batch_binding.py -m "not postgres and not live" qua 342 sau sửa. Lấy lại 5 tin Thanh Xuân khớp hash, thử tin đầu với Qwen thật có một lượt OK, hai lượt ReadTimeout, không xác nhận tin. Không tính kiểm tra một tin này vào bảng so sánh.

Đã tiếp tục đối chiếu Qwen trên tin thật và ca mất lượt ở mục M0–M4 phía trên.

### Trước khi chốt bản phát hành

**25/12/2026 · 08:03 · F02 so sánh ba model và ba bộ đọc local.** [Kết quả, mã băm, lệnh chạy và giới hạn](reports/f02-reader-contest/README.md). Trên main a1b8ea3 có nhiều thay đổi chưa commit từ trước. Giữ Qwen đang chạy, không deploy, không push, không gọi Gemini. HTTP 3030 trả 200 và reader 17827 báo ok. Chưa kiểm thử lại giao diện.

- Thêm bộ đọc grounded trong research_linked, nối qua research_queue và research_runtime. Tách tạo payload khỏi HTTP trong research_local, tách phiên bản model trong research_intelligence và runtime, cập nhật compose, .env.example, tools/start-homematch.ps1 và README. Đã kiểm tra 20 payload trước/sau giống nhau. Có 13 ca mới trong test_reader_comparison.
- Chạy bench.py và server.py theo báo cáo, chấm bằng score.py và validate.py. 11 tin thật và 12 bài bất lợi, 360 lượt với 276 lần suy luận local trên ma trận chính. Ministral grounded có 19/28 vị trí đúng và 0 HARD sai kể cả thử mất lượt, đổi kết quả ở 12/20 cặp. Qwen linked 22/28 và 2 HARD sai khi mất lượt. Không cấu hình nào qua cổng thay mặc định. Tám tin bổ sung ở ứng viên dẫn đầu có 24/24 timeout khi đang chạy test DB, sau khi hết tải và khởi động lại tiến trình thử đạt 6/8, không timeout nhưng đổi 8/8 cặp. Chưa chấm mù độc lập.
- Windows python -m pytest tests/test_reader_comparison.py tests/test_linked_scope.py tests/test_linked_reader.py tests/test_batch_binding.py tests/test_lease_quorum.py tests/test_research_local_portal.py tests/test_mixed_reader.py tests/test_research_invariants.py tests/test_research_pilot.py -m "not postgres and not live" -q --tb=short trong backend qua 338. Docker PG17 riêng, python -m pytest -p no:cacheprovider -o faulthandler_timeout=40 -q --tb=short -rs tests ../tests/agent_evals -m "not live" qua 1162, bỏ qua hai FalkorDB, loại 13 live và một cảnh báo Graphiti. Đã dọn DB và mạng thử. Ruff check, format --check, docker compose config -q, kiểm tra cú pháp PowerShell và git diff --check qua.

**Việc ưu tiên tiếp theo** — Đo lại Ministral grounded và Qwen linked trên một tập tin mới khi chỉ một model chiếm GPU mỗi lần, tách riêng hoán vị vị trí và tải để tìm nguyên nhân mất tin trước khi quyết định đổi mặc định.

### Mốc trước · linked v10

**25/12/2026 · 07:34 · F02 linked v10, chưa qua cổng thay mặc định v7.** [Báo cáo, dữ liệu và lệnh chạy](reports/f02-evidence-10/README.md). Cây main a1b8ea3 có nhiều thay đổi chưa commit từ trước. Không deploy, push hay chỉnh dữ liệu trên localhost. HTTP 3030 trả 200. Không gọi Gemini.

- research_linked, research_local và research_runtime đánh số câu, tham chiếu dòng có duy nhất một giá tháng ở lượt kiểm tra tiền thuê, tăng version linked. Thêm hồi quy test_linked_scope và kiểm tra tính đầy đủ của log ở reports/f02-evidence-10/compare.py. Bỏ thử nghiệm đổi schema cho các tin có phí do kém ổn định.
- So với v9 trên 31 tin Trọ Hà Nội đã lọc ở sáu khu, HARD đúng trong Top 5 giữ 44/46 đủ lượt và 132/138 khi mất lượt, không có HARD sai trong mẫu, đổi thành viên khi đảo giảm 3 → 0 trên 24 cặp. Tập mới 12 tin tổng hợp còn 1 lần HARD sai khi đủ lượt và 7 khi mất lượt. Chạy từng tin vẫn sai 4/12, không lỗi vận chuyển. Có đối chứng lời hướng dẫn, bỏ ràng buộc và đọc mở. Chưa chứng minh vượt v7, chưa có chấm mù độc lập.
- Chạy python -m pytest tests/test_linked_scope.py tests/test_linked_reader.py -q --tb=short trong backend qua 92. Docker PostgreSQL 17 riêng, python -m pytest -p no:cacheprovider -o faulthandler_timeout=40 -q --tb=short -rs tests ../tests/agent_evals -m "not live" qua 1149, bỏ qua 2 FalkorDB, không chọn 13 live, một cảnh báo Graphiti. Đã dừng DB thử và gỡ mạng thử. Ruff check, format --check và git diff --check qua. Chạy Qwen local tách riêng qua các lệnh trong báo cáo. Không chạy lại UI.

**Việc ưu tiên tiếp theo** — Thử yêu cầu dẫn chứng cụ thể cho đối tượng thuê, ngoại lệ giá và trạng thái cuối trước khi gán nhãn, chấm trên tập mới có tiêu đề tự nhiên và tiêu đề mâu thuẫn trong cùng ngân sách.

### Mốc trước · linked v9

**25/12/2026 · 07:08 · F02 linked v9, giữ v7 mặc định.** [Báo cáo, nhãn và cách tái hiện](reports/f02-evidence-9/README.md). Cây main a1b8ea3 còn nhiều chỉnh sửa từ trước, không commit/push hay thay dịch vụ trên 3030. Đối chứng là bản linked v8 đã chụp vào $env:TEMP/hm-evidence-9/app trước khi sửa, xem [manifest](reports/f02-evidence-9/manifest.json).

- Sửa research_linked, research_contract, research_queue, research_intelligence, research_local, research_runtime, rent_evidence và publisher_locality. Bổ sung test_linked_scope, cập nhật test_linked_reader. Liên kết trên một đề nghị thuê được kiểm riêng, không đồng nhất căn với số câu. Kiểm tra ngoại lệ giá qua cả kỳ thuê, vai trò các phí riêng, cập nhật rút tin, receipt và retry sau mất lượt. Địa danh trùng tên ở hai cấp hành chính có thể cần xác minh. Chưa xác nhận tình trạng trống thực tế.
- Qwen local, không gọi Gemini. 35 tin Trọ Hà Nội ở sáu khu, 2 thứ tự × 4 tình huống mỗi khu. HARD đúng đủ lượt 39 → 50/52, mất lượt 111 → 150/156. HARD sai 13 → 0 gồm 5 lượt ưu đãi và 8 lượt địa bàn của hai bài. Hoàng Mai giữ riêng đúng 40/40 vị trí nhưng đổi thành viên 3/4 cặp. Còn sót tin có phí ở Cầu Giấy và mất một ca đúng khi đủ lượt ở tập tổng hợp giữ riêng. Chưa chấm độc lập hay chứng minh vượt v7.
- Docker PostgreSQL 17 cô lập, từ /app chạy python -m pytest -p no:cacheprovider -o faulthandler_timeout=40 -q --tb=short -rs tests ../tests/agent_evals -m "not live" qua 1145, bỏ qua 2 FalkorDB, không chọn 13 live, một cảnh báo Pydantic từ Graphiti. Sau khi chuyển kiểm tra kỳ giá lên trước và giới hạn đánh giá phí đúng bài, chạy lại python -m pytest -q tests/test_linked_scope.py tests/test_linked_reader.py tests/test_lease_quorum.py tests/test_research_pilot.py tests/test_research_invariants.py tests/test_batch_binding.py qua 265 cả Windows và Docker. Ruff check và format, git diff --check qua. Không chạy lại UI hoặc E2E full. HTTP localhost:3030 trả 200.

**Việc ưu tiên tiếp theo** — Đánh giá độc lập độ ổn định của việc phân bổ phí, tiền cọc và tiền thuê khi hoán vị tin trên một tập mới có nhiều ca âm trước khi đổi mặc định.

### Trước khi sửa liên kết căn và ngoại lệ giá

**25/12/2026 · 06:37 · Đã thử nghiệm F02 linked và sửa điều phối Qwen, Retry-After F01. Giữ v7 mặc định.** [Kết quả, giới hạn và lệnh tái hiện](reports/f02-linked/README.md). Đã chụp backend/app trước sửa tại $env:TEMP/hm-v8-verification và lưu manifest băm. Không đổi dịch vụ thật, không commit/push. Các container test đã dừng, 3030 trả 200. Cây main a1b8ea3 có nhiều thay đổi chưa commit từ trước.

- Sửa chat_model, chat_middleware, chat, chat_research, research_local, research_intelligence, research_runtime, research_contract, research_scheduler và research_queue. Thêm research_linked cùng test và phép đo. Test khởi động chat, Gemini và đăng nhập Playwright được bổ sung. Chuyển bản thử qua F02_READER_POLICY=linked trên môi trường cô lập. Hai job tranh slot vẫn có thể làm một lần HTTP timeout nếu bỏ admission. Trong lần đo có admission cả hai hoàn thành. Chưa chứng minh cold start.
- Docker PostgreSQL 17 cô lập, từ /app chạy python -m pytest -p no:cacheprovider -o faulthandler_timeout=40 -q --tb=short -rs tests ../tests/agent_evals -m "not live" qua 1.073, 2 bỏ qua và 13 live không chọn. Chạy riêng tests/test_memory.py -k "local_graphiti_retrieval or recall_distinguishes" với FalkorDB test qua 2. Trong web chạy npm.cmd run build, npm.cmd run typecheck và npm.cmd run test:e2e, 63 qua mặc định. Sau cấu hình lại test, thêm 8 nguồn/bản đồ qua, còn 12 tùy chọn. Ruff check, format, git diff --check qua. Không gọi Gemini live.
- Trên 6 tin giữ riêng, mất một lượt đạt 15/18 so với 0/18, đủ lượt đạt 4/6 so với 6/6, biến động khi đảo thứ tự. Trên 6 bài Thanh Xuân, với 4 bài thường, HARD 4 → 8/8 khi đủ lượt, 4 → 4/8 khi mất lượt 2. Một bài ưu đãi tháng vẫn được gắn đạt theo giá thường 3/4 lượt. Chưa qua gate thay thế, chưa có chấm mù độc lập.

**Việc ưu tiên tiếp theo** — Kiểm chứng sự tương ứng giữa các cách gọi cùng căn ở nhiều câu và phạm vi thời gian áp dụng giá trên tập độc lập trước khi xét lại việc thay v7.

### Mốc trước bản thử linked

**25/12/2026 · 05:43 · Đã chuyển localhost:3030 sang bộ đọc F02 mới theo yêu cầu.** API 4ab0b95235c7 và worker aec19b7a434c chạy normalized, corroborated, phiên bản 7. Đối chiếu 55 tệp Python của API với backend/app đều trùng. Docker build từ cây làm việc main a1b8ea3 gồm cả thay đổi backend tồn tại từ trước, chưa commit/push. Không thay container web, DB, FalkorDB, không chạy seed hoặc migration. Đã giữ image API và worker cũ với tag before-f02-v7-0fa17216 và before-f02-v7-bb35c096. Không xóa tài liệu thí nghiệm và dữ liệu cũ.

- Đồng bộ mặc định tại compose.yaml, .env.example, research_runtime, cập nhật README và tools/start-homematch.ps1. Gộp các hàm đọc cờ cũ vào ReaderPolicy, bỏ hằng phiên bản chụp lúc import, chuyển bộ kiểm chứng về research_contract và phần tách câu dùng chung về research_binding. Sửa research_local, research_scheduler, research_intelligence, research_queue, research_reassessment và các test liên quan. Giữ các chế độ so sánh rõ tên. Chuyển nhu cầu ở ghép, tổng phí, giá thiếu đơn vị và tin đơn chưa xác định kỳ thuê sang luồng đọc chi tiết. Không dùng hết lượt kiểm tra cuối cho một tin đơn đã đọc. Giữ tin đã rút và địa danh mơ hồ ngoài Top 5.
- Trước chuyển mặc định có 1.050 test qua với PostgreSQL. Lần chạy đầu sau đổi còn 15 lỗi, gồm các giả định cũ về lượt đọc, vị trí mơ hồ và các ca dùng chung hàng đợi sau khi test phục hồi dừng giữa chừng. Sau sửa, Docker PostgreSQL 17 cô lập chạy từ backend `python -m pytest -v --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m "not live" -rs` exit 0, 1.055 qua, 2 bỏ qua đã chạy riêng FalkorDB đều qua, 13 live không chọn. 39 test_lease_quorum qua. Ruff check, format --check backend/app backend/tests và git diff --check exit 0. Còn cảnh báo graphiti_core và Git về kết thúc dòng. Chạy lại 3 lệnh replay trong [báo cáo trước](reports/f02-lease-1225/README.md) và so từng kết quả, 56/56 trùng Top 5, HARD và danh sách bỏ sót.
- Từ repo gốc, đặt F02_READER_NETWORK=docker-desktop và F02_PORTAL_LOCAL_PORT=17827 trong tiến trình triển khai. Chạy `docker compose --project-name homematch --env-file .env -f compose.yaml -f compose.graphiti.yaml build api worker`, sau đó cùng cấu hình `up -d --wait --wait-timeout 100 --no-deps --no-build api worker`. Exit 0, web 200. Đăng nhập qua proxy web trước và sau khi đổi, sáu phản hồi của phiên đăng nhập, danh sách 22 hội thoại, hồ sơ current_search / persistent / effective và lịch sử job có cùng checksum. Đã thoát phiên kiểm tra. Toàn DB giữ 6 tài khoản, 144 hội thoại, 70 hồ sơ, 400 tin nhắn, 4 job hoàn tất.
- Smoke từ trong container API với Qwen thật, ba tin tổng hợp trong bộ nhớ, không ghi DB. Lần đầu local_disposition timeout sau 6.069 ms, lần đọc lại và kiểm chứng còn lại không đủ căn cứ, trả rỗng. Chạy lại cùng dữ liệu và đảo thứ tự đầu vào đều chọn đúng phòng nguyên căn nhiều giường, loại tin nhượng chỗ và tin đã cho thuê. Tối đa 3 lượt mỗi lần. Không dùng Gemini, không đo lại tin thật, không chạy UI bằng trình duyệt hoặc E2E từ chat.

**Việc ưu tiên tiếp theo** — Tách thời gian chờ Qwen khỏi thời gian sinh ở lần đọc đầu sau khi nghỉ, khắc phục việc rơi tin đúng khi thiếu một lượt và đo lại recall với cùng ngân sách.

### Mốc trước khi chuyển mặc định


**25/12/2026 · 05:33 · Qwen và xác nhận tiền thuê khi mất lượt.** [Số liệu, nguồn và lệnh tái hiện](reports/f02-lease-1225/README.md). Bổ sung research_contract.py, test_lease_quorum.py, thay research_queue, research_intelligence, research_local, research_terms, research_runtime, research_reassessment, chat_research, README và cách lập khóa cache của reports/f02-tenure-1225/matrix.py để hỗ trợ dữ liệu lồng. Chỉ bật thử bằng F02_READER_POLICY=corroborated, phiên bản bằng chứng 7 tách khỏi 6 mặc định. Main a1b8ea3 còn nhiều sửa đổi chưa commit từ các phiên trước. Chưa deploy, chưa đổi 3030, không gọi Gemini.

Giữ ba lượt và timeout gốc. Đã chặn ca nhượng chỗ đảo thứ tự trong 8/8 phép thử nhưng nhóm này khi mất lượt chỉ giữ 0/18 cơ hội đúng. Trên 14 tin tổng hợp giữ riêng, không gây lỗi đạt HARD 12/12. Khi mất lượt, HARD 0 → 11/36, sai Top 5 1 → 0 nhưng số đúng trong Top 5 31 → 11/36. Với 12 bài từ Trọ Hà Nội ở hai quận, mất lượt có 42 xác nhận HARD đúng so với 0, Top 5 đúng 54 → 44, báo riêng một bài khuyến mại. Đây là số lần xuất hiện lặp, chưa có người chấm độc lập. Chưa chạy lại UI hay E2E toàn hệ thống.

Exit 0 cho python -m pytest -v --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m "not live" -rs từ backend trong Docker PostgreSQL 17 cô lập (1.050 qua, 2 bỏ qua đã chạy riêng trên FalkorDB đều qua, 13 không chọn), 36 ca test_lease_quorum, score.py, ruff check và ruff format --check backend/app backend/tests reports/f02-lease-1225 reports/f02-tenure-1225/matrix.py, git diff --check. Còn cảnh báo Pydantic từ graphiti_core và cảnh báo kết thúc dòng Git có sẵn.

**Ưu tiên tại thời điểm đó** — Đo phương án kiểm chứng quan hệ tài sản và giá bằng hai lần đọc độc lập có trích dẫn ngay khi mất một lượt, thay điều kiện vị trí đang kéo giảm recall, giữ giới hạn và chấm lại ca relocation cùng một tập mới trước khi đổi mặc định.

### Mốc trước đợt đối chiếu quyền thuê


**25/12/2026 · F02 khi Qwen đọc phòng có nhiều giường và bị mất một lượt.** [Phương pháp, bảng đo, lệnh và tệp JSONL](reports/f02-tenure-1225/README.md). Đã thay research_queue.py, research_offer_reader.py, research_intelligence.py, research_runtime.py, thêm test_reader_loss.py và reports/f02-tenure-1225. Phân biệt quyền thuê với đồ đạc, phục hồi theo nhóm khi mất lượt, giữ phạm vi có căn cứ riêng với giá và dùng lượt trống để phủ quyết sau lỗi đọc sâu. Cache v6. Không tăng timeout, số lượt hoặc tự bật hybrid. Main a1b8ea3 có nhiều thay đổi sẵn chưa commit. Không deploy, không chạm dữ liệu 3030, không gọi Gemini.

Exit 0 cho backend và agent_evals với PostgreSQL 17 tạm (1.014 qua, 2 bỏ qua chạy FalkorDB riêng đều qua, 13 live không chọn), Ruff check và format, git diff --check. Qwen3.5 4B Q4_K_M local. Tập giữ riêng đầu khi chủ động mất đúng một lượt tăng 16/36 → 31/36, 0 lọt. Tập bổ sung 24/36 → 36/36 nhưng cùng một bài nhượng chỗ xuất hiện sai 3 lần thay vì 2 khi đảo vị trí. Tập kiểm tra cuối 14/18 → 18/18 không lọt. Đây là lượt lặp trên bài tổng hợp, không phải số phòng thật. Không có HARD sai trên các ma trận chính. Lúc mất lượt, bản mới chỉ khôi phục ứng viên chưa xác minh. Giá tuần đã bị loại trong kiểm tra lại. Còn sai lệch theo vị trí và tình huống bỏ sót phòng gia đình. Chưa kiểm thử lại UI hoặc thị trường thật trong phiên này.

**Ưu tiên tại thời điểm đó** — Đối chiếu bộ đọc với nhãn quyền thuê cấp phòng do người độc lập chấm, gồm tin nhượng một phần chỗ ở và tin cho thuê nguyên phòng nhiều giường, giữ nguyên ngân sách và yêu cầu không tăng tin sai trước khi phát hành.

### Mốc trước đợt đo phục hồi Qwen

**25/12/2026 · Kiểm thử bất lợi P01 và P02.** [Báo cáo, lệnh và số đo](reports/redteam-1225/README.md) cùng [47 dòng đối chiếu](reports/redteam-1225/runs.jsonl). Main a1b8ea3 còn nhiều thay đổi chưa commit từ trước. Chỉ chạy ở stack tạm 13482 và 13486, đã dọn. Không deploy, không đổi mặc định standard và không tác động dữ liệu 3030. Trang 3030 phản hồi HTTP 200.

Web sửa use-chat.ts, chat-drafts.ts, tab-storage.ts và thử lại aqua-calm.spec.ts. Xử lý dữ liệu khôi phục hỏng, phiên mất mạng và dọn nháp theo tài khoản. Backend sửa research_queue, research_local, research_intelligence, research_offer_reader, research_runtime và research_reassessment. Bằng chứng phiên bản 5, trích dẫn đúng tin, kiểm tra rút tin riêng, giữ kết quả lần đọc cuối khi worker phục hồi. Test đổi ở test_evidence_boundaries, test_normalized_research và test_reader_adversarial. Có ba bộ tin tổng hợp trong reports/redteam-1225.

Exit 0 cho backend với PostgreSQL 17 (987 qua, 2 ca FalkorDB qua riêng, 13 live không chọn), Playwright mặc định 63 qua và 20 opt-in bỏ qua, chạy riêng 8 ca nguồn/bản đồ thật và 3 ca runtime live qua. Hai lượt Gemini có tổng cộng 2 HTTP attempt. Ba seed điều hướng qua, typecheck, Ruff check và format 110 file, git diff --check qua. Có cảnh báo Graphiti và xuống dòng. Số đo nguồn thật, thứ tự bản thử và phạm vi chưa chạy ghi trong báo cáo.

Hybrid cuối trên mixed có 4/4 ứng viên phù hợp, 1 HARD, không lọt sai. Holdout hồi quy cũ 9/9, 2 HARD. Nhóm tenure mới 2/3, 1 HARD. Standard trên unseen 4/5, 2 HARD. Một lượt đọc không khả dụng giảm recall standard trên mixed. Đã loại bản chỉ sửa mô tả nội thất vì chấm HARD nhầm tin đã có khách. Mẫu nhỏ, chưa đủ căn cứ đổi mặc định.

Mục tiêu của phiên trước là kiểm tra quyền thuê riêng và tình trạng rút tin khi đảo thứ tự và mất một lượt đọc ở ngân sách ba lượt.

### Mốc trước đợt kiểm thử bất lợi

**25/12/2026 · Gemini và F02 hybrid.** [Phân tích, bằng chứng và tái lập](reports/f02-hybrid-1225/README.md). Main a1b8ea3 còn thay đổi chưa commit từ nhiều phiên. Lượt này chạm chat.py, chat_model.py, chat_middleware.py, gemini_wire.py, research_queue.py, research_intelligence.py, research_offer_reader.py, research_local.py, research_runtime.py, research_scheduler.py, test_gemini_agent.py, test_hybrid_reader.py, README, .env.example và báo cáo. Không đổi default standard, chưa triển khai lên 3030.

Đã tái hiện lỗi UI lưu được nhưng không tìm do tham chiếu tin mới bị biến thành chuỗi JSON. Sửa hợp đồng sinh, giữ kiểm tra trích dẫn cũ, giảm 546 token đầu vào ở ca lặp lại. Ghi mốc TCP, TLS, gửi body và nhận phản hồi, không kéo dài deadline. Không có dữ liệu đủ chi tiết từ chín timeout trước để quy lỗi cho quota hay mạng. Lượt mới có một lỗi E2E trước sửa, Tây Hồ, tổng chi phí và tiền phòng riêng qua sau sửa. Tổng 6 HTTP attempt gồm chẩn đoán. Sau ca UI cuối đã đưa kiểm tra địa danh mơ hồ lên trước bước đọc giá. Chạy lại snapshot ở cùng khu chưa rõ tỉnh tốn 0 Qwen, thêm tên thành phố có 3 tin cần xác minh, 0 HARD. Một lượt đọc local không khả dụng trước khi phục hồi.

Qwen local, cùng 136 lượt đọc logic và 18 lần gọi trên sáu nhu cầu mỗi nhánh. Compact 18 lượt tin / 5 HARD, coverage 26 / 1, hybrid 26 / 5. Giữ số HARD từng ca. Holdout tổng hợp 27 tin, recall 6/9 → 8/9, precision 6/7 → 8/8, HARD đúng 1 → 2 so với compact. Còn bỏ sót phòng có giường tầng cho gia đình. Chưa xác nhận được số căn vật lý hoặc ưu thế thống kê. Không dùng kết quả này để thay mặc định.

Exit 0 cho PostgreSQL 17 với 972 qua, FalkorDB 2 qua riêng, 13 backend live loại, có cảnh báo Graphiti. Playwright 61 mặc định qua và 20 opt-in bỏ qua, 8 tích hợp thật chạy riêng với hybrid qua. Ruff check và format 111 file qua, git diff --check qua. Các lệnh cụ thể và phạm vi trong báo cáo.

**Việc ưu tiên tiếp theo** — Kiểm tra độc lập khả năng phân biệt thuê cả phòng có nội thất với thuê giường trên các họ tin mới, giữ nguyên giới hạn ba lượt và kiểm tra lại HARD từng truy vấn trước khi cân nhắc đổi mặc định.

### Mốc trước thử nghiệm hybrid

**25/12/2026 · E2E, kiểm thử bất lợi và thử nghiệm coverage.** [Phân tích, kết quả từng ca và lệnh chạy](reports/f02-ranking-1225/README.md). Main a1b8ea3 có thay đổi trước đó, chưa commit, chưa triển khai lên 3030. Bốn module thay đổi gồm research_queue, research_runtime, research_ranking và research_intelligence. Thêm test_screen_coverage, báo cáo, README và .env.example. Bản coverage thử hai nhóm và một kiểm tra độc lập, không tăng ba lượt. Giữ standard mặc định. Có 14 test mới cho đọc nhiều trang, bằng chứng giá, lời từ chối và khôi phục.

Exit 0 cho PostgreSQL 952 qua, 2 FalkorDB qua riêng, 13 backend live loại, cảnh báo Graphiti. Ruff 110 file và git diff --check qua. Playwright 61 mặc định và 8 tích hợp qua. Nhóm Gemini exit 1, ba qua và tám MODEL_DEADLINE. Không tạo được dữ liệu thật để chạy replay thứ tự lựa chọn. Tổng 72 qua, 8 lỗi, 1 chưa chạy. Tính cả lần tạo dữ liệu có 11 HTTP attempt theo agent_runs. Không thấy HTTP status ở chín lượt quá hạn, chưa xác định được lỗi ở nhà cung cấp hay mạng.

Hai nhóm mới với Qwen local có precision 3/6 → 5/5, recall 3/6 → 5/6 cho tin đáng xem. Ba truy vấn thật 8 → 15 lượt tin, đủ HARD 2 → 0. Tất cả 15 còn thiếu RENT_BASIS. Không coi là chứng minh vượt trội hay đủ điều kiện thay bản mặc định.

**Việc ưu tiên tiếp theo** — Tách thời gian chờ phản hồi Gemini khỏi thời gian xử lý P01 trên một lượt có yêu cầu ghi hồ sơ, giữ deadline và giới hạn gọi hiện tại.

### Trước đợt đo coverage

**25/12/2026 · Refactor P01, P02, web và benchmark.** [Chi tiết thay đổi, lệnh và giới hạn](reports/refactor-1225.md). Mốc so là bản đang sửa trên main a1b8ea3, giữ thay đổi trước, chưa commit hoặc deploy. Tách chat_middleware, chat_prompts, chat_completion khỏi chat_model và chat. Tách research_actions khỏi research_scheduler, gom đối chiếu giá ở research_binding, dùng chung cấu hình reader và địa lý. Tách dashboard và use-workspace-data, bỏ CSS, export và import dư, bật kiểm tra TypeScript. Gom đăng nhập test vào sign-in và quy trình nạp benchmark vào f02_trial_setup.

Exit 0 cho backend 938 qua, 2 FalkorDB qua riêng, 13 live loại, một cảnh báo Graphiti. Trùng kết quả từng ca backend và Playwright mặc định trước/sau, 696 đối chiếu giá và 300 snapshot. Playwright 61 mặc định và 8 bật riêng qua, 12 chưa chạy. Không gọi Gemini. Build web, typecheck, Ruff check và format trên 108 file, git diff --check qua. Quét rộng tools còn I001 và C408 trong bộ chấm cũ đã khóa. Đã dừng stack tạm, bản cũ 3030 trả 200.

**Việc ưu tiên tiếp theo** — Đo nguyên nhân timeout Qwen khi nhàn và khi có tải với cùng ngân sách ba lượt đọc ở ca bỏ lọc vùng.

### Trước refactor

**25/12/2026 · Kiểm thử gián đoạn P01, P02 và UI.** [Số đo, lệnh và hạn chế](reports/f02-red-final-1225/README.md). Trên main a1b8ea3 giữ nguyên thay đổi cũ, chưa commit hoặc deploy. Sửa chat.py kiểm deadline khi kết thúc, research_intelligence chặn phản hồi quá hạn, rent_evidence, research_binding, research_normalize và research_queue kiểm giá mâu thuẫn cả tiêu đề và mô tả. Sửa use-chat, chat-drafts và conversation-pane cho từ chối, hai nháp, Stop đến chậm. Sửa start-homematch.ps1 kiểm reader từ API và sửa kiểu abstain trong challenge.py. Test tại test_chat, test_evidence_boundaries, test_price_disagreement, aqua-calm và a2a.

Exit 0 cho pytest offline 938 qua, 2 FalkorDB chạy riêng qua, 13 live loại, 1 cảnh báo Graphiti. Ruff check và format --check 104 file, build Next, npm.cmd run typecheck, git diff --check, score.py qua. Playwright mặc định 61 qua 20 bỏ qua, chạy riêng thêm 8 ca qua với nguồn thật, A2A, hủy và đổi vùng, bản đồ và hai scope. Qwen 11/11 khi đọc bình thường, 7/11 khi vừa mất lượt đầu vừa timeout thêm. Chưa chạy 12 ca Playwright khác, không dùng Gemini. Stack tạm đã dừng. 3030 cũ vẫn trả HTTP 200.

Ca đối chứng cho lượt đo tiếp theo là bỏ lọc vùng có 14/20 tin vượt sức chứa.

### Các lượt trước, chỉ dùng để đối chiếu

**25/12/2026 · F02 tìm lại hai tin bị thiếu.** [Báo cáo, bằng chứng và lệnh](reports/f02-recall-1225/README.md). Sửa research_queue, research_binding, research_local, research_intelligence. Thêm test_mixed_reader và báo cáo f02-recall-1225. Giữ thay đổi chưa commit của các phiên trước, chưa triển khai. Bản chính localhost 3030 a1b8ea3 trả 200. Tách gói kiểm chứng khi tin dài không được đọc, gắn giá quy đổi vào đúng hai dòng nguồn và kiểm phép nhân. Giữ trạng thái cần xác minh. Không tăng trần 3 lượt, không gọi Gemini.

Chạy lại 24 truy vấn Qwen local với mã băm khớp và nhãn cũ đã khóa. Recall chính từ 14/19 lên 16/19 bằng Git. Toàn tập từ 54/62 lên 56/62. Đây là hồi quy có dùng hai ca để phát triển. Không mất tin cũ. Truy vấn 2 ReadTimeout khiến số khẳng định đủ từ 5 còn 4. Truy vấn 16 vẫn có local_statement thiếu nội dung. Còn một tin chưa rõ địa bàn trong Top. Red team 6 ca quy đổi qua. PostgreSQL riêng, python -m pytest -q --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m 'not live' -rs exit 0, 922 qua, 2 FalkorDB bỏ qua, 13 live loại, 1 cảnh báo. Bổ sung kiểm cọc và trần, chạy lại riêng test_mixed_reader 11 qua. Ruff check và format --check qua, git diff --check chỉ cảnh báo LF/CRLF. Chưa chạy E2E UI.

**Việc ưu tiên tiếp theo** — Kiểm chứng cách giữ bằng chứng giá khi lượt sàng lọc chậm hoặc local_statement trả thiếu nội dung trong cùng ba lượt, trên tập mới chưa dùng để sửa. Phần dưới là lịch sử.

**25/12/2026 · Harness F02, thử nghiệm compact.** [Báo cáo, quy ước, lệnh và số đo](reports/f02-harness-1225/README.md). Sửa research_queue, research_intelligence và research_local. Thêm tests/test_batch_recovery.py và báo cáo f02-harness-1225. Giữ thay đổi cũ M0–M4, QA và đọc nhóm bên dưới. Chưa commit, chưa triển khai. Web 3030 trả 200, image a1b8ea3. Không dùng Gemini. Qwen local đọc nhóm giá cấu trúc từ 2/6 lên 6/6 hai chiều. Năm nhóm tổng hợp mất lượt đầu hoặc trả toàn không chắc giữ 11/11 ở mức cần xác minh. Hai nhóm bổ sung giữ 3/4, không lọt giường ở bản cuối. Giới hạn 3 lượt, tính luôn lượt lỗi.

24 truy vấn mù nội bộ, 183 yêu cầu nguồn, không kích hoạt phục hồi tự nhiên. Trước và sau cùng 54 cặp hữu ích, Git 52. Sau loại cụm từng gặp còn 14, 14 và 16. Một tin chưa rõ quận trong Top compact. Riêng 8 truy vấn tiêm lỗi lần đầu trên tin thật, 78 yêu cầu mạng, tăng từ 3 lên 22 cặp hữu ích, số xác nhận giảm 2 xuống 0. Không thay mặc định. Chưa có giám khảo độc lập và chưa đo server còn bận sau timeout.

Test_batch_recovery 10 qua. Đợt Docker dùng nhầm image release thiếu num2words đã dừng 137. Dùng lại hm-m04-backend:trial đúng dependency, PostgreSQL 17 riêng, python -m pytest -q --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m 'not live' -rs exit 0, 911 qua, 2 FalkorDB bỏ qua, 13 live loại, 1 cảnh báo. Ruff check và format --check 104 file qua. git diff --check chỉ cảnh báo LF/CRLF. Không chạy UI E2E.

**Việc ưu tiên tiếp theo** — Kiểm chứng phân bổ ba lượt cho nhóm pha trộn giá trong mô tả và giá có cấu trúc, bắt đầu từ hai cặp BUDGET ở truy vấn 3 và 9. Phần dưới là lịch sử.

**25/12/2026 · F02 đọc nhóm, giữ bản chính a1b8ea3.** [Báo cáo, lệnh và dữ liệu ẩn danh](reports/f02-group-reader-1225/README.md). Chưa commit, chưa triển khai. Giữ các thay đổi M0–M4 và QA cũ bên dưới. Đã sửa research_queue, research_local, research_intelligence, thêm test_batch_binding, cập nhật test_paired_pilot và hai công cụ f02_paired_pilot, f02_pilot_score. Tách mã tin khỏi số dòng và rà lại giá nguồn có cấu trúc để đề xuất có điều kiện. Không nâng PUBLISHED_ONLY thành đạt HARD. Pilot cũ 28 so với 64 có 26 cặp chung, 38 mất, 2 thêm. Không đủ vết gán nguyên nhân cho toàn bộ 38.

Hai đợt × 24 truy vấn × 3 nhánh dùng chung phản hồi nguồn, 365 yêu cầu thật, Qwen local, 0 Gemini. Sau khi sửa ở đợt 1, đợt xác nhận có 59 cặp hữu ích so với 21 trước sửa và 66 Git. Sau loại cụm từng gặp còn 34, 1 và 39 tương ứng. Chấm mù nội bộ trên bằng chứng rút gọn, thiếu người chấm độc lập và mã căn xác thực. Red team giữ 5/5 khi sàng lọc thành công, có lần còn 2/5 khi local_screen UNAVAILABLE. Nhóm tin hỗn hợp có giá cấu trúc chỉ giữ 2/6, không lọt ca sai trong mẫu. Không bật compact mặc định.

Exit 0 cho python -m pytest -q --tb=short -o faulthandler_timeout=40 tests ../tests/agent_evals -m 'not live' -rs trong Docker với PostgreSQL riêng, 901 qua, 2 FalkorDB bỏ qua, 13 live loại, 1 cảnh báo. Ruff check và format --check qua 104 file. git diff --check chỉ cảnh báo LF/CRLF. Web localhost 3030 trả 200, image a1b8ea3. Chưa chạy lại UI trong phiên này.

**Việc ưu tiên tiếp theo** — Kiểm chứng cách phục hồi khi sàng lọc cả nhóm trả OTHER hoặc UNAVAILABLE trong ba lượt model, giữ kiểm chứng giá, loại thuê và tin đã rút. Phần dưới là lịch sử.

**25/12/2026 · M0–M4 thử nghiệm trên main a1b8ea3, chưa phát hành.** [Báo cáo, lệnh và giới hạn](reports/m04-a1b8ea3/README.md). Giữ lại phần kiểm định trước đó và thư mục reports/qa-a1b8ea3-2026-12-24 chưa commit. Workspace sửa P01 (chat, chat_model, gemini_wire), P02 (bằng chứng, reader, queue, scheduler, runtime, chấm lại), UI thẻ tin, Compose, dependency và lock backend, bổ sung kiểm thử, công cụ pilot và báo cáo. Không thay đổi localhost 3030. P01 live có WAIT thiếu căn cứ, sau sửa trả lời ngân sách sinh 1 job và hoãn 0, cả hai có yêu cầu chờ thật. 9 HTTP Gemini tính cả chẩn đoán. PostgreSQL chặn cạnh tranh hai tab. Qwen nhóm giữ 3/5 tin riêng, đọc lẻ 5/5, vẫn bỏ sót tiền gộp kỳ, phí theo người và số nói tắt. Trong 24 truy vấn mù nội bộ, compact có 28 cặp hữu ích sơ bộ so với 64 trên frozen, 20 trên safety và 9 trên rotation. Không bật compact mặc định. Thiếu holdout độc lập cho bản cuối, kiểm live P01 có mặc định và đo cold/warm. Có ReadTimeout khi sàng lọc dù luồng vẫn hoàn tất.

Kiểm tra exit 0 cho Ruff, pytest offline trong Docker 888 qua, 2 graph qua riêng, 13 live loại khỏi lệnh chính, npm run typecheck trong image, npm run test:e2e với fixture 56 qua 20 bỏ qua, bộ Playwright 3 ca nguồn thật qua riêng, git diff --check chỉ cảnh báo LF/CRLF. Sửa lỗi thu thập do trộn môi trường graph bằng cách chạy riêng. Các ca chạy thêm, test lỗi và quyết định giữ bản cũ ghi trong báo cáo.

**Việc ưu tiên tiếp theo** — Đo và sửa mất tin đủ căn cứ ở bước đọc nhóm, đối chiếu theo từng tin với đọc lẻ, bảo toàn đối tượng thuê và thời điểm giá, rồi mới khóa holdout mới. Phần dưới là lịch sử.

**24–25/12/2026 · Kiểm định main a1b8ea3.** [Báo cáo, lệnh, giới hạn và các ca tái hiện](reports/qa-a1b8ea3-2026-12-24/README.md). Không đổi mã sản phẩm. Thêm báo cáo, JSON kết quả đã lọc và hai script chẩn đoán trong reports/qa-a1b8ea3-2026-12-24, chưa commit. Ruff, typecheck, validate-only 111 hội thoại qua. Pytest trên PostgreSQL riêng exit 0 với 844 qua, 2 FalkorDB qua riêng, 13 pytest live không chạy. 12 ca job_probe qua, nhưng assertion không chấm hết chất lượng. Redteam cũ không chạy được vì fixture lỗi thời, dùng bản chuyển đổi riêng và kiểm lại. Playwright 74/76 qua khi gộp các stack, hai ca pending-search exit 1 ở dòng 51. Tiếp tục bằng UI trên cùng hai thread, 4 triệu được ghi nhưng 0 job, hoãn 0 job. 17 HTTP attempts P01 trên stack live, chưa gồm Graphiti. Qwen 5/10 phép đáng ra đạt được xác nhận, 0 PASS sai trên mẫu 32 phép. Thử mới theo nhóm có 3/8 vị trí sai đối tượng hoặc giá, đều thuộc diện cần xác minh. Đã dọn các stack, volume và DB kiểm thử tạm. 3030 HTTP 200 và reader ok, số hàng dữ liệu chính không đổi. Log chẩn đoán cục bộ ở %TEMP%/hm-a1b8-qa-1224.

**Việc ưu tiên tiếp theo** — Truy vết quyết định Gemini và bằng chứng qua chuyển đổi directive đến pending_search, khắc phục mất yêu cầu chờ và kiểm lại cả hai nhánh với ngân sách mặc định lẫn hồ sơ sạch. Phần dưới là lịch sử.

**24/12/2026 · Đóng gói bản chính thức từ codex/architecture-verification cho main.** Người dùng yêu cầu commit, merge fast-forward nếu có thể, push main và đồng bộ localhost:3030. Điểm gốc 4eb7ed0. Bộ phát hành gồm P01, F02 normalized, UI, migration, công cụ, kiểm thử và báo cáo. Loại khỏi Git 7 tệp đánh giá theo từng tin có địa chỉ, giữ cục bộ ở worktree nghiên cứu. File cấu hình và model nằm ngoài Git. Kiểm tra trước phát hành tại worktree bằng Ruff check app tests, pytest -q tests/test_research_local_portal.py tests/test_source_scope.py tests/test_normalized_research.py tests/test_offer_replay.py ../tests/agent_evals -m 'not live' --tb=short, npm run typecheck và git diff --cached --check đều exit 0. Pytest 101 qua và 4 bỏ qua. Bộ đầy đủ và giới hạn chấm mù ghi bên dưới. Mã chính thức lấy từ git rev-parse origin/main, đối chiếu nhãn org.opencontainers.image.revision của container và mã nguồn trong image. Sau khi đồng bộ, khởi động lại từ checkout main bằng ./tools/start-homematch.ps1 -EnvFile ./.env. Giữ nguyên project homematch và hai volume hiện có.

**Việc ưu tiên tiếp theo** — Đo sàng lọc Qwen trên tập tách cụm mới ở cả trạng thái nguội và nóng, ghi riêng timeout, bỏ lọt giường và giữ nhầm phòng riêng khi có phí theo đầu người. Phần dưới là lịch sử.

**24/12/2026 · F02 normalized là mặc định chính thức trên localhost 3030 theo yêu cầu người dùng.** Chạy tại worktree codex/architecture-verification, từ 241 lên 242 mục Git chưa commit. Không merge, push hay thay checkout main. Thay research_runtime, research_pilot, research_local, research_scheduler, research_ranking, compose.yaml, .env.example, README, tools/start-homematch.ps1 và kiểm thử liên quan. Giữ engine của job cũ, dùng baseline cho job thiếu engine. Giữ tin có giá tháng cùng thành phố khi chưa xác định được khoảng cách tới điểm đến trong diện cần xác minh. Mâu thuẫn địa chỉ cùng mã căn chỉ để rà. Sửa fixture thiếu thời điểm quan sát và xét cả địa danh mơ hồ. Không thêm quy tắc từ khóa.

- Đã sao lưu PostgreSQL bằng pg_dump -Fc và kiểm tra danh mục pg_restore -l. Bản sao ở %LOCALAPPDATA%/HomeMatch/backups/before-norm-20261224-201812.dump, giữ image cũ với tag before-normalized-1224. docker compose --project-name homematch --env-file D:/homematch/.env -f compose.yaml -f compose.graphiti.yaml build thành công. Chạy ./tools/start-homematch.ps1 -EnvFile D:/homematch/.env thành công, sau khi bật Docker Desktop có thể gọi & "$env:LOCALAPPDATA/HomeMatch/Start-HomeMatch.ps1". Không chạy Compose từ checkout main cũ. Giữ volume homematch_db-data và homematch_memory-graph. Migration 0002 tới 0004_research_jobs, trước và sau nâng cấp đều 139 thread, 396 tin, 69 hồ sơ, 115 receipt trước các chat thử. Kiểm tra từ worker normalized HTTP 200. F01 Gemini live, Graphiti, F02 Qwen3.5-4B local. Đặt F02_RESEARCH_ENGINE=baseline khi cần quay lại cho job mới, giữ nguyên schema.
- Backend .venv/Scripts/python.exe -m pytest -q -rs tests ../tests/agent_evals -m 'not live' --tb=short trên PostgreSQL 17.12 lần đầu 3 lỗi, sau sửa 844 qua exit 0, 2 bỏ qua FalkorDB, 13 live loại, 1 cảnh báo Graphiti. Thử riêng pytest -q tests/test_memory.py --tb=short với FalkorDB tạm qua 21 kể cả hai ca trên, bỏ một ca Gemini. Ruff check backend/app backend/tests, format --check năm module, uv lock --check --offline, uv pip check --offline, typecheck web và git diff --check qua. Đã dừng DB, graph và stack thử. Log tạm trong %TEMP%/hm-release-norm-1224.
- npm run test:e2e trên 13048 (fixture chat, bật nguồn thật) lần đầu 61 qua, 13 bỏ qua và 2 lỗi. Cấp DEMO_PASSWORD của stack cho runner, sửa timeout tổng của bài có hai lần poll 60 giây. Chạy lại 2 bài qua trên image mới. journey-live.spec.ts qua với 2/5 tin có ghim và đường đi bộ, xe máy. Trên 3030 hai ca live chat-research.spec.ts qua với 2 request Gemini, không fallback. Tìm Tây Hồ có một biên nhận và một job, tải lại không trùng, mặc định không đổi. Hoãn có 0 job. Tổng cộng 66 ca Playwright khác nhau qua nhiều lần chạy, còn 10 ca tùy chọn chưa chạy. Không chạy thao tác xóa memory trên dữ liệu chính.
- Chat Tây Hồ 4 triệu và form Đống Đa 4,5 triệu lần đầu bị timeout local_screen sau 6 giây. Đo trực tiếp một lần sàng lọc Đống Đa có 2907 ms xử lý đầu vào và 3065 ms sinh kết quả. Thử đầu ra nullable trên dữ liệu tổng hợp bỏ lọt giường, đã loại phương án đó. Có ca tổng hợp phí nước tính theo người bị Qwen nhận nhầm là ở ghép. Đổi cách nạp llama.cpp sang --load-mode none để giảm bộ nhớ thường trú trên máy. Giữ nguyên timeout, prompt và hạn mức. Chạy lại listing-evidence-live.spec.ts ca actual publisher trên 3030 và Playwright riêng %TEMP%/hm-release-norm-1224/replay-ui.cjs nhập Tây Hồ bằng form. Hai lượt đạt 3/3 thao tác local, sàng lọc 5886 và 4315 ms, chưa chứng minh hết timeout. Đống Đa có 1 đủ theo tin + 4 cần xác minh, Tây Hồ 2 cần xác minh, 1 bài nhiều căn chuyển sang rà. Không chấm mù lại. Giới hạn về cụm trùng vẫn theo [báo cáo](reports/f02-source-audit/README.md).

**Việc ưu tiên tiếp theo** — Đo sàng lọc Qwen trên tập tách cụm mới ở cả trạng thái nguội và nóng, ghi riêng timeout, bỏ lọt giường và giữ nhầm phòng riêng khi có phí theo đầu người. Phần dưới là lịch sử.

**24/12/2026 · F02 đọc nguồn trước reader.** [Báo cáo, lệnh và giới hạn](reports/f02-source-audit/README.md). Worktree codex/architecture-verification có sẵn 238 mục Git dở, kết thúc 241. Đổi research_queue, scheduler, local, intelligence, offer_reader, normalize, reassessment, test_normalized_research, test_offer_replay, test_source_scope, tools/f02_source_trial.py và f02_offer_review.py. PostgreSQL 17.12 riêng với backend .venv/Scripts/python.exe -m pytest -q -rs tests ../tests/agent_evals -m 'not live' --tb=short exit 0 đạt 840 qua, 2 skip FalkorDB, 13 loại live, cảnh báo Graphiti. Thêm 3 ca sau đó chạy test_source_scope.py riêng được 7/7. Ruff check và format --check 14 file qua, git diff --check exit 0. 12 job qua pytest với Qwen3.5-4B thật và nguồn tổng hợp, 16 tin x 2 scope không có PASS sai, còn 5 kết luận bỏ sót. Bốn tin ghép và mặt bằng không lọt bộ thử riêng, một căn riêng bị giữ nhầm. Chấm mù một người chấm AI trên 24 yêu cầu mới, 72 lượt tìm, 260 HTTP, không Gemini. Xác nhận đúng theo yêu cầu 9/24 so với 0/24 đầu phiên và 2/24 baseline. Tin giường Thanh Xuân và ca tính theo người Nam Từ Liêm đều ngoài Top 5 bản thử. Ít nhất hai phòng đúng bị giữ nhầm. Loại 91/106 cụm lịch sử và lặp thì cả ba nhánh 0 xác nhận đúng. 10 đề nghị đạt chưa thấy trước đó trong Top 5 bản thử có 7 BUDGET và 3 UNKNOWN. Không đổi mặc định, không test UI, không deploy hoặc push. Sau khóa chuyển tham chiếu nhãn cũ sang manifest có hash, tính lại cả hai báo cáo điểm và truy vết không đổi. Đã dừng model và PostgreSQL thử, bỏ gói chấm thô và mật khẩu tạm. Thư mục %TEMP%/hm-source-1225 còn bản sao app đầu phiên, dữ liệu PostgreSQL test đã dừng và log chẩn đoán.

**Việc ưu tiên tiếp theo** — Thử trên dev riêng cách gắn giá tháng có cấu trúc với bằng chứng đối tượng thuê của chính căn đó, kiểm cả phí theo đầu người và giường ghép. Dùng tập tách cụm từ trước khi đo để quyết định phát hành. Phần dưới là lịch sử.

**24/12/2026 · F02 triển khai và chấm mù.** [Báo cáo, mã chẩn đoán, lệnh và giới hạn](reports/f02-offer-harness/README.md). Worktree codex/architecture-verification có sẵn 232 mục Git dở, sau phiên 238 mục. Thay đổi các adapter eno, HelpRent, hợp nhất và xếp hạng, research_offer_reader, normalize, intelligence, queue, scheduler, runtime, chat_research, chính sách tái sử dụng, bộ thử, tools/f02_offer_trial.py, tools/f02_offer_review.py và observer. Không đổi mặc định, không push, không thay dịch vụ 3030. Qwen3.5-4B local, không Gemini. Chạy trong backend .venv/Scripts/python.exe -m pytest -q -rs tests ../tests/agent_evals -m 'not live' --tb=short với PostgreSQL 17.12 tạm đạt 836 qua, 2 skip FalkorDB, 13 live loại, 1 cảnh báo Graphiti. Ruff check và format --check 23 file qua. 12 job fixture Qwen trước và sau ba sửa cuối giống nhau. Đã dừng PostgreSQL, Qwen và xóa gói chấm thô. Hai thư mục DB kiểm thử đã dừng còn trong %TEMP%/hm-offer-1224. Chưa chạy UI hoặc Gemini. 96 lượt tìm thật trên 24 yêu cầu, 303 HTTP. Nhánh mới và normalized cũ có 6/24 nhu cầu chứa đề nghị đạt, xác nhận đúng 0 so với 3. Cả hai lọt một giường thuê. 113/206 gói không chấm dứt khoát. Không có người chấm thứ hai. Sau khóa sửa thêm hợp tranh chấp và dùng lượt dư để rà nhóm tin, chưa chấm mù lại trên lô khác.

**Việc ưu tiên tiếp theo** — Tách bộ thu bằng chứng khỏi reader để mọi nhánh có cùng ngữ cảnh nguồn theo phiên bản rồi đo lại trên lô độc lập, truy vết nguyên nhân mất từng đề nghị đạt trước khi cân nhắc thay mặc định. Các phần sau là lịch sử.

**24/12/2026 · Red team F02 sau audit.** [Báo cáo tổng hợp, lệnh, dữ liệu và đề xuất](reports/f02-harness-redteam-1224/README.md). Thêm bộ chẩn đoán và log tổng hợp trong reports/f02-harness-redteam-1224 cùng ghi chú này. Giữ các thay đổi dở trong codex/architecture-verification. Không sửa app, mặc định hoặc localhost. Dùng pytest -m 'not live' cho các file F02 chọn theo lệnh trong báo cáo, 518 qua. Chạy reader.py với 16 tin, job_probe.py qua pytest 12 ca trên ba engine, challenge.py và veto.py mỗi tập tám tin, Qwen3.5-4B local. Các lệnh đo kết thúc thành công, phát hiện xác nhận sai ở cả evidence và normalized, thẻ giá cũ lọt cả baseline. Không thay reader bằng bước ép đồng ý vì mất cả các tin đúng trong mẫu. redteam.py lặp lại 13 mục giống observed.json, replay.py tính lại log. Ruff check và format --check qua sáu script. Đã dừng máy chủ tạm. SQLite và nguồn tổng hợp, không thử lại PostgreSQL, UI, tin live, Gemini hay chấm độc lập.

**Ưu tiên tại thời điểm red team** — Viết hồi quy giá thẻ khác chi tiết và đảo thứ tự cùng mã trước khi sửa cách hợp nhất quan sát giá cho cả ba nhánh. Bảo toàn công việc chờ qua replay vẫn nằm trong danh sách lỗi mở. Phần dưới là lịch sử.

**24/12/2026 · Audit harness F02.** [Bằng chứng, nguồn nghiên cứu, lệnh tái hiện](reports/f02-harness-audit-1224/README.md). Chỉ thêm báo cáo, probes.py và ghi chú này trong worktree codex/architecture-verification đang có sẵn các sửa đổi chưa commit. Không sửa runtime, mặc định hay 3030. Không gọi Gemini. Tái hiện mất công việc đọc sau khôi phục, sai phạm vi diện tích, chi phí khi ngắt và nghẽn budget. Tiêm đầu ra sai cho kỳ thuê qua được bộ kiểm nhưng Qwen thật giữ UNKNOWN. API fixture SQLite, HTTP tổng hợp và Qwen3.5-4B local. Chạy pytest trên test_research_recovery, test_research_scheduler, test_research_jobs, test_evidence_engine và test_normalized_research với -m 'not live' có 66 qua. Chạy 5 phép chẩn đoán offline và local, chạy riêng lại budget_priority với A/B Qwen, exit 0. Đã dừng model tạm. Không kiểm tra live tin mới hay PostgreSQL lần này.

**Ưu tiên tại thời điểm audit** — Bảo toàn công việc xác minh còn chờ khi worker khôi phục, kiểm thử cùng dữ liệu và phần ngân sách còn lại trước khi đổi lịch đọc.

### Lịch sử hai lô mù

**24/12/2026 · F02 sau hai lô mù, giữ baseline.** [Báo cáo, số liệu và cách chạy](reports/f02-norm-1224/README.md). Cờ thử `normalized` dùng Qwen3.5-4B loopback. Đã sửa đối chiếu giá theo kỳ, đính chính, phí, lịch đọc và lọc địa bàn HelpRent, giới hạn giá eno. Thay đổi nằm ở listing_evidence, research_normalize, research_queue, research_intelligence, research_local, research_matching, research_terms, research_helprent, research_runtime, research_scheduler, test_normalized_research, tools/f02_*trial.py, tools/f02_*score.py, tools/f02_source_audit.py, README và reports/f02-norm-1224. Bộ dev 15 → 22/24, còn bất đồng số lẻ viết bằng chữ. Chấm mù nguồn thật một người chấm AI, 24 ca rồi 12 ca khác. Loại mã cũ vẫn 0/24 và 0/12. Không đủ điều kiện thay thế. HelpRent đã giới hạn ở lô hai, sau chấm sửa lỗi mất kết quả trước giới hạn, chỉ test gián đoạn có kiểm soát. Không gọi Gemini, không deploy, không đổi 3030. Giữ các thay đổi dở có sẵn trên codex/architecture-verification, chưa commit.

Đã chạy các lệnh reader và benchmark trong báo cáo với thư mục tạm, kiểm tra hash snapshot tái dựng cùng điểm hai lô, xóa hai gói chấm thô. Trong backend dùng PostgreSQL 17 riêng và `.venv/Scripts/python.exe -m pytest -q tests ../tests/agent_evals -m 'not live' --tb=short` trả exit 0, 803 qua, 2 bỏ qua, 13 loại theo bộ lọc, một cảnh báo Pydantic từ Graphiti. Riêng test_normalized_research.py 14 qua, Ruff check và format --check đạt 18 file. Chưa chạy E2E chat/UI hay chấm độc lập bên ngoài.

Kế hoạch của đợt này là xác minh giá trên từng đơn vị thuê từ nguồn được phép bằng tập tách trước mã đăng, có ngữ cảnh điều khoản đủ và người chấm độc lập.

### Lịch sử trước thử nghiệm normalized

**24/12/2026 · F02 M0–M4, tiếp tục giữ baseline.** [Báo cáo, công thức, gói chấm và cách chạy](reports/f02-evidence-1224/README.md). Engine thử `evidence` dùng loopback Qwen3.5-4B và lịch đọc có kiểm soát. M1–M3 còn thiếu độ phủ, chưa thay mặc định. Lô mù đầu 24 nhu cầu không có nhánh thắng. Có 3 mã giao với dev và chưa có hai người chấm. Không tái dùng lô mở nhãn để chọn phiên bản. Đã sửa đường đọc giá, phí, diện tích, tiêu đề, bảng mã nhiều phòng và địa danh mơ hồ. M4 đã kiểm trên stack tạm tách 3030, chat fixture, PostgreSQL 17, nguồn thật, 0 Gemini.

Đã chạy trong backend `.venv/Scripts/python.exe -m pytest -q tests ../tests/agent_evals -m 'not live' --tb=short` với TEST_DATABASE_URL riêng, trong web `npm run typecheck`, `npm run build` và Playwright trên HOMEMATCH_TEST_URL riêng với LIVE_RENTAL_SOURCES=1, ISOLATED_F02_STACK=1 và DEMO_PASSWORD của fixture. Kết quả và ngoại lệ lint trong báo cáo. Không push, không thay dữ liệu local đang dùng. Worktree có thay đổi từ trước ở cả backend, web, tools, docs và reports, chưa tách commit.

Kế hoạch khi đó là đo độ phủ khoản thuê và phí còn thiếu trên lô mới.

**24/12/2026 · Thẩm định lại F02 từ mục tiêu người thuê.** Dùng [kế hoạch cuối](docs/superpowers/plans/2026-12-24-homematch-f02-research.md). [Báo cáo mới](reports/f02-multisource/final-review-2026-12-24.md) và JSON đi kèm. Bản trước lưu ở [tài liệu lịch sử](docs/superpowers/plans/2026-12-24-f02-research-prior-review.md). Đã chạy thử độc lập qua Python và llama.cpp, 48 lượt chấm local, 0 Gemini. Cùng 12 lần gọi, trích khoản rồi tính đúng 22/24 so với tự kết luận 14/24, còn 1 lần báo đạt sai. Đọc qua MCP công khai eno.vn, chưa có kết luận về Top 5. Chỉ sửa tài liệu và dữ liệu đánh giá, không đổi ứng dụng hoặc chạy E2E. Worktree codex/architecture-verification còn thay đổi local. **Việc tiếp theo** là M0, khóa đánh giá và kiểm mù 5 tin máy cho đạt cùng 15 vị trí thiếu giá, ghi rõ trường hợp hết hạn hoặc không chấm được.

**24/12/2026 · Chọn model local thử cho F02.** [Báo cáo thử trên RTX 3050 Laptop](reports/f02-multisource/local-model-2026-12-24.md) kèm JSON. Đã thêm Qwen3.5-4B Q4_K_M vào [kế hoạch](docs/superpowers/plans/2026-12-24-homematch-f02-research.md). Dùng Python và llama.cpp chạy từng model trên dữ liệu tổng hợp, 58 lượt chấm mỗi bản sinh văn bản và 16 lượt xếp hạng riêng, không tính warm-up hoặc thử trước. Bản mới đúng 11/12 quyết định phạm vi giá, 8/8 tên hành động nhưng vẫn sai một số nội dung truy vấn. Chưa đạt điều kiện thay mặc định. Chưa thử cùng Docker, chưa chạy E2E, không gọi Gemini hoặc đổi cấu hình ứng dụng. Worktree codex/architecture-verification còn thay đổi local. **Việc tiếp theo** là M0, khóa phép đo và lập bảng chấm mù giá trên dữ liệu thật đủ quyền trước khi so model qua cùng bộ đọc.

**24/12/2026 · Rà soát khả năng tìm và đọc F02.** Đã cập nhật [cùng kế hoạch M0–M4](docs/superpowers/plans/2026-12-24-homematch-f02-research.md) và [báo cáo thăm dò](reports/f02-multisource/web-probe-2026-12-24.md). Công cụ web chạy 12 truy vấn, dùng Python local kiểm hai hàm nhận URL và gọi 9 lượt search_listings công khai qua eno_read. Sáu truy vấn mở có 66 URL phân biệt, 0 qua cổng đọc web hiện tại. Chưa có chấm mù hay đo Deep Research. Worktree codex/architecture-verification còn thay đổi dở. Chỉ sửa tài liệu, không thay ứng dụng, không chạy suite, không gọi Gemini. **Việc tiếp theo** là M0, khóa phép đo và chấm mù 5 tin máy cho đạt cùng 15 vị trí chỉ thiếu giá, tách lỗi không tiếp nhận nguồn khỏi lỗi đọc tin. Các mục dưới là lịch sử.

**24/12/2026 · Chốt kế hoạch F02, codex/architecture-verification.** Dùng [bản M0–M4 đã chốt](docs/superpowers/plans/2026-12-24-homematch-f02-research.md) cho đợt tiếp theo. Kế hoạch ghi rõ ranh giới model, adapter và backend, các phép thử phát hiện hardcode và điều kiện thay lịch đọc. Chỉ cập nhật tài liệu trong worktree còn thay đổi local. Chưa thay runtime, chưa chạy suite hay gọi Gemini. Thống kê từ báo cáo cũ là kết quả máy, chưa có nhãn độc lập. **Việc ưu tiên tiếp theo** là M0, khóa phép đo và lập bảng chấm mù cho 5 tin máy cho đạt cùng 15 vị trí chỉ thiếu giá của Federated. Các mục dưới đây là lịch sử.

**24/12/2026 · F02 đa nguồn, codex/architecture-verification.** [Báo cáo, căn cứ Homigo và lệnh chạy](reports/f02-multisource/README.md). Thêm research_hausto, research_discovery và chế độ federated trong scheduler/runtime, cập nhật web, pilot, intelligence, Compose, .env.example, README và danh mục quyền. Thêm test_federated, tools/f02_federated_trial.py, tools/f02_federated_score.py. Đóng băng app trước sửa trong %TEMP%/hm-f02-multi-v1/old. 206 mục Git đã thay đổi trước phiên, nay 212. Không thay localhost, chưa push. Chạy live 8+6 nhu cầu qua ba lịch. Federated và Adaptive đều có 50 vị trí, 5 đủ ba HARD theo máy. Đủ địa bàn và diện tích 20 so với 12, tốn 44 so với 33 lượt khám phá, đều 66 chi tiết. Chưa có ID căn, không đọc Facebook trực tiếp, không gọi Gemini. Giữ baseline. Trong backend chạy .venv/Scripts/python.exe -m pytest -q -m "not postgres and not live" --tb=short đạt 720, bỏ qua 3, loại 27, một cảnh báo Graphiti. Ruff, docker compose config --quiet và kiểm điểm offline đạt. Docker Engine chưa kết nối, chưa kiểm worker/UI hay SearXNG live. **Việc ưu tiên tiếp theo** là đánh giá mù bằng chứng phạm vi giá của các tin chưa xác minh trên tập mới với cùng chi phí thực. Các mục bên dưới là lịch sử.

**24/12/2026 · F02 đọc công khai local, codex/architecture-verification.** [Báo cáo, nhãn mù, ngân sách và cách chạy](reports/f02-local-portal-1224/README.md). Thêm research_local, nối reader và lịch verified, đối chiếu phạm vi căn, cờ loopback tắt mặc định, cải tiến bộ chấm và sửa race của test_single_write_audit. Đọc mô tả trên Trọ Hà Nội có ghi xuất xứ Facebook, không có quyền Page hoặc truy cập Facebook trực tiếp. Không gọi Gemini. Sáu vị trí cũ đạt 6/6 theo từng URL, 5/6 theo job vì giới hạn 3 model. Holdout đầu 5 đúng/6 xác nhận, Adaptive 1/1. Lỗi giá phụ thuộc ngày vào ở, sau sửa hai tập hồi quy 9/9 đúng, Adaptive 1/1, mỗi bên tìm được 9 vị trí đủ theo nhãn. Giữ baseline. Backend 740 đạt, 2 skip, 13 loại. Sau sửa nhóm 211 đạt, Ruff và Compose config đạt. Dừng GPU server và DB, giữ model 2,50 GB ngoài Git trong TEMP. Chưa đổi 3030, chưa push. Worktree đã có 203 mục Git từ trước, giữ thay đổi khác. **Việc ưu tiên tiếp theo** là kiểm chứng cách phân bổ ba lượt local ở nơi có trên ba ứng viên tốt, đo cả độ phủ từng trường trên dữ liệu mới chưa dùng phát triển. Các mục dưới là nhật ký cũ.

**24/12/2026 · F02 đọc theo dòng, codex/architecture-verification.** [Báo cáo, lệnh, dữ liệu và giới hạn](reports/f02-bound-final/README.md) · [quyền nguồn](docs/f02-source-permissions.md). Thay đổi research_binding, reader, intelligence, scheduler, eno, unit_feed, cờ Compose, test và tools/f02_masked*. Chấm mù thứ hạng bởi một AI trên 26 URL, sáu ca. Vị trí đủ ba HARD theo nhãn lần lượt 3/17, 7/17 và 7/18 với cũ, adaptive và verified. Máy tự xác nhận đúng lần lượt 1, 2, 1. Verified trước sửa 0/18. Tổng ba HTTP Gemini thật, chưa có ID từ kho được chủ quản cấp quyền. Hồi quy PostgreSQL 699 đạt, 2 bỏ qua, 13 loại, một cảnh báo, Ruff và Compose config đạt. Đã dừng DB thử. Giữ baseline, chưa đổi 3030, chưa commit/push. Worktree có 196 mục thay đổi từ trước, giữ nguyên các phần khác. **Việc ưu tiên tiếp theo** là lấy tập độc lập có quyền xử lý theo căn từ workspace GiayToNha hoặc nguồn tương đương để đo theo ID thật và có người chấm thứ hai. Các mục dưới là nhật ký cũ.

**24/12/2026 · F02 M0–M4, ứng viên verified chưa được duyệt thay baseline.** [Báo cáo, lệnh chạy và bằng chứng](reports/f02-verification-1224/README.md). Worktree codex/architecture-verification, 191 mục Git có sẵn. Đã thêm bộ đọc, truy vấn bổ sung có hạn mức, audit, cổng chấm, UI chứng cứ và kiểm thử. Backend 668 đạt, 2 skip, 13 ngoài marker. Sau bổ sung trích dẫn điều kiện chạy lại nhóm 150 và 14 ca A2A/recovery. Playwright 56 đạt, 19 bỏ qua, chạy riêng nhóm nguồn 7 đạt. Gemini thử tổng hợp 6 lượt. Benchmark sáu ca, cũ 1/17, adaptive 2/17, verified không gửi tin thật cho model 0/18 vị trí đạt ba HARD theo máy. Không có ID căn để kết luận số căn mới hay chấm mù độc lập. Giữ baseline, chưa đổi localhost:3030, chưa commit hoặc push. **Việc ưu tiên tiếp theo** là thu tập độc lập có mã căn và quyền xử lý từng phòng để chấm bằng chứng thực tế trước khi xét thay baseline.

**24/12/2026 · P00, P01.5 và P02.5 trên codex/architecture-verification.** [Báo cáo, lệnh, benchmark và manifest](reports/p00-p025-2026-12-24/README.md). Tái hiện observer cài sau dispatch và job hết hạn đầu queue. Sửa probe và worker, quan hệ phạm vi ngân sách, đối chiếu theo version, đọc tin có nhiều loại danh mục và chứng cứ diện tích/giá. Cập nhật docs/f02-plan.md, docs/f02-research-ui.md và UI xem lại từng tin. Backend 645 đạt, 2 skip, 11 loại theo marker. Playwright 62 đạt, 13 skip. Gemini live 3 HTTP 200, hoãn 0 rồi tìm 1. E2E đọc nguồn chạy riêng. Trên 12 vị trí thật, đủ ba HARD từ 1 lên 2. Giữ baseline. Không chạy Graphiti live. Stack thử đã dừng. Bản cũ cổng 13045 vẫn HTTP 200. Có 187 mục Git từ trước phiên, giữ thay đổi đang dở. Chưa commit/push hoặc build F03. **Việc ưu tiên tiếp theo** là chấm mù giá và diện tích trên tập tin mới có định danh phòng được phép trước khi mở F03. Các mục dưới đây là nhật ký theo thời điểm.

**24/12/2026 · Rà soát trước feature tiếp theo, chỉ lập kế hoạch.** [Bằng chứng, lệnh chạy và ma trận test](docs/superpowers/plans/2026-12-24-homematch-roadmap.md). Chỉ ghi tài liệu này và HANDOFF. Giữ 186 mục Git có sẵn trên codex/architecture-verification, chưa commit/push, không thay ứng dụng, không gọi Gemini. Backend offline 616 đạt, 1 lỗi P02_READER_COUNT, 2 bỏ qua, 10 loại. Chạy riêng 24/24 đạt, chưa chốt nguyên nhân. Web fixture 55 đạt, 18 bỏ qua. Hai lịch đều 1/12 vị trí đủ ba HARD trên mẫu live. Stack thử đã dừng. **Việc ưu tiên tiếp theo nếu duyệt** là kiểm soát thứ tự nhận job của worker nền và consumer thủ công để xác định nguyên nhân P02_READER_COUNT. Các ưu tiên cũ chuyển vào backlog, gồm chuyển phạm vi chi phí qua nhiều lượt.

**24/12/2026 · Back/Forward và kiểm thử UI hỗn hợp.** [Báo cáo, lệnh và giới hạn](reports/ui-navigation-audit-2026-12-24.md). Worktree codex/architecture-verification còn nhiều thay đổi có sẵn, chưa commit/push. Đã cập nhật riêng web localhost:13045 build `09IlXlK_4vn5gjDLRHczr`, giữ API, worker và DB. Đã dừng stack fixture 13189. Sửa workspace, aqua-dialog, profile, hanoi-search, manual-assessment, settings và use-chat. Thêm workspace-history và tab-storage. Kiểm tra hồi quy trong ui-return, ui-exploration và ui-stress. Sửa năm vấn đề về Back, trạng thái editor, tạo chat trễ, quota lưu trữ và phạm vi nháp. TypeScript, build và diff check đạt. Playwright có 57 ca riêng biệt đạt, 16 ca live hoặc replay chưa chạy. Thử 27 trường, bốn chuỗi hỗn hợp 260 click, hai tài khoản fixture. Kiểm lại Back trên 13045 với hai chat sẵn có, không ghi sau login. Không gọi Gemini. Giữ việc ưu tiên chuyển phạm vi chi phí bên dưới.

**24/12/2026 · Thanh trái liền nền và bản đồ cận cảnh.** Cập nhật riêng web [localhost:13045](http://localhost:13045), build `fXqZNeMAJ6y9fRJ9A-qEz` từ codex/architecture-verification, giữ DB, worker và API. Worktree có nhiều thay đổi chưa commit từ trước. Chưa push, chưa đổi main. Workspace, globals và studio dùng nền chung và cụm tài khoản nổi. Map-base, street-style, journey-map, research-map, rentals và research-preview.css thêm tên đường địa phương, số nhà khi có, đường viền thay khối 3D, phóng quanh ghim, mở rộng, thu giá ở tầm gần. Bỏ maxBounds ở màn xem thử. Bản đồ offline đóng gói vẫn chỉ phủ một phần Hà Nội. [OpenFreeMap](https://openfreemap.org/) không cần khóa. [OSM raster](https://operations.osmfoundation.org/policies/tiles/) dự phòng theo khung nhìn.

Tại web `npm run typecheck`, staging Docker `npm run build` (cảnh báo lockfile trong staging), `git diff --check` đạt. `HOMEMATCH_TEST_URL=http://localhost:13189`, `playwright test street-style.spec.ts appearance.spec.ts login.spec.ts workspace.spec.ts comparison.spec.ts aqua-calm.spec.ts rental-choices.spec.ts research-progress.spec.ts cross-navigation.spec.ts research.spec.ts research-map.spec.ts --trace off --max-failures=4 --output=test-results/alley-final` đạt 40, bỏ qua 5 ca live. Đã dừng stack tạm. Mở rộng comparison.spec và thêm street-style.spec. Chạy validateStyleMin trên style OpenFreeMap thực tế, không lỗi. Đọc bốn ô vector z14 (13008/7213, 13116/7451, 13046/7698, 13005/7733), mỗi ô có tên đường nhỏ và số nhà. Ghim minh họa từ hình học đường trên nền thật ở Hà Nội, Đà Nẵng, TP.HCM và Cần Thơ. Chromium 320px tái hiện lỗi đè nguồn với thước đo, chuyển hai control về cùng góc để Leaflet xếp chồng theo chiều dọc, đo lại cả bốn không giao nhau. Kiểm tra Chromium tắt WebGL có tile raster. Không suy ra độ chính xác địa chỉ phòng hay độ phủ toàn thành phố. Live 13045 thử Ctrl K, đóng mở thanh trái, đổi giao diện, kiểm tra khung 320–1440px, kể cả ngang 667×350, không tràn ngang, 0 lỗi JS và 0 POST sau login. Chưa thử điện thoại vật lý hay tìm phòng live mới. Không gọi Gemini. Giữ ưu tiên chuyển phạm vi chi phí bên dưới.

**24/12/2026 · Cảnh ven hồ và ba cách xem Top 5 trong chat.** Đã thay riêng web [localhost:13045](http://localhost:13045) trên codex/architecture-verification, build `8TFK5ObnrSP-JiyhK30P2`. Giữ API, worker, dữ liệu và main ở D:/homematch. Worktree còn nhiều thay đổi trước phiên, chưa commit/push. Dựa trên [Linear](https://linear.app/now/behind-the-latest-design-refresh), [ChatGPT](https://openai.com/index/powering-product-discovery-in-chatgpt/) và [Zillow](https://www.zillow.com/learn/rental-pricing-transparency/). Sửa workspace, conversation-pane, interface-icon, studio/globals/motion CSS và thêm public/images/lakeside.webp chỉ cho màn chào. Đổi cảnh lưu cục bộ, tôn trọng giảm chuyển động. Sửa rental-shortlist, listing-gaps, listing-journey, journey-map và rentals.css. Danh sách, so sánh và bản đồ dùng lại cùng kết quả. Nhóm tin trùng tọa độ, giữ tin thiếu ghim, tách tiền thuê và phí đã biết. Bổ sung appearance.spec và comparison.spec.

Chạy tại web `npm run typecheck`, `npm run build` trong staging Docker (cảnh báo nhiều lockfile) và `git diff --check` thành công. Với `HOMEMATCH_TEST_URL=http://localhost:13189`, chạy `playwright test appearance.spec.ts login.spec.ts workspace.spec.ts comparison.spec.ts aqua-calm.spec.ts rental-choices.spec.ts research-progress.spec.ts cross-navigation.spec.ts research.spec.ts research-map.spec.ts --trace off --max-failures=4 --output=test-results/lake-approved` đạt 39, bỏ qua 5 ca live. Dừng stack test. Trên 13045 ảnh trả HTTP 200, Chromium 1440 và 390 px kiểm tra đổi cảnh, nháp, reload, Ctrl K, hồ sơ và sáng/tối, 0 lỗi JS và 0 POST sau đăng nhập. Video dùng tin minh họa với nền bản đồ thật. Không gọi Gemini, chưa đo thiết bị vật lý hay chạy tìm tin live mới. Giữ việc ưu tiên chuyển phạm vi chi phí bên dưới.

**24/12/2026 · Giao diện ngày và đêm.** Đã cập nhật riêng web localhost:13045 từ worktree codex/architecture-verification, giữ nguyên API, worker và dữ liệu. Nhiều thay đổi có sẵn, chưa commit hoặc push. Sửa workspace, conversation-pane, profile, rental-shortlist, listing-gaps, chat-research-result, partial-research, neighborhood, layout và CSS. Thêm appearance, chat-drafts, interface-icon và studio.css. Bản nháp chưa gửi nằm trong sessionStorage của tab theo tài khoản và chat. Chọn giao diện nằm trong localStorage. Không gửi thêm dữ liệu cho Gemini. Bộ lọc so sánh chỉ áp dụng khi đang mở bảng.

Đã tái hiện mất nháp khi reload, nút sao chép thiếu tên truy cập được và mất click thứ hai khi trình duyệt chụp chuyển cảnh. Thay chuyển cảnh toàn trang bằng lớp nền CSS, giữ phím tắt và chế độ giảm chuyển động. Mở rộng appearance.spec, comparison.spec và aqua-calm.spec. Ca đổi cookie đợi tài khoản thứ hai tải xong trước khi đăng xuất để GET nền không điều hướng trước click cần kiểm tra.

Tại web chạy `npm run typecheck` và `npm run build` đạt, staging Docker có cảnh báo nhiều lockfile. `HOMEMATCH_TEST_URL=http://localhost:13189` với `playwright test appearance.spec.ts login.spec.ts workspace.spec.ts comparison.spec.ts aqua-calm.spec.ts rental-choices.spec.ts research-progress.spec.ts cross-navigation.spec.ts research.spec.ts research-map.spec.ts --trace off` đạt 38, bỏ qua 5 ca live. Đã dừng stack tạm. Tại 13045 đăng nhập và kiểm tra nháp, reload, Ctrl K, sáng/tối, hồ sơ desktop và 390px. Sau đăng nhập 0 POST và 0 lỗi JS trong lượt kiểm tra. Video dùng bản mô phỏng, không phải kết quả thử nguồn thật. Chưa đo trên thiết bị vật lý. Việc ưu tiên tiếp theo vẫn là ca chuyển phạm vi chi phí bên dưới.

**24/12/2026 · Chi phí từ chat đến Top 5 và UI.** [Báo cáo, lệnh và giới hạn](reports/f02-cost-ui-2026-12-24.md). Worktree codex/architecture-verification còn nhiều thay đổi từ trước, chưa commit/push. Bản local cổng 13045 đã cập nhật API, worker và web, giữ DB. Stack test tạm đã dừng. Bản main ở D:/homematch chưa đổi.

Gemini 3.1 Flash-Lite dùng 9 HTTP attempts cho 5 lượt. Hai phạm vi rõ đúng ở lần đầu. Tái hiện và sửa bước tự gán tiền thuê cho ngân sách mơ hồ, thử lại nguyên câu và một câu mới đều qua. Mỗi lượt một receipt và một job. Hai phiên bản trùng snapshot, mặc định 4,1 triệu không đổi. Năm tin Tây Hồ mỗi lượt đều là gợi ý, chưa có giá cả phòng đủ bằng chứng. Xem giới hạn thu thập trong báo cáo.

Thay đổi trong chat_model, gemini_wire, research_plan, research_matching, research_ranking, research_scheduler và test_gemini_agent, test_research_adversarial. Web sửa chat-research-result, listing-gaps, hanoi-search, workspace, conversation-pane, layout và CSS. Thêm rental-shortlist, neighborhood, rentals.css, cost-scope-live.spec, comparison.spec và mở rộng aqua-calm.spec. Sửa trần tổng sau phí, form tiền thuê riêng, giao diện so sánh và khoảng đệm hồ sơ mobile. PostgreSQL offline 597 qua, 2 bỏ qua, 10 loại theo marker. Ruff, typecheck và build đạt. Playwright fixture 35 qua, 5 bỏ qua. Playwright kiểm thử hủy, lịch sử và nháp trên 13045 qua.

**Việc ưu tiên tiếp theo** là kiểm tra chuyển phạm vi chi phí qua nhiều lượt với mặc định đã gồm phí và trần tiền thuê riêng ở chat hiện tại, so receipt, hai scope, snapshot và kết quả khi reset.

**P01/P02 · 24/12/2026 · Kiểm thử tình huống bất lợi.** [Báo cáo và lệnh thực tế](reports/f02-red-team-2026-12-24.md). Làm trên worktree codex/architecture-verification còn thay đổi từ các phiên trước. Không commit, không đẩy, không thay DB volume. Đã cập nhật API, worker và web local cổng 13045. Sửa rent_evidence, listing_evidence, research_offers, research_pilot, research_eno, research_scheduler, chat_research, gemini_wire, chat_model, hanoi-search và manual-assessment. Thêm test_research_adversarial và research-adversarial.spec, mở rộng test_gemini_agent, research.spec và chat-research.spec.

PostgreSQL tách riêng với pytest ngoài live cho kết quả 585 qua, 2 bỏ qua, 10 loại theo marker live, một cảnh báo deprecation từ Graphiti. Ruff, kiểm tra kiểu web và build đạt. Playwright fixture 16 qua, 4 bỏ qua dành cho live. Năm ca form và nguồn thật qua trên cổng 13045. Chat Gemini dùng 12 HTTP attempts có một timeout. UI từng qua nhưng kiểm DB phát hiện ghi nhầm mặc định. Đã restore đúng nội dung trước test, phiên bản mặc định tăng tới 5. Các lượt kiểm tra tiếp theo dùng tài khoản cách ly có ngân sách kế thừa khác giá người thuê nhập. Đúng số job và scope sau sửa, còn thiếu phạm vi chi phí trong tin Tây Hồ. Bước bổ sung riêng phạm vi phí cuối phiên mới kiểm qua HTTP transport kiểm soát.

Đã kiểm tra lại bằng bộ ca chi phí tách biệt ngay phía trên.

**F02, 23/12/2026 · Phương án thuê và bằng chứng.** [Thay đổi, benchmark, hạn chế và cách chạy lại](reports/f02-offer-research-2026-12-23.md). Cập nhật worktree codex/architecture-verification và bản localhost:13045, có nhiều thay đổi trước phiên, chưa commit. Lõi mới ở research_plan, research_offers, research_pilot, research_scheduler, research_identity, research_matching, research_ranking, research_eno, research_assessment, rent_evidence, listing_evidence, research_unit_feed và chat_research. Web dùng hợp đồng mở rộng, mã phương án và bản nháp câu hỏi trong form, chat, chi tiết bằng chứng và bản đồ. Không đổi F01, volume hay cấu hình lịch mặc định.

Đã chạy `python -m pytest -q --tb=short -m 'not live'` trong container tạm với DB homematch_test, 518 đạt, 2 skipped, 10 deselected, một cảnh báo Graphiti. Ruff check và format --check đạt, web npm run typecheck và npm run build đạt. Playwright rental-choices 2 đạt, 1 bỏ qua. Form live TP.HCM và Hà Nội đã mở. Chưa chạy chat live trong phiên này. Không tốn Gemini. Hai công cụ f02_offer_benchmark và f02_paired_sources so với bản trước sửa. Mẫu thật còn yếu tại Hà Nội, chưa đủ căn cứ đổi lịch mặc định. Bộ cũ f02_replay_rank giữ đúng 6 ca.

**Backlog trước đợt kiểm thử** gồm lấy một tập tin Hà Nội có quyền đọc và nhãn giá, diện tích theo đúng từng phòng để chấm mù hai lịch ở cùng ngân sách. Giữ kiểm tra phạm vi phí P01 trong backlog.


**P01/P02, 23/12/2026, giá và ưu tiên giữa các loại nhà.** [Báo cáo, lệnh kiểm tra và hai chat có thể mở lại](reports/p01-p02-rental-choices-2026-12-23.md). Worktree codex/architecture-verification còn các thay đổi trước phiên, chưa commit. Đã cập nhật bản chạy localhost:13045, volume giữ nguyên. Thay đổi tập trung ở domain, preferences, gemini_wire, chat_model, rent_evidence, listing_evidence, research_eno, research_identity, research_scheduler, research_pilot, research_matching, research_ranking, form và ba nơi hiển thị giá. Thêm test_rental_evidence_order, mở rộng test_gemini_agent và thêm rental-choices.spec.ts.

PostgreSQL test riêng, `python -m pytest -q --tb=short -m 'not live'` đạt 495, bỏ qua 2 và loại 10 live. Ruff, typecheck, build và replay Playwright hai chat đạt. Dùng sáu HTTP Gemini gồm một timeout và hai lượt dùng mặc định cũ trước khi sửa. Hai chat thành công đều một job và giữ thứ tự ROOM trước APARTMENT. Ba mã tin Tân Bình chưa đủ căn cứ đơn vị thuê. Phần đối chiếu khi Gemini trả null mới xác minh offline. Ca cuối có trần 7 triệu nhưng chưa có phạm vi phí.

**Backlog P01** gồm đo độ chính xác của quyết định giữ hay đổi phạm vi chi phí trên các câu mới, gồm trường hợp thiếu một phần đề xuất và dùng lại hồ sơ, đối chiếu receipt với snapshot trước khi thay chính sách.


**P01/P02, 23/12/2026.** [Kết quả kiểm thử địa lý, giá và luồng chat thật](reports/p01-p02-geography-rent-live-2026-12-23.md). Trên worktree codex/architecture-verification đã cập nhật phân giải địa bàn, kiểm chứng giá, trạng thái chờ, lọc loại nhà và dùng một scheduler chung với ba lịch. Đã nạp backend/app vào API cùng worker đang chạy ở localhost:13045 rồi restart. Không thay volume, chưa commit, còn nhiều thay đổi của các mốc trước.

Đã chạy trong container test PostgreSQL riêng với hai thư mục dữ liệu /tests và /reports, `python -m pytest -q --tb=short -m 'not live'` đạt 442, bỏ qua 2, không chọn 10 live, 1 cảnh báo Graphiti. Sau khi thêm kiểm tra tiêu đề và giá thẻ, chạy lại 9 nhóm bằng `python -m pytest -q --tb=short tests/test_research_invariants.py tests/test_research_pilot.py tests/test_research_scheduler.py tests/test_research_supply.py tests/test_research_discovery.py tests/test_research_assessment.py tests/test_room_identity.py tests/test_semantic_intent.py tests/test_research_recovery.py -m 'not live' -rs` đạt 229. Ruff check và format --check đạt. Hai chat TP.HCM cuối qua Playwright có receipt SUCCESS, job và snapshot cùng phiên bản, mỗi chat đúng 1 job và 5 thẻ đúng thành phố sau reload. Hai lượt trượt deadline và một chat cũ mất địa bàn đã được ghi ở báo cáo. Tổng 6 HTTP model. Không dùng ETA để khẳng định gần trường. Chưa chứng minh lịch thích ứng tốt hơn.


**Rà soát P01/P02 trên bản local, chưa sửa logic.** [Báo cáo, lệnh chạy và ca tái hiện](reports/p01-p02-hardcode-audit.md). Bốn nhóm test offline đạt 124 ca. Kiểm tra bổ sung phát hiện tin sai thành phố có thể lọt Top, giá theo người được chấm đạt trần cả phòng, trạng thái chờ không có câu hỏi, bộ lọc loại nhà bỏ qua SOFT và hai đường điều phối khác chính sách. Không chạy live, PostgreSQL hoặc Gemini trong lượt rà soát này. Giữ nguyên các thay đổi local có trước.

**P02, kiểm chứng nguồn Đà Nẵng và Cần Thơ (10/12/2026).** Đã build API, worker baseline và web trên `localhost:13045`, giữ các volume dữ liệu. HelpRent Da Nang dùng API công khai và đối chiếu tiền thuê tháng giữa thẻ và trang chi tiết. Cần Thơ Land được bật cho nghiệm thu local cá nhân, phi thương mại qua `F02_CANTHOLAND_LOCAL_REFERENCES=1`. Adapter lấy danh mục từ chỉ mục nhà đăng, so kỳ thuê và ưu tiên trạng thái đã thuê trên trang.

Qua Playwright, seed hồ sơ ở hai chat riêng bằng REST và bấm Tìm tin thật. Mỗi chat hoàn tất đúng một job. Đà Nẵng có 5 tin giá tháng 6,5–7,9 triệu. Lượt đọc Cần Thơ đầu có 3 tin. Lượt qua UI có 5 tin Ninh Kiều giá tháng 1,5–3 triệu. Hai tin có thể trùng và thiếu bằng chứng loại nhà; cả năm tin Cần Thơ chưa xác minh cơ sở trường hay đường đi bộ. Cả hai ca dùng 0 request Gemini. Các adapter mới đi qua baseline. Các runner thử nghiệm chưa được đưa vào nghiệm thu nguồn mới. [Tin, tiêu chí thiếu và số lượt đọc](reports/f02-supply-danang-cantho-2026-12-10.md)

Kiểm chứng `python -m pytest -q --tb=short -m 'not live'` trong container với PostgreSQL test riêng được 395 đạt, 2 bỏ qua, 10 live không chọn. Ruff cho các module đổi, kiểm tra TypeScript và build Compose đạt. Worktree còn thay đổi từ các mốc trước.

**Backlog P02** gồm chấm mù các giá còn chưa xác minh theo đơn vị thuê, dùng bằng chứng đã được phép đọc từ nhiều địa bàn.

**P01, quote từ lượt cũ (10/12/2026).** Gemini dùng chung hàm kiểm chứng quote với PreferenceService để lọc đề xuất trước khi hình thành batch và trước bước rà ghi chú. Phần còn lại vẫn đi qua MCP, ghi nguyên tử theo scope, hai version, receipt và snapshot. Batch toàn đề xuất thiếu căn cứ giữ chặn ghi và tìm. Adapter Gemini đọc chuỗi số nguyên ASCII thành đúng kiểu cho field số nguyên. REST/MCP vẫn dùng kiểu chặt. Kiểm tra trong container với PostgreSQL và `pytest -m 'not live'` đạt 375 ca, 2 bỏ qua và 10 live không chọn.

Hai ca chat live trên tài khoản thử có hồ sơ rỗng và hai version `0/0`, với `gemini-3.5-flash-lite`. Đà Nẵng lưu `location.area`. Đại học Cần Thơ lưu `location.anchor`, WALK và trần 4 triệu. Mỗi ca có một receipt SUCCESS và đúng một job CHAT COMPLETED, `attempts=1`, snapshot khớp P01 và version `1/0` theo thứ tự hiện tại/mặc định. Đà Nẵng có năm tin cần kiểm tra giá tháng, cả năm có bằng chứng địa bàn Đà Nẵng. Cần Thơ trả 0 tin. Cả hai lượt chưa có tin ở danh sách ưu tiên để chấm Top 5. Dùng 5 request Gemini cho toàn đợt, các lượt cuối đạt một request mỗi ca. Đã dừng stack test tạm. API `13045` đã cập nhật code và giữ cấu hình model của bản nghiệm thu.

**Chẩn đoán Gemini chat (10/12/2026).** Từ cùng container, cùng key và liên tiếp trên cùng kết nối HTTP, prompt ngắn trả `200` sau 1.147 ms. Request chat phát lại từ SDK đã gửi xong body sau 2 ms, nhận `503` từ Google sau 1.263 ms. Request chat có khoảng 30 KB, phần lớn là prompt và schema. Một cặp đo chưa đủ để quy quan hệ nhân quả cho dung lượng. Đã giảm chỉ dẫn Gemini trùng, thêm số byte vào trace, tách metadata hỏi tùy chọn khỏi quyết định tìm đã có căn cứ, và khai báo giá trị thao tác rõ trên wire, giữ canonical validation. Không đổi deadline hay thêm luật địa danh. 59 test adapter đạt, 2 ca live tách riêng.

**Kiểm lại live** với `gemini-3.5-flash-lite`, prompt `description`. Đà Nẵng nhận 200 sau một lần retry, nhưng mức mục tiêu 8 triệu xung đột với mức tối đa mặc định 4,1 triệu. Lượt làm rõ trần 8 triệu nhận 200, model đề xuất cả một mục tiêu có quote lấy từ câu trước nên batch bị từ chối theo guard chứng cứ. Đại học Cần Thơ lưu đúng anchor, WALK, loại phòng và 4 triệu qua receipt SUCCESS, rồi model hỏi ngày nhận phòng. Lượt trả lời yêu cầu tìm ngay nhận hai HTTP 503. PostgreSQL xác nhận 0 job ở cả hai chat và chưa chấm được Top 5. Dùng 16 request thật gồm 2 request đo đối chứng và 14 request chat qua các bản sửa. API nghiệm thu quay về cấu hình model ban đầu; giữ các sửa đổi code.

**Gemini thay thế cho chat ngoài Hà Nội.** Cùng một key đang dùng cho chat, `gemini-3.5-flash-lite` trả 200 cho một prompt ngắn ở mức thinking tối thiểu. Trên UI cổng 13045, ca Đà Nẵng dùng một request và hết deadline trước phản hồi. Ca Đại học Cần Thơ dùng hai request và nhận hai HTTP 503. Cả hai lượt có 0 receipt, version hồ sơ lượt tìm bằng 0, không có địa bàn đã lưu và PostgreSQL xác nhận 0 job P02. Tổng 4 request, đã tính prompt ngắn. Chưa có Top 5 để chấm ở lượt live này.

Sau lượt chat live, kiểm tra trực tiếp `generateContent` với prompt ngắn trên bốn key riêng biệt, một request mỗi key và cùng model `gemini-3.1-flash-lite`. Cả bốn trả `503 UNAVAILABLE`. Chưa có key phản hồi thành công để chạy tiếp ca chat. Kết luận này áp dụng cho model và thời điểm đo. [Mã lỗi Gemini](https://aistudio.google.com/docs/api-errors)

**Chat live ngoài Hà Nội (10/12/2026).** Qua UI cổng `13045`, đã gửi yêu cầu tìm căn hộ Đà Nẵng và phòng gần Đại học Cần Thơ. Gemini `gemini-3.1-flash-lite` trả 503 hai lần cho Đà Nẵng. Ca Đại học Cần Thơ đầu tiên vào lúc cooldown nên không gửi HTTP. Thử lại sau cooldown nhận thêm một 503, tổng 3 request Gemini. Cả ba lượt kết thúc `MODEL_UNAVAILABLE`, có 0 receipt, version hồ sơ hiện tại vẫn 0 và mỗi lượt có 0 job P02 trong API lẫn PostgreSQL. Chưa nghiệm thu model trích địa bàn, bàn giao đúng một job hay Top 5 từ chat live. Kết quả tìm thật từ form và hồi quy nguồn bên dưới vẫn dùng được làm đối chứng riêng.

**P01–P02, địa bàn theo nhu cầu (10/12/2026).** Luồng chat, form và API cũ dùng địa bàn do người thuê nhập hoặc hồ sơ snapshot, bỏ mặc định PTIT/Hà Đông. Hà Nội là phạm vi của nhà đăng Trọ Hà Nội và nền bản đồ dự phòng. eno đọc theo địa bàn đầu vào, thử tìm theo chữ nếu bộ lọc địa điểm trả rỗng. Cả ba runner đều có ca hồi quy ngoài Hà Nội. Nếu Trọ Hà Nội trả thẻ qua truy vấn chung, cần bằng chứng địa bàn trước khi đưa vào kết quả. Bản đồ tra cứu và chấp nhận tọa độ hợp lệ ngoài Hà Nội. Giao diện live chỉ hiện kết quả của job thực tế. GiayToNha vẫn cần quyền workspace.

Lượt đọc nguồn thật ở Đà Nẵng, Phủ Lý và Tây Hồ dùng 0 Gemini. Hai nơi đầu có lần lượt 5 và 2 tin cần kiểm tra giá tháng. Tây Hồ có 5 tin ưu tiên với bằng chứng địa bàn. PostgreSQL fixture đạt 369 test, 2 bỏ qua, 10 ca live không chọn. Bộ chấm offline đạt 20 ca, replay giữ đủ 6 kết quả, và 7 ca Playwright mục tiêu đạt, gồm hai ca đọc nhà đăng thật trong và ngoài Hà Nội. Đã build trên `localhost:13045` với `baseline`. [Quyền và phạm vi nguồn](docs/f02-source-permissions.md)

**P02, đối chứng chọn lượt đọc Top 5 (10/12/2026).** Đã build runner mới trên bản nghiệm thu `localhost:13045`; worker tiếp tục phục vụ `baseline`. Chạy 144 lượt cho 36 kịch bản với bốn cấu hình, 0 request Gemini. Tập holdout có 64 vị trí có tin ở bản đang chạy và 89 ở từng bản luân phiên, thích ứng. Cả hai bản mới đọc 480 chi tiết. Chấm mù nội bộ 14 cặp thuộc ba kịch bản, ba phương án đều trả 11 thẻ thiếu bằng chứng HARD và 0 căn có mã đủ HARD. Kiểm lại API GiayToNha trả 401 khi chưa có quyền workspace. Còn 394 URL trùng giữa hai tập. Gate giữ baseline. Backend có PostgreSQL đạt 359 ca, 2 bỏ qua và 10 ca live không chọn. Bộ chấm offline đạt 20 ca, Playwright đạt 5 ca. Worktree còn thay đổi từ các mốc trước. [Báo cáo, nhãn và lệnh tái lập](reports/f02-research-engine/top5-impact/README.md)

**P01 → P02, kiểm chứng hai lỗi ngày 10/12/2026.** Khi hai tin cùng mã căn trong cùng nguồn kiểm kê ghi hai phường khác nhau, cả reader mặc định và scheduler trả `CONFLICT` ở cả hai thứ tự. Bộ Top 5 có bốn căn xác minh được và một căn mâu thuẫn chờ đối chiếu. Receipt, hồ sơ hai scope và snapshot đến worker giữ nguyên HARD/SOFT của điều kiện phức hợp. Điều kiện SOFT còn mở hiển thị để hỏi lại, điều kiện HARD còn mở chặn việc báo đủ bằng chứng. Ghi chú cũ thiếu phân loại tiếp tục được đánh dấu cần xác minh.

Trên bản nghiệm thu `localhost:13045`, đã build lại API, worker và web. Chạy pytest với PostgreSQL riêng và `-m "not live"` được 355 đạt, 2 bỏ qua, 10 live không chọn. Bộ chấm offline đạt 18 ca, replay khớp 6 ca, Ruff và TypeScript đạt. Playwright đạt 5 ca gồm một lần đọc lại thẻ có quan sát nguồn thật và bốn chuyển trạng thái có kiểm soát. Một request thật cho câu tiếng Việt có hai scope nhận HTTP 503 từ Gemini trước quyết định đầu tiên. Ca này có 0 receipt, cả hai version bằng 0 và 0 job. Phần diễn giải câu đó bằng model live còn mở. Regression đi qua adapter với phản hồi Gemini kiểm soát nằm ở [test Gemini](backend/tests/test_gemini_agent.py), [test receipt PostgreSQL](backend/tests/test_postgres.py) và [test nhận diện phòng](backend/tests/test_room_identity.py).

**P02 M2–M5, ngày 10/12/2026.** Bản nghiệm thu local ở `localhost:13045`, worktree `codex/architecture-verification`. Runner thử nghiệm phân biệt tin/phòng/tòa, mở rộng địa bàn theo vùng đi tới, lập lịch khám phá và đọc chi tiết, ghi chi phí trước khi gọi nguồn, phục hồi kết quả tạm theo lease và hai version. Đã thử adaptive trực tiếp và trả cả API lẫn worker về baseline. Không đổi schema PostgreSQL. Worktree vẫn chứa nhiều thay đổi chưa commit của các mốc trước.

Đã tái hiện lỗi ngân sách đọc bị nhánh toàn Hà Nội chiếm toàn bộ khi tìm Đống Đa và lỗi mất kết quả tạm nếu worker chết sát deadline. Kiểm thử sản phẩm dùng PostgreSQL thật và trình duyệt, gồm cả trường hợp hai khuôn khổ quyền sở hữu và phiên bản hồ sơ. Đọc [báo cáo và lệnh tái lập](reports/f02-research-engine/m2-m5.md) để phân biệt test thật, ca kiểm soát và điều kiện nghiệm thu còn mở.

**Việc ưu tiên tiếp theo của P02:** lấy quyền đối chứng trên một bộ phòng có mã căn ổn định, tách cụm đăng lại trước khi giao gói holdout cho người chấm độc lập.

Lần chạy M5 có 216 lượt cho 36 kịch bản, 405 URL phân biệt, 0 model call. Long Biên 5 triệu trả 0 tin ưu tiên ở cả hai phương pháp. 332 URL trùng giữa dev và holdout, chưa có mã căn hay nhãn độc lập. Kết luận của gate là giữ baseline. Lệnh thu và chấm ở README; [gate M5](reports/f02-research-engine/m5-paired/release.json). Backend fixture + PostgreSQL đạt 343 test, 2 skip và 10 ca live không chọn.

### Các lần thử nguồn trước M2

**P02, thử nguồn và bằng chứng ngày 10/12/2026.** Nhánh local `codex/architecture-verification`, bản nghiệm thu ở `http://localhost:13045`. Baseline Git local `refs/homematch/baselines/p02-pre-research-v1` đóng băng code bẩn đang chạy trước M1. Reader trả bằng chứng cho từng điều kiện, trạng thái mâu thuẫn, thời điểm đọc và trường nguồn. Hai nguồn chuyên ngành tiếp tục là mặc định. Overlay SearXNG/Mwmbl giới hạn host/đường chi tiết, dùng chung ngân sách đọc và chỉ giữ cache trong một lượt. Không dùng ETA để xếp hạng. Không migration hoặc push.

So sánh cặp nguồn thật cho Đống Đa và Long Biên. SearXNG lần lượt trả 6 và 1 URL, thêm 0 tin có thể đọc. Hai phiên bản trả cùng 5 và 0 tin. Gói mù dev Đống Đa có 14 tin, chưa có nhãn độc lập. Chưa chứng minh tăng số phòng riêng biệt. Lệnh chạy, số đo, giới hạn và đầu ra tại [báo cáo thử nguồn](reports/f02-research-engine/README.md). Worktree còn thay đổi cũ ngoài phạm vi.

Kiểm tra các mốc M0–M1 gồm replay 6 bộ xếp hạng cũ, test nguồn/job, bộ chấm, PostgreSQL, typecheck và Playwright đọc thẻ bằng chứng với nhà đăng thật trên cổng 13045. Khi chạy backend local, dùng `uv run --no-sync pytest -q -m 'not postgres and not live'` từ thư mục `backend` để subprocess Graphiti import đúng package.

Image cuối chạy bằng container fixture riêng có mount corpus, reports và tools: 333 backend test đạt, 2 skip, 10 live deselected. UI, API và worker đã khởi động lại, DB cũ tiếp tục chạy. Sidecar SearXNG thử nghiệm đã dừng.

Lần kiểm tra Long Biên lúc 15:57 ngày 10/12/2026: chạy lại dev-02 trên đúng ngân sách; baseline và nhánh web đều trả rỗng. OpenAPI GiayToNha có mã từng phòng nhưng endpoint dữ liệu trả 401 khi chưa cấp khóa. Ba trang studio MixStay được mở trên UI đều ghi mã tin. Đã lưu lần chạy và [đối chiếu nguồn](reports/f02-research-engine/long-bien-room-sources.md). Chỉ thay báo cáo và bàn giao, không đổi logic tìm/xếp hạng.

GiayToNha là ứng viên cho bước đối chứng mã căn ở Long Biên.

| Thuộc tính | Giá trị tại lần bàn giao này |
| --- | --- |
| Cập nhật | 10/12/2026, Asia/Ho_Chi_Minh |
| Bộ hướng dẫn | v1.0, dành cho giai đoạn trước build |
| Feature | F01 và lát cắt đầu F02 — Đối chiếu nhà thuê |
| Baseline sản phẩm | [docs/f01-plan.md](docs/f01-plan.md), phiên bản 1.1 |
| Trạng thái implementation | F01 và F02 được tích hợp cho bản chính. F02 tìm tin thật từ chat và màn đối chiếu, đồng thời có bản đồ mô phỏng |
| Repo đích / branch | hoanganhb680-arch/HomeMatch, nhánh chính `main` |
| Stack/auth/database | FastAPI, PostgreSQL 17, cookie session local, MCP SDK Python 2.3, LangGraph, Next.js 16 |
| Build / unit / integration | Build Compose và frontend, test backend với PostgreSQL thật và Playwright đã chạy |
| Benchmark / eval | Đã đo fixture và chạy bộ eval F01. Gemini và Graphiti local đã chạy smoke live. Chưa nghiệm thu OpenAI hoặc Zep Cloud |
| Backlog commute | Đo thời gian đi xe máy trên tập cửa vào đã xác nhận trước khi cân nhắc đưa vào thứ hạng. |

**Kiểm chứng ghim và cao điểm, 10/12/2026.** Chạy nguồn thật tại 9 khu, 28 tin vào shortlist từ 6 khu, 23 có ghim và 5 thiếu ghim. Lấy hai ghim đầu mỗi khu có tin, đo được 24 tuyến ô tô/xe máy bằng Valhalla. Google Maps web cho 18 dự báo ô tô trên 6 tuyến, ba khung giờ ngày 11/12. Khi làm tròn tới phút, 4/6 ETA HomeMatch thấp hơn cả đầu dưới của dải Google lúc 18:00. Một số ghim khớp mạng đường trong vài mét nhưng còn nghi vấn địa chỉ. Chưa đủ căn cứ cho xếp hạng, xe máy cao điểm và cửa vào thực địa còn thiếu đối chứng. [Mẫu, liên kết tin và các số đo](reports/f02-commute-hanoi-2026-12-10.md)

Thêm nhãn ghim/thiếu tọa độ trên thẻ, nhãn thời gian chưa xét giờ khởi hành và liên kết Google Maps dùng đúng cặp tọa độ/phương tiện. Thêm công cụ tái đo `tools/f02_audit_commute.py`. Đã triển khai web local trên 13045, giữ DB. `uv run --no-sync pytest -q tests/test_research_geo.py tests/test_research_pilot.py` đạt 79 ca, Ruff và TypeScript đạt, replay tái lập 6 bộ xếp hạng. Playwright đạt 2/2 gồm tin cũ thiếu tọa độ và tìm tin/đo tuyến live, so kết quả trên thẻ và tọa độ trong link Google. Không gọi Gemini. Worktree vẫn có các thay đổi cũ chưa commit.

**Bản đồ đường phố và đường đi F02, 10/12/2026.** Worktree `codex/architecture-verification`, bản nghiệm thu `http://localhost:13045` dùng DB hiện có. Thẻ chat và form mở bản đồ chi tiết, có lớp tổng quan dự phòng. Reader lưu ghim do nguồn công bố ở từng tin. Photon cho chọn địa danh, Valhalla đo tuyến theo phương tiện và hiển thị đoạn lệch từ ghim tới mạng đường. Tái hiện rồi sửa lỗi panel Đối chiếu che bản đồ khi đổi từ desktop sang mobile. Đã thay đổi reader, API geo, thẻ tin, hộp thoại responsive, lớp bản đồ, Compose và test. Có nhiều thay đổi cũ chưa commit trong worktree.

- `uv run --no-sync pytest -q tests/test_api.py tests/test_research_geo.py tests/test_research_pilot.py` đạt 89 ca. Ruff, TypeScript và Compose production build đạt. Gọi API đo tuyến khi chưa đăng nhập trả 401.
- Ba ca Playwright của lượt nghiệm thu đạt 3/3, gồm mở lại chat có điều kiện còn thiếu, mở bản đồ mẫu và tìm tin thật rồi chuyển tuyến giữa viewport 1440/390 px. 5 tin Đống Đa, 4 có ghim của nguồn. Giữa một đoạn phố Chùa Bộc và Học viện Ngân hàng, đi bộ 605 m/481 s, xe máy 1.355 m/307 s. Chọn ghim nguồn của tin 242 Đường Láng tới cùng đích cho tuyến xe máy 3.177 m/622 s, đầu tuyến lệch ghim 3 m, cuối tuyến 25 m. Các số là phản hồi provider tại lần đo. Dùng 0 request Gemini. [Hợp đồng, nguồn bản đồ và lệnh kiểm tra](docs/f02-research-ui.md#bản-đồ-và-quãng-đường-tại-hà-nội)
- Kiểm tra độc lập ba tile vector zoom 14 ở Chùa Bộc, Hà Đông và Long Biên đều có lớp đường, công trình và số nhà. Chưa kiểm chứng mức phủ cho toàn thành phố, vị trí cửa nhà hay thời gian thực địa. Phần tái kiểm Gemini với trần ngân sách mặc định của P01 vẫn mở.

**Giao diện Top 5 tím mực, 09/12/2026.** Giá thuê tháng và địa chỉ đứng đầu mỗi thẻ, phần hổ phách chỉ rõ dữ kiện còn thiếu hoặc khác nhu cầu. Thanh chat dùng một nền tím, panel hồ sơ làm nổi bật giá trị và giữ nhãn phạm vi. Bản web chạy cổng 13045 với DB nghiệm thu cũ. Kiểm tra 3 tin nguồn thật ở 1440 px và 390 px cùng thao tác đổi chat, giữ nháp và mở lịch sử hồ sơ. Playwright đạt 8/8, TypeScript và Compose build đạt. [Kết quả kiểm tra](reports/p01-p02-live-audit.md#giao-diện-top-5-tím-mực--09122026).

**Tiến độ tìm thật và danh sách trong chat, 09/12/2026.** Progress dùng chung truy vấn chi tiết job với màn Đối chiếu. Khi job kết thúc, chat cập nhật từ receipt của job và giữ vị trí đọc. Danh sách hiển thị tối đa 5 tin theo thứ tự P02, kèm điều kiện thiếu hoặc khác nhu cầu trên từng tin. Bản chạy cổng 13045 dùng dữ liệu Compose nghiệm thu cũ. Thao tác live xen kẽ ghi nhận cả QUEUED và READING, một job Đống Đa và 3 tin thật. Ca này từ bản trước sửa semantic còn dùng trần mặc định do Gemini bỏ đề xuất ghi. Bản cuối xác minh hoãn tạo 0 job, còn ca khởi tạo yêu cầu 4 triệu gặp deadline trước header Gemini. [Bằng chứng lượt chạy và kiểm thử](reports/p01-p02-live-audit.md#tiến-độ-tìm-thật-và-top-5-trong-chat--09122026).

**Audit thao tác chéo trên UI nghiệm thu, 09/12/2026.** Bấm xen kẽ trên Chromium live cổng 13045, đổi chat và viewport, mở panel, quay lại và reload. Sửa mất nháp tin và mẫu bản đồ theo chat, composer cướp focus, truy vấn lịch sử theo từng phím, trở về sai panel và reload sai chat khi mở Đối chiếu lúc chờ POST tạo chat. Hai lần đo exploratory mỗi lần thực hiện 94 thao tác qua 26 loại điều khiển. Bản nghiệm thu đã rebuild và Playwright live đạt 7/7. [Chuỗi tái hiện, kết quả và phần còn mở](reports/p01-p02-live-audit.md#audit-thao-tác-xen-kẽ-trên-ui--09122026).

**Trang đăng nhập nghiệm thu, 09/12/2026.** Bản cổng 13045 đang chạy trang đăng nhập một bước với ảnh minh họa Hà Nội ở desktop, ô username hỗ trợ autofill, nút hiện mật khẩu và báo lỗi trong form. Stack thử đọc `DEMO_USERNAME` và `DEMO_PASSWORD` từ tệp môi trường riêng. Tài khoản `tester1` trỏ đúng owner nội bộ `an`; API trả 401 cho hai tên cũ và 200 cho tên mới với cấu hình nghiệm thu. Đối chiếu trước/sau vẫn có 44 chat, 50 tin và 21 hồ sơ của tài khoản nghiệm thu. Playwright trên 13045 kiểm ở 320, 390, 768 và 1440 px, gồm mật khẩu sai, hiện/ẩn và Enter thành công. `uv run --no-sync pytest -q tests/test_api.py --tb=short` đạt 11 ca. TypeScript, Ruff và Compose build đạt. Bản nghiệm thu vẫn chạy. Nền ngoài trang đăng nhập đã chuyển sang tím than và được kiểm lại trên Chromium desktop/mobile cùng ca Playwright đăng nhập.

**Kiểm lại live toàn bộ luồng P01/P02 sau thay đổi transcript, 09/12/2026.** Xác minh UI responsive, hồ sơ hai scope và phân biệt giả định bằng hai receipt, Graphiti ghi/truy xuất thật và xóa qua UI, P02 Đống Đa đúng một job, nguồn Hà Nội, A2A chống trùng và loại snapshot cũ. Sửa panel inline bị áp exit animation gây tràn ngang khi đổi viewport. Event Graphiti gặp lỗi Gemini trước ghi nay kết thúc FAILED, thay vì khóa hàng đợi ở UNKNOWN. Vẫn giữ UNKNOWN cho lỗi chưa chắc trạng thái ghi. Sau sửa đã kiểm PostgreSQL 321 ca đạt và E2E fixture 28 ca đạt. Các lượt Gemini cần để chốt nhắc lại tin đầu, hoãn tìm và trả lời memory trên UI gặp deadline. [Ma trận live và các lượt chạy](reports/p01-p02-live-audit.md#kiểm-lại-sau-thay-đổi-transcript--09122026).

**Toàn bộ transcript theo cuộc hội thoại, 09/12/2026.** Adapter nạp tất cả tin của đúng `conversation_id` từ PostgreSQL theo thứ tự, giữ nguyên vai trò và nội dung. Gỡ giới hạn 6 tin và 700 ký tự. Test mới kiểm payload qua Gemini SDK có 8 tin trước đó, giữ cả dữ kiện sau mốc 700 ký tự, và loại đúng một cuộc chat khác cùng tài khoản. Với PostgreSQL và Graphiti local trên Compose thử cổng 13045, API privacy xác nhận provider `graphiti`. Hai lượt smoke Gemini có 10 tin cũ đã được seed và memory dài hạn tắt để phân biệt nguồn. Run `678ef426-6be1-4511-a7ad-530a4abe345a` hết deadline chưa có header. Run `76387fdf-3de1-42ba-b8ff-55d98e6d6681` nhận HTTP 503. Khả năng nhắc lại từ đầu đoạn chat chưa xác nhận được bằng model live. 70 ca offline đạt, 2 deselected, bằng `uv run --no-sync pytest -q tests/test_gemini_agent.py tests/test_chat_model.py tests/test_semantic_intent.py -m "not live" --tb=short`. Ruff, Compose build và hai test context chạy lại đều đạt. Bộ nhớ dài hạn tạm chọn `MEMORY_PROVIDER=graphiti` theo cấu hình Graphiti/FalkorDB có sẵn. Bản sửa ở worktree local.

**Đã xác minh P02 tiếp tục yêu cầu đang chờ, 09/12/2026.** Khi có yêu cầu tìm đang hoạt động, adapter nạp nguyên văn lượt người dùng giao việc và lời hỏi của trợ lý từ sổ tin nhắn cùng thread. Gemini dùng điều kiện người dùng đặt để phân biệt trả lời đủ, hoãn và chuyện ngoài yêu cầu. Quyền hỏi không tạo thêm điều kiện bắt buộc. Backend giữ xác minh dẫn chứng, version và chống trùng. Không thêm lượt gọi model hay schema nghiệp vụ. Kiểm thử hồi quy ngoài ngân sách dùng giới hạn thời gian đi bộ để xác nhận nội dung thực sự tới Gemini qua HTTP, không suy ra hành động từ cấu trúc mới. Từ `backend`, `uv run --no-sync pytest -q tests/test_gemini_agent.py tests/test_chat_model.py tests/test_semantic_intent.py -m "not live" --tb=short` đạt 69, loại 2 ca live. Ruff, TypeScript và Compose build đạt.

Trên Chromium và Compose thử cổng 13045, dùng tài khoản Bình chưa có hồ sơ mặc định, cả hai ca trong `tests/pending-search.spec.ts` đạt. Người thuê yêu cầu tìm phòng Đống Đa sau khi trả lời trần giá. “4 triệu nhé” lưu `budget.max=4000000`, tạo đúng một job `f4cb2ef5-abd9-4801-a804-597fb94169eb` và hiển thị 3 tin thật sau reload. “để mai tìm” tạo 0 job và xóa trạng thái chờ, run `b73514de-65bf-4be9-9343-1ccf8c8e2763`. Đối chiếu trực tiếp số job trong PostgreSQL. Tổng 4 request Gemini, cả 4 HTTP 200, mỗi lượt một request, 0 retry và 0 fallback. Lệnh trong `web`: `npx playwright test tests/pending-search.spec.ts --workers=1` với `LIVE_PENDING_SEARCH=1`, `HOMEMATCH_TEST_URL=http://localhost:13045`, `HOMEMATCH_PENDING_ACCOUNT=binh`. Thay đổi còn local ở `codex/architecture-verification`.

**Kiểm thử live P01/P02 ngày 09/12/2026.** Playwright trên Compose thử riêng kiểm hồ sơ, quyền, dừng chat, memory Graphiti qua hai chat và xóa graph, nguồn thuê Hà Nội, A2A retry, hồ sơ đổi version và bản đồ mẫu. Sửa thanh lịch sử nhận đoạn đầu ngay khi server báo đã tiếp nhận lượt chat. Bỏ bốn trường cũ trong schema sinh Gemini. Hai gate chưa đạt: lưu mặc định thiếu `scope_evidence`, và Gemini lưu câu trả lời ngân sách nhưng chọn giữ trạng thái tìm. HTTP 503 và deadline cũng xuất hiện độc lập. Các nhánh feature lịch sử đều là tổ tiên của main theo Git local. Kiểm trên bản tích hợp chưa commit trong `codex/architecture-verification`. [Ma trận, trace và lệnh tái chạy](reports/p01-p02-live-audit.md).

**P02 làm theo quyết định hội thoại.** Bỏ bước buộc hỏi khu vực rồi trần ngân sách. Model chọn ghi nhận yêu cầu chờ kèm câu hỏi nếu cần, hoặc bàn giao ngay với thông tin hiện có. Tiếp tục tìm cần một hành động có căn cứ trong tin hiện tại và một yêu cầu đang chờ. Bỏ bước backend tự chuyển trích dẫn cũ thành quyết định tiếp tục dựa trên receipt. Câu hỏi do model đưa ra đi qua quyền hỏi và budget hiện hữu. Hủy, hoãn, chống job trùng và kiểm snapshot/version dùng hợp đồng cũ. Các trace live ghi dưới đây thuộc bản trước. Ca mới dùng output mô phỏng và không gọi Gemini. Với PostgreSQL thử riêng, `uv run --no-sync pytest -q tests ../tests/agent_evals -m "not live" --tb=short` từ `backend` đạt 317 passed, 2 skipped, 10 deselected. Cùng hồ sơ trống, model có thể yêu cầu tìm ngay hoặc chọn hỏi chỗ đậu xe hay câu hỏi mở. Tiếp tục đã có căn cứ tạo một job, replay giữ một job, hoãn hoặc chỉ trích tin cũ tạo 0 job. Ruff đạt.

**Refactor P01 sau khi khóa baseline.** Bộ chấm kiểm ghi chú theo cả hai scope, số job lưu thật, ID và version của job. [Baseline](reports/f01-single-write-baseline.json) giữ SHA-256 của gold và source, ghi 5 request với 2/5 lượt khớp nhãn. Bộ test mục tiêu offline trước đổi runtime đạt 76. Gemini hiện gửi patch một lần cùng phản hồi cuối. Tool OpenAI chỉ chuẩn bị đề xuất. Cả hai cùng áp dụng qua một đường MCP sau khi model hoàn tất. Các đợt vẫn có thể tạo hai receipt theo hai scope. Bỏ cặp quyết định tìm và thời điểm có thể tự mâu thuẫn. Bỏ yêu cầu phải dùng số thứ tự đoạn cho chỉ thị đã trích nguyên văn. P02 giữ phần giải đáp khi thông báo trạng thái tìm và cho phép ngân sách mục tiêu khi phù hợp.

Tổng cộng đúng 12 request Gemini gồm 5 baseline, 5 bản trung gian và 2 đối chiếu sau khi bỏ tool đề xuất Gemini. Ở [bản trung gian](reports/f01-single-write-candidate.json), hai trường hợp cố gọi tool lần đầu vượt giới hạn một request mỗi lượt thử. [Lượt live cuối](reports/f01-single-write-final.json) đã mở yêu cầu chờ, ghi đúng mức 4 triệu nhưng trích lại câu giao việc từ lượt trước nên chưa tạo job. Sau khi hết quota, sửa bằng cách đối chiếu với yêu cầu chờ, receipt của field đang hỏi và profile hiệu lực. Test phát lại hai response thật qua transport giả, kiểm đúng một job và document P02. Test hoãn sử dụng output mô phỏng. Không gọi thêm model sau bản sửa cuối. `reports/f01-single-write-final.json` là trace live trước sửa nối tiếp. Bộ regression cuối chạy trong `backend` với TEST_DATABASE_URL PostgreSQL thử riêng bằng `uv run --no-sync pytest -q tests ../tests/agent_evals -m "not live" --tb=short` đạt 312 passed, 2 skipped, 10 deselected. Case phát lại trực tiếp trên PostgreSQL kiểm đúng một job cho lượt ngân sách, không tạo thêm khi replay, document worker và hai scope. `uv run --no-sync ruff check app tests` đạt. P02 đọc nguồn fixture trong test. Bản sửa còn ở worktree local `codex/architecture-verification`.

**Audit chốt hướng P01/P02 ngày 09/12/2026.** Một đề xuất cho mỗi lượt chat, một đường ghi dùng chung service, giữ căn cứ và nguyên nghĩa điều kiện chưa biểu diễn được. Bàn giao A2A sau commit. Cải thiện evaluator trước khi thay runtime. Đã kiểm tra 111 hội thoại/169 lượt trong corpus, chạy 74 ca offline và hai probe cô lập về quyết định sai nghĩa có trích dẫn hợp lệ. Phiên audit dùng 0 request Gemini. [Báo cáo và quyết định](reports/p01-natural-dialogue-audit.md).

**Kiểm chứng lại nguyên nhân lỗi ghi chú.** Bản schema trước vẫn chấp nhận yêu cầu có field nếu lượt phân loại đầu gắn nhãn ngoài catalog. Test hồi quy phát đúng quyết định sai đó. Adapter Gemini hiện kiểm lại các mục STATED sắp đi vào ghi chú, trong cùng PreferenceAgent và ngân sách của lượt. Nếu map được, nó tạo operation theo catalog, giữ nguyên scope và chứng cứ từ quyết định gốc. Nếu điều kiện đầy đủ nhưng không biểu diễn được, nó giữ nguyên ghi chú. Nếu kết quả kiểm thiếu hoặc chưa chắc, batch chưa ghi và P02 chưa bắt đầu. Turn chỉ có field không gọi bước kiểm này.

Kiểm bằng hai request Gemini. Cả hai ca mô phỏng lượt phân loại đầu đưa một nhu cầu thang máy vào ghi chú. Request thật đầu map đúng thang máy nhưng trả UNCERTAIN cho điều kiện cửa kính, nên không có receipt hay job. Sau làm rõ quy tắc cho điều kiện kết hợp, request thật thứ hai map đúng một cách diễn đạt mới về thang máy thành `amenities.elevator=true, HARD`, giữ nguyên điều kiện chung chủ có lối vào riêng. Đối chiếu hai receipt SUCCESS, hai revision, hai scope version 1/1, một A2A job và document P02. Lệnh live chọn đúng ca `tests/test_mixed_holdout.py::test_live_residual_review_repairs_replayed_bad_decision[followup]` với `LIVE_RESIDUAL_REVIEW=1`, key và database thử riêng. [Báo cáo hai lần gọi](reports/f01-residual-review.json).

Suite offline với PostgreSQL thử đạt 312 passed, 2 skipped, 8 deselected. Test lỗi phân loại chạy cả khi đánh giá lại trả field và khi yêu cầu làm rõ, trong trường hợp làm rõ kiểm thêm rằng không có P02 job. Chạy `uv run --no-sync ruff check app tests` thành công. Bản sửa ở worktree `codex/architecture-verification`.

**Kiểm chứng Gemini chọn field và ghi chú, 09/12/2026.** Checkpoint của lượt lỗi trước đó cho thấy model chọn ghi chú cho yêu cầu thang máy ngay trong `preference_patch`. Wire cũ cho phép ghi chú tự do song song với danh sách operation. Wire mới bắt buộc chọn biểu diễn cho từng tiêu chí. Trường có sẵn dùng schema Operation. Điều kiện phụ thuộc hoặc ngoài catalog giữ nguyên mệnh đề có bằng chứng. Cả hai đường ghi Gemini dùng chung bộ giải mã. Các document PostgreSQL đã lưu vẫn giữ lịch sử gốc.

Trên PostgreSQL thử cổng 55444, hai câu dự phòng khóa nhãn trước bản sửa cuối đều đạt. C lưu `amenities.elevator=true, HARD` mặc định và giữ điều kiện ban công ở đợt hiện tại. D lưu `amenities.washing_machine=true, HARD` cho đợt hiện tại và giữ điều kiện giao chìa khóa ở mặc định. Mỗi ca có hai receipt SUCCESS, hai revision, version 1/1 và một job A2A. Worker đưa đúng document cùng tham chiếu bằng chứng vào hàm đọc nguồn. Nguồn tin được thay bằng fixture để phép thử dừng đúng biên P02. [Bằng chứng live](reports/f01-representation-holdout.json). Test phát lại hai response đã thu dùng MockTransport và chấm theo nhãn khóa trước đó.

Tổng 5 request Gemini. Một request dev hết deadline trước response. Hai request thử đầu trả HTTP 200 nhưng validator bác ghi chú có thuộc tính operation, khiến cả batch trống. Schema cuối tách phần tử catalog và phần tử ghi chú. Ghi chú có thể biểu đạt thao tác SET hoặc độ quan trọng của cả mệnh đề, còn toán hạng field bị từ chối. Hai request cuối trên câu dự phòng đều HTTP 200, không retry, không fallback. Hai ca lỗi đầu là dữ liệu chẩn đoán, không tính vào tỷ lệ đạt của bản cuối. Chạy live chọn duy nhất một cặp bằng `LIVE_REPRESENTATION_HOLDOUT=1` và `uv run --no-sync pytest -q -s "tests/test_mixed_holdout.py::test_live_representation_holdout[reserve]"` trong `backend` với TEST_DATABASE_URL và key qua môi trường.

Trong `backend`, với TEST_DATABASE_URL riêng, `uv run --no-sync python -m pytest -q tests ../tests/agent_evals -m "not live" --tb=short` đạt 310 passed, 2 skipped, 7 deselected. Sau khi giữ trường hợp danh sách criteria rỗng là không ghi, chạy lại `tests/test_gemini_agent.py tests/test_mixed_holdout.py -m "not live"` đạt 47 passed, 6 deselected, gồm hai replay từ response thật. Ruff check/format đạt. Các thay đổi ở nhánh local `codex/architecture-verification`. DB thử dùng lại volume riêng và được dừng sau kiểm chứng.

**Kiểm chứng trước đó.** A2A là đường bàn giao P01 → P02. Agent Card công khai qua cổng web, JSON-RPC dùng cookie và version 1.0. P01 tạo cùng một ResearchJob khi hoàn tất chat. Test phủ replay cùng ID, quyền hai người dùng, hủy, hết deadline khi không có worker và nhận artifact. Hai URL eno.vn cùng ID tin gốc nay chỉ cần đọc chi tiết một lần.

Gemini dev tái hiện lỗi câu hỏi CORE thiếu field sau khi hai receipt đã commit. SDK replay cũng tái hiện được lỗi cùng kênh trước commit. Nguyên nhân chi tiết của lần cũ trước khi ghi chưa truy ngược được. [Kết quả holdout A/B](reports/f01-mixed-holdout.json) ghi đủ cả hai scope và phân biệt giả định. B bỏ sót câu trả lời phí đỗ xe do model đặt vào kênh văn bản tự do. Sau khi bắt buộc lựa chọn `information_answer` trong schema sinh, [ca mới C](reports/f01-mixed-followup.json) hiển thị được phần trả lời và giữ nguyên số người, nhưng đưa yêu cầu thang máy vào ghi chú thay vì field. Ca C vẫn FAIL dù có cả hai receipt và hai version 1/1. Tổng lượt làm việc này dùng 5 request Gemini. Không dùng từ khóa để chuyển note thành field. [Chi tiết các ca](reports/p01-p02-architecture-verification.md).

Đã kiểm riêng Graphiti trên FalkorDB thử với 0 request model. Câu hỏi có từ chung lấy được sự kiện gốc. Dữ kiện đã hết hiệu lực có nhãn thời gian trong context, dữ kiện hiện hành xếp trước. Truy vấn diễn đạt khác hoàn toàn trong một ca thử vẫn bỏ sót dữ kiện. Lệnh kiểm riêng là `uv run --no-sync python -m pytest -q -s tests/test_memory.py -k "original_episode or superseded_claim"` với `HOMEMATCH_TEST_FALKORDB=1`, host và port trỏ vào graph thử. Hai ca đạt.

Trong `backend`, `uv run --no-sync python -m pytest -q tests ../tests/agent_evals -m "not live" --tb=short` với PostgreSQL 17 ở 55444 đạt 306 passed, 2 skipped, 5 deselected. Hai ca FalkorDB opt-in đã chạy riêng ở trên. Ruff check/format, kiểm lock offline, `uv pip check`, TypeScript và build Compose đạt. Trên cổng 13044, `npm run test:e2e` đạt 28 passed, 6 skipped. Sau build cuối, chạy lại năm ca A2A và workspace đạt 5/5. Replay xếp hạng F02 khớp sáu ca. Cổng 3030 tiếp tục phục vụ bản main. Các thay đổi trong worktree chưa commit.

**Bản kiểm chứng kiến trúc trên nhánh `codex/architecture-verification`, xuất phát từ `4eb7ed0`.** [Kết quả đối chiếu từng nhận xét](reports/p01-p02-architecture-verification.md). Đường ghi P01, recovery sau envelope lỗi và binding consent/provider đã có hồi quy. F02 có ResearchJob dùng chung, hủy job đang đọc, lịch sử mở lại, tiến độ theo nguồn, expiry 24 giờ và so HARD/SOFT bằng bằng chứng có cấp địa lý. Migration 0003 và 0004 đã chạy trên PostgreSQL thử riêng. 3030 vẫn dùng bản main trước thay đổi này.

Trong `backend`, chạy `uv run --no-sync python -m pytest tests ../tests/agent_evals -m "not live" -q` với TEST_DATABASE_URL PostgreSQL 17 tại cổng thử 55444: 292 passed, 1 skipped, 3 deselected. Thêm ca nâng từ 0003 với chat cũ rồi chạy riêng `pytest -q tests/test_research_upgrade.py`: 1 passed. `alembic check`, Ruff, TypeScript, build Compose đều đạt. Playwright trên Compose riêng ở cổng 13044, `LIVE_RENTAL_SOURCES=1 npm run test:e2e`: 29 passed, 4 skipped (live model/replay). Đã tìm thật theo địa bàn và toàn Hà Nội, hủy từ trình duyệt rồi reload mở lại lịch sử. Replay sáu kịch bản xếp hạng và validate corpus 111 hội thoại/169 lượt đạt.

Gemini 3.1 Flash-Lite, DB và tin người dùng tổng hợp, không bật memory. Ba lần thử sớm cùng câu kết hợp Tây Hồ, chỗ để xe mặc định và mức 9 triệu giả định: hai lần fallback (một lần có receipt, một lần không ghi), một lần thành công đúng hai scope và không ghi ngân sách. Một lần thử với câu mới sau bản sửa cuối, Ba Đình ở scope hiện tại và điều hòa HARD ở mặc định, giả định 8 triệu không ghi: 2 receipt, 0 fallback, 1 HTTP request. Tổng 4 HTTP request Gemini. Chưa có acceptance về accuracy trên holdout hay Zep Cloud.

Bản sửa và test đang ở worktree local, chưa phát hành. Backlog về nguồn theo phòng tiếp tục được ghi tại mục 3.

**Đã có**. Ứng dụng chạy ở http://localhost:3030, với tài khoản fixture An và Bình. Migration 0002, API và web đã healthy. Port 3030 được chọn vì 3000 đang dùng bởi một dịch vụ khác. Scope triển khai local dùng dữ liệu tổng hợp.

**Bằng chứng**. Xem [đánh giá](reports/f01-evaluation.md), [độ trễ](reports/f01-latency.md) và [README](README.md). Benchmark 120 lượt/cấu hình với fixture nhằm đo đường local. Accepted và Profile API chưa đạt mục tiêu p95 trong lượt đo này.

HANDOFF ghi hiện trạng. Các quyết định đầy đủ nằm trong plan; không dùng file này để âm thầm đổi scope hoặc ngưỡng nghiệm thu.

**Quyết định theo yêu cầu mới nhất**. Bỏ giá trị mặc định HARD/SOFT theo field và suy luận mức cần thiết bằng từ khóa trong fixture. Live Agent đánh giá ngữ cảnh, service chỉ lưu enum được gửi rõ trong mutation, form cho người dùng tự chọn. Khi không có mức, hồ sơ giữ null.

**Rà soát nhận diện ý định**. Live Agent phát chỉ thị có cấu trúc và trích dẫn để dừng, mở lại, bỏ qua hoặc handoff. Lưu mặc định yêu cầu bằng chứng phạm vi riêng cho từng mục trong tin hiện tại. Model quyết định có cần tra memory qua adapter đọc, runtime xác minh consent. Fixture chỉ chạy kịch bản nguyên câu đã định nghĩa.

**Smoke Gemini trước khi sửa**. Đường OpenAI-compatible gặp HTTP 400 do độ phức tạp schema. Harness native ghi được hồ sơ qua MCP/PostgreSQL, nhưng ca dừng hỏi rơi vào fallback envelope. Xem [báo cáo live Gemini](reports/f01-evaluation.md#smoke-test-gemini-31-flash-lite).

**Bản sửa Gemini**. LiveAgent có lựa chọn SDK native, schema giao tiếp gọn và kiểm tra payload qua cùng schema nghiệp vụ F01. Chỉ thị dùng chỉ số đoạn của tin hiện tại. Smoke thật ghi hai tiêu chí, dừng hỏi đúng và bỏ qua lời trích dẫn trong hai lượt với ba request thành công. Holdout còn chờ nghiệm thu.

**Graphiti local**. HomeMatch có cấu hình Compose riêng cho FalkorDB và dùng khóa Gemini dành cho memory. Smoke trên graph thử nghiệm đã ghi một tin tiếng Việt, tìm được dữ kiện với truy vấn 586 ms, kiểm chứng graph tài khoản khác rỗng, xóa và xác nhận graph biến mất. Lượt ghi mất 17,747 giây. Toàn bộ ca dùng 4 yêu cầu sinh nội dung và 11 yêu cầu embedding. Chưa đo p95 và chưa chạy toàn bộ fault suite trên Graphiti live.

**Xác minh sau khi chuyển cấu hình**. Web ở cổng 3030 trả HTTP 200. REST báo model `live`, memory provider `graphiti` và consent mặc định tắt. Hai khóa Gemini khác nhau và từng khóa đã qua smoke một yêu cầu. PostgreSQL chạy 91 test backend không live. Ruff, TypeScript, Compose build và `uv lock --check` đạt.

**Kiểm thử live hai thread qua web proxy và SSE**. Mỗi thread dùng một đợt tìm riêng trong tài khoản tổng hợp. Lần đầu graph đã ghi dữ kiện nhưng lượt tra vượt giới hạn 800 ms. Đo riêng trước khi gửi request cho thấy nạp thư viện và tạo client mất khoảng 844 ms ở tiến trình lạnh. Chuyển việc nạp thư viện sang khi API khởi động và giữ giới hạn tra cứu. Lần chạy lại, thread B trả chính xác tên hồ bơi chỉ có trong thread A. Xóa đến `COMPLETED`, graph cũ biến mất, bật lại rồi tra trả rỗng, và lịch sử local còn đọc được. Outbox thread B bị hủy khi xóa trước khi dispatch. Hai lượt chạy dùng tổng cộng 12 yêu cầu sinh nội dung và 13 yêu cầu embedding theo log HTTP. Ở cả hai lần, câu trả lời xác nhận của thread A dùng fallback envelope nhưng tin người dùng vẫn được ingest. Chưa đo p95 tra cứu cold/warm.

Backend với PostgreSQL kiểm thử sau bản sửa đạt 92 test không live. Ruff đạt và web trả HTTP 200. FalkorDB không còn graph của hai tài khoản thử, cả hai tài khoản đã tắt memory.

**Sửa fallback ở thread A**. Hai checkpoint live đều ghi câu xác nhận kèm câu hỏi trong `reply_text`, trong khi `questions` rỗng. Phát lại payload cho thấy lỗi `question count mismatch` từ bộ kiểm tra câu hỏi. Adapter Gemini giữ các câu trả lời không có dấu hỏi và chỉ ghép câu hỏi từ `questions` để backend kiểm tra. Kiểm thử hồi quy dùng lại cả hai payload và kiểm tra biên câu hỏi toàn chiều rộng Unicode. Chạy live lại đúng tin nhắn cũ với memory bật trên PostgreSQL thử nghiệm tách riêng. Gemini vẫn đưa câu hỏi vào `reply_text`, còn SSE chỉ trả “Vâng, tôi đã hiểu.”. Dùng một request Gemini, không gọi tool, không ghi hồ sơ, không fallback và không có câu hỏi chờ. Outbox đã nhận tin thử rồi được hủy trước dispatch, không dùng embedding. Bản sửa đang chạy trên API local.

Backend với PostgreSQL kiểm thử đạt 96 test không live. Ruff kiểm tra và format đạt. API chạy đúng image đã smoke-test, web trả HTTP 200.

**Nghiệm thu lại hai thread trên HomeMatch sau bản sửa**. Một lượt mỗi thread, cùng tài khoản tổng hợp và hai đợt tìm riêng. Thread A trả “Chào bạn, tôi đã ghi nhận thông tin này.” trong 1,65 giây, không fallback, câu hỏi chờ hay thay đổi hồ sơ. Worker xử lý outbox A thành công. Thread B gọi `get_preferences` với `recall_context=true`, nhưng đường tra hết hạn 800 ms. Checkpoint cho thấy Gemini nhận danh sách dữ kiện rỗng, nên ca nhớ giữa hai thread chưa qua ở lượt này. Xóa đạt `COMPLETED` sau 4,25 giây, graph không còn trong FalkorDB, bật lại tra rỗng và transcript còn đọc được. Outbox B bị hủy trước dispatch, memory của tài khoản thử được tắt. Log ghi 6 phản hồi sinh nội dung và 6 phản hồi embedding, cùng một lượt tra hết hạn. HomeMatch trả HTTP 200.

**Sửa điểm nghẽn tra memory**. Một probe trên graph tổng hợp đo 741,2 ms cho embedding từ xa, 760,8 ms cho toàn bộ đường đọc cũ và 3,8 ms cho hai truy vấn toàn văn local. Đường cũ chờ query embedding trước khi chạy tìm kiếm kết hợp. Adapter FalkorDB mới tìm toàn văn song song trên edge facts và nội dung episode, vẫn giữ cùng graph theo tài khoản và epoch, cùng giới hạn 800 ms. Regression dùng FalkorDB thật với embedder bị chặn và truy vấn ban đầu mất khoảng 7 ms. Phép đo này dùng graph nhỏ, chưa là p95 ở tải thực tế. Tra cứu local dựa vào độ khớp văn bản. Chưa đánh giá nhóm câu hỏi diễn đạt khác hoàn toàn với dữ kiện và lời gốc.

**Nghiệm thu live sau bản sửa tra memory**. Thread A trả “Vâng, tôi đã hiểu.” trong 1,47 giây, không fallback. Thread B nhớ đúng “hồ bơi Mây Đồng Hồ” trong 2,68 giây, không timeout. Xóa đạt `COMPLETED` sau 3,56 giây, graph vắng trong FalkorDB, bật lại vẫn tra rỗng. Lịch sử chat còn đọc được và tài khoản thử đã tắt memory. Log xác nhận 3 request sinh nội dung ở Agent, 3 request sinh nội dung và 6 embedding ở worker khi ghi, 0 embedding ở API khi đọc. Probe chẩn đoán dùng thêm 1 embedding. Web trả HTTP 200.

Suite backend với PostgreSQL đạt 96 test. Ca FalkorDB không dùng Gemini chạy riêng với `HOMEMATCH_TEST_FALKORDB=1` và đạt. Ruff kiểm tra và format đạt.

### Lịch sử chat và bảng màu mới

Bản local ở http://localhost:3030 và preview ở http://localhost:13032 liệt kê từng cuộc chat, lấy đoạn đầu của tin nhắn làm nhãn khi có, và tìm theo tên hoặc nội dung. Tạo chat mới tạo một hồ sơ hiện tại riêng. Các cuộc chat cũ vẫn mở lại theo ID và giữ liên kết hồ sơ cũ. Đối chiếu trước và sau khi thay container preview cho cùng nội dung hội thoại, tin nhắn và hồ sơ. Cổng 3030 dùng image của nhánh Aqua Calm trong Compose hiện có.

Mẫu lịch sử từ [Copilot](https://support.microsoft.com/en-US/Microsoft-365-Copilot/how-microsoft-365-copilot-chat-history-works), [Gemini](https://support.google.com/gemini/answer/13666746) và [ChatGPT](https://help.openai.com/en/articles/10056348-finding-your-chats-projects-and-files-in-chatgpt). Tách màu bề mặt, điều hướng và thao tác theo [Material Design](https://m3.material.io/styles/color/the-color-system/) và kiểm tra sáu cặp màu chữ chính theo [W3C](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html). Kết quả các cặp đã đo từ 6,44:1 đến 14,15:1.

Build `homematch-flat-api` và `homematch-flat-web` đạt. `pytest -q -m 'not live'` đạt 106 ca. `npm run test:e2e` đạt 15 ca trên fixture. Preview mở lại dữ liệu cũ bằng tìm kiếm, kiểm tra tràn ngang từ 320 đến 1440 px. Các lượt kiểm tra dùng fixture hoặc đọc dữ liệu có sẵn. Task ưu tiên vẫn ghi ở §3.

Khi cập nhật 3030, gắn image đã build cho API, worker và web rồi chạy `docker compose -f compose.yaml -f compose.graphiti.yaml up -d --no-deps --no-build --wait --wait-timeout 55 api worker web`. Trước và sau cập nhật, đối chiếu dấu vân tay của 138 hội thoại, 392 tin nhắn, 68 hồ sơ, 114 bản sửa và trạng thái privacy. Container và volume PostgreSQL/FalkorDB được giữ. Chromium xác nhận bảng màu, tìm kiếm, mở chat và hồ sơ cũ ở cả 3030 và 13032.

### Kiểm tra live sau khi merge c5dc2ed

Chromium trên 3030 đã xác minh danh sách chat và bảng màu mới, tìm lại chat Gò Vấp, mở chat mới với hồ sơ riêng và tải lại để kiểm tra hồ sơ. Chat cũ giữ nguyên hai tin nhắn, khu vực Gò Vấp, ngân sách 5,5 triệu và version hồ sơ. Lượt Gemini đầu timeout sau một HTTP request. Lượt thử lại hoàn tất với một HTTP request và không gọi tool. Đã dùng form lưu 6,2 triệu trong chat thử, rồi xác minh qua UI/API sau reload. Tổng hai HTTP request Gemini. Ca lưu ngân sách bằng model chưa đạt trong lượt kiểm tra này.

### Bố cục ba cột

Preview ở http://localhost:13032 mở thanh lần tìm bên trái, chat giữa và hồ sơ bên phải trên desktop từ 1200 px. Có tìm theo tên lần tìm hoặc cuộc trò chuyện đang tải, thu gọn độc lập hai cột và mở hồ sơ chi tiết ngay cạnh chat. Mobile dùng hộp thoại. Trạng thái thu gọn lưu theo tài khoản trong tab.

Bản tinh chỉnh dùng tông tối xanh của HomeMatch. Cột trái có lối tắt chat, tìm kiếm và bộ nhớ, nhóm lần tìm mở/thu gọn được. Kết quả tìm kiếm hiện tạm thời trong nhóm đang thu gọn. Cột phải là bảng nổi với khu vực tiêu chí đang áp dụng, lịch sử và thao tác. Playwright xác nhận mở/thu gọn nhóm, giữ bản nháp và các luồng cũ.

Build `docker build -t homematch-three-panel-web ./web` đạt. `HOMEMATCH_TEST_URL=http://localhost:13033` và `npm run test:e2e` chạy 15/15 ca với fixture riêng. Mở lại hội thoại và hồ sơ cũ trên preview thật, kiểm tra không tràn ngang ở 320, 390, 768, 1024, 1280 và 1440 px. Không phát sinh lượt gọi model. Tại mốc ba cột ban đầu, cổng 3030 phục vụ bản trên main. Task ưu tiên ở §3.

### Cập nhật localhost:3030 từ main

Deploy local commit `d815183` bằng `docker compose -f compose.yaml -f compose.graphiti.yaml build api worker web`, sau đó `docker compose -f compose.yaml -f compose.graphiti.yaml up -d --no-deps --no-build --wait --wait-timeout 55 api worker web`. Cả hai lệnh trả exit 0. PostgreSQL và FalkorDB giữ container và volume, schema vẫn ở 0002. Đối chiếu dấu vân tay trước và sau deploy, trước khi gửi dữ liệu smoke, cho cùng 137 hội thoại, 390 tin, 67 hồ sơ và 112 revision. Cấu hình consent cũng khớp.

Chromium trên cổng 3030 mở lại một hội thoại cũ và đối chiếu hồ sơ hiệu lực. Trong một lần tìm thử mới, Gemini ghi khu vực và ngân sách qua một lần gọi tool, tổng hai request, không fallback. Đã sửa ngân sách và reload, mở lịch sử, kiểm tra hồ sơ mobile 390 px và quyền giữa hai tài khoản. Graphiti được xác nhận qua cấu hình privacy. Lượt smoke này kiểm tra chat và hồ sơ, còn ca truy xuất memory live là bằng chứng ở trên. Task tiếp theo giữ ở §3.

### Chat và hồ sơ sau nghiên cứu UI — 08/12/2026

[Báo cáo nghiên cứu và kiểm thử](reports/f01-ui-research.md) ghi 12 nguồn, lỗi trước sửa và đối chiếu live. Bản Aqua Calm gồm giao diện, lịch sử hội thoại, hướng dẫn cho model và kiểm thử đi kèm. Preview giữ database demo riêng tại http://localhost:13032. Chạy React/Next production build, 14 Playwright trên fixture độc lập, 105 backend offline trên PostgreSQL và các lượt trình duyệt Gemini. §3 giữ ca độc lập còn thiếu.

### Aqua Calm — 08/12/2026

- Bản xem thử tại [localhost:13032](http://localhost:13032). Dùng An hoặc Bình với mật khẩu local trong README. Preview chạy bằng image `homematch-aqua-web` và `homematch-aqua-api`, container có hậu tố `-preview`, database tổng hợp `homematch_aqua_demo`. Dịch vụ hiện có ở cổng 3030 vẫn trả HTTP 200. Nếu cần giải phóng RAM của preview, dùng `docker stop homematch-aqua-web-preview homematch-aqua-api-preview`.
- Giao diện gồm điều hướng theo lần tìm, lịch sử chat và bản nháp riêng theo thread, editor theo trường, tóm tắt nhu cầu, mặc định lâu dài, lịch sử với bản xem trước khôi phục và quản lý bộ nhớ. Bản sao giao diện trước và sau có 14 cặp ảnh, thêm ảnh editor mobile. Tài khoản, nội dung và trạng thái memory trong ảnh dùng fixture.
- `npm run typecheck` và `npm run build` trong web đều đạt. `HOMEMATCH_TEST_URL=http://localhost:13032` với `npm run test:e2e` chạy 12 ca Playwright, đạt 12. Chromium đã kiểm tra reflow tại 1440, 1280, 768, 390, 360 và 320 CSS px. Chưa kiểm tra bàn phím ảo trên Safari iOS hoặc Chrome Android bằng thiết bị thật.
- `python -m pytest -p no:cacheprovider -q -m 'not live' /src/tests` chạy trong image backend với PostgreSQL `homematch_test` và FalkorDB local. 105 ca đạt, một ca live loại khỏi lệnh, một cảnh báo deprecation từ Graphiti. Ruff và `git diff --check` đạt.
- Một request Gemini 3.1 Flash-Lite trên DB riêng đã nhận đúng version và khu vực mới, với 0 tool và 0 retry. Payload trả về có câu trả lời đúng và một câu hỏi cho field đã được form xử lý, khiến finalizer cũ dùng fallback. Sau khi sửa, phát lại chính payload này qua mock transport đã đạt cả hai ca lưu form trước và trong lúc model đang xử lý. Chưa gọi Gemini lại sau bản sửa để giữ giới hạn một request. Memory Graphiti/Zep live chưa chạy lại trong lần redesign này.

### Aqua Calm — nhập chat và điều hướng thu gọn

- Có thể nhập và gửi từ lần mở đầu tiên. Tin nhắn đầu tạo lần tìm và chat rồi gửi nội dung đã nhập. Các lượt đang gửi, chờ kiểm tra hoặc gửi lại được quản lý theo từng thread. Khung chat dùng ô nhập tự do. Thanh trái desktop rộng 64 CSS px và danh sách lần tìm mở trong drawer.
- TypeScript, Docker build web, `git diff --check` và 14/14 Playwright với fixture tại cổng 13033 đều đạt. Hai ca hồi quy thất bại trước khi sửa và đạt sau khi sửa. Container kiểm thử tạm đã dừng.
- Cổng 13032 hiện dùng Gemini 3.1 Flash-Lite trên database preview đã có. Kiểm thử nhập một câu hỏi tự do từ UI trả lời ở trạng thái `COMPLETED` với một request, 0 tool và 0 fallback. Memory preview vẫn offline. Cổng 3030 trả HTTP 200.
- Ảnh mới `HomeMatch-Chat-Compact.png` và `HomeMatch-Chat-Compact-Mobile.png` được chụp từ bản preview live với dữ liệu tổng hợp.

### 1.1. Cách đặt bộ tài liệu vào repository

| File trong gói | Đích |
| --- | --- |
| `AGENTS.md` | Root repo; nếu đã có file, hợp nhất các phần F01 phù hợp, không ghi đè quy tắc sẵn có |
| `LESSONS.md` | Root repo; nếu repo đã có journal thì hợp nhất theo ID/source rõ ràng |
| `HANDOFF.md` | Root repo; đây là trạng thái bàn giao ban đầu |
| `docs/f01-plan.md` | Bản plan v1.1 đi kèm, giữ nguyên nội dung nguồn |

Bản plan đi kèm được sao nguyên byte từ `rentmatch_f01_implementation_plan_v1.1.md`: **70.493 byte**, SHA-256 `97c069c8d9eee942aa323ec25d2352041508e6e1eb55b918056f3cb75ea00cff`. Hash này chỉ nhận diện baseline đi kèm; cập nhật version/hash khi một thay đổi đặc tả được chấp nhận, không dùng hash để cấm sửa hợp lệ.

Ba file Markdown không tự cài hook, MCP server hoặc runtime harness. AGENTS là entry point; LESSONS và HANDOFF được đọc theo chỉ dẫn của repo/tool. Chỉ thêm file cấu hình tương thích coding tool khi đã xác minh công cụ cần nó.

### F02 · Lát cắt đầu, 08/12/2026

[Quyết định sau khi phản biện đề xuất v4](docs/f02-plan.md). Kiểm thử trước sửa tái hiện 4 lỗi bàn giao trên hai loại envelope và hai scope. Sau sửa, yêu cầu tìm bị chặn khi một mutation chưa xác nhận, kể cả khi thao tác sau đã lưu phần khác. Snapshot phải còn khớp cả hai version. Thêm API và panel **Đối chiếu tin thuê** cho dữ liệu người dùng nhập. Ca giá từ trả **Cần xác minh**.

- Build `npm run build` đạt. `HOMEMATCH_TEST_URL=http://localhost:13034 npm run test:e2e` đạt 16 ca trên preview SQLite fixture. Mở preview dùng cấu hình `AUTH_ORIGIN=http://localhost:13034`, `API_INTERNAL_URL=http://127.0.0.1:18034`. Backend fixture khởi tạo bằng `python -m app.bootstrap` và phục vụ bằng `python -m uvicorn app.main:app --host 127.0.0.1 --port 18034`. Next dev phục vụ từ worktree ở cổng 13034.
- `pytest -q -m 'not live'` với `TEST_DATABASE_URL` trỏ PostgreSQL 17 dành riêng cho test đạt 124 ca, 1 skip do integration fixture tùy chọn và 1 live tách khỏi lệnh. Ruff và TypeScript đạt. Bản F01 tại 3030 trả HTTP 200 sau khi khởi động lại dịch vụ sẵn có.
- Thay đổi chưa commit. Chưa có worker nghiên cứu, nguồn tìm tự động hoặc chứng cứ cho định tuyến Hà Nội. Ca model thật của F01 chưa được chạy lại trong lượt F02.

### F02 · PoC nguồn Hà Nội, 08/12/2026

- [Báo cáo PoC](reports/f02-source-poc.md). Tìm API DuLieu.dev ra dữ liệu hiện hành theo snapshot. Mở trang nguồn thấy trần, đơn vị, mục đích thuê và tình trạng thường cần đọc chi tiết. GiayToNha có API chính thức theo quyền workspace, chưa có key thử mẫu Hà Nội. CSV Trọ Hà Nội đọc được 56 hàng tổng hợp CC BY 4.0. Gate nguồn cho job chưa đạt.
- Thêm `listing.availability` vào API và panel. Tin có trích dẫn hết hạn hoặc đã cho thuê ra nhóm `LISTING_UNAVAILABLE`. Tái hiện trước sửa với HTTP 422 khi gửi trường này. Sau sửa, Chromium trên preview xác nhận 4 ca từ 3 tin thật, gồm tin hết hạn có giá mâu thuẫn. Không dùng Gemini.
- `python -m pytest -q -m 'not live'` với `TEST_DATABASE_URL` tới PostgreSQL 17 dành cho test đạt 124 ca, 1 skip tích hợp tùy chọn, 1 deselected live. `ruff check`, `ruff format --check`, `npm run typecheck` và `npm run build` đạt. `HOMEMATCH_TEST_URL=http://localhost:13035 npm run test:e2e` đạt 16 ca. Preview dùng SQLite fixture riêng tại cổng 18035 và `npm run dev -- --port 13035`. F01 ở 3030 trả HTTP 200. Thay đổi F02 còn chưa commit.

### F02 · Preview chat và bản đồ, 08/12/2026

- [Thiết kế và nguồn nghiên cứu UI](docs/f02-research-ui.md). Trên 13035, tài khoản fixture có nút **Xem thử tìm nhà**. Panel phải nhận các ghim theo tiến độ mô phỏng, có chọn điểm, phóng to/thu nhỏ, toàn cảnh và hoạt động. Chat nhận thẻ khớp và cần xác minh sau đối chiếu. Chọn thẻ hoặc ghim đồng bộ hai phía. Mobile mở bảng bản đồ và trả focus vào thẻ. Có nhãn mô phỏng ở cả hai phía. Luồng mẫu dừng được và không ghi hồ sơ hoặc tin nhắn.
- `npm run typecheck` và `npm run build` đạt. `HOMEMATCH_TEST_URL=http://localhost:13035 npm run test:e2e` đạt 18/18, gồm hai ca F02 mới. Chromium tải 9 tile OpenStreetMap HTTP 200 ở 1440 px. Kiểm tra không tràn ngang ở 1280, 1024, 390 và 320 px. Ca lỗi tile trong Playwright vẫn xem và chọn được ghim từ tọa độ mẫu. F01 ở 3030 vẫn trả HTTP 200.
- Preview chạy dữ liệu tổng hợp cục bộ và nền bản đồ thật. Chưa có job, stream backend F02, geocoder hoặc tài liệu cấp quyền sử dụng tin mới. Không gọi model. Chưa commit hoặc triển khai lên 3030.

### Độ mượt giao diện — 09/12/2026

- Worktree `codex/ui-motion` trên `b9f6f2c`. Rà màn đăng nhập, lịch sử chat, composer, hồ sơ hiệu lực và mặc định, chỉnh sửa và khôi phục, bộ nhớ, tìm tin thật, đối chiếu tin nhập tay và bản đồ mô phỏng. Chuyển động chủ yếu dùng opacity và translate, với 120–220 ms cho nút, kết quả và ngăn mở. Dialog giữ cơ chế native và hành vi focus. Tham khảo [Chrome I/O 2026](https://developer.chrome.com/blog/new-in-web-ui-io26), [Material 3 Motion](https://m3.material.io/styles/motion/overview/how-it-works), [Carbon Motion](https://www.carbondesignsystem.com/building-blocks/foundations/motion/overview) và [W3C Animation from Interactions](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions).
- Ca tái hiện trước sửa cho thấy kết quả F02 cập nhật vào cùng message khiến người đang theo cuối chat bị cách đáy 618 px. Ca hồi quy mới kiểm tra cả theo cuối chat và đang đọc phía trên. Composer tự tăng tới 170 px trên Chromium, nhập dài cuộn trong ô. Bộ nhớ phản hồi theo trạng thái đã lưu. Tìm thật hiện trạng thái đang đọc nguồn. Tiến độ dạng số lấy từ các mốc thực tế của luồng mô phỏng.
- Chromium của đợt thử trả `ERR_NAME_NOT_RESOLVED` cho nền OpenStreetMap. Đã kiểm tra ghim, thẻ, zoom và ca tải lại khi tile lỗi. Bản đồ mô phỏng dùng điểm tổng hợp. [Chính sách tile OpenStreetMap](https://operations.osmfoundation.org/policies/tiles/).
- Chromium Playwright trên preview với `LIVE_RENTAL_SOURCES=1` đạt 26 ca, gồm luồng đọc tin thật Cầu Giấy. Bốn ca cần model live hoặc replay được bỏ qua. Chạy lại hai ca bản đồ sau khi bổ sung kiểm tra phục hồi tile và focus, cả hai đạt. TypeScript và Next production build đạt. Đăng nhập kiểm tra từ 320–1440 px. Mở ngăn bằng Enter, đóng bằng Escape và trả focus ở cả hai chế độ chuyển động. Dùng 0 request Gemini.
- Preview fixture của nhánh `codex/ui-motion` tại http://localhost:13038. Bản chạy thật dùng `main` tại cổng 3030.

### Nền bản đồ cục bộ và trạng thái lỗi — 09/12/2026

- Tái hiện Chromium `ERR_NAME_NOT_RESOLVED` trên máy chủ tile đồng thời xác định bản xem thử tải tất cả nền qua máy chủ này. Gỡ phụ thuộc khi chạy bằng dữ liệu vector cục bộ thu gọn của khu vực trung tâm Hà Nội, bao gồm đường, mặt nước, công viên và tên địa danh. Nguồn ODbL có ghi ở asset và trên bản đồ. Điểm nhà vẫn dùng dữ liệu mô phỏng. [Giấy phép OpenStreetMap](https://www.openstreetmap.org/copyright)
- Asset `web/app/hanoi-overview.json` từ dữ liệu OpenStreetMap ngày 09/12/2026 03:51:35 UTC, lấy qua Overpass công khai có phạm vi giới hạn. Chạy `uv run --with shapely python tools/f02_export_hanoi_map.py --query` để lấy truy vấn và `uv run --with shapely python tools/f02_export_hanoi_map.py --input <response.json>` để tạo asset. GeoJSON 223.257 byte, khoảng 49 KB gzip. Gói cùng chunk Leaflet tải khi mở bản đồ. [Nguồn Overpass](https://wiki.openstreetmap.org/wiki/Overpass_API#Instances_with_global_data_coverage)
- Tìm tin phân biệt toàn bộ nguồn lỗi, chỉ một phần nguồn phản hồi, kết quả rỗng và có tin chỉ có giá trên thẻ. Nếu chưa đọc được hồ sơ, màn đối chiếu hiện trạng thái chờ hoặc nút thử lại. Luồng đọc hồ sơ vẫn giữ dữ liệu lúc lỗi refresh nếu đã có snapshot.
- Chromium chặn toàn bộ request ngoài origin vẫn vẽ 152 hình đường, hồ và ghim ở desktop. Xác nhận ngăn bản đồ tại 320 và 390 px. Chạy lại cả bộ Playwright trên preview với `LIVE_RENTAL_SOURCES=1`: 27 đạt, gồm tìm tin thật và ca phân biệt lỗi nguồn với tin chưa rõ giá. Bốn ca cần model live hoặc replay được bỏ qua. TypeScript, build production và Ruff cho script xuất bản đồ đạt. Dùng 0 request Gemini. Bản sửa chạy trên preview fixture cổng 13038 của `codex/ui-motion`.

Mở bản đồ trên bản chạy live bằng nút **Xem bản đồ mẫu**. Bản đồ đi cùng dữ liệu mô phỏng và không thực hiện lượt tìm hoặc gọi model. Luồng mẫu dùng chung mã UI với bản fixture. Build production và TypeScript đạt. Trên preview cổng 13038, chạy lại Playwright với `LIVE_RENTAL_SOURCES=1` đạt 28 ca, 4 ca model live được bỏ qua. Ca hồi quy cho chế độ live xác nhận nút mở được bản đồ và không gửi yêu cầu tìm hoặc chat.

## 2. Command registry

Các lệnh M0–M0.5 từ gốc repo và cấu hình DB riêng ở [hướng dẫn chạy lại](reports/roadmap-v5/README.md#chạy-lại-từ-gốc-repo). Chỉ chạy web duyệt trên loopback. Không dùng chuỗi kết nối mặc định của ứng dụng thay cho TEST_DATABASE_URL.

| Mục đích | Working directory | Command | Trạng thái / bằng chứng |
| --- | --- | --- | --- |
| Cài backend theo lockfile | Root | uv sync --project backend --frozen | Đã khóa dependency; Compose build dùng uv sync --frozen |
| Cài frontend | web | npm ci | PASS trong Compose build |
| Khởi động DB, API, worker, web | Root | docker compose up -d --build --wait | PASS local |
| Khởi động với Graphiti local | Root | docker compose -f compose.yaml -f compose.graphiti.yaml up -d --build --wait | Cần khóa Gemini dành riêng cho memory trong .env |
| Migration | Root | docker compose exec -T api alembic current; docker compose exec -T api alembic check | 0002, schema đồng bộ |
| Backend unit, contract, PostgreSQL | backend | python -m pytest -q với TEST_DATABASE_URL theo README | PASS |
| Frontend typecheck và E2E | web | npm run typecheck; npm run test:e2e | PASS, 14 ca Playwright trên bản Aqua Calm |
| Agent eval tiếng Việt | Root | python tools/f01_evaluate.py --split all | Chạy fixture; xem báo cáo để biết ca sai và gate live |
| Benchmark fixture | Root | python tools/f01_benchmark.py --path optimized hoặc baseline | 120 lượt mỗi cấu hình |
| CI không cần dịch vụ live | GitHub Actions | [Offline checks](.github/workflows/offline.yml) | Lệnh backend và Compose được chạy lại local trên DB thử riêng |

## 3. Backlog F02 — Đo nguồn bổ sung có giá và diện tích theo từng phòng

Ngày 09/12/2026, chat và form tìm thật trên `codex/f02-hanoi` đã thêm đối chiếu theo từng tin từ bản hồ sơ tại lúc tìm. Top 5 yêu cầu đã đối chiếu giá tháng, xếp ưu tiên theo bằng chứng, giữ tin thiếu thông tin và ghi rõ giá trị cần kiểm tra cùng mức bắt buộc/ưu tiên. Lượt chat cũ thiếu dữ liệu đối chiếu hiển thị hạn chế này. Tin chỉ có giá trên thẻ hoặc mâu thuẫn giá nằm trong mục mở riêng. Điều kiện mở hiện nguyên văn, tiêu chí không quan tâm được bỏ qua. Các trường chưa có bộ đọc bằng chứng riêng như thú cưng được hiển thị là chưa xác minh.

Kiểm thử trực tiếp trên Compose riêng qua trình duyệt, Đống Đa, tiền thuê tối đa 5 triệu, diện tích tối thiểu 22 m², cho nuôi mèo: Trọ Hà Nội trả 48 thẻ, eno.vn trả 0. Cả 5 tin trong top thiếu bằng chứng diện tích và cho nuôi mèo; giao diện hiện điều kiện nuôi mèo ở từng tin trong cả hai nhóm (5 + 5). Dùng 0 request Gemini. Chạy `npm run test:e2e` tại `web` trỏ tới port 13038: 21 passed, 5 skipped. Chạy từ `backend` với PostgreSQL test riêng: `uv run --no-sync python -m pytest tests ../tests/agent_evals -q -m "not live"` đạt 249 passed, 1 skipped, 3 deselected. Test khởi động Graphiti dùng subprocess import app và cần cwd backend. TypeScript, Ruff và replay thứ hạng gốc trên sáu snapshot đạt. Chưa đưa lên 3030.

Ngày 09/12/2026 đã chấm mù thứ hạng cho 80 tin trong sáu địa bàn, 240 nhãn HARD. Đọc hai nguồn thực tế, 246 thẻ, 100 URL qua bộ lọc. So trên cùng snapshot và 30 vị trí: giá thấp 1 tin đủ căn cứ và 4 vi phạm, F02 trước 2 và 1, F02 mới 5 và 0. Dùng 0 request Gemini. Một AI gán nhãn, chưa có người chấm thứ hai. Phần tăng nằm tại hai khu đã dùng để chẩn đoán. Thanh Xuân là khu mới lấy sau khi khóa bản cuối, không có cải thiện. [Báo cáo và dữ liệu theo từng tin](reports/f02-blind-hanoi/README.md)

Trên worktree đang có thay đổi từ các phiên trước, cập nhật reader diện tích, đơn giá công tơ, xếp hạng theo diện tích HARD từ hồ sơ vào worker và REST, cùng cách hiển thị tin thiếu bằng chứng ở chat và form. Chạy PostgreSQL riêng với `uv run --no-sync pytest -q -m "not live" --tb=short`: 235 passed, 1 skipped, 3 deselected. Ruff đạt. `uv run --project backend --no-sync pytest -q tests/agent_evals`: 12 passed. `uv run --project backend --no-sync python tools/f02_replay_rank.py` khớp đủ sáu ca và các biến thể. TypeScript, build Compose và Playwright đạt 20, 5 live/replay skip. Bản sửa local trên `codex/f02-hanoi`; chưa cập nhật 3030.

**Việc ưu tiên tiếp theo** là kiểm tra một nguồn được phép cấp giá tháng và diện tích theo cùng mã phòng, rồi đo số tin đủ HARD tăng thêm trên truy vấn giữ lại tại các khu còn 0 kết quả đạt.

Ngày 09/12/2026, rà soát F01/F02 và refactor trên worktree `codex/f02-hanoi`. Thay đổi nằm trong schema Gemini và điều khiển hội thoại, phép chiếu kết quả research theo version, nguồn eno.vn và kiểm chứng giá cho hai nguồn, form tìm và hai bộ chấm. Đã tách trường hợp SOFT khỏi bộ lọc trần giá. Worktree có cả các thay đổi F02 từ trước. [Báo cáo, giới hạn và nguồn đối chiếu](reports/f01-f02-logic-audit.md)

Chạy `uv run --no-sync ruff check app tests` và `uv run --no-sync pytest -q -m "not live" --tb=short` trong backend với PostgreSQL 17 riêng. Kết quả 222 passed, 1 skipped, 3 deselected. `uv run --project backend --no-sync pytest -q tests/agent_evals` đạt 11. Validate corpus có 111 hội thoại, 169 lượt. Build Compose fixture và chạy `npm --prefix web run test:e2e` trên 13038 đạt 20, bỏ qua 5 ca live/replay. Backend live trên 18039 dùng tổng 6 request Gemini, 3 lượt holdout khớp nhãn. So sánh `tools/f02_compare.py` với dữ liệu PTIT hiện có cho 0 cặp HomeMatch/ChatGPT/Gemini đủ dữ liệu. Chưa có đo tải mới, kiểm Zep live hay triển khai bản này lên 3030.

Phép thử chấm mù đề xuất ở phiên rà soát đã được thực hiện trong báo cáo trên.

Ngày 09/12/2026, sửa adapter Gemini để phân loại căn cứ theo từng operation và note. Adapter lọc ý giả định khỏi patch, giữ các mục thực sự xác lập cùng tin, và không hiển thị phần lời đáp có thể xác nhận nhầm mục đã bị lọc. Prompt hướng dẫn chọn HARD cho giới hạn thực tế và tách thời điểm tìm khỏi độ đầy đủ của hồ sơ. Các hợp đồng REST/MCP giữ schema nghiệp vụ.

Chạy dev trên ba tình huống và xác nhận trên ba hội thoại holdout khác lượt trước. Bản cuối khớp nhãn cả ba ca sau một lần gặp MODEL_DEADLINE. Tổng 14 lần gửi HTTP, trong đó lần đo holdout hoàn tất dùng 3 request HTTP 200. Bộ chấm nay ghi lỗi lượt kết thúc sớm và tiếp tục hội thoại độc lập khi thread mới chưa có state. [Kết quả và lệnh tái lập](reports/f01-evaluation.md#kiểm-tra-lại-quyết-định-ghi-và-tìm-ngay)

Quan sát trước đợt rà soát: F01-VI-010 chỉ đặt trần mà model mở yêu cầu tìm đang chờ. Bộ chấm cũ chỉ chấm phần hồ sơ ở ca này. Báo cáo rà soát trên ghi thay đổi hợp đồng và lượt kiểm tra bằng ca độc lập.

Ngày 09/12/2026, thêm workflow Offline checks trên PR và push vào main. Backend chạy lint, dependency, unit, PostgreSQL và kiểm tra corpus. Web build Compose ở chế độ fixture, kiểm tra TypeScript và chạy Playwright. `actionlint` 1.7.12 và kiểm tra lockfile đạt. Chưa có lượt GitHub-hosted cho thay đổi local này.

`uv run --no-sync pytest -q -m "not live"` với PostgreSQL 17 thử riêng đạt 203 passed, 1 skipped, 3 deselected. Trong đó có sáu ca mới. Gửi lại cùng request trong khi worker đọc nguồn vẫn giữ đúng một tác vụ. Hoãn khi hồ sơ đã đủ tạo 0 tác vụ. Đổi từng scope trước claim hoặc giữa lúc đọc đều trả STALE và bỏ dữ liệu cũ. Bộ test evaluator đạt 8/8 và corpus có 108 hội thoại hợp lệ. Compose build và khởi động thành công trên cổng thử 13038. `npm run typecheck` đạt. Playwright với `HOMEMATCH_TEST_URL=http://localhost:13038` đạt 19 passed, 5 skipped dành cho cấu hình live hoặc replay.

Đo Gemini 3.1 Flash-Lite trên bốn hội thoại holdout có sẵn qua API local với DB thử riêng. Tổng 5 request, tất cả HTTP 200, không fallback. Một hội thoại khớp toàn bộ nhãn. Ba ca lệch ở strength ngân sách, ghi từ câu giả định và handoff ngay. Mẫu nhỏ này không đạt gate chất lượng. Giữ nguyên mã agent, prompt và nhãn trong lượt đo. Xem [lệnh và kết quả theo ca](reports/f01-evaluation.md#mẫu-holdout-gemini-ngày-09122026).

Việc ưu tiên tiếp theo là xử lý việc ghi tiêu chí từ câu giả định, dùng các họ tình huống ở tập dev để phát triển và giữ một tập độc lập để xác minh.

Ngày 09/12/2026, bản F02 local ở 13035 đạt hai ca live với Gemini 3.1 Flash-Lite. Adapter cũ làm mất union của `Operation.value` khi xuất khai báo hàm qua HTTP, chỉ còn object thứ tự ưu tiên. Adapter mới gửi JSON Schema với đầy đủ kiểu dữ liệu và để F01 kiểm tra giới hạn nghiệp vụ. Một thử nghiệm chuyển nguyên mọi giới hạn Pydantic nhận HTTP 400 vì schema tạo quá nhiều trạng thái. Cũng tái hiện được lượt đã trả đúng quyết định nhưng không gửi chỉ số đoạn cho tin chỉ có một đoạn. Quy tắc tham chiếu duy nhất và regression cho tin nhiều đoạn nằm trong [hợp đồng](docs/f01-contracts.md).

Trong web, `LIVE_PENDING_SEARCH=1`, `HOMEMATCH_TEST_URL=http://localhost:13035`, `npm run test:e2e -- tests/pending-search.spec.ts --max-failures=1` đạt 2/2 trong 34,4 giây. Sau reload, chat 82828680-a1ef-423b-b391-eb0b0d3f31c9 nhận trần 4.000.000 VNĐ và hoàn tất đúng một tác vụ tại Đống Đa, hiển thị bốn tin. Chat 3ea40d83-cf64-4d13-b164-0c0f07bf35de đóng yêu cầu khi người dùng hoãn, tạo 0 tác vụ. Bốn lượt cuối đều HTTP 200, mỗi lượt một request, không fallback. Tổng cả chẩn đoán là 15 HTTP attempts. Ở lượt trả lời ngân sách, model trả REQUEST_LISTINGS khi đã có yêu cầu chờ. State machine dùng lại run gốc. Hai ca này chưa đo tỷ lệ chính xác ngữ nghĩa trên các cách nói khác.

Trong backend, `python -m pytest -q --tb=short` với TEST_DATABASE_URL PostgreSQL đạt 197 passed, 4 skipped, một cảnh báo deprecation Graphiti. Ruff đạt. Các sửa đổi nằm trong `app/chat_model.py`, `app/gemini_wire.py`, `tests/test_gemini_agent.py` cùng tài liệu ở worktree codex/f02-hanoi. Việc ưu tiên tiếp theo là đo quyết định tìm, hoãn, chỉ sửa hồ sơ và mức HARD/SOFT trên tập hội thoại giữ riêng.

Lượt đổi khóa ngày 09/12. Hai khóa mới và hai khóa cũ người dùng đã cấp được lưu bằng Windows DPAPI ngoài repository. Các khóa đang dùng trong cấu hình cũ được lưu thêm với nhãn riêng. Preview 13035 chạy Gemini 3.1 Flash-Lite với khóa mới thứ hai đọc từ kho được mã hóa. Cả hai khóa mới vượt qua phép thử generateContent tối giản. UI nhận HTTP 200 trên 3.1 với cả hai khóa nhưng lượt đầu fallback hoặc hỏi lại khu vực đã nêu do không có patch hồ sơ. Thử đối chứng 3.5 với khóa thứ hai thấy một 503 rồi hồi phục HTTP, nhưng cả hai lượt mở đầu vẫn fallback. Tổng 9 request tạo nội dung. Chưa qua gate hai hội thoại live. Không ghi khóa vào Git, log hay tài liệu.

Lượt chạy lại ngày 09/12. Probe trực tiếp 3.1 Flash-Lite trả 503 trong 1,66 giây với thông báo nhu cầu cao. Trong preview, sau hai HTTP 503 liên tiếp adapter chờ 15 giây và cho một request thử lại. Bộ đếm không tính request bị chặn tại adapter. Lỗi provider và lỗi deadline không tự tạo yêu cầu tìm. 3.5 Flash-Lite trả 200 trong 2,06 giây với probe tối giản, nhưng transcript UI thực tế gặp 503, deadline và lần trả HTTP 200 có patch chuỗi bị cắt còn dấu mở object.

GeminiReply hiện có `preference_patch` dạng object để ghi hồ sơ và trả quyết định trong cùng một lần model. Adapter chuyển patch qua MCP `update_preferences` với chính sách chứng cứ và version hiện có. Regression dựa trên transport kiểm soát xác nhận một quyết định tạo một receipt và lưu yêu cầu chờ. Preview chạy lại 3.1 Flash-Lite sau đối chứng.

Chạy `LIVE_PENDING_SEARCH=1` và `HOMEMATCH_TEST_URL=http://localhost:13035 npm run test:e2e -- tests/pending-search.spec.ts` trên cả hai cấu hình. 3.1 không qua lượt mở đầu. Sau khi áp dụng patch dạng object, 3.5 vẫn gặp 503 rồi deadline ở ca dương, và ca hoãn không nhận được envelope hợp lệ ngay lượt đầu. Tổng 15 request tạo nội dung, gồm hai probe trực tiếp. Bản này vẫn chưa qua gate live hai hội thoại.

Bản mới trên cổng 13035 tách quyết định tìm tin bắt buộc trong hợp đồng Gemini khỏi câu hỏi hồ sơ. Search chuyển trạng thái từ quyết định đã có bằng chứng. Việc ghi ngân sách thành công một mình không làm yêu cầu chờ chạy. Lượt tiếp tục bị từ chối ghi đánh dấu ý định tìm là gián đoạn để tránh chạy trên dữ liệu cũ. Mô tả hợp đồng nằm trong [F01 contracts](docs/f01-contracts.md).

Backend regression dùng PostgreSQL kiểm thử đạt 190 ca, bỏ qua 4. Ruff và TypeScript đạt. `SCRIPTED_PENDING_SEARCH=1` với `npm run test:e2e -- tests/pending-search.spec.ts` đạt 2 ca qua UI, adapter Gemini giả lập và nguồn tin thật. Ca ngân sách tạo đúng một tác vụ hoàn tất và bốn liên kết. Ca hoãn tạo 0 tác vụ. Preview đã quay lại Gemini 3.1 Flash-Lite.

Với `LIVE_PENDING_SEARCH=1`, cả hai ca UI dừng ở lượt mở đầu trên Gemini 3.1 Flash-Lite (4 request, đều 503) và 3.5 Flash-Lite (3 request, một deadline và hai 503). Chạy riêng hai câu trả lời ngắn qua `LIVE_PENDING_ANSWER=1` và `pytest -q -s tests/test_gemini_agent.py -k live_short_answer_from_seeded` dùng hai request, cả hai trả 503. Tổng 9 request thật trong phiên. Gate live vẫn chờ provider phản hồi.

Chẩn đoán Gemini ngày 09/12. Probe HTTP trực tiếp cùng khóa và model 3.1 Flash-Lite trả 200 trong 1,69 giây với yêu cầu tối giản. UI của HomeMatch nhận HTTP 503 trực tiếp sau 4,59 và 2,38 giây. Các lượt deadline đã có request đi nhưng chưa nhận trạng thái HTTP. Thử 3.5 Flash-Lite với cùng hợp đồng vẫn có các lần 503 hoặc deadline. Preview 13035 quay lại 3.1 Flash-Lite, deadline cha giữ 10 giây.

Chat ghi mã HTTP và thời gian tới response headers, dùng một lớp runtime retry tối đa một lần và chỉ khi còn thời gian. Có mã lỗi riêng cho provider 503 và deadline trong lúc đang đợi model. Hai lỗi sau HTTP 200 đã được xử lý: runtime cấp scope CURRENT_SEARCH khi Gemini bỏ qua, và runtime giữ chỉ thị tìm có căn cứ khi đã thay lời xác nhận do model tạo bằng trạng thái nghiệp vụ. REST/MCP vẫn kiểm tra scope, hai version và chứng cứ. Gemini khai báo enum directive trong schema tool. [Google về lỗi Gemini API](https://ai.google.dev/gemini-api/docs/troubleshooting)

`LIVE_PENDING_SEARCH=1`, `HOMEMATCH_TEST_URL=http://localhost:13035`, `npm run test:e2e -- tests/pending-search.spec.ts` trên bản cuối: ca ngân sách hồi phục sau 503 nhưng response 200 hỏi ngân sách mà thiếu chỉ thị bắt đầu tìm, nên test dừng khi không có yêu cầu chờ. Ca hoãn chạm deadline ngay lượt mở đầu. Cả hai chưa nghiệm thu live, và lượt lỗi không xếp tìm. Tổng 18 request Gemini trong phiên gồm hai probe trực tiếp. Bộ regression trước thay đổi enum đạt 185 ca, bỏ qua 4; các ca adapter chạy riêng trên schema mới. Next task giữ nguyên là qua gate live của hai hội thoại với provider phản hồi ổn định.

Regression backend ngày 09/12: `python -m pytest -q --tb=short` với TEST_DATABASE_URL trỏ tới PostgreSQL thử riêng đạt 183 ca, bỏ qua 4 ca có điều kiện. Các lần chạy model thật được ghi riêng bên dưới.

Ngày 09/12, preview 13035 giữ yêu cầu tìm qua các lượt và qua reload. Yêu cầu thông thường có thể chờ địa bàn hoặc trần tiền thuê. Backend kiểm tra snapshot đã lưu rồi ghi lời báo tìm và tạo tác vụ trong cùng transaction tiêu thụ ý định. Hoãn tìm xóa yêu cầu đang chờ. Không có tác vụ hẹn giờ cho ngày mai. Cách xử lý directive, lỗi và retry xem [hợp đồng hội thoại](docs/f01-contracts.md).

Hai ca Playwright trong `web/tests/pending-search.spec.ts` với backend thử riêng, Gemini transport kịch bản và nguồn thuê thật đạt 2/2. Sau reload, câu “4 triệu nhé” trả bốn liên kết Đống Đa trong một danh sách; “để mai tìm” xóa pending và tạo 0 danh sách. Backend kiểm tra thêm việc phát lại request và trường hợp ngân sách cùng lượt hoãn. Build web, TypeScript và Ruff đạt. Thay đổi còn ở worktree F02.

Live chưa đạt. Trong web, `LIVE_PENDING_SEARCH=1` và `HOMEMATCH_TEST_URL=http://localhost:13035` với `npm run test:e2e -- tests/pending-search.spec.ts`: cả hai ca dừng ở lượt mở đầu, tổng bốn HTTP 503 từ Gemini. Trong backend, `LIVE_PENDING_ANSWER=1` và `python -m pytest -q -s tests/test_gemini_agent.py -k live_short_answer_from_seeded` gửi riêng mỗi câu trả lời ngắn sau một lượt mở đầu kiểm soát, mỗi câu một HTTP attempt. Câu trả lời ngân sách hết thời gian, câu hoãn gặp GoogleAPIError. Tổng sáu request tới Gemini trong phiên.

Preview 13035 dùng Gemini 3.1 Flash-Lite ở chế độ live. Giữ DB hội thoại thử cũ, PostgreSQL riêng cho checkpoint qua `CHECKPOINT_DATABASE_URL` (mặc định dùng `DATABASE_URL`). Khi model phát HANDOFF có bằng chứng và trạng thái ghi đã xác định, backend xếp tìm nguồn vào hàng đợi trong cùng transaction chốt lượt. Dispatcher đọc snapshot, kiểm tra version trước và sau I/O, gắn kết quả vào đúng lời đáp. Reload đọc lại từ lịch sử. Fixture F01 chỉ dùng kịch bản test.

Lượt Gemini thật nhận ra yêu cầu xem phòng Tây Hồ 4 triệu nhưng payload thiếu version persistent. Bản sửa lấy cả hai version từ đúng context model đã thấy và từ chối version mâu thuẫn. Lượt phát lại chính hai tool call ấy sau sửa chạy qua UI, MCP và nguồn thật, xét 48 thẻ Trọ Hà Nội, eno.vn trả 0, hiển thị 4 tin và reload thành công. Những lần chạy đầu-cuối mới với Gemini thật gặp HTTP 503 hoặc timeout; ca chỉ thuật lại lời người khác chưa qua gate live. Việc thêm nguồn cấp phòng tại Long Biên vẫn trong backlog.

Kiểm chứng bản chat: trong backend, `python -m pytest -q --tb=short` với PostgreSQL test cho 180 passed, 2 skipped; `ruff check app tests` đạt. Trong web, `npm run build` đạt. Suite UI trực tiếp dùng `LIVE_CHAT_RESEARCH=1`, `HOMEMATCH_TEST_URL=http://localhost:13035` và `npm run test:e2e -- tests/chat-research.spec.ts`. E2E phát lại chỉ thay giao tiếp với model trong một backend thử riêng. Backend 18035 của preview dùng model thật.

Preview 13035 trên `codex/f02-hanoi` dùng `POST /v1/research/hanoi`. Form nhận khu vực, ngân sách và điểm đến từ hồ sơ, cho phép chỉnh theo lượt. Không nhập khu vực sẽ tìm toàn Hà Nội. API cũ của PTIT còn dùng được. Trên cùng trần 4 triệu, mở thêm tối đa ba địa bàn thiếu tăng độ đa dạng của top 5 từ ba lên bốn địa bàn theo nguồn. Tây Hồ và Đống Đa mỗi nơi có bốn đầu mối, Long Biên trả rỗng. Cần nguồn cấp phòng có quyền phân phối để đo số phòng còn trống ở vùng thiếu. [Kết quả và cách đo](reports/f02-rental-search-strategy.md)

Kiểm tra bản Hà Nội ngày 08/12: backend `python -m pytest -q --tb=short` với PostgreSQL test đạt 178 ca, bỏ qua 2. Web `npm run build` thành công; `npm run test:e2e -- tests/research.spec.ts` với HOMEMATCH_TEST_URL ở 13035 và LIVE_RENTAL_SOURCES=1 đạt 3 ca, gồm đọc tin Cầu Giấy rồi tìm toàn thành phố trong cùng giao diện. Phần F02 đang ở worktree, chưa phát hành lên 3030.

Pilot PTIT trước đây có tra API chi tiết eno.vn, đối chiếu Offer với mô tả, bỏ tin đã gỡ, xếp tin theo bằng chứng và độ mới, hiển thị địa chỉ, trích giá và đường đến trường. Chạy nguồn thật cho 1 và 3 đầu mối có giá tháng ở trần 4 và 5 triệu. Có 0 phòng xác minh đủ điều kiện và 0 lượt so sánh đủ ba sản phẩm. [Phương pháp và kết quả](reports/f02-deep-research.md)

Kiểm tra 08/12 trong backend bằng `python -m pytest -q --tb=short` với PostgreSQL test cho 171 passed, 2 skipped. Trong web, `npm run build` đạt và `npm run test:e2e -- tests/research.spec.ts` chạy với HOMEMATCH_TEST_URL trỏ tới 13035, LIVE_RENTAL_SOURCES=1 cho 3 passed. Tại root, `python -m unittest discover -s tests/agent_evals -p test_f02_compare.py` cho 2 passed. Bộ chấm đọc được hai lượt HomeMatch thật.

Pilot live ở cổng 13035, trong Đối chiếu tin thuê → Tìm tin thật. Đã thử qua UI và web proxy với Trọ Hà Nội và MCP eno.vn. Đối chiếu 17 thẻ và 3 chi tiết, giữ 1 đầu mối. Code và test trên worktree codex/f02-hanoi cùng các thay đổi F02 từ trước. Xem [báo cáo PTIT](reports/f02-ptit-pilot.md).

Sau lượt rà lỗi, F01 tính lại trạng thái từ hồ sơ hiệu lực khi mở chat, nạp model và chốt câu hỏi Gemini. F02 dùng chung bộ đọc số tiền, khoảng, cận mở và mẫu số cho nguồn live và tin nhập tay. Đã sửa chọn năm tin trước khi đọc, lỗi một bản ghi làm rớt nguồn, và trả kết quả tìm theo version cũ. Backend đạt 163 ca, UI đạt 20/20, gồm xóa memory trên DB thử riêng. Cùng bộ fixture có 80/108 hội thoại lệch nhãn trên cả hai nhánh. Hai lần gọi Gemini thật đều HTTP 503. Ca F01-VI-005 và kiểm tra receipt khi Gemini phục hồi vẫn nằm trong backlog F01. [Ma trận tái hiện và lệnh kiểm chứng](reports/f01-f02-regression.md)

Kiểm tra ngày 08/12/2026. Trong backend, `python -m pytest -q -m "not live"` với PostgreSQL test cho 138 passed, 1 skipped, 1 deselected. Ruff và kiểm tra uv lock đạt. Trong web, `npm run build` đạt, `npm run test:e2e -- tests/research.spec.ts` với HOMEMATCH_TEST_URL trỏ tới 13035 và LIVE_RENTAL_SOURCES=1 cho 2 passed, gồm kiểm tra nguồn live qua UI và ca điền giá sai. Cổng 3030 và 13035 cùng trả HTTP 200.

Ca Gemini liên quan câu hỏi chờ của F01 nằm trong backlog. Trên cơ sở dữ liệu thử riêng, mở một thread đã hỏi khu vực, lưu khu vực bằng form rồi gửi một câu hỏi về khu vực đang dùng. Dùng một request Gemini và kiểm tra SSE trả khu vực đã lưu, không tạo câu hỏi chờ mới cho khu vực và không ghi thêm nhu cầu.

## 4. Thứ tự triển khai và gate

Đây là phân rã thực thi của roadmap plan §14, không thay đổi phạm vi. Mỗi dòng chỉ chuyển `DONE` khi có bằng chứng nghiệm thu. Gate theo milestone; không bắt chạy toàn bộ suite cho mọi chỉnh sửa tài liệu.

| ID | Lát cắt | Phụ thuộc | Gate chính | Trạng thái |
| --- | --- | --- | --- | --- |
| F01-B00 | Khảo sát/bootstrap tối thiểu | Repo/workspace đích | Setup và command có bằng chứng | DONE — Compose healthy, migration 0002 |
| F01-B01 | Schema, field catalog, operation semantics | B00 | 12 nhóm được định nghĩa; 10 ca domain đầu tiên chạy | DONE — D01–D10 và hồi quy domain |
| F01-B02 | Migration, repository, Profile Service | B01 | Ownership, atomicity, versions, receipt/idempotency | DONE — test transaction/ownership PostgreSQL |
| F01-B03 | REST và editor tối thiểu | B02 | Sửa/reload đúng; form conflict không mất dữ liệu | DONE — Playwright chat, form và reload |
| F01-B04 | Hai MCP tool, Agent, chat/SSE | B03 | Chat → MCP → DB → UI; lời lưu dựa receipt | PARTIAL — wire MCP và provider mô phỏng PASS; live BLOCKED |
| F01-B05 | Adaptive elicitation, checkpoint, harness hoàn chỉnh | B04 | Stop/resume, envelope, local/global budget, cancel | DONE — policy, Stop, credential-free recovery |
| F01-B06 | Zep, outbox worker, privacy | B05 | Retrieval thật, fallback, consent và delete race | PARTIAL — vòng đời privacy offline PASS; Zep live BLOCKED |
| F01-B07 | Coordinator stub, history/restore/reconnect | B05; B06 cho integration đầy đủ | Snapshot/version đúng; không lộ full chat | DONE — handoff, history và restore/reconnect local |
| F01-B08 | Regression, load/eval, tài liệu vận hành | B06–B07 | Báo cáo chất lượng/latency có nguồn và giới hạn | PARTIAL — đo local và fixture; live/các gate thiếu còn mở |

Trong B04 đã phải có auth/ownership ở service, deadline/call guard tối thiểu và truthfulness theo receipt. B05 hoàn thiện policy và edge cases; không để một loop không giới hạn hoạt động chờ tới B05. B01–B03 không cần LLM/Zep live.

### 4.1. Mười ca domain đầu tiên cho B01

Đây là danh sách test cần triển khai, **chưa chạy**. B01 kiểm tra schema và phép biến đổi thuần; B02 mới chứng minh transaction/DB concurrency.

| ID | Ca | Expected |
| --- | --- | --- |
| D01 | SET giá trị hợp lệ, đúng unit/type | Value và metadata đúng field |
| D02 | Field lạ, sai type hoặc range | Bị từ chối, không thay state |
| D03 | Current-search có override | Effective dùng override |
| D04 | Không có override | Effective dùng persistent default |
| D05 | CLEAR trên field đang kế thừa | UNKNOWN che default, không hồi sinh giá trị cũ |
| D06 | RESET_TO_DEFAULT | Bỏ override và dùng lại default |
| D07 | MARK_INDIFFERENT | Khác UNKNOWN và không thành điều kiện lọc |
| D08 | SET tại scope đích: (a) giữ nguyên trạng thái đã lưu; (b) tạo override mới bằng default | (a) NO_CHANGE; (b) mutation vì đổi semantics kế thừa dù effective value chưa đổi |
| D09 | Một operation không hợp lệ trong batch | Toàn bộ batch không được áp dụng |
| D10 | Patch thuộc CURRENT_SEARCH | Không tự đổi PERSISTENT hoặc field không được nhắc đến |

B02 bổ sung test transaction/version cả hai scope, duplicate retry, lost update, rollback nguyên tử, ownership và relative update. Không dùng fake repository làm bằng chứng concurrency PostgreSQL. Phân biệt equality của trạng thái nghiệp vụ với request/audit metadata; xác định rõ khi tạo override mới, đổi strength/scope hoặc evidence có ý nghĩa được tính là thay đổi.

### 4.2. Chọn phần tài liệu cần đọc

| Công việc | Plan | Lessons |
| --- | --- | --- |
| Bootstrap/kiến trúc | §1–3, §13–14, §17 | L001–L004, L016–L018 |
| Schema/service/REST | §4, §6, §9, §11 | L005, L007–L009 |
| MCP/model adapter | §5.6, §6–7, §13 | L004, L008–L011 |
| Elicitation/prompt | §5, §15 | L002, L005–L007, L011 |
| Memory/privacy | §8–10, §15 | L003, L012–L015 |
| Multi-agent handoff | §3, §7, §12 | L001, L010, L016, L018 |
| Eval/benchmark/release | §10, §15–16 | L015, L017 |

## 5. Các quyết định cần giữ nguyên

Baseline v1.1 đã chốt; các dòng sau là mốc kiểm tra, chi tiết nằm tại plan:

1. Một Preference Agent, hai business MCP tools; không search/feasibility trong F01.
2. Hội thoại linh hoạt; khai thác trong model call hiện có, không thêm classifier.
3. PostgreSQL profile là dữ liệu hiệu lực; checkpoint cho thread; Zep cho long-term context.
4. Shared harness code, policy riêng, request state riêng; coordinator stub trước Supervisor.
5. REST/MCP dùng chung service; validation, authorization, versioning và transaction ở backend.
6. Unknown/indifferent, hard/soft, explicit/inferred, persistent/current-search là các trục riêng.
7. Không ép đủ 12 nhóm; stop active asking vẫn cho passive extraction; optional theo ngữ cảnh.
8. Final envelope được kiểm tra trước hiển thị câu hỏi; receipts không chờ final text.
9. Zep ingestion ngoài critical path; tắt khác xóa; mapping/consent/epoch do backend quản lý.
10. Các call limit/SLO là cấu hình và mục tiêu cần kiểm chứng, không phải kết quả đã đạt.

## 6. Mốc latency và compatibility

Nguồn chuẩn: plan §5.6, §7, §10. Các mốc dưới đây để agent kiểm tra drift; khi thay baseline phải cập nhật đồng bộ và ghi lý do.

| Chỉ số/giới hạn khởi điểm | Giá trị | Đã đo? |
| --- | --- | --- |
| Model decisions/turn | Tối đa 3 | Chưa |
| Logical business tool calls/turn | Tối đa 3; get 1, update 2 | Chưa |
| Runtime deadline | Tối đa 10 giây và không vượt phần còn lại của parent | Chưa |
| Câu hỏi | Ưu tiên 1, tối đa 2/turn; tối đa 3 turn hỏi liên tiếp | Chưa |
| Discovery mở | Tối đa 1/episode, nếu user cho phép/còn budget | Chưa |
| Ordinary chat path | Mục tiêu 1 model call, 0 business tool | Chưa |
| Simple update path | Mục tiêu 2 model calls, 1 business tool | Chưa |
| Chat thường, text hữu ích đầu tiên | Mục tiêu p95 ≤ 2 giây | Chưa |
| Chat thường / chat update hoàn tất | Mục tiêu p95 ≤ 5 / 8 giây | Chưa |
| Zep retrieval timeout | Khởi điểm 800 ms; điều chỉnh theo dữ liệu | Chưa |

Trước khi chốt provider/SDK, smoke-test tool calling cùng final structured response. Trace strategy thực tế và mọi retry; không tuyên bố số call trên nếu fallback làm vượt. Domain contract giữ nguyên khi đổi model; semantics và latency phải eval lại.

Benchmark: cùng model/dataset/output policy; có tải 1/5/10, warm/cold riêng, queue delay, lỗi, timeout và fallback. Baseline/optimized đều giữ ownership và transaction. Không dùng accepted event làm thời gian tới câu trả lời hữu ích. Chi tiết mẫu tối thiểu và release gate theo plan, không lặp toàn bộ ở đây.

## 7. Kiểm chứng và rủi ro còn mở

### 7.1. Trạng thái kiểm chứng hiện tại

| Nhóm | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Baseline | Đã đối chiếu hash | SHA-256 tại §1.1 |
| API, DB, UI | PASS local | Compose healthy, Alembic head 0002, TypeScript/build và Playwright |
| Domain/DB/MCP | PASS offline và PostgreSQL thật | Pytest, MCP v2 qua TCP, kiểm thử receipt/concurrency |
| Model live | BLOCKED | Thiếu OPENAI_API_KEY; adapter đã qua smoke với HTTP provider mô phỏng |
| Zep live | BLOCKED | Thiếu ZEP_API_KEY; consent, outbox và delete đã kiểm thử với fixture |
| Latency | PARTIAL | Kết quả fixture ở reports/f01-latency.md; chưa có số liệu nhà cung cấp thật |

### 7.2. Điểm cần giải quyết khi build

| Điểm chưa biết | Khi nào xử lý | Cách xử lý |
| --- | --- | --- |
| Repo, auth, migrations, test stack thật | B00 | Inspect/reuse; không giả định thiếu |
| Version SDK và adapter phù hợp | Trước B04 | Pin + compatibility smoke test |
| Provider/model và chi phí sử dụng | Trước live eval | Dùng cấu hình/credential đã được cấp; ghi model/deployment; không tự mua dịch vụ |
| Zep plan/API thực dùng và endpoint behavior | B06 | Xác minh adapter, lifecycle và retry theo tài liệu/version thực |
| Chất lượng semantic, stop/resume | B04–B05 | Golden/holdout có nhãn, review lỗi thực |
| SLO khả thi trên môi trường thật | B04–B08 | Đo rồi điều chỉnh với lý do; không hạ quality để đạt biểu đồ |

Đây là các điểm cần xác minh theo thời điểm, không phải lý do chặn toàn bộ build ngay từ đầu.

## 8. Quy trình bàn giao giữa các phiên/agent

### 8.1. Ownership khi triển khai song song

Hiện chưa phân công worker build. Khi dùng nhiều coding agent, owner tích hợp điền bảng dưới bằng task thật. Không cần dựng agent framework để làm việc này.

| Task | Owner | Phạm vi được sửa | File chung cần phối hợp | Trạng thái |
| --- | --- | --- | --- | --- |
| F01-B00 | Chưa phân công | Khảo sát/bootstrap trong repo được giao | Manifest, lockfile, README, HANDOFF | NOT_STARTED |

Worker báo kết quả cho owner; owner tích hợp sửa HANDOFF và file chung. Shared workspace phải trao đổi trước khi sửa cùng đoạn; worktree chỉ dùng khi phù hợp. Không ghi đè dirty edits không thuộc task.

### 8.2. Cập nhật cuối phiên

Ghi **delta** và trạng thái hiện tại; không chép toàn bộ transcript. Tối đa vài phiên gần nhất trong file này; lịch sử dài có thể chuyển vào Git/issues hoặc archive theo quy ước repo.

```markdown
### Session <ngày-giờ, timezone> — <task ID>

- Người/agent thực hiện: <owner>
- Repo / branch / commit hoặc diff: <đã xác minh>
- Mục tiêu phiên: <hành vi cụ thể>
- Kết quả: <DONE | IN_PROGRESS | BLOCKED, kèm lý do>
- File đã sửa: <đường dẫn thật và mục đích>
- Hành vi đã có: <quan sát được>
- Kiểm chứng: <cwd + command chính xác + exit/result + artifact nếu có>
- Chưa chạy: <test/integration/benchmark nào, vì sao>
- Dirty work / migration / process còn chạy: <trạng thái để phiên sau tiếp tục>
- Quyết định mới: <nguồn chấp thuận, ảnh hưởng, lesson nếu có>
- Blocker và bằng chứng: <hoặc không có>
- Next task: <một task ưu tiên, điều kiện hoàn thành, phần cần đọc>
```

Không lưu API keys, private chat, thông tin người thuê hoặc payload nhạy cảm trong handoff. Dùng ID giả/fixture hoặc liên kết tới log đã được xử lý phù hợp.

### 8.3. Prompt bắt đầu phiên build

```text
Hãy bắt đầu triển khai RentMatch F01 trong repository/workspace tôi đã giao.
Đọc AGENTS.md và HANDOFF.md; dùng docs/f01-plan.md v1.1 làm baseline,
đọc LESSONS.md theo task. Thực hiện F01-B00 trước, ghi nhận hiện trạng
và command thật. Khi đủ nền, tiếp tục F01-B01 và lát cắt đã được giao.
Giữ phạm vi hai business MCP tools và kiến trúc đã chốt. Chỉ báo DONE
khi có bằng chứng; cập nhật HANDOFF cuối phiên. Nếu thiếu credential
dịch vụ ngoài, làm phần offline trước và nêu chính xác phần bị chặn.
```

### 8.4. Prompt tiếp tục sau khi đổi phiên/model

```text
Tiếp tục công việc theo AGENTS.md và HANDOFF.md trong repo hiện tại.
Kiểm tra Git/diff và bằng chứng của phiên trước trước khi nhận trạng thái
DONE. Làm next task trong phạm vi đã giao, giữ thay đổi đang dang dở,
đọc đúng mục plan/lessons, kiểm chứng phần đã sửa rồi cập nhật HANDOFF.
Không bắt đầu thiết kế lại toàn bộ F01 nếu không có yêu cầu hoặc bằng chứng mới.
```

## 9. Nguồn xây bộ hướng dẫn

Đối chiếu ngày 08/12/2026. Các nguồn giải thích convention/capability, không chứng nhận code RentMatch đã chạy. Quy tắc và task cụ thể là thiết kế cho dự án này.

- [AGENTS.md — định dạng và cách sử dụng](https://agents.md/): Markdown hướng dẫn coding agent, nội dung setup/test và scope thư mục.
- [Factory — AGENTS.md](https://docs.factory.com/harness/agents-md): hướng dẫn ngắn, cụ thể, command đúng repo; dẫn chiếu tài liệu dài và tránh lặp nhiều instruction files.
- [Anthropic — Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents): làm việc tăng dần, lưu progress và bằng chứng để phiên sau tiếp tục.
- [MCP — Tools, revision 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/server/tools): tool schemas và structured results; không phải chuẩn cho file LESSONS/HANDOFF.
- [LangChain — Structured output](https://docs.langchain.com/oss/python/langchain/structured-output): strategy và yêu cầu tương thích khi dùng tools cùng output có cấu trúc.
- [Zep — Retrieving context](https://help.getzep.com/v4/retrieving-context), [memory security](https://help.getzep.com/v4/memory-security), [deleting data](https://help.getzep.com/v4/deleting-data-from-the-graph): retrieval, ranh giới instruction/data và vòng đời xóa bất đồng bộ.

Đặc tả chi tiết, nguồn nghiên cứu elicitation và tất cả test case F01 nằm trong [plan v1.1](docs/f01-plan.md).
