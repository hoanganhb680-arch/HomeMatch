# HomeMatch · Đề xuất xử lý các lỗi còn lại trước nhóm 3

26/12/2026 · Phân tích trên nhánh `codex/m1a-coordination` với thay đổi chưa commit. Chưa thay đổi runtime. Mẫu live đến từ [đợt kiểm tra nền](foundation-audit.md) và [bằng chứng restart](foundation-restart.json). Các phép thử mới bên dưới chạy ngoại tuyến.

## 1. Ưu tiên luồng trả lời giá khi đang có yêu cầu tìm

Trong 4 đợt trực tiếp, câu trả lời giá ngắn qua 2/4, hoãn sau câu hỏi qua 4/4. Đợt đầu trượt ở ca giá nhưng không có traceback đủ chi tiết. Ở đợt cuối có một lần ghi, đề xuất WAIT_FOR_CLARIFICATION kèm một câu hỏi, 0 câu được hiện và 0 lần giao tìm. Log không ghi trường của câu hỏi. Không suy ra cả hai ca trượt cùng nguyên nhân.

**Điểm cần đính chính.** [Bộ hoàn tất](../../backend/app/chat_completion.py) ghi `pending_after=bool(pending)`. [Bộ chuyển trạng thái](../../backend/app/chat_research.py) vẫn giữ ID yêu cầu đã ngắt. Cờ này không chứng minh yêu cầu đang có quyền tự tìm. Một lần ngắt an toàn có thể khiến người thuê phải đưa lại lệnh tìm.

Phát lại `complete_turn` trên cùng hồ sơ tổng hợp đã có khu vực và giá vừa ghi. Đầu vào là quyết định giả lập để tách riêng các nhánh xử lý. Đây không phải bản ghi đầy đủ của lần gọi Gemini bị lỗi.

| Quyết định | Câu đề xuất | Câu hiện | Trạng thái | Giao tìm |
| --- | --- | --- | --- | --- |
| CONTINUE | Không | 0 | Bỏ trạng thái chờ | Dùng ID yêu cầu ban đầu |
| WAIT_FOR_CLARIFICATION | Hỏi lại mức trần vừa lưu | 0 | Xóa waiting_for, đặt interrupted=true, hướng dẫn ra lệnh lại | Không |
| WAIT_FOR_CLARIFICATION | Hỏi loại nhà | 1 | Chờ trường mới | Không |
| POSTPONE | Không | 0 | Bỏ yêu cầu | Không |

**Giải pháp đề nghị**

1. Ghi lý do chuyển trạng thái sau chính sách hiển thị, gồm trường đang chờ, trường được đề xuất, trường đã ghi theo biên nhận, lý do ẩn, cờ ngắt, phiên bản khớp hay không, kết quả giao tìm. Chỉ ghi mã trường và trạng thái. Không ghi tin nhắn thô, giá trị, khóa hoặc định danh người thuê.
2. Tách điều kiện người thuê yêu cầu khỏi câu hỏi bổ sung của trợ lý. Lưu điều kiện đã xác minh cùng ID yêu cầu, ID câu hỏi đã hiện và hai phiên bản. Hỏi thêm một tiện ích tùy chọn không được tự biến thành điều kiện mới để khởi chạy.
3. Khi có mâu thuẫn giữa đề xuất chờ và câu trả lời đã đủ cho điều kiện gốc, dùng bước xác minh có sẵn của [LiveAgent](../../backend/app/chat_model.py) trong hạn mức còn lại, trước khi ghi. Đối chiếu tin hiện tại, câu hỏi đã hiện và yêu cầu ban đầu. Chỉ cho tiếp tục khi có bằng chứng xác nhận CONTINUE, quyền gốc còn hiệu lực và không có ý hoãn, lệnh trái nhau hoặc yêu cầu mới. Sau ghi, xác nhận biên nhận hoặc NO_CHANGE hợp lệ và phiên bản snapshot trước khi giao qua A2A. Một giá trị có sẵn trong hồ sơ không tự cấp quyền.
4. Nếu không xác minh được, giữ trạng thái ngắt rõ ràng. Hiện nội dung đã lưu và hành động **Tìm với hồ sơ hiện tại** khi thích hợp. Hành động này là yêu cầu mới của người thuê, phải kiểm lại phiên bản và chống gửi trùng. Không tự chuyển mọi WAIT sang CONTINUE.

**Ca phải thêm trước khi sửa** gồm trả lời đủ nhưng model hỏi trùng, hỏi thêm tiêu chí tùy chọn, người thuê đặt hai điều kiện mà mới đáp ứng một, vừa trả lời vừa hoãn, form thay đổi giữa lượt, phản hồi trễ sau Stop, retry sau mất SSE và restart. Kiểm số job, ID gốc, snapshot, biên nhận và câu thực sự hiện.

