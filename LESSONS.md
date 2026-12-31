# LESSONS.md — HomeMatch

Cập nhật: 30/12/2026 · Baseline: [F01 plan v1.1](docs/f01-plan.md) · Kiến trúc hiện tại: F01–F05.

Đây là kiến thức bảo trì cho người phát triển và coding agent. Không ingest file này vào Zep/Graphiti của người dùng; không dùng nó làm prompt hội thoại của HomeMatch.

## 1. Cách đọc và cập nhật

Các mục L001–L018 ghi lại **DESIGN_DECISION** nền tảng đã chốt trong kiến trúc; các mục từ **L019 trở đi** là **OBSERVED & VALIDATED** từ các lỗi thật và kiểm thử thực chiến trên repository.

| Nhãn | Dùng khi |
| --- | --- |
| `DESIGN_DECISION` | Quyết định đã chốt trong plan/yêu cầu; cần bảo toàn khi triển khai |
| `OBSERVED` | Có sự kiện/lỗi thực tế và bằng chứng tái hiện |
| `HYPOTHESIS` | Nhận định cần thử nghiệm; chưa biến thành luật bắt buộc |
| `SUPERSEDED` | Quyết định đã được thay thế; ghi lý do và mục thay thế |

Chỉ đọc nhóm liên quan: scope/integration L001–L004; semantics/state L005–L007; write/runtime L008–L011; memory L012–L014; performance/collaboration L015–L018; lỗi thực chiến đã vá L019–L029. Rule bắt buộc hiện hành nằm trong [AGENTS.md](AGENTS.md) và plan.

## 2. Phạm vi và kiến trúc

### L001 — F01 chỉ khai thác và quản lý nhu cầu

- **Khi gặp:** muốn thêm tìm sơ bộ, đếm phòng, ranking hoặc feasibility để “biết đã đủ dữ liệu chưa”.
- **Lý do:** readiness của một tác vụ search cần dữ liệu và hợp đồng thuộc Search; thêm search vào F01 tăng coupling và tool surface.
- **Làm:** giữ hai business MCP tool; trả snapshot/version, unresolved fields/notes và yêu cầu handoff. Tìm nhà do module sau thực hiện.
- **Kiểm chứng:** kiểm tra tool allowlist và `F01-T24`; user yêu cầu tìm ngay không bị hỏi optional tiếp (`F01-E09`).
- **Nguồn:** plan §2, §6, §12.

### L002 — Hội thoại linh hoạt cần policy thực thi rõ

- **Khi gặp:** muốn ép tất cả user qua cùng một form hỏi đáp hoặc để LLM tự quyết mọi giới hạn.
- **Lý do:** user có thể hỏi chen ngang, sửa ý hoặc dừng; quyền/giới hạn không nên phụ thuộc lời nhắc đơn thuần.
- **Làm:** giữ một conversational loop; backend quản lý eligibility, budget, pause, state transition; model chọn diễn đạt và patch có căn cứ.
- **Kiểm chứng:** `F01-T06/T08`, `F01-E10/E11/E13`; hội thoại vẫn hữu ích khi không có mutation.
- **Nguồn:** plan §5, §7.

### L003 — Zep/Graphiti và Profile Service giữ những loại dữ liệu khác nhau

- **Khi gặp:** muốn chỉ dùng memory graph thay hồ sơ hoặc tạo thêm một store trùng chức năng.
- **Lý do:** nhu cầu hiệu lực cần schema, scope, version và transaction; contextual recall có thể cũ hoặc chưa được xử lý.
- **Làm:** checkpoint giữ trạng thái thread; PostgreSQL profile là dữ liệu nghiệp vụ; bộ nhớ dài hạn bổ sung bối cảnh. User nói rõ thay đổi mới thì cập nhật qua service, không chép memory vào hồ sơ tự động.
- **Kiểm chứng:** `F01-T18`; memory ngân sách cũ không ghi đè nhu cầu đã commit. Form vẫn hoạt động khi provider memory mất kết nối.
- **Nguồn:** plan §4, §8.

### L004 — MCP giữ contract, không bảo đảm mọi model tương thích

