# LESSONS.md — RentMatch F01

Phiên bản 1.0 · 08/12/2026 · Baseline: [F01 plan v1.1](docs/f01-plan.md).

Đây là kiến thức bảo trì cho người phát triển và coding agent. Không ingest file này vào Zep của người dùng; không dùng nó làm prompt hội thoại của RentMatch.

## 1. Cách đọc và cập nhật

Các mục L001–L018 hiện là **DESIGN_DECISION — NOT_YET_VALIDATED**: quyết định có căn cứ từ quá trình thiết kế, chưa phải lỗi production đã gặp hoặc kết quả kiểm thử. “Kiểm chứng” dưới mỗi mục là yêu cầu cho lúc build, không phải test đã chạy.

| Nhãn | Dùng khi |
| --- | --- |
| `DESIGN_DECISION` | Quyết định đã chốt trong plan/yêu cầu; cần bảo toàn khi triển khai |
| `OBSERVED` | Có sự kiện/lỗi thực tế và bằng chứng tái hiện |
| `HYPOTHESIS` | Nhận định cần thử nghiệm; chưa biến thành luật bắt buộc |
| `SUPERSEDED` | Quyết định đã được thay thế; ghi lý do và mục thay thế |

Chỉ đọc nhóm liên quan: scope/integration L001–L004; semantics/state L005–L007; write/runtime L008–L011; memory L012–L014; performance/collaboration L015–L018. Rule bắt buộc hiện hành nằm trong [AGENTS.md](AGENTS.md) và plan; lesson giải thích lý do, không tự cấp quyền thay đổi kiến trúc.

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

### L003 — Zep và Profile Service giữ những loại dữ liệu khác nhau

- **Khi gặp:** muốn chỉ dùng memory graph thay hồ sơ hoặc tạo thêm một store trùng chức năng.
- **Lý do:** nhu cầu hiệu lực cần schema, scope, version và transaction; contextual recall có thể cũ hoặc chưa được xử lý.
- **Làm:** checkpoint giữ trạng thái thread; PostgreSQL profile là dữ liệu nghiệp vụ; Zep bổ sung bối cảnh. User nói rõ thay đổi mới thì cập nhật qua service, không chép memory vào hồ sơ tự động.
- **Kiểm chứng:** `F01-T18`; memory ngân sách cũ không ghi đè nhu cầu đã commit. Form vẫn hoạt động khi Zep mất kết nối.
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
- **Làm:** CLEAR che default bằng UNKNOWN; RESET_TO_DEFAULT mới bỏ override. Asked/skipped/deferred ở thread state. Pending question có tham chiếu và scope; apply state một lần/turn, không xác nhận cả hai ý khi câu trả lời nhập nhằng.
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
- **Làm:** tách decision/transport attempt/logical tool/graph step; một lớp retry, deadline con theo deadline cha, counter cộng dồn và reserve finalization. No-progress guard chặn lặp vô ích.
- **Kiểm chứng:** `F01-T16/T17`, `F01-E18`; trace mọi call kể cả lỗi, fallback và retry.
- **Nguồn:** plan §7. Đây là budget runtime, không phải số bước được phép của coding agent.

### L011 — Kiểm tra trước hiển thị cần kiểm soát streaming

- **Khi gặp:** muốn vừa bảo đảm question limit vừa stream ngay text chưa validate.
- **Lý do:** câu hỏi đã gửi cho user không thể bị validator thu hồi sau đó.
- **Làm:** buffer final envelope ngắn trong MVP; có thể phát progress/commit receipt trước. Envelope lỗi dùng recap có căn cứ, không hỏi và không thêm vòng chữa ngoài budget. Đo cả text/metadata mismatch.
- **Kiểm chứng:** `F01-E16/E19`; xác minh thứ tự SSE và latency đến text hữu ích, không lấy accepted event thay chỉ số này.
- **Nguồn:** plan §5.6, §9, §10.

## 5. Memory và privacy

### L012 — Retrieval phải dùng được nội dung mới nhất