## 2. Câu vừa chốt nhu cầu, vừa giả định, vừa hoãn

Ca này qua 1/4. Trong 3 lần trượt, quyết định đầu POSTPONE có căn cứ, HTTP 200 sau 3.725, 4.538 và 1.930 ms. Lần gọi thứ hai chưa có mã phản hồi khi hết hạn. Không ghi và không giao tìm. Với hạn 10 giây và phần dự phòng 500 ms, thời gian tối đa còn lại tương ứng khoảng 5,78, 4,96 và 7,57 giây trước khi trừ các chi phí khác. Chưa xác định máy chủ, đường truyền hay SDK chiếm bao nhiêu thời gian ở lần gọi hai.

Phát lại [GeminiReply.needs_edit_review](../../backend/app/gemini_wire.py) cho thấy câu hoãn đơn không cần kiểm tra hồ sơ lần nữa. Với ví dụ ba mệnh đề, kiểm tra hồ sơ được bật dù quyết định hoãn đã rõ, kiểm tra thời điểm tìm không được bật. [resolve_profile](../../backend/app/chat_model.py) mang cả danh mục, hồ sơ và lịch sử để phân biệt thay đổi thật với giả định.

Đo thân request trên transport mô phỏng của SDK cài theo lockfile với ca `vi-mixed-True-True` trong [test_gemini_agent.py](../../backend/tests/test_gemini_agent.py). Một mẫu cho kết quả sau.

| Request | Byte | Thinking | Trần đầu ra |
| --- | ---: | --- | ---: |
| get_preferences và GeminiReply | 39.183 | LOW | 1.400 |
| GeminiTurnPatch | 20.829 | MINIMAL | 1.400 |