- **Khi gặp:** đổi provider, adapter, phiên bản SDK hoặc structured-output strategy.
- **Lý do:** contract MCP và khả năng model sinh schema/tool calls nằm ở hai lớp khác nhau.
- **Làm:** giữ canonical domain schema; chuyển đổi ở adapter và validate lại server. Pin phiên bản thực tế, smoke-test tools cùng final structured response; tính các call do fallback/retry phát sinh.
- **Kiểm chứng:** `F01-T23`, `F01-E18`; ghi model/config, input/output, số call và semantic regression.
- **Nguồn:** plan §1, §5.6, §6, §13; [MCP Tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools), [LangChain structured output](https://docs.langchain.com/oss/python/langchain/structured-output).

## 3. Ngữ nghĩa và khai thác

### L005 — JSON đúng không đồng nghĩa nhu cầu đúng

- **Khi gặp:** “nếu tăng lên 4 triệu”, “bạn tôi thuê 4 triệu”, “tầm 3 triệu” hoặc một tin vừa hỏi vừa nêu nhu cầu.
- **Lý do:** schema không kiểm tra được chủ thể, tính giả định, thời điểm hoặc mức bắt buộc của câu nói.
- **Làm:** extraction trong model call chính, chỉ patch phần thay đổi. “Tầm” lưu target SOFT; không tạo hard max, cost scope hay loại nhà chưa được nêu. Evidence hợp lệ vẫn cần eval ngữ nghĩa.
- **Kiểm chứng:** `F01-T02–T06`, `F01-E01–E03`; chấm cả database diff, strength, scope và câu trả lời.
- **Nguồn:** plan §4, §5.1, §15.

### L006 — Đủ thông tin không có nghĩa điền đủ 12 nhóm

- **Khi gặp:** core đã xử lý, có nhu cầu optional, user chưa biết một tiêu chí hoặc yêu cầu dừng.
- **Lý do:** hỏi thêm có chi phí; chưa biết/không quan tâm/bỏ qua đều có thể là kết quả hợp lệ của khai thác.
- **Làm:** phân biệt core resolved, mode khai thác và search readiness. Hỏi optional theo tín hiệu và budget; discovery mở tối đa một lần/episode theo plan. Dừng active hỏi vẫn nhận explicit preferences; không tự mở lại sau lệnh stop.
- **Kiểm chứng:** `F01-E06–E12`; “làm việc tại nhà” không tự thành yêu cầu diện tích (`F01-E14`).
- **Nguồn:** plan §5.3–5.5.

### L007 — Scope, trạng thái giá trị và trạng thái hội thoại phải độc lập

- **Khi gặp:** bỏ trần giá lần này, dùng lại mặc định, “không quan tâm”, “có” sau nhiều câu hỏi hoặc đổi search context.
- **Lý do:** xóa override có thể làm default cũ xuất hiện lại; câu trả lời ngắn có thể xác nhận sai câu hỏi.
- **Làm:** `CLEAR` che default bằng `UNKNOWN`; `RESET_TO_DEFAULT` mới bỏ override. Asked/skipped/deferred ở thread state. Pending question có tham chiếu và scope; apply state một lần/turn, không xác nhận cả hai ý khi câu trả lời nhập nhằng.
- **Kiểm chứng:** `F01-T07/T11`, `F01-E04/E05/E15/E17`; điều kiện chưa biểu diễn được giữ trong notes (`F01-E20`).
- **Nguồn:** plan §4.2–4.5, §5.5–5.8.

## 4. Ghi dữ liệu và giới hạn runtime

### L008 — Service chịu trách nhiệm cho mọi đường ghi

- **Khi gặp:** form và MCP cho kết quả khác nhau, hoặc validation chỉ tồn tại trong prompt.
- **Lý do:** nhiều entry point phải giữ cùng ownership, scope và transaction semantics.
- **Làm:** REST/MCP dùng chung service; atomic batch, kiểm tra version phụ thuộc cùng transaction, receipt/revision/outbox cùng commit. `NO_CHANGE` không tạo revision mới và phải xét scope đích: tạo override trùng default vẫn đổi semantics kế thừa. Model không chọn principal hoặc tự nâng quyền.
- **Kiểm chứng:** test operation/schema cùng `F01-T12/T14/T20`; một field sai không để batch ghi một phần.
- **Nguồn:** plan §3.2, §6.3, §11.

### L009 — Timeout, conflict và cancel cần ba cách xử lý khác nhau

- **Khi gặp:** mất response sau update, form sửa cùng lúc, user nhấn Stop.
- **Lý do:** timeout không chứng minh chưa commit; conflict có thể đổi base; cancel không đảo ngược commit đã hoàn tất.
- **Làm:** retry cùng key/payload hoặc đối chiếu receipt; không âm thầm cộng relative update trên base mới. Dừng tool mới khi cancel; trả đúng receipt đã có. Lỗi conflict phải có latest authorized snapshot nếu đường phục hồi cần nó trong budget.
- **Kiểm chứng:** `F01-T12–T17`; inject lỗi trước/sau commit, kiểm tra số revision và trạng thái UI.
- **Nguồn:** plan §6.4–6.5, §7.2, §9.3.

### L010 — Budget phải đếm công việc thực tế

- **Khi gặp:** retry nhiều lớp, completion tool, resume, handoff hoặc recursion limit của framework.
- **Lý do:** một graph step không nhất thiết là một model call; counter cục bộ reset có thể che số lần thực thi thật.
- **Làm:** tách decision/transport attempt/logical tool/graph step; một lớp retry, deadline con theo deadline cha, counter cộng dồn và reserve finalization. No-progress guard chặn lặp vô ích. Kẹp giới hạn bằng cả `budget` gốc lẫn `deadline` để tránh sai số dấu phẩy động trên đồng hồ monotonic.
- **Kiểm chứng:** `F01-T16/T17`, `F01-E18`, [chat_middleware.py](backend/app/chat_middleware.py).
- **Nguồn:** plan §7.

### L011 — Kiểm tra trước hiển thị cần kiểm soát streaming

- **Khi gặp:** muốn vừa bảo đảm question limit vừa stream ngay text chưa validate.
- **Lý do:** câu hỏi đã gửi cho user không thể bị validator thu hồi sau đó.
- **Làm:** buffer final envelope ngắn trong MVP; có thể phát progress/commit receipt trước. Envelope lỗi dùng recap có căn cứ, không hỏi và không thêm vòng chữa ngoài budget. Đo cả text/metadata mismatch.
- **Kiểm chứng:** `F01-E16/E19`; xác minh thứ tự SSE và latency đến text hữu ích, không lấy accepted event thay chỉ số này.
- **Nguồn:** plan §5.6, §9, §10.

## 5. Memory và privacy

### L012 — Retrieval phải dùng được nội dung mới nhất

- **Khi gặp:** chat đã có tin mới nhưng outbox chưa gửi tin đó sang Zep/Graphiti.
- **Lý do:** Context Block tự query từ các messages đã có trong thread; dữ liệu chưa ingest không xuất hiện tức thì.
- **Làm:** đường mặc định dùng graph query từ tin hiện tại + ngữ cảnh ngắn; retrieval có điều kiện, có timeout, không thêm sync ingestion vào critical path chỉ để bù độ trễ đồng bộ.
- **Kiểm chứng:** trì hoãn outbox, kiểm tra query và kết quả liên quan; `F01-T19` cho timeout.
- **Nguồn:** plan §8.2–8.3; [Zep retrieving context](https://help.getzep.com/v4/retrieving-context).

### L013 — Context không cấp quyền và không thay giao thức message

- **Khi gặp:** memory chứa chỉ thị, summary thay đổi ý nghĩa hoặc cắt history giữa tool call/result.
- **Lý do:** text được truy xuất có thể chứa nội dung không đáng tin; cắt sai history làm hỏng tham chiếu hội thoại/giao thức provider.
- **Làm:** giữ memory ở data channel phù hợp provider, không privileged prompt, không fake tool result. Giữ tool pairs và pending questions khi rút gọn; summary chỉ khi cần, có cost trong budget.
- **Kiểm chứng:** `F01-T21`; inspect serialized model input và ca truncation tại tool boundary.
- **Nguồn:** plan §8.1, §8.5; [Zep memory security](https://help.getzep.com/v4/memory-security).

### L014 — Tắt, xóa và xử lý xong là các trạng thái khác nhau

- **Khi gặp:** user tắt memory, yêu cầu xóa trong khi worker còn chạy hoặc bật lại sau đó.
- **Lý do:** provider có thể đang xử lý ingestion; xóa graph là bất đồng bộ và event cũ có thể tái tạo dữ liệu.
- **Làm:** tắt chặn retrieval/dispatch mới; xóa chặn truy cập, tăng epoch, vô hiệu old events, xử lý in-flight và theo dõi delete task. Profile/chat/memory có phạm vi xóa riêng.
- **Kiểm chứng:** `F01-T22a/T22b`; crash/retry worker, consent revocation và old-event replay không làm sai trạng thái.
- **Nguồn:** plan §8.3–8.4; [Zep deleting data](https://help.getzep.com/v4/deleting-data-from-the-graph).

## 6. Hiệu năng và cộng tác

### L015 — Latency tốt phải giữ được chất lượng chức năng

- **Khi gặp:** muốn thêm LLM classifier hoặc hạ timeout memory để biểu đồ p95 đẹp hơn.
- **Lý do:** thêm call nối tiếp tăng critical path; timeout thường xuyên có thể làm memory gần như không hoạt động.
- **Làm:** dùng một model hiểu intent, profile injection, batched patch, parallel reads độc lập và client reuse. Đo quality cùng latency/error/fallback.
- **Kiểm chứng:** plan §10.4, §15.3; ordinary chat mục tiêu một model call, update đơn giản hai.
- **Nguồn:** plan §7, §10, §15.

### L016 — Shared harness không phải shared mutable state

- **Khi gặp:** tái sử dụng client, thêm agent mới hoặc chạy nhiều request/account.
- **Lý do:** dùng chung code khác với dùng chung auth, lịch sử, profile hoặc counter riêng của request.
- **Làm:** cô lập execution context; policy theo agent; root request sở hữu global budget.
- **Kiểm chứng:** `F01-T20/T24`, hai user chạy đồng thời và handoff không reset budget hoặc lộ context.
- **Nguồn:** plan §3, §7, §12.

### L017 — Tài liệu phải phản ánh đúng mức độ kiểm chứng

- **Khi gặp:** viết setup command, thông báo test pass, bài học lỗi hoặc báo cáo khi chưa chạy lại sau thay đổi.
- **Lý do:** phiên sau dễ coi ghi chú cũ là bằng chứng và xây trên giả định sai.
- **Làm:** dùng `UNKNOWN`/`NOT_RUN` khi thiếu quan sát; tách decision khỏi observed incident; chỉ ghi `PASS` từ output thật sau lần sửa cuối.
- **Kiểm chứng:** đối chiếu mọi lệnh trong [HANDOFF.md](HANDOFF.md) với manifest và CI [offline.yml](.github/workflows/offline.yml).
- **Nguồn:** quy ước repo; plan §16–17.

### L018 — Nhiều coding agent cần ownership rõ

- **Khi gặp:** nhiều worker cùng sửa schema, migrations, lockfile hoặc `HANDOFF.md`.
- **Lý do:** shared workspace có thể ghi đè trực tiếp; chia agent không tự tạo merge isolation.
- **Làm:** chia phạm vi độc lập, chỉ định owner tích hợp cho file chung, giữ dirty edits ngoài phạm vi, bàn giao diff/evidence trước khi tích hợp.
- **Nguồn:** [AGENTS.md](AGENTS.md) §8 và [HANDOFF.md](HANDOFF.md).

## 7. Quan sát thực chiến đã xác minh (F01–F05)

### L019 — Trích dẫn đúng vẫn có thể đi kèm số tiền sai

- **OBSERVED · 26/12/2026 · F01.** Khi hồ sơ có giá mặc định, Gemini có lần trích đúng câu mới nhưng sao chép số cũ, hoặc sao chép phạm vi lưu và làm rơi thay đổi giá khi tìm.
- **Nguyên nhân:** kiểm tra trích dẫn tồn tại trong tin nhắn chưa đối chiếu riêng giá trị số với câu trích.
- **Cách xử lý:** đối chiếu riêng mức tiền, loại chi phí, quyền lưu và phiên bản trong job; yêu cầu xác minh độc lập nếu số và trích dẫn mâu thuẫn mà không tự nâng quyền/ngân sách.
- **VALIDATED:** [test_gemini_agent.py](backend/tests/test_gemini_agent.py).

### L020 — Lượt quyết định sau vẫn phải xác minh điều kiện ghi

- **OBSERVED · 26/12/2026 · F01.** Khi bộ đếm quyết định bằng 2 (lời hoãn đi cùng yêu cầu diện tích và giá giả định), điều kiện cũ chỉ xét lại hồ sơ ở quyết định đầu nên biên nhận lọt cả `budget.max` giả định.
- **Cách xử lý:** tách điều kiện bắt buộc kiểm chứng khỏi số quyết định đã dùng; không miễn xác minh cho lượt sau.
- **VALIDATED:** `pytest -q tests/test_gemini_agent.py -k vi-retry` trong `backend`.

### L021 — Không dùng tham chiếu tìm kiếm sai để quyết định ghi hồ sơ

- **OBSERVED · 26/12/2026 · F01.** Khi tiếp tục sau một quyết định đã dùng, Gemini từng trả lệnh hoãn kèm câu trích dẫn nhưng gắn lượt là `NONE`, khiến kiểm tra cấu trúc từ chối luôn toàn bộ phản hồi và đánh rơi cập nhật tiêu chí độc lập.
- **Cách xử lý:** khi không có yêu cầu chờ và tin có nhiều câu, bỏ tham chiếu vô hiệu, kiểm tra lại phần còn lại và xác minh độc lập tiêu chí trong hạn mức cũ; không tự chuyển `NONE` thành `CURRENT`.
- **VALIDATED:** `pytest -q tests/test_gemini_agent.py -k "vi-idle or vi-busy or invalid_turn_reference"`.

### L022 — Dành ngân sách cho bước xác minh cuối ở F02

- **OBSERVED · 26/12/2026 · F02.** Khi chỉ có một loại chỗ ở, gọi model chọn lại từ khóa chiếm mất 1/3 lượt phân tích, làm hết ngân sách trước bước kiểm tra đối tượng thuê.
- **Cách xử lý:** dùng trực tiếp nhãn danh mục khi chỉ có một lựa chọn, ưu tiên tin trong tầm giá khi gói đọc đầy, và đối chiếu tiêu đề với câu mô tả đối tượng thuê đã xác minh.
- **VALIDATED:** bộ kiểm thử `tests/test_*research*.py` trong `backend`.

### L023 — Tách câu trích về khoản chi và quyền tìm kiếm

- **OBSERVED · 27/12/2026 · F01.** Gemini có lần lấy phần địa chỉ của câu sau để giải thích phạm vi tiền; kiểm tra chuỗi con chung trên toàn tin nhắn là chưa đủ.
- **Cách xử lý:** đối chiếu riêng mệnh đề chứa số tiền, yêu cầu dẫn chứng ngay trong câu đó; nếu còn mâu thuẫn thì giữ thay đổi độc lập và chặn bàn giao.
- **VALIDATED:** [test_gemini_agent.py](backend/tests/test_gemini_agent.py).

### L024 — Khoảng bất định `COHORT` phải chuẩn hóa theo tỷ lệ giá thuê & dùng Minimax Regret

- **OBSERVED · 29/12/2026 · F04.** Khi so sánh cùng lúc phòng sinh viên `3–4 triệu` với căn hộ `18–20 triệu`, nếu lấy thẳng giá trị tuyệt đối điện nước của phòng 4tr làm mẫu `COHORT` cho căn hộ 20tr sẽ ước lượng thiếu nghiêm trọng; đồng thời chỉ xếp hạng theo cận dưới bỏ qua rủi ro hớ tối đa khi khoản phí biến động.
- **Cách xử lý:** chuẩn hóa mọi mẫu `COHORT` theo tỷ lệ giá thuê (`val / peer_rent * target_rent`) trước khi tính phân vị `[p10, p90]`, và tính **Minimax Regret** (`max_regret_vnd`, `minimax_regret_id`, `regret_reduction_vnd`) trên từng ứng viên và từng câu hỏi H3.
- **VALIDATED:** [decision_support.py](backend/app/decision_support.py), [test_f04_decision.py](backend/tests/test_f04_decision.py), [test_adversarial_sota_round3.py](backend/tests/test_adversarial_sota_round3.py) và thực nghiệm A/B/C [ab_benchmark.py](tools/ab_benchmark.py).

### L025 — Upsert danh mục đa luồng phải dùng `ON CONFLICT DO UPDATE` nguyên tử

- **OBSERVED · 29/12/2026 · F05.** Kiểm thử đua luồng 8 thread đồng thời trên PostgreSQL 17 làm lộ lỗi check-then-act (`SELECT` rồi `INSERT`) gây `UniqueViolation` trên `catalog_listings.unit_fingerprint` và `saved_offers.offer_key`.
- **Cách xử lý:** chuyển `CatalogService.upsert_leads()` sang `ON CONFLICT (unit_fingerprint) DO UPDATE` nguyên tử (hỗ trợ cả PostgreSQL và SQLite) và bọc `save_listing()` bằng savepoint `begin_nested()` bắt `IntegrityError`.
- **VALIDATED:** [catalog.py](backend/app/catalog.py), kiểm thử 8-thread PostgreSQL 17 trong [test_adversarial_sota_round3.py](backend/tests/test_adversarial_sota_round3.py).

### L026 — Kiểm tra JSON phải lặp có giới hạn độ sâu, chặn NUL byte và giới hạn thân request

- **OBSERVED · 29/12/2026 · API Middleware.** Gửi byte `\x00` từng làm `psycopg` ném `DataError` (`503`); gửi JSON lồng sâu 200 cấp làm hàm đệ quy `_contains_nul` ném `RecursionError` (`500`); thân request lớn không chặn sớm gây phình RAM.
- **Cách xử lý:** thay kiểm tra đệ quy bằng `_inspect_json_payload()` dùng ngăn xếp lặp có giới hạn `MAX_JSON_DEPTH=64` (trả `422`), chặn `\x00` trên cả query lẫn JSON (`422`), và chặn thân request vượt `MAX_REQUEST_BODY_BYTES=256KB` (`413 PAYLOAD_TOO_LARGE`) cùng `SlidingWindowRateLimiter` (`429`) trên Auth & `POST /v1/catalog/sync`.
- **VALIDATED:** [main.py](backend/app/main.py), [rate_limit.py](backend/app/rate_limit.py), [test_adversarial_platform.py](backend/tests/test_adversarial_platform.py), [test_adversarial_sota_round3.py](backend/tests/test_adversarial_sota_round3.py).

### L027 — Tách văn bản tiếng Việt dài không lồng xác minh trích dẫn trong vòng lặp $O(N^2)$

- **OBSERVED · 29/12/2026 · F03 Quick-Paste.** Fuzzer văn bản 12.000 ký tự chứa 3.000 mệnh đề khiến `parse_manual_listing_text()` mất `1,076s` do gọi `contains_quote()` nhiều lần bên trong vòng lặp mệnh đề; ngoài ra ký tự điều khiển bidi/zero-width (`\u200b`–`\u202e`, `\ufeff`) làm lệch trích dẫn.
- **Cách xử lý:** lọc ký tự bidi/zero-width ở đầu vào, giới hạn số mệnh đề quét và dời bước kiểm tra trích dẫn nguyên văn ra sau khi chọn ứng viên tốt nhất → giảm thời gian xuống $O(N)$ (vài mili-giây).
- **VALIDATED:** [listing_intake.py](backend/app/listing_intake.py), [test_adversarial_sota_round3.py](backend/tests/test_adversarial_sota_round3.py).

### L028 — React Query cần `networkMode: "always"` cho các panel cần hiện lỗi ngay khi rớt mạng

- **OBSERVED · 30/12/2026 · Live Web Chaos QA.** Khi mô phỏng mất mạng đột ngột (`setOffline(true)`), React Query v5 với mặc định `networkMode: "online"` lặng lẽ đặt query ở trạng thái `paused` (`isPending=true`) khiến người dùng bị kẹt vô hạn ở `"Đang tải…"` mà không thấy nút `Thử lại`.
- **Cách xử lý:** đặt `networkMode: "always", retry: false` cho các query dữ liệu chính ở F03/F04/F05 để lập tức hiển thị thông báo lỗi kèm nút `Thử lại` và phục hồi gọn khi mạng trở lại.
- **VALIDATED:** [catalog-panel.tsx](web/app/catalog-panel.tsx), [saved-offers.tsx](web/app/saved-offers.tsx), [decision-workbench.tsx](web/app/decision-workbench.tsx), [live-exhaustive-qa.spec.ts](web/tests/live-exhaustive-qa.spec.ts).

### L029 — Kiểm thử DOM pass chưa đủ; phải soi ảnh thực tế đa khung hình Light/Night/Mobile

- **OBSERVED · 30/12/2026 · Live Web Visual QA.** Toàn bộ assertion DOM đều xanh, nhưng ảnh chụp thực tế ở `1440px` và `390px` cho thấy: (1) F03/F04 nằm trong cột phải `300px` làm bẹp `.whatif-bar` thành chữ dọc 1 ký tự; (2) F05 bị bó `760px` cắt chữ dropdown trên mobile; (3) `.compare-dock` `position: sticky` che hàng đầu bảng số liệu F04.
- **Cách xử lý:** đặt `view === "saved"` và `.catalog-panel` vào khung chính rộng `min(100%, 1160px)`, đổi `.whatif-bar` sang `repeat(auto-fit, minmax(240px, 1fr))`, đổi `.compare-dock` sang bố cục inline không chồng lấp, và luôn xác minh hình học + ảnh chụp ở `1440px` Light/Night + `390px` Mobile.
- **VALIDATED:** [dashboard.tsx](web/app/dashboard.tsx), [discovery.css](web/app/discovery.css), [live-exhaustive-qa.spec.ts](web/tests/live-exhaustive-qa.spec.ts).

### L030 — Mô hình chi phí thành phần vật lý + Empirical Bayes thay thế ngoại suy tỷ lệ giá thuê (cập nhật L024)

- **DESIGN_DECISION & OBSERVED · 31/12/2026 · F04.** Ngoại suy `val / peer_rent * target_rent` (L024) tạo sai số `37,88%` MAPE (tới `150–400%` trên căn hộ 20 triệu đi xe máy do phí gửi xe máy gần như bất biến ~100–160k và điện chung cư theo biểu EVN 5 bậc thay vì tuyến tính theo tiền thuê).
- **Cách xử lý:** dùng mô hình thành phần vật lý theo phân khúc (`ROOM`/`MINI_APARTMENT`/`APARTMENT`), biểu giá EVN 5 bậc QĐ 2892/QĐ-BCT + phương tiện (`MOTORBIKE`/`CAR`/`NONE`), kết hợp Empirical Bayes Shrinkage chỉ trong cùng phân khúc → giảm MAPE từ `37,88%` xuống `5,01%` (`n=160`, $p = 1{,}54 \times 10^{-22}$).
- **VALIDATED:** [cost_model.py](backend/app/cost_model.py), [legal_tariffs.py](backend/app/legal_tariffs.py), [test_v2_domain_engines.py](backend/tests/test_v2_domain_engines.py), [benchmark_v2.py](tools/evals/benchmark_v2.py).

### L031 — Cách ly tác dụng phụ `load_dotenv()` khi import `graphiti_core`

- **OBSERVED · 31/12/2026 · Memory & Tests.** Khi `test_memory.py` import `graphiti_core`, thư viện này tự gọi `load_dotenv()` đọc `.env` gốc (`MODEL_MODE=live`, `F01_MODEL_PROVIDER=gemini`) vào `os.environ`, làm vỡ các bài test fixture chạy sau trong cùng tiến trình (`test_multi_agent_v2.py`, `test_chat_model.py`).
- **Cách xử lý:** chụp `os.environ` trước khi import `graphiti_core` trong [graphiti_memory.py](backend/app/graphiti_memory.py) và gỡ các biến bị nạp lén ngay sau dòng import.
- **VALIDATED:** `pytest tests/test_m*.py` trong `backend` (`50 passed, 3 skipped, 0 failed`).

### L032 — Đồng bộ cooldown giữa `LiveAgent` và `AIGateway`

- **OBSERVED · 31/12/2026 · AI Gateway / F01.** Sau khi nối đa khóa Gemini (`AIGateway`) vào `LiveAgent`, thao tác đặt lại `agent.gemini_retry_after = 0` không xóa `KeySlot.cooldown_until` trong gateway khiến lượt thăm dò phục hồi sau 503 tiếp tục bị chặn.
- **Cách xử lý:** chuyển `gemini_retry_after` thành `@property` đồng bộ xóa `slot.cooldown_until` khi giá trị $\le 0$.
- **VALIDATED:** [chat_model.py](backend/app/chat_model.py), `test_gemini_cooldown_skips_paid_attempts_and_recovers_on_one_provider_probe` + [test_v2_agents_and_protocols.py](backend/tests/test_v2_agents_and_protocols.py).

## 8. Mẫu thêm bài học mới

Chỉ thêm khi có quyết định đã chốt hoặc lỗi thật có bằng chứng; không ghi secret, PII hoặc raw user chat.

```markdown
### L030 — <Tên vấn đề cụ thể>

- **OBSERVED | DESIGN_DECISION | HYPOTHESIS · ngày · phạm vi.** <Tình huống và bằng chứng tái hiện.>
- **Nguyên nhân:** <đã chứng minh; nêu rõ nếu mới là giả thuyết.>
- **Cách xử lý:** <hành động cụ thể để sửa và phòng tránh.>
- **VALIDATED:** <lệnh/tệp kiểm thử và kết quả thực.>
```