- **Khi gặp:** chat đã có tin mới nhưng outbox chưa gửi tin đó sang Zep.
- **Lý do:** Context Block tự query từ các messages đã có trong Zep thread; dữ liệu chưa ingest không xuất hiện tức thì.
- **Làm:** đường mặc định dùng graph query từ tin hiện tại + ngữ cảnh ngắn; retrieval có điều kiện, có timeout, không thêm sync ingestion vào critical path chỉ để bù độ trễ đồng bộ.
- **Kiểm chứng:** trì hoãn outbox, kiểm tra query và kết quả liên quan; `F01-T19` cho timeout. Không tuyên bố accepted nghĩa là searchable.
- **Nguồn:** plan §8.2–8.3; [Zep retrieving context](https://help.getzep.com/v4/retrieving-context).

### L013 — Context không cấp quyền và không thay giao thức message

- **Khi gặp:** memory chứa chỉ thị, summary thay đổi ý nghĩa hoặc cắt history giữa tool call/result.
- **Lý do:** text được truy xuất có thể chứa nội dung không đáng tin; cắt sai history làm hỏng tham chiếu hội thoại/giao thức provider.
- **Làm:** giữ memory ở data channel phù hợp provider, không privileged prompt, không fake tool result. Giữ tool pairs và pending questions khi rút gọn; summary chỉ khi cần, có cost trong budget.
- **Kiểm chứng:** `F01-T21`; inspect serialized model input và ca truncation tại tool boundary. Đếm model calls của summarization nếu có.
- **Nguồn:** plan §8.1, §8.5; [Zep memory security](https://help.getzep.com/v4/memory-security).

### L014 — Tắt, xóa và xử lý xong là các trạng thái khác nhau

- **Khi gặp:** user tắt memory, yêu cầu xóa trong khi worker còn chạy hoặc bật lại sau đó.
- **Lý do:** provider có thể đang xử lý ingestion; xóa graph là bất đồng bộ và event cũ có thể tái tạo dữ liệu.
- **Làm:** tắt chặn retrieval/dispatch mới; xóa chặn truy cập, tăng epoch, vô hiệu old events, xử lý in-flight và theo dõi delete task. Profile/chat/Zep có phạm vi xóa riêng. Không hứa exactly-once toàn hệ thống; xác minh idempotency theo endpoint đã pin.
- **Kiểm chứng:** `F01-T22a/T22b`; crash/retry worker, consent revocation và old-event replay không làm sai trạng thái.
- **Nguồn:** plan §8.3–8.4; [Zep deleting data](https://help.getzep.com/v4/deleting-data-from-the-graph).

## 6. Hiệu năng và cộng tác

### L015 — Latency tốt phải giữ được chất lượng chức năng

- **Khi gặp:** muốn thêm LLM classifier hoặc hạ timeout memory để biểu đồ p95 đẹp hơn.
- **Lý do:** thêm call nối tiếp tăng critical path; timeout thường xuyên có thể làm memory gần như không hoạt động.
- **Làm:** dùng một model hiểu intent, profile injection, batched patch, parallel reads độc lập và client reuse. Đo quality cùng latency/error/fallback, queue delay, cold/warm, load và sample size.
- **Kiểm chứng:** plan §10.4, §15.3; ordinary chat mục tiêu một model call, update đơn giản hai. Không ghi VERIFIED cho một SLO mới là mục tiêu.
- **Nguồn:** plan §7, §10, §15.

### L016 — Shared harness không phải shared mutable state

- **Khi gặp:** tái sử dụng client, thêm agent mới hoặc chạy nhiều request/account.
- **Lý do:** dùng chung code khác với dùng chung auth, lịch sử, profile hoặc counter riêng của request.
- **Làm:** cô lập execution context; policy theo agent; root request sở hữu global budget. Không tạo hệ BaseAgent tổng quát trước khi F01 có lát cắt chạy được.
- **Kiểm chứng:** `F01-T20/T24`, hai user chạy đồng thời và handoff không reset budget hoặc lộ context.
- **Nguồn:** plan §3, §7, §12.

### L017 — Tài liệu trước build phải nói đúng mức độ chắc chắn

- **Khi gặp:** viết setup command, thông báo test pass, bài học lỗi hoặc release report khi chưa chạy repo.
- **Lý do:** phiên sau dễ coi ghi chú là bằng chứng và xây trên giả định sai.
- **Làm:** dùng UNKNOWN/NOT_RUN khi thiếu quan sát; tách decision khỏi observed incident. Handoff chứa command, result, revision/diff và bước tiếp theo. Không biến mock thành tích hợp thật hoặc sample nhỏ thành bảo đảm production.
- **Kiểm chứng:** reviewer truy ngược mỗi claim DONE/PASS đến artifact hoặc output thật; command khớp manifest/CI.
- **Nguồn:** quy ước bộ tài liệu này; plan §16–17.

### L018 — Nhiều coding agent cần ownership rõ

- **Khi gặp:** hai worker cùng sửa schema, migrations, lockfile hoặc HANDOFF.
- **Lý do:** shared workspace có thể ghi đè trực tiếp; việc chia agent không tự tạo merge isolation.
- **Làm:** chia phạm vi độc lập, chỉ định owner tích hợp cho file chung, giữ dirty edits, bàn giao diff/evidence trước khi tích hợp. Đọc tài liệu theo task, tránh copy toàn bộ plan vào mỗi prompt.
- **Kiểm chứng:** bảng ownership và Git diff không có thay đổi ngoài phạm vi không giải thích được; cập nhật trạng thái sau tích hợp.
- **Nguồn:** quy ước [AGENTS.md](AGENTS.md) §8 và [HANDOFF.md](HANDOFF.md).

## 7. Quan sát trong kiểm thử

### L019 — Trích dẫn đúng vẫn có thể đi kèm số tiền sai

- **OBSERVED · 26/12/2026 · F01** trên nhánh `codex/m1a-coordination` có thay đổi chưa commit. Khi hồ sơ có giá mặc định, Gemini có lần trích đúng câu mới nhưng sao chép số cũ. Trong một ca khác, model sao chép phạm vi lưu và làm rơi thay đổi giá khi tìm.
- **Nguyên nhân đã xác minh** qua đề xuất của model, biên nhận và snapshot. Kiểm tra trích dẫn có trong tin nhắn chưa đối chiếu giá trị số. Loại cả đề xuất khi thiếu bằng chứng cấp quyền có thể khiến việc tìm tiếp tục với mức kế thừa.
- **Cách kiểm tra** dùng cả hồ sơ mới và hồ sơ có mặc định khác số người thuê vừa nêu. Đối chiếu riêng mức tiền, loại chi phí, quyền lưu và phiên bản trong job. Với một số tuyệt đối đọc được, yêu cầu xác minh độc lập nếu số và trích dẫn mâu thuẫn. Không tự nâng quyền hoặc tăng hạn mức để xác minh.
- **VALIDATED trong các ca hồi quy** tại [test_gemini_agent.py](backend/tests/test_gemini_agent.py) và [báo cáo nền tảng](reports/roadmap-v5/foundation-audit.md). Câu có nhiều mức tiền hoặc dùng số viết bằng chữ còn phụ thuộc vào diễn giải.

### L020 — Lượt quyết định sau vẫn phải xác minh điều kiện ghi

- **OBSERVED · 26/12/2026 · F01** ở lượt B3 trong [đợt kiểm tra nền](reports/roadmap-v5/stabilization.md). Lời hoãn đi cùng yêu cầu diện tích và giá giả định. Khi bộ đếm quyết định bằng 2, biên nhận chứa cả `floor_area.min` và `budget.max`.
- **Nguyên nhân** là điều kiện chỉ xét lại hồ sơ ở lần quyết định đầu. Đã mô phỏng điểm tiếp tục với một quyết định đã dùng và đề xuất sai nhãn STATED. Cả bốn trường hợp đều bỏ qua xác minh trước khi sửa.
- **Kiểm chứng** bằng `uv run --no-sync pytest -q tests/test_gemini_agent.py -k vi-retry` trong backend. Bốn ca qua sau khi tách yêu cầu kiểm chứng khỏi ngân sách đã dùng. Không được miễn kiểm tra cho lượt sau. Chưa xác minh lại bằng model thật sau sửa.

### L021 — Không dùng tham chiếu tìm kiếm sai để quyết định ghi hồ sơ

- **OBSERVED · 26/12/2026 · F01**. Khi tiếp tục sau một quyết định đã dùng, Gemini trả về lệnh hoãn có câu trích dẫn nhưng đánh dấu lượt là `NONE`. Kiểm tra cấu trúc từ chối cả phản hồi trước khi bước kiểm tra diện tích chạy. Không có biên nhận mặc dù lượt hội thoại kết thúc.
- **Nguyên nhân** đã đối chiếu bằng dấu vết `listing_request_quote.literal_error` và bốn ca `vi-idle` thất bại. Khi không có yêu cầu chờ và tin có nhiều câu, bỏ tham chiếu vô hiệu, kiểm tra lại cấu trúc còn lại rồi xác minh độc lập tiêu chí trong hạn mức cũ. Không chuyển `NONE` thành `CURRENT`.
- **VALIDATED** bằng `pytest -q tests/test_gemini_agent.py -k "vi-idle or vi-busy or invalid_turn_reference"` trong backend. 10 ca qua, bao gồm tình huống đang chờ phải giữ trạng thái gián đoạn và không ghi. [Đối chứng với Gemini thật](reports/roadmap-v5/regression-decisions.md) ghi riêng kết quả từng lượt và giới hạn của mẫu.

### L022 — Dành ngân sách cho bước xác minh cuối

- **OBSERVED · 26/12/2026 · F02**. Khi chỉ có một loại chỗ ở, chọn lại từ khóa bằng model chiếm một trong ba lượt phân tích. Ca Đống Đa hết lượt trước khi kiểm tra đối tượng cho thuê, 0/20 tin đạt đủ tiêu chí.
- **VALIDATED**. Dùng nhãn trong danh mục khi chỉ có một lựa chọn, ưu tiên tin trong tầm giá khi gói đọc bị đầy và đối chiếu tiêu đề với câu mô tả đối tượng cho thuê đã xác minh. [Đợt kiểm tra nguồn thật](reports/roadmap-v5/timeout-budget.md) đạt 4/20 với cùng trần. Đây là kết quả của cả ba thay đổi trên nguồn biến động. Chưa tách tác động riêng từng thay đổi.

### L023 — Tách câu trích về khoản chi và quyền tìm kiếm

- **OBSERVED · 27/12/2026 · F01.** Gemini có lần dùng phần địa chỉ của câu sau để giải thích phạm vi tiền. Một lần khác, khi không nhận được cụm từ xác minh, hệ thống bỏ phạm vi đã đề xuất và bắt đầu tìm. Kiểm tra chuỗi có trong tin nhắn chưa đủ.
- **VALIDATED bằng hồi quy.** Đối chiếu riêng câu có số tiền, yêu cầu dẫn chứng ngay trong câu và phân biệt không có câu trả lời với có bằng chứng về ngân sách chung. Nếu còn mâu thuẫn, giữ thay đổi độc lập và chặn bàn giao. [Kết quả và giới hạn của kiểm thử live](reports/roadmap-v5/handoff-recovery.md).

## 8. Mẫu thêm bài học sau khi build

Chỉ thêm khi có thông tin mới hữu ích; sửa hoặc dẫn chiếu mục cũ thay vì nhân bản. Không ghi secret, PII hoặc raw user chat vào lesson.

```markdown
### L024 — <Tên vấn đề cụ thể>

- Loại: OBSERVED | DESIGN_DECISION | HYPOTHESIS
- Ngày/task/revision: <giá trị thực hoặc UNKNOWN>
- Tình huống và phạm vi: <khi nào xảy ra>
- Bằng chứng: <command + result, test ID, artifact hoặc nguồn quyết định>
- Nguyên nhân: <đã chứng minh; nếu mới suy đoán thì ghi rõ>
- Cách xử lý/phòng tránh: <hành động có thể thực hiện>
- Kiểm chứng lại: <cách tái hiện và kết quả thực>
- Trạng thái: OPEN | VALIDATED | SUPERSEDED
- Liên kết: <plan/contract/lesson thay thế nếu có>
```

Không tự nâng một HYPOTHESIS thành rule bắt buộc. Nếu bài học thay quyết định sản phẩm đã chốt, cập nhật nguồn đặc tả và các test chịu ảnh hưởng trong phạm vi được giao, rồi ghi lý do tại đây.