Đây là kích thước gửi đi, không phải số token hay phép đo độ trễ live. Vòng hai đã dùng MINIMAL. [Tài liệu Google về thinking](https://ai.google.dev/gemini-api/docs/thinking) mô tả các mức được hỗ trợ. [Hướng dẫn structured output](https://ai.google.dev/gemini-api/docs/structured-output) khuyến nghị kiểm tra giá trị trong ứng dụng ngay cả khi cấu trúc đúng.

**Thử nghiệm đề nghị**

- Trước tiên đo thời gian còn lại khi bắt đầu từng quyết định, bước HTTP cuối cùng, kích thước gửi, thời điểm nhận header và mã lỗi. Dùng lại `model_http_trace` và lưu số liệu đã lược dữ liệu khi timeout.
- A giữ nguyên. B thay bước trích lại toàn hồ sơ bằng kiểm tra hẹp cho trường hợp có thể chứng minh đã phân loại đủ từng mệnh đề. Yêu cầu mã mệnh đề, loại ý định, trường, phạm vi và trích dẫn. Kiểm đủ các mệnh đề, kể cả câu giả định và ý hoãn. Nếu thiếu, chồng lấn hoặc có tham chiếu chưa rõ, giữ đường kiểm tra đầy đủ. Khi đã hết ngân sách, không ghi phần nghi ngờ và không khởi chạy tìm.
- Chỉ thử bỏ lần gọi hai sau khi có bằng chứng độc lập rằng các trường đã được xác minh và kết quả đối chứng không làm tăng ghi nhầm. Giữ các ca trả sai nhãn giả định thành STATED. Khi chỉ xác minh được ý hoãn, chặn việc tiếp tục tìm trước và phản hồi trung thực về các mục chưa lưu.
- Đo trên tập tiếng Việt độc lập có đảo thứ tự mệnh đề, hồ sơ mới và hồ sơ có mặc định. Chạy xen kẽ A/B trên cùng phiên bản model. So sánh tỷ lệ đúng theo biên nhận, số lần gọi, tỷ lệ timeout và p50/p95 kèm cỡ mẫu. Không tăng deadline hay lặp tới khi xanh.

## 3. Tách phục hồi công việc khỏi chất lượng nguồn

Ở lần restart cuối, 1 job được nhận 2 lần, giữ nguyên snapshot, phiên bản, giới hạn và deadline. Đã dùng 8 lượt khám phá, 20 lượt chi tiết và 3 lượt model. Có 20 tin được đánh giá, 3 tin trong báo cáo, 0 tin khớp, kết quả một phần. [Scheduler](../../backend/app/research_scheduler.py) đặt BUDGET_EXHAUSTED khi còn việc trong hàng đợi sau khi dừng. Số 0 chưa cho biết có phải do nguồn thiếu dữ liệu, tiêu chí không đạt hay tin không vào nhóm hiển thị.

- Dùng các trường audit đã có gồm `cards_seen`, `observations`, `excluded`, `missing_by_field`, `reader_outcomes`, `hard_offers`, `outside_top` và `remaining_by_source`. Lưu số liệu tổng hợp theo nguồn trong báo cáo nghiệm thu. Tách tin không đạt, thiếu bằng chứng, không xác định được địa bàn và trùng phòng. So sánh `audit.hard_offers` toàn tập với `summary.matched` trong danh sách hiển thị.
- Với địa danh trùng tên, hỏi tỉnh/thành hoặc cho chọn địa bàn trước khi tốn lượt đọc sâu. Kiểm cặp cùng địa danh có và không có tỉnh/thành. Không gán mặc định Hà Nội.
- Chạy cùng tập dữ liệu đóng băng có và không restart để kiểm tính nhất quán, sau đó mới chạy nguồn đang thay đổi. So sánh cách phân bổ hiện tại với cách ưu tiên trang có thể bổ sung chứng cứ HARD còn thiếu trong cùng hạn mức. Không xếp tin chưa rõ thành tin khớp.
- Đường normalized dùng bộ đọc cục bộ và tắt `model.ask` của bộ đọc từ xa tại khởi tạo. Hai bài Gemini với tin tổng hợp không chứng minh độ phủ của đường này. Cần kiểm riêng nguồn và phiên bản bộ đọc đã chạy.

## 4. Đúng 10 bài backend live còn thiếu của đợt trước

Đã kiểm kê lại bằng `uv run --no-sync pytest --collect-only -q tests ../tests/agent_evals -m live` từ backend. Có 14/1.582 bài được chọn. Đợt trước đã gọi 3 bài Gemini agent và 1 bài Graphiti. Mỗi bài dưới đây có thể chứa nhiều trường hợp, không đồng nghĩa 10 API call.

| Ưu tiên | Bộ kiểm tra | Số bài | Điều kiện |
| --- | --- | ---: | --- |
| 1 | [Bàn giao giá](../../backend/tests/test_budget_live.py) | 1 | F01_LIVE_COST, PostgreSQL riêng, tối đa 4 HTTP |
| 1 | [Ghi một lần](../../backend/tests/test_single_write_audit.py) | 1 | LIVE_SINGLE_WRITE, cố định contract, SHA-256 và F01_CASE_REQUEST_CAP trước chạy. Đo thêm cost_scope và housing riêng |
| 2 | [Nhiều phạm vi và câu hỏi tiếp](../../backend/tests/test_mixed_holdout.py) | 2 | LIVE_MIXED_HOLDOUT và LIVE_MIXED_FOLLOWUP, trần 3 và 1 |
| 2 | [Biểu diễn nhu cầu và kiểm tra điều kiện](../../backend/tests/test_mixed_holdout.py) | 4 | LIVE_REPRESENTATION_HOLDOUT và LIVE_RESIDUAL_REVIEW, 2 tập mỗi nhóm, trần 4, 4, 1, 1 |
| 3 | [Bộ đọc và lập kế hoạch](../../backend/tests/test_verified_live.py) | 2 | F02_SYNTHETIC_LIVE, chỉ dùng dữ liệu tổng hợp |

**Điều kiện đề nghị trước khi sang nhóm 3.** Mọi ca có ý hoãn, không có quyền hoặc phiên bản sai tạo 0 job ngoài ý muốn. Mỗi yêu cầu hợp lệ tạo đúng 1 job bám snapshot. Không có ghi giá giả định hay đổi mặc định ngoài ý muốn. Báo cáo đủ 14 bài live, nêu riêng lỗi nhà cung cấp và lỗi nghiệp vụ. Dùng một tập độc lập có số lượt lặp chốt trước để đánh giá ổn định, không dùng một lượt qua thay cho cả chuỗi.

## Kiểm chứng phiên phân tích

- Chạy `uv run --no-sync pytest -q --tb=short tests/test_search_contract.py tests/test_evidence_engine.py tests/test_gemini_agent.py -m "not live" -k "defer or pending_amount or suppressed_followup or unrelated_followup or ambiguous_locality or inconclusive_review"` từ backend. Exit 0, 75 qua, 260 không chọn, 33,63 giây.
- Bài đo SDK lặp lại một ca trong tập trên, exit 0. Hai phép phát lại hàm chính sách chạy ngoại tuyến. Không gọi Gemini, nguồn tin hoặc sửa dữ liệu thật trong phiên phân tích này.
