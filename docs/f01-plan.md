# RentMatch — Kế hoạch triển khai F01

## Khai thác và quản lý nhu cầu thuê nhà bằng AI Agent

| Thuộc tính | Giá trị |
| --- | --- |
| Mã feature | `F01 — Preference Elicitation & Management` |
| Phiên bản tài liệu | `1.1` |
| Ngày đối chiếu tài liệu | 08/12/2026 |
| Phạm vi | Một feature hoàn chỉnh trong hệ thống multi-agent RentMatch |
| Trạng thái | Kế hoạch triển khai; chưa phải mã nguồn đã chạy hoặc kết quả benchmark |
| Kiến trúc | Conversational Agent, hai MCP tool, shared harness tối thiểu, policy riêng |

> Mục tiêu: người dùng trò chuyện tự nhiên; hệ thống hiểu và ghi nhận nhu cầu có căn cứ, cập nhật hồ sơ ngay, nhớ ngữ cảnh khi được phép và bàn giao hồ sơ cho module tiếp theo. Agent không bắt người dùng hoàn thành một form phỏng vấn.

Các quyết định, giới hạn và SLO trong tài liệu là đề xuất cho RentMatch. Các tài liệu tham khảo giải thích khả năng của framework và dịch vụ, không xác nhận rằng RentMatch đã đạt những chỉ số này.

**Thay đổi v1.1:** bổ sung Adaptive Preference Elicitation, semantic intent, state dừng/mở lại, field activation, response envelope, test và ngân sách latency liên quan. Giữ nguyên phạm vi F01, hai MCP tool và kiến trúc memory.

## 1. Quyết định kiến trúc đã chốt

| Hạng mục | Quyết định |
| --- | --- |
| Agent trong F01 | Một `PreferenceAgent`, hỗ trợ hội thoại và tool calling linh hoạt |
| Nền tảng | LangChain `create_agent()` trên LangGraph |
| Harness | Code dùng chung; execution state riêng theo request; policy riêng của F01 |
| Điều phối multi-agent | Nhận task từ coordinator và trả kết quả có cấu trúc; chưa xây Supervisor LLM |
| MCP tools | `get_preferences`, `update_preferences` |
| Short-term memory | LangGraph PostgreSQL Checkpointer |
| Long-term memory | Zep qua `MemoryProvider` adapter |
| Hồ sơ nghiệp vụ | PostgreSQL JSONB, có phiên bản và lịch sử thay đổi |
| Frontend | Chat, bảng hồ sơ, cài đặt memory; REST + SSE |
| Thực thi nền | PostgreSQL outbox và một worker |
| Mô hình triển khai | Modular monolith; API và MCP cùng codebase, có thể cùng process |
| Cách xây | Hoàn thiện từng lát cắt chạy được, đo latency từ sớm |

`create_agent()` cung cấp vòng lặp model–tool và các điểm mở rộng bằng middleware; đây là nền phù hợp để giữ hội thoại linh hoạt. MCP chuẩn hóa giao diện công cụ. Đổi nhà cung cấp model vẫn cần adapter và kiểm thử lại khả năng dùng schema, tool calling và streaming. [R1][R3][R4]

## 2. Phạm vi và tiêu chí thành công

### 2.1. Phải hoàn thành trong F01

- [ ] Hiểu nhu cầu thuê nhà bằng tiếng Việt, kể cả một tin nhắn có nhiều tiêu chí.
- [ ] Trả lời câu hỏi chen ngang; không coi mọi câu nói là yêu cầu cập nhật.
- [ ] Phân biệt điều kiện bắt buộc, sở thích linh hoạt và chưa xác định.
- [ ] Thêm, sửa, bỏ hoặc đánh dấu không quan tâm một tiêu chí.
- [ ] Hỏi bổ sung theo ngữ cảnh và dừng hỏi đúng lúc.
- [ ] Hiển thị hồ sơ đã commit trên giao diện.
- [ ] Tiếp tục hội thoại theo thread; dùng Zep để nhớ bối cảnh xuyên phiên khi được phép.
- [ ] Cho phép bật/tắt memory, xóa memory dài hạn và chỉnh hồ sơ bằng form.
- [ ] Có giới hạn loop, timeout, chống ghi lặp, xử lý cập nhật đồng thời.
- [ ] Xuất snapshot/version và unresolved notes cho coordinator.
- [ ] Có bộ kiểm thử hội thoại, lỗi tích hợp và báo cáo latency.

### 2.2. Ranh giới với module khác

| Nghiệp vụ | Chủ sở hữu |
| --- | --- |
| Hiểu, làm rõ, lưu nhu cầu | F01 |
| Chuẩn hóa địa điểm bằng geocoding | Location Service ở giai đoạn tích hợp |
| Tìm nhà, tìm sơ bộ, đếm nguồn cung | Search Module |
| Tính tuyến đường, chi phí, xếp hạng | Các module phân tích và recommendation |
| Đề xuất nới điều kiện do ít kết quả | Search/Optimization; F01 hỗ trợ hỏi lại |
| Liên hệ chủ nhà, đặt lịch, giao dịch | Module tương tác thuê nhà |

Trong F01, `location` có thể giữ mô tả địa điểm và cờ chưa phân giải. Agent không tự tạo tọa độ hoặc tuyên bố đã tìm được phòng.

### 2.3. Preference Learning trong bản đầu

Ghi nhận **ưu tiên người dùng nói rõ**, ví dụ “gần trường quan trọng hơn diện tích”, cùng feedback event có căn cứ. Cho phép người dùng chỉnh trọng số trên form nếu muốn.

Học trọng số từ click, lượt lưu nhà, so sánh cặp và tự thích nghi theo hành vi là phần mở rộng sau khi có dữ liệu từ Search/Recommendation. Không suy ra các trọng số chính xác như 40%/30% từ một câu nói mơ hồ. Không dùng phản hồi hành vi để nới điều kiện HARD.

### 2.4. Giả định triển khai

- Ứng dụng có hoặc sẽ có authentication cơ bản; mọi API/MCP operation đều biết account đã xác thực.
- Một đợt tìm nhà có `search_id` riêng; nó có thể kéo dài qua nhiều thread hội thoại.
- Nếu các module khác chưa tồn tại, dùng fixture và coordinator stub để kiểm thử contract.
- Bản đầu chạy một backend instance; vẫn dùng optimistic locking cho cạnh tranh giữa chat và form. Trước khi scale nhiều instance, thay lock trong RAM bằng cơ chế điều phối dùng chung.

## 3. Kiến trúc và trách nhiệm

```mermaid
flowchart TD
    UI["Chat và Preference Editor"] --> API["FastAPI"]
    API --> RUN["Agent Runner và shared harness"]
    RUN --> AG["Preference Agent và policy F01"]
    RUN --> CTX["Context Builder"]
    CTX --> CP["LangGraph Checkpointer"]
    CTX --> ZEP["Zep MemoryProvider"]
    AG --> MCP["MCP: get và update preferences"]
    MCP --> SVC["Preference Service"]
    API --> SVC
    SVC --> DB["PostgreSQL"]
    DB --> WORK["Outbox worker"]
    WORK --> ZEP
    RUN --> COORD["Coordinator contract"]
```

Sơ đồ mô tả quan hệ logic; không yêu cầu tạo một service triển khai riêng cho mỗi ô.

### 3.1. Harness dùng chung và policy riêng

| Lớp | Xây trong F01 | Chưa cần xây |
| --- | --- | --- |
| Shared harness | Request context, deadline, counters, tool wrapper, cancellation, tracing | Framework Agent tổng quát hoặc hệ plugin tự phát hiện |
| Policy F01 | Allowlist field, quy tắc khai thác, stop conditions, quyền cập nhật | Search policy, ranking policy |
| Coordinator | `run_id`, global deadline/budget, typed result, nhận yêu cầu handoff | Supervisor LLM, cây delegation động |

Shared code không đồng nghĩa với shared mutable state. Không dùng chung lịch sử hội thoại, profile snapshot hay header xác thực giữa tài khoản. Khi F01 được gọi nhiều lần trong một root request, coordinator giữ bộ đếm cộng dồn để handoff không reset budget.

### 3.2. Luật phụ thuộc

REST API và MCP tools cùng gọi `PreferenceService`. Service chứa validation, ownership, versioning và transaction; không phụ thuộc model, LangChain hoặc Zep. `MemoryProvider` và `ModelAdapter` cô lập SDK của nhà cung cấp.

LangChain nhấn mạnh context riêng cho từng thành phần trong hệ thống multi-agent. F01 chỉ bàn giao dữ liệu cần thiết, không gửi toàn bộ chat hoặc Zep context cho mọi Agent. [R5]

## 4. Schema hồ sơ nhu cầu

### 4.1. Mười hai nhóm tiêu chí

| Nhóm | Trường con tiêu biểu | Khi khai thác |
| --- | --- | --- |
| `property_type` | Loại nhà hoặc danh sách loại chấp nhận | Sớm; có thể linh hoạt |
| `budget` | `target`, `max`, `cost_scope`, currency | Sớm; làm rõ tiền thuê hay tổng chi phí khi cần |
| `location` | Khu vực, tên địa điểm cần ở gần, trạng thái phân giải | Sớm |
| `occupant_count` | Số người ở | Khi đề cập ở cùng người khác |
| `move_in_date` | Ngày/khoảng ngày và độ linh hoạt | Khi sắp chuyển nhà hoặc có hạn chót |
| `commute` | Phương tiện, thời gian mong muốn/tối đa | Khi nói về đi học, đi làm |
| `floor_area` | Diện tích mong muốn/tối thiểu | Khi đề cập rộng, chật, không gian sử dụng |
| `furnishing_level` | Không nội thất, cơ bản, đầy đủ, linh hoạt | Khi nói về đồ đạc/chuyển vào ở ngay |
| `amenities` | Danh mục tiện nghi và mức cần thiết từng mục | Theo nhu cầu sinh hoạt |
| `living_rules` | Chung chủ, giờ giấc, thú cưng, nấu ăn | Khi có ngữ cảnh liên quan |
| `lease_duration` | Khoảng thời hạn thuê | Khi thuê ngắn hạn, thực tập, công tác |
| `priorities` | Thứ tự ưu tiên; trọng số đã xác định nếu có | Từ phát biểu, chỉnh form hoặc feedback |

`priorities` bao gồm phần `priority_weights` trong các trao đổi trước; tên nhóm được mở rộng để lưu thứ tự ưu tiên mà không bắt người dùng đưa phần trăm.

Tiền dùng integer VNĐ; diện tích dùng m²; thời gian dùng phút. Ngày tương đối được xử lý theo timezone người dùng; vẫn giữ câu gốc và độ chính xác. “Đầu tháng sau” không tự biến thành một ngày chắc chắn nếu người dùng chưa nói rõ.

### 4.2. Các trục dữ liệu phải độc lập

| Thuộc tính | Giá trị/ý nghĩa |
| --- | --- |
| `state` | `KNOWN`, `UNKNOWN`, `INDIFFERENT` |
| `strength` | `HARD`, `SOFT`, hoặc chưa xác định |
| `basis` | `EXPLICIT`, `INFERRED`; suy luận chưa được tự biến thành điều kiện chính thức |
| `source` | `USER_MESSAGE`, `FORM_EDIT`, `LEARNING`; backend ghi nhận |
| `scope` | `CURRENT_SEARCH`, `PERSISTENT` |
| `evidence_ref` | Tin nhắn/form event làm căn cứ; do runtime/server liên kết |
| `updated_at` | Thời gian server |

`asked`, `skipped`, `deferred` thuộc trạng thái khai thác trong thread, không gộp vào enum giá trị sở thích. “Đã xác nhận không quan tâm” là một trạng thái hợp lệ.

Ví dụ một phần hồ sơ đã commit:

```json
{
  "schema_version": 1,
  "scope": "CURRENT_SEARCH",
  "version": 8,
  "items": {
    "budget.target": {
      "state": "KNOWN",
      "value": 3000000,
      "unit": "VND/month",
      "strength": "SOFT",
      "basis": "EXPLICIT",
      "source": "USER_MESSAGE",
      "evidence_ref": "msg_42"
    },
    "budget.cost_scope": {
      "state": "UNKNOWN",
      "value": null,
      "strength": null
    }
  }
}
```

Pydantic định nghĩa kiểu cho từng field. Không dùng `dict[str, Any]` không giới hạn làm hợp đồng nghiệp vụ. Có thể dùng operation union theo loại dữ liệu; adapter chuyển schema sang tập tính năng model hỗ trợ và server luôn kiểm tra lại.

### 4.3. Scope và kế thừa

Hồ sơ hiệu lực được ghép theo từng field: override `CURRENT_SEARCH` trước, sau đó mới đến mặc định `PERSISTENT`. Zep không tham gia như một lớp tự động ghi đè.

- Mỗi scope có version riêng.
- Snapshot hiệu lực chứa cả `persistent_version` và `current_search_version`.
- Yêu cầu hiện tại mặc định sửa `CURRENT_SEARCH`.
- Chỉ sửa `PERSISTENT` khi người dùng yêu cầu lưu cho những lần sau hoặc có chính sách đã được họ chọn rõ ràng.
- Bật Zep memory không tự cho phép biến mọi nhu cầu tạm thời thành mặc định dài hạn.

### 4.4. Ý nghĩa các operation

| Operation | Ý nghĩa |
| --- | --- |
| `SET` | Gán một giá trị đã chuẩn hóa tại scope đích |
| `CLEAR` | Đưa tiêu chí về UNKNOWN và che giá trị kế thừa nếu có |
| `MARK_INDIFFERENT` | Người dùng xác nhận không dùng tiêu chí này |
| `RESET_TO_DEFAULT` | Xóa override của đợt tìm nhà, dùng lại mặc định dài hạn |

Nhờ phân biệt các phép trên, “bỏ trần giá lần này” không vô tình làm trần giá cũ xuất hiện lại. Thao tác xóa dữ liệu cá nhân khỏi mọi kho là API privacy riêng, không phải `CLEAR`.

### 4.5. Điều kiện kết hợp và dữ liệu chưa hỗ trợ

Với “chung chủ cũng được nếu giờ giấc tự do”, giữ quan hệ điều kiện trong `unresolved_notes` nếu schema chưa biểu diễn chính xác. Hỏi làm rõ khi cần; không tự tách thành hai bộ lọc làm đổi nghĩa. Mỗi ghi chú có câu gốc, evidence, trạng thái xử lý và được chuyển sang module sau như thông tin chưa được đảm bảo.

## 5. Adaptive Preference Elicitation — Policy hội thoại và khai thác

### 5.1. Mục tiêu và cơ chế nhận biết ý định

Agent bắt đầu tiếp nhận nhu cầu ngay từ tin nhắn đầu tiên; không cần bật chế độ phỏng vấn hay đi qua workflow cố định. **Passive extraction** luôn khả dụng kể cả khi chủ động hỏi đã dừng. **Active elicitation** chỉ xảy ra khi có ích và được policy cho phép.

Sử dụng Semantic Intent Recognition + Schema-guided Extraction + Dialogue State Tracking trong chính model call của Preference Agent. Không thêm classifier, extraction agent hay MCP tool. Nghiên cứu SGD dùng mô tả intent/slot để hỗ trợ hiểu ngôn ngữ và theo dõi trạng thái; ví dụ hội thoại có nhãn cũng hữu ích để làm rõ ý nghĩa schema. [R13][R14]

| Dialogue act (có thể đồng thời) | Xử lý |
| --- | --- |
| INFORM / REVISE / REMOVE | Trích xuất phần nhu cầu thực tế, rõ nghĩa; patch một lần qua MCP |
| CONFIRM | Chỉ cập nhật đúng nội dung được xác nhận, dựa vào câu hỏi đang chờ |
| REQUEST_INFO / HYPOTHETICAL | Trả lời, không ghi giả định thành nhu cầu |
| CONTEXT_SIGNAL | Gợi ý tiêu chí liên quan; chưa phải yêu cầu chính thức |
| SKIP / STOP | Điều chỉnh dialogue state; không tự xóa profile |
| OTHER / TOPIC_CHANGE | Giao tiếp bình thường, không ép hỏi về thuê nhà |

| Tin nhắn | Kết quả |
| --- | --- |
| “Tầm 3 triệu” | SET budget.target, SOFT; chưa có max/cost scope |
| “Không quá 3,5 triệu” | SET budget.max, HARD; scope chi phí vẫn cần làm rõ nếu ảnh hưởng |
| “Nếu tăng lên 4 triệu thì sao?” | Không update; trả lời giả định hoặc đề nghị chuyển module |
| “Bạn tôi thuê 4 triệu” | Không đổi ngân sách của người dùng |
| “Trước đây tôi thuê 4 triệu” | Bối cảnh lịch sử, không tự áp dụng cho hiện tại |
| “Tăng thêm 500 nghìn” | Cần field và giá trị gốc rõ; không cộng lại trên base mới khi conflict |
| “Tôi muốn dưới 4 triệu, studio là gì?” | Update ngân sách và trả lời câu hỏi; không suy ra loại nhà |
| “Tôi có mèo” | Tín hiệu ngữ cảnh; chưa tự tạo yêu cầu HARD |
| “Nhà phải cho tôi nuôi mèo” | Update trực tiếp, không hỏi xác nhận thừa |
| “Thôi đừng hỏi nữa” | Dừng chủ động hỏi, vẫn nhận nhu cầu mới |

Không dựa vào keyword matching. LLM xem chủ thể (ai), thời điểm (hiện tại/lịch sử), tính giả định, phủ định, phạm vi và mục đích câu nói. Trích xuất chỉ phần thay đổi (incremental patch), không tái sinh toàn bộ profile. `update_preferences` description phải nêu rõ điều kiện gọi/không gọi này. Backend validate schema, evidence, quyền, scope và version; không có validator cú pháp nào chứng minh được ngữ nghĩa luôn đúng.

### 5.2. Field definitions và nguồn chính sách duy nhất

`modules/preferences/field_policies.py` cung cấp một catalog tĩnh, kiểm thử được, dùng chung với Pydantic field keys. Mỗi field có description, positive/negative examples, priority, impact, semantic activation contexts và allow_skip. Không tạo registry động hay lặp danh mục trong nhiều prompt. Sinh phần hướng dẫn rút gọn từ catalog; cache theo schema/policy version. Ví dụ (minh họa; key cụ thể phải khớp schema cuối):

```yaml
budget.target:
  description: Mức giá mong muốn, không đồng nghĩa trần tuyệt đối
  priority: CORE
  impact: HIGH
  examples: ["tầm 3 triệu", "khoảng 4 triệu"]
  negative_examples: ["tối đa 3 triệu", "bạn tôi thuê 3 triệu"]
  default_strength: SOFT
  allow_skip: true
living_rules.pets:
  description: Điều kiện cho phép loại thú cưng cần mang đến nhà mới
  priority: CONTEXTUAL
  impact: HIGH
  activation_context: ["nuôi thú cưng", "dự định mang thú cưng", "hạn chế nuôi thú cưng"]
  allow_skip: true
```

`activation_context` là mô tả ngữ nghĩa cho LLM, không phải regex hay classifier phụ. CORE/CONTEXTUAL/OPTIONAL/LEARNED là ưu tiên khai thác, độc lập với HARD/SOFT của sở thích cụ thể.

### 5.3. Khi nào đủ thông tin và khi nào dừng?

Phân biệt ba kết quả độc lập:

| Trạng thái | Ý nghĩa |
| --- | --- |
| `core_resolved` | Vị trí, ngân sách, loại nhà đã được xử lý: có giá trị, linh hoạt, hoặc người dùng chủ động chưa biết/bỏ qua |
| `elicitation_mode` | ACTIVE (được chủ động hỏi), SUFFICIENT (đủ cho mục tiêu khai thác hiện tại), PAUSED (tạm ngừng hỏi) |
| `search_ready` | Do Search Module xác định dựa trên tác vụ; không suy ra từ core_resolved hoặc mode |

Không đặt ngưỡng 12/12 hoặc 80%. CORE đủ không có nghĩa tất cả sở thích đã biết. UNKNOWN do người dùng chưa được hỏi khác UNKNOWN đã được trả lời “chưa biết”; trường hợp sau dùng dialogue state để đánh dấu đã xử lý, không biến thành dữ liệu lọc.

Thứ tự quyết định dừng: yêu cầu dừng/chuyển bước của người dùng > đổi chủ đề > hết question budget > không còn câu hỏi có giá trị. Khi CORE đã xử lý, vẫn có thể hỏi một tiêu chí quan trọng đang được kích hoạt hoặc một câu khám phá mở nếu người dùng còn muốn tư vấn; sau đó chuyển SUFFICIENT. Không hỏi thêm chỉ để làm đầy profile.

| Stop reason | Mode |
| --- | --- |
| USER_REQUESTED_STOP / HANDOFF_REQUESTED | PAUSED |
| TOPIC_CHANGED / QUESTION_BUDGET_EXHAUSTED | PAUSED |
| USER_SKIPPED_REMAINING | PAUSED |
| CORE_SUFFICIENT / NO_RELEVANT_FIELDS | SUFFICIENT (chỉ dùng CORE_SUFFICIENT khi core_resolved) |

PAUSED và SUFFICIENT đều tiếp nhận patch mới. SUFFICIENT có thể mở lại chủ động hỏi khi người dùng mở chủ đề thuê nhà hoặc có tín hiệu mới quan trọng và không có lệnh dừng còn hiệu lực. USER_REQUESTED_STOP chỉ mở lại khi người dùng rõ ràng muốn tiếp tục khai thác hoặc bắt đầu đợt mới; một nhu cầu tự bổ sung không mặc nhiên hủy lệnh dừng. TOPIC_CHANGED có thể mở lại khi người dùng quay về nhu cầu; hết budget chỉ mở lại khi có yêu cầu tiếp tục rõ ràng hoặc đợt khai thác mới. Không reset counter mỗi lần tool chạy hoặc mỗi lần handoff.

### 5.4. Khai thác tiêu chí không bắt buộc

Kết hợp passive extraction, contextual activation (tín hiệu sinh hoạt) và một câu open-ended discovery. Usage-related questions là hướng nghiên cứu phù hợp khi người dùng chưa biết cách diễn đạt thuộc tính họ cần. [R15] Bài toán chọn chuỗi câu hỏi và tối ưu giá trị thông tin cũng được nghiên cứu [R16][R17]; MVP chỉ dùng heuristic, không tuyên bố tính Information Gain hay Expected Value of Information chính xác vì chưa có dữ liệu ứng viên/mô hình utility.

| Nhóm | Điều kiện kích hoạt hoặc chiến lược |
| --- | --- |
| property_type | CORE; hỏi nếu loại hình còn chưa rõ và ảnh hưởng nhu cầu |
| budget | CORE; làm rõ target/max/cost_scope theo tình huống |
| location | CORE; khu vực hoặc anchor, không tự sinh tọa độ |
| occupant_count | Thuê cùng bạn/gia đình, ở ghép |
| move_in_date | Sắp hết hợp đồng, nhập học, chuyển nhà |
| commute | Đi học/đi làm thường xuyên, quan tâm thời gian di chuyển |
| floor_area | Muốn rộng, nhiều người ở, cần không gian sử dụng; không tự sinh số m² |
| furnishing_level | Có/không có đồ, muốn chuyển vào ngay |
| amenities | Nấu ăn, gửi xe, làm việc tại nhà, cần thông thoáng; chỉ map vào key có trong catalog |
| living_rules | Thú cưng, về muộn, nấu ăn, chung chủ |
| lease_duration | Thực tập, công tác, thuê ngắn hạn/dài hạn |
| priorities | Đánh đổi được nói rõ; không ép người dùng cho phần trăm |

Ví dụ: “Tôi thường làm việc ở nhà” có thể kích hoạt Internet hoặc không gian làm việc; không tự suy ra phòng tối thiểu 25 m². Nếu tiêu chí như độ yên tĩnh chưa có trong schema/có dữ liệu downstream, lưu `unresolved_notes` theo mục 4.5, không tạo field tùy ý. “Tôi có mèo” có thể hỏi “Bạn có định mang mèo đến nhà mới không?”; sau đó mới làm rõ mức bắt buộc nếu cần. Nếu người dùng đã nói “nhà phải cho nuôi mèo” thì ghi trực tiếp.

Khi thiếu tín hiệu, sau CORE và nếu người dùng vẫn muốn tư vấn, hỏi khám phá mở tối đa một lần mỗi đợt: “Ngoài giá và vị trí, bạn có điều kiện sinh hoạt nào đặc biệt cần lưu ý không, chẳng hạn thú cưng, chỗ để xe hay giờ giấc ra vào?”. Nếu không có gì thêm thì dừng. Không thể bảo đảm phát hiện một sở thích người dùng chưa từng đề cập.

Thứ tự ưu tiên mặc định: mâu thuẫn có tác động lớn → điều kiện loại trừ tiềm năng có căn cứ → CORE chưa xử lý → optional có tín hiệu trực tiếp → discovery mở → không hỏi. Không cần LLM router riêng. Người dùng muốn tìm ngay/dừng thì bỏ qua câu hỏi tùy chọn; bàn giao unresolved fields cho coordinator.

### 5.5. Dialogue State Tracking và question budget

State nằm trong checkpoint theo thread và đợt khai thác; không nhân bản hồ sơ chính thức. Mỗi lần đổi search context phải reset hoặc chuyển state một cách có chủ đích.

```python
# Pseudocode; dùng TypedDict/Pydantic phù hợp runtime đã pin.
class ElicitationState(TypedDict):
    mode: Literal['ACTIVE', 'SUFFICIENT', 'PAUSED']
    episode_id: str
    asked_fields: list[str]
    skipped_fields: list[str]
    deferred_fields: list[str]
    pending_questions: list[dict]
    consecutive_question_turns: int
    open_discovery_asked: bool
    stop_reason: str | None
    last_applied_turn_id: str | None
```

`pending_questions` lưu question ID, message ID, field key, question kind, proposed value (nếu có) và scope; danh sách tối đa hai mục. Câu “có”, “không”, “đúng rồi” chỉ xác nhận nội dung có tham chiếu rõ. Nếu hỏi hai ý rồi nhận một từ “có” nhập nhằng, không mặc định xác nhận cả hai. Câu trả lời cho question cũ sau đổi chủ đề/episode cần kiểm tra tham chiếu, không áp dụng nhầm. CORE missing và `core_resolved` tính lại từ profile hiệu lực + dialogue state; không lưu bản sao dễ lỗi thời.

- Một câu hỏi mặc định, tối đa hai ý hỏi nghiệp vụ một turn; discovery mở tính một câu.
- Tối đa ba lượt chủ động hỏi liên tiếp. Tính counter một lần theo user turn đã hoàn tất, không theo LLM call. Một câu trả lời không hỏi có thể kết thúc chuỗi, nhưng không tự xóa stop reason do người dùng yêu cầu dừng.
- Không hỏi lại KNOWN/INDIFFERENT, SKIPPED hoặc DEFERRED trong đợt hiện tại nếu không có yêu cầu làm rõ/thay đổi mới. UNKNOWN chưa được hỏi không đồng nghĩa đã bỏ qua.
- Không reset budget để lách giới hạn bằng recap, retry hoặc chuyển agent.

Backend tạo allowlist field chưa xử lý và giới hạn hỏi; LLM chọn câu phù hợp với ngữ cảnh trong cùng model call. Nếu pause không cho hỏi, allowlist rỗng nhưng tool update vẫn có thể dùng. Pseudocode:

```python
def eligible_fields(profile, state, policies, allow_questions):
    if not allow_questions or state['consecutive_question_turns'] >= 3:
        return []
    excluded = set(state['skipped_fields']) | set(state['deferred_fields'])
    return [p.key for p in policies
            if p.key not in excluded and not is_resolved(profile, p.key)
            and p.priority != 'LEARNED']
```

Đây là tập được phép hỏi, không phải danh sách bắt buộc hỏi; việc đánh giá semantic relevance nằm ở LLM. Trường hợp sửa/làm rõ giá trị đã biết phải có evidence mới và policy cho phép. Discovery là question kind riêng, không phải field giả trong profile.

### 5.6. Response envelope và kiểm soát câu hỏi

Final response dùng metadata nhỏ trong chính lượt model trả lời; có thể kết hợp nhiều dialogue acts. Ví dụ:

```json
{
  "reply_text": "Bạn có định mang mèo đến nhà mới không?",
  "dialogue_actions": ["CONTEXT_SIGNAL", "CLARIFY"],
  "question_fields": ["living_rules.pets"],
  "questions": [
    {"kind": "CLARIFY", "field": "living_rules.pets", "proposed_value": null}
  ],
  "elicitation_update": {
    "action": "CONTINUE",
    "skipped_fields": [],
    "deferred_fields": [],
    "stop_reason": null
  },
  "handoff_requested": false
}
```

`elicitation_update.action` hỗ trợ UNCHANGED, CONTINUE, SUFFICIENT, PAUSE, STOP. Runtime kiểm tra enum, allowlist, số questions, stop reason, state transition và tính nhất quán giữa `question_fields` với `questions`. Với discovery, kind=DISCOVERY và field=null; không truyền field giả cho MCP. Backend tự gắn question/message ID và turn ID. Apply state một lần mỗi turn đã hoàn tất; không biến metadata thành profile update. Không tin action của model để bỏ qua stop policy.

Nếu muốn enforce question budget trước khi người dùng thấy câu hỏi, phải validate envelope trước khi phát nội dung hỏi; với MVP buffer final reply ngắn rồi phát `reply_text` sau validation (có thể stream event tiến độ/receipt trước). Không tuyên bố vừa stream text chưa kiểm tra vừa bảo đảm hard limit câu hỏi. Nếu provider có streaming cấu trúc đáng tin, chỉ stream phần không chứa câu hỏi đã được xác thực; benchmark riêng trước khi bật. Nếu envelope sai, dùng deterministic recap hoặc receipt không có câu hỏi, pause và log lỗi; không thêm model call ngoài budget. Metadata không bảo đảm nội dung text đúng hoàn toàn; test cả text và state để phát hiện câu hỏi không được khai báo.

LangChain có ProviderStrategy/ToolStrategy; model dùng tool phải hỗ trợ đồng thời tool calling và structured output [R18]. Pin provider/version, kiểm tra chiến lược thực tế (kể cả fallback tự động), không coi completion tool hoặc schema retry là miễn phí. Chỉ bật cấu hình đã đạt smoke test với 1 model call cho chat thường, 2 cho update đơn giản; nếu không đạt, cân nhắc provider khác hoặc giảm phạm vi streaming, không âm thầm thêm classifier.

### 5.7. Xác nhận và sửa sai

Yêu cầu trực tiếp, rõ nghĩa cập nhật ngay. Không yêu cầu xác nhận lại mọi trường. Tín hiệu sinh hoạt hoặc suy luận chưa được xác nhận không tự trở thành HARD, và không tự áp dụng thay đổi dài hạn. Trường nhập nhằng để lại trong draft/ghi chú; gom các phần đã rõ vào batch hợp lệ. Khi người dùng xác nhận một câu hỏi đang chờ, kiểm tra đúng question và scope; nếu không rõ, hỏi làm rõ khi policy cho phép.

Nếu policy server chặn thay đổi, Agent phải tôn trọng kết quả; không dùng cờ `confirmed=true` do model sinh. Evidence và validation không bảo đảm hiểu đúng ngữ nghĩa, vì vậy UI cần hiện diff và cho sửa/khôi phục.

### 5.8. Thứ tự triển khai policy trong runtime

1. Nạp profile hiệu lực, thread state, catalog rút gọn và memory cần thiết; tính field eligibility và budget bằng Python.
2. Model chính hiểu tất cả dialogue acts, trích xuất patch có căn cứ hoặc trả lời trực tiếp. Nếu cần tool, thực hiện trong loop có giới hạn.
3. Sau commit, refresh snapshot theo receipt trước lần gọi model tiếp theo; tính lại eligibility từ profile mới, tránh hỏi lại field vừa cập nhật.
4. Validate final envelope, áp dụng dialogue state, phát response; nếu lỗi dùng fallback có căn cứ. Enqueue memory được phép ngoài đường phản hồi.

Không thêm MCP tool, LLM classifier hay Agent. Phần policy đặc thù đặt ở `agents/preference/elicitation.py`, schema response ở `response_schema.py`, dùng lại deadline/loop guard của shared harness. Đánh giá semantic extraction, question relevance, stop/resume và latency qua test ở mục 15.


## 6. Hợp đồng hai MCP tool

Tool có `description`, `inputSchema`, `outputSchema`. Kết quả nghiệp vụ trả ở `structuredContent`; adapter tuân thủ `content` và `isError` của MCP. JSON đúng schema không có nghĩa là đúng ý người dùng. [R3]

### 6.1. `get_preferences`

| Thuộc tính | Thiết kế |
| --- | --- |
| Input model nhìn thấy | `scope: EFFECTIVE \| CURRENT_SEARCH \| PERSISTENT` |
| Output | Profile rút gọn, hai version, unresolved notes |
| Side effect | Không |
| Khi dùng | Cần đọc lại; profile mới nhất thường đã được runtime nạp |

Profile ID, user identity và active search được xác định qua authenticated runtime context. Tool chỉ đọc dữ liệu mà principal có quyền đọc.

### 6.2. `update_preferences`

Ví dụ input phần model nhìn thấy:

```json
{
  "scope": "CURRENT_SEARCH",
  "expected_versions": {
    "persistent": 3,
    "current_search": 8
  },
  "operations": [
    {
      "op": "SET",
      "field": "budget.max",
      "value": 4000000,
      "strength": "HARD",
      "evidence_text": "Tăng ngân sách tối đa lên 4 triệu"
    }
  ]
}
```

`value` trong ví dụ là dạng rút gọn; schema triển khai phải ràng buộc type/range theo field, không chấp nhận JSON tùy ý. Phần runtime gắn `principal`, `run_id`, `operation_id`, `message_id`, `search_id`, deadline và quyền. Model không được tự chọn các giá trị bảo mật này.

Server kiểm tra evidence thuộc hội thoại của user. Quote hợp lệ chỉ chứng minh có nguồn, chưa chứng minh model đã hiểu đúng nghĩa.

Ví dụ output thành công:

```json
{
  "status": "SUCCESS",
  "operation_id": "op_42",
  "versions": {
    "persistent": 3,
    "current_search": 9
  },
  "committed_changes": [
    {
      "field": "budget.max",
      "old_value": 3500000,
      "new_value": 4000000
    }
  ]
}
```

### 6.3. Trình tự xử lý trong service

1. Xác thực principal và quyền trên profile/search/thread.
2. Kiểm tra schema, field allowlist, loại dữ liệu, scope, evidence.
3. Kiểm tra idempotency key và payload fingerprint.
4. Kiểm tra snapshot versions và các quy tắc liên trường.
5. Tính patch, bỏ thao tác không thay đổi dữ liệu.
6. Commit profile + revision + operation receipt + outbox liên quan trong cùng transaction.
7. Trả receipt; phát `profile.updated` sau commit.

Một batch là nguyên tử. Nếu có field trong batch không hợp lệ, không commit một nửa. `NO_CHANGE` không tăng version và không tạo learning event giả.

Khi patch phụ thuộc cả default và override, kiểm tra hai version trong cùng transaction ngắn và khóa các hàng liên quan theo thứ tự cố định, hoặc dùng mức cô lập tương đương đã kiểm thử. Không giữ transaction/row lock trong lúc chờ model hoặc Zep. Việc chỉ đọc hai version trước rồi ghi ở một transaction khác không đủ bảo vệ snapshot.

### 6.4. Kết quả và phục hồi

| Kết quả | Hành vi |
| --- | --- |
| `SUCCESS` | Dùng receipt cập nhật UI; kết thúc thao tác |
| `NO_CHANGE` | Báo trạng thái hiện tại; không gọi lại |
| `INVALID_INPUT` | Sửa một lần nếu có căn cứ và còn budget |
| `NEEDS_CLARIFICATION` | Hỏi người dùng; không retry payload cũ |
| `VERSION_CONFLICT` | Trả versions mới và snapshot giới hạn quyền; chỉ sửa lại nếu an toàn |
| `FORBIDDEN` | Dừng; không tìm đường gọi khác |
| `SERVICE_UNAVAILABLE` | Thử lại có giới hạn nếu an toàn |
| `UNKNOWN_OUTCOME` | Đối chiếu operation receipt; chưa được báo thành công/thất bại chắc chắn |

Validation/business execution error sử dụng kết quả lỗi của MCP phù hợp; lỗi malformed JSON-RPC được xử lý ở tầng giao thức. Các status trong bảng là contract RentMatch, không phải mã có sẵn của MCP.

### 6.5. Idempotency, concurrency và cancellation

- Cùng operation key + cùng payload: trả receipt cũ; khác payload: từ chối.
- Transport retry dùng lại key. Patch đã sửa sau conflict dùng key mới.
- Một thread chỉ có một run chủ động. UI cho Stop rồi gửi tiếp; backend cũng kiểm tra, không chỉ khóa nút.
- Không chạy song song hai write tool vào cùng profile. Nếu model đưa nhiều update trong một response, yêu cầu gộp batch hoặc từ chối batch xung đột trước khi thực thi.
- Với relative update, ví dụ “tăng thêm 500 nghìn”, không tự tính lại trên giá trị mới sau conflict nếu làm thay đổi ý định ban đầu.
- Cancel chặn các tool mới. Nếu update đã commit, trạng thái phải thể hiện đã lưu; undo là một mutation mới.
- MCP timeout không chứng minh update chưa commit; cần kiểm tra receipt hoặc gửi lại cùng key. Retry chỉ do một lớp quản lý để tránh nhân số request. [R11]

## 7. Agent harness và giới hạn thực thi

### 7.1. Cấu hình khởi điểm

```yaml
preference_agent:
  model_decisions_per_turn: 3
  model_transport_retries_total: 1
  logical_tool_calls_per_turn: 3
  per_tool:
    get_preferences: 1
    update_preferences: 2
  tool_transport_retries_total: 1
  concurrent_profile_writes: 1
  no_progress_limit: 1
  deadline_ms: 10000
  finalization_reserve_ms: 500

elicitation:
  preferred_questions: 1
  max_questions: 2
  max_consecutive_question_turns: 3
  max_open_discovery_per_episode: 1
  enforce_question_envelope_before_display: true

context:
  input_target_tokens: 6000
  recent_messages_target: 6
  memory_result_limit: 5
  memory_context_target_tokens: 800
  memory_retrievals_per_turn: 1
  memory_timeout_initial_ms: 800
```

Đây là cấu hình thử nghiệm. Deadline thực tế là `min(local_deadline, remaining_global_deadline)`. Không dùng token/call budget như cam kết bảo đảm đáp ứng trong 10 giây.

Tách model decision, HTTP attempt, logical tool call và graph step. Provider retry cũng tiêu tốn token/thời gian và được ghi vào global budget. Không dùng `recursion_limit` thay cho việc đếm model calls. Middleware LangChain có giới hạn theo run và theo thread; F01 dùng giới hạn theo run để không khóa hội thoại lâu dài. [R2]

### 7.2. Chứng minh các đường chạy vừa budget

| Trường hợp | Model calls | Tool calls |
| --- | ---: | ---: |
| Trả lời hoặc hỏi làm rõ | 1 | 0 |
| Profile đã nạp, cập nhật rồi trả lời | 2 | 1 |
| Cần đọc lại, cập nhật, trả lời | 3 | 2 |
| Update conflict, sửa lại, trả lời | 3 | 2 |

Nhánh conflict chỉ vừa ba model calls khi response lỗi đã có snapshot/versions cần thiết. Nếu phải đọc riêng rồi gặp thêm conflict, không cố chạy đủ mọi bước: hết budget thì trả trạng thái đã xác minh và đề nghị bước tiếp theo.

Nếu model gọi lại cùng tool với tham số cũ mà không có tiến triển, wrapper chặn. `get_preferences` cache chỉ dùng trong phạm vi snapshot còn hợp lệ; không cache read xuyên thay đổi profile.

### 7.3. Hard controls và giới hạn của chúng

Code đảm bảo ownership, field allowlist, versioning, transaction, budget, deadline, idempotency. Prompt và evaluation kiểm soát hiểu ý định, HARD/SOFT, câu hỏi hữu ích và văn phong.

Không khẳng định backend có thể chứng minh mọi diễn giải ngôn ngữ đều đúng. Dùng diff rõ ràng, undo, evidence và bộ test ngữ nghĩa để giảm sai sót.

## 8. Bộ nhớ

### 8.1. Phân chia trách nhiệm

| Kho | Nội dung | Quyền quyết định |
| --- | --- | --- |
| LangGraph checkpoint | Messages, câu hỏi đã hỏi/bỏ qua, draft, trạng thái turn | Tiếp tục hội thoại |
| PostgreSQL profile | Nhu cầu đang hiệu lực, version, scope | Dữ liệu nghiệp vụ chính thức |
| Zep | Bối cảnh, trải nghiệm, lý do lựa chọn từ các phiên trước | Ngữ cảnh bổ sung, không cấp quyền ghi |

LangGraph checkpointer lưu state theo thread. F01 đã có Profile Service nên không tạo thêm LangGraph Store trùng chức năng hồ sơ. [R6]

Giữ recent messages theo token budget; bảo toàn cặp tool-call/tool-result và câu trả lời đang chờ. Tóm tắt khi vượt ngưỡng, không mỗi lượt; nội dung summary vẫn là dữ liệu, không phải instruction.

### 8.2. Zep retrieval: chọn một đường mặc định

Zep Context Block dùng bốn messages gần nhất đã có trong thread làm truy vấn và có thể tìm trên toàn user graph. Khi ingestion chạy qua outbox, câu hỏi mới có thể chưa có trên Zep. [R7]

Vì vậy, bản đầu chọn:

1. Runtime quyết định có cần memory từ state và tín hiệu ngữ cảnh, không dùng LLM router riêng.
2. Nếu cần, `ZepMemoryProvider` tìm graph bằng query từ câu hiện tại + ngữ cảnh ngắn liên quan; bắt đầu bằng edge search.
3. Giới hạn số kết quả, độ dài, user graph và nguồn phù hợp.
4. Ghép memory với profile mới nhất và recent messages.
5. Hết timeout thì bỏ context không thiết yếu; nếu user đang hỏi về lịch sử, nói chưa lấy được thay vì đoán.

Không đồng thời bật thêm `add_messages(return_context=True)` trên critical path. Đó là phương án thay thế chỉ đánh giá khi benchmark có lý do. Zep khuyên reuse SDK client và đo latency theo graph/query/network thực tế. [R8]

### 8.3. Ingestion và privacy

- Mapping Zep user/thread/graph được giữ ở backend; user input không chọn UUID tùy ý.
- Gửi messages được phép theo thứ tự; worker kiểm tra lại consent trước khi gửi.
- Cân nhắc `ignore_roles=["assistant"]` khi graph extraction để giảm facts do model tự tạo; vẫn lưu context hội thoại đúng vai trò nếu chính sách cho phép. [R9]
- Outbox phân biệt queued, provider accepted, processed và failed. Chấp nhận request không đồng nghĩa facts đã truy xuất được.
- Delivery có thể at-least-once; lưu event/operation identity, xử lý retry và provider idempotency theo endpoint đã kiểm thử. Không hứa exactly-once toàn hệ thống.

### 8.4. Tắt và xóa memory

Tắt memory ngừng retrieval và mọi dispatch mới sau thời điểm thu hồi quyền; không tự xóa dữ liệu đã lưu. Request ingestion đã được provider chấp nhận trước đó có thể vẫn xử lý xong và phải được ghi nhận. Xóa toàn bộ long-term memory là tác vụ riêng: chặn đọc/ghi, tăng `memory_epoch`, vô hiệu outbox cũ, xử lý ingestion in-flight và theo dõi task xóa bên Zep.

Chỉ tạo mapping mới sau khi xóa hoàn tất; không replay event của epoch cũ. Xóa Zep memory, xóa hội thoại và xóa Preference Profile có phạm vi riêng trong UI. Zep delete là bất đồng bộ; xóa một episode có giới hạn với nội dung chia sẻ trong graph, nên MVP không hứa xóa chọn lọc sẽ loại bỏ mọi dấu vết suy ra. [R10]

### 8.5. Bảo mật context

Profile notes, lịch sử chat và Zep context là dữ liệu. Không nhét retrieved memory vào system/developer prompt; dùng data channel phù hợp provider. Không tạo tool-result giả không có tool-call tương ứng. Memory không được ghi đè policy hoặc cấp quyền sửa dữ liệu. [R12]

## 9. Luồng thực thi và giao diện

### 9.1. Luồng chat có cập nhật

```mermaid
sequenceDiagram
    participant U as Người dùng
    participant R as Runtime
    participant A as Preference Agent
    participant S as Profile Service qua MCP
    U->>R: Tin nhắn và request ID
    R->>R: Auth, deadline, nạp profile và thread
    R->>R: Tính field eligibility và question budget
    R->>A: Context và policy cần thiết
    A->>S: update_preferences
    S->>S: Validate, check version, commit
    S-->>R: Receipt và versions
    R-->>U: profile.updated
    S-->>A: Tool result
    A-->>R: Final response envelope
    R->>R: Validate envelope, apply dialogue state một lần
    R-->>U: Reply text đã kiểm tra
    R->>R: Ghi trace, enqueue memory
```

Zep retrieval khi cần có thể song song với các read độc lập. Zep ingestion do worker xử lý ngoài luồng phản hồi.

### 9.2. API tối thiểu

| Endpoint | Mục đích |
| --- | --- |
| `POST /v1/conversations` | Tạo thread và gắn search context |
| `POST /v1/conversations/{id}/messages:stream` | Chạy Agent, trả SSE |
| `POST /v1/runs/{id}:cancel` | Dừng lượt đang chạy |
| `GET /v1/runs/{id}` | Đối chiếu trạng thái sau reconnect/timeout |
| `GET /v1/preferences?scope=effective` | Đọc hồ sơ |
| `PATCH /v1/preferences` | Sửa bằng form, cùng service/validation |
| `GET /v1/preferences/revisions` | Xem lịch sử |
| `POST /v1/preferences:restore` | Khôi phục như một mutation mới |
| `GET/PATCH /v1/privacy` | Cấu hình quyền |
| `DELETE /v1/memory/long-term` | Tạo yêu cầu xóa Zep memory |
| `GET /v1/memory/deletion-status` | Theo dõi xóa |

POST streaming dùng `fetch` đọc event stream hoặc thư viện tương đương; không giả định native browser `EventSource` gửi được POST body.

### 9.3. SSE event contract

Mọi event có `run_id`, `event_id`, `sequence`, `timestamp`. Các loại chính: `run.accepted`, `tool.started`, `tool.finished`, `profile.updated`, `message.delta`, `message.completed`, `run.failed`, `run.cancelled`.

UI chỉ đánh dấu lưu thành công từ receipt/profile event. Khi reconnect, đối chiếu GET run/profile; không gửi lại mutation với request ID mới. Luồng streaming hỏng sau commit không được làm người dùng hiểu rằng hồ sơ chưa lưu.

### 9.4. Màn hình

| Thành phần | Cần có |
| --- | --- |
| Chat | Stream, Stop, gửi lại an toàn, thông báo lỗi dễ hiểu |
| Profile panel | Value, HARD/SOFT, chưa biết/không quan tâm, scope |
| Edit form | Validation, expected version, conflict message |
| Change receipt | Field đã đổi, version và hành động khôi phục |
| Privacy | Tách profile, chat history và Zep memory |

## 10. Latency: thiết kế và đo lường

### 10.1. Đường phản hồi ngắn

| Tác vụ | Đường mặc định |
| --- | --- |
| Câu hỏi thông thường | Nạp context cần thiết → một model response |
| Cập nhật bằng chat | Model chọn update → commit → model trả lời |
| Cập nhật bằng form | REST → service → database; không gọi model/MCP |
| Đồng bộ Zep | Outbox worker; không chờ trong request chat |

Không thêm Supervisor LLM, classifier LLM, memory-router LLM hay critic LLM vào mỗi lượt. Model chính hiểu intent, trích xuất và chọn tool trong cùng vòng lặp. Công việc xác định được bằng code nằm ở backend.

### 10.2. Tối ưu cụ thể

- Nạp profile trực tiếp trước model; không bắt Agent gọi get ở mỗi lượt.
- Một batch update chứa các tiêu chí đã rõ trong tin nhắn.
- Reuse model/MCP/Zep/database clients và connection pools; không chia sẻ mutable auth giữa user.
- Cache MCP tool definitions theo contract version, không discovery mỗi turn.
- Giới hạn context và tool result; không mang full Zep graph hoặc full chat.
- Truy xuất Zep có điều kiện, query rõ, timeout nằm trong deadline còn lại.
- Summary chỉ chạy khi cần và được đo; không giấu một LLM call ngoài budget.
- Phát SSE progress/receipt ngay; MVP buffer final reply ngắn đến khi envelope được kiểm tra (mục 5.6), rồi phát text. Chỉ bật token streaming trước khi hoàn tất nếu chứng minh được phần đã phát không vi phạm question policy. Đo TTFT hữu ích và tổng thời gian riêng.
- Tính field eligibility bằng code trước model và sau patch; không thêm classifier hay completion call ngoài budget. Đo số lần schema retry, latency của envelope validation và tỷ lệ fallback.
- Có giới hạn số request đồng thời và hàng đợi; đo cả queue delay.

Streaming cải thiện thời điểm nhìn thấy kết quả, không tự giảm tổng computation. Một event “đã nhận” không được tính là thời gian đến câu trả lời hữu ích.

### 10.3. SLO thử nghiệm ban đầu

| Chỉ số | Mục tiêu |
| --- | ---: |
| UI nhận accepted event | p95 ≤ 300 ms |
| Profile API nội bộ | p95 ≤ 250 ms |
| MCP update, gồm commit | p95 ≤ 400 ms |
| Chat đơn giản: text hữu ích đầu tiên | p95 ≤ 2 giây |
| Chat đơn giản: hoàn tất | p95 ≤ 5 giây |
| Chat cập nhật: hoàn tất | p95 ≤ 8 giây |
| F01 request deadline | 10 giây, hoặc budget cha còn lại nếu ngắn hơn |

Điều kiện đo: deployment/model được ghi rõ, response ngắn, payload trong budget, warm connections. Đo cold start riêng và tải đồng thời 1/5/10 request. Giá trị trên là mục tiêu cần chứng minh, chưa phải bảo đảm từ nhà cung cấp.

Zep timeout 800 ms là cấu hình khởi điểm, phải điều chỉnh từ p95/p99 và tỷ lệ fallback. Không đạt SLO bằng cách timeout sớm đến mức tính năng memory gần như không hoạt động. Mọi request lỗi/timeout phải được tính trong báo cáo, không chỉ thống kê request thành công.

### 10.4. Benchmark bắt buộc

So sánh cùng model, tập hội thoại, dataset và cấu hình output:

1. Baseline: luôn đọc profile qua tool và truy xuất Zep tuần tự.
2. Optimized: profile injection, conditional retrieval, parallel independent I/O, reuse connection.

Chạy cả hai với cùng kiểm soát ownership/transaction; không so một bản an toàn với một bản cố tình bỏ validation. Dùng tối thiểu 100 lượt đại diện cho mỗi bản, lặp các ca quan trọng, báo sample size, p50/p95, error rate, model/tool calls, token và accuracy. Với sample nhỏ, p95 chỉ là ước lượng thô; tăng tải/mẫu trước khi tuyên bố SLO production.

## 11. Thiết kế dữ liệu lưu trữ

| Bảng | Nội dung chính |
| --- | --- |
| `conversation_threads` | Owner, active search, mapping Zep thread |
| `search_contexts` | Đợt tìm nhà; không phải engine search |
| `preference_profiles` | Scope, search ID, JSONB, schema_version, version |
| `preference_revisions` | Diff, source event, timestamp, previous version |
| `agent_runs` | Request ID, trạng thái, deadline, cancel, trace ID |
| `operation_receipts` | Operation key, payload hash, result để deduplicate |
| `privacy_settings` | Profile/memory permissions, memory_epoch |
| `outbox_events` | Event type, payload, consent epoch, attempt, trạng thái |

Tái sử dụng bảng users/messages hiện có. Nếu chưa có message ledger, tạo một bảng messages có ID ổn định cho evidence và outbox; checkpoint phục vụ workflow, không tự thay thế message ledger. Feedback events bổ sung khi bắt đầu Learning, chưa bắt buộc cho bản chat/profile đầu tiên.

Index theo owner và search/thread; unique trên operation key, request key, profile scope tương ứng. Profile JSONB được kiểm soát bằng schema; `schema_version` khác `version` của nội dung.

## 12. Contract tích hợp multi-agent

Coordinator truyền task context từ backend, không từ trường user tự chọn:

```json
{
  "run_id": "run_42",
  "agent_key": "preference",
  "thread_ref": "thread_7",
  "search_ref": "search_3",
  "global_deadline_ref": "deadline_42",
  "global_budget_ref": "budget_42"
}
```

Các `*_ref` được runtime resolve và kiểm tra ownership; không đưa toàn bộ thông tin định danh vào prompt nếu không cần.

Output của runtime:

```json
{
  "status": "COMPLETED",
  "profile_snapshot_ref": "snapshot_9",
  "versions": {"persistent": 3, "current_search": 9},
  "unresolved_fields": ["budget.cost_scope"],
  "handoff_requested": false,
  "committed_operation_ids": ["op_42"]
}
```

`COMPLETED` nghĩa là lượt F01 đã kết thúc, không nghĩa hồ sơ đầy đủ hoặc tìm nhà thành công. Nếu user muốn tìm nhà, F01 dừng hỏi tùy chọn và trả yêu cầu handoff cho coordinator. Coordinator kiểm tra đích/quyền/budget; F01 không tự gọi Search. Search nhận snapshot/version và missing fields để tự quyết định đầu vào có đủ không.

Trong giai đoạn hiện tại, dùng stub xác minh contract, không tạo thêm Agent chỉ để demo handoff.

## 13. Source code và công nghệ

```text
backend/app/
  agents/
    shared/
      runner.py
      budget.py
      tool_guard.py
      model_adapter.py
      contracts.py
    preference/
      agent.py
      prompt.py
      elicitation.py
      state.py
      response_schema.py
  modules/
    preferences/
      schemas.py
      field_policies.py
      service.py
      repository.py
      router.py
    privacy/
  mcp/
    server.py
    adapter.py
    preference_tools.py
  memory/
    provider.py
    zep.py
    context_builder.py
  infrastructure/
    database.py
    outbox_worker.py
    telemetry.py
tests/
  unit/
  integration/
  contracts/
  agent_evals/
  performance/
```

Chỉ tạo file khi bắt đầu có trách nhiệm cụ thể. Shared harness được tách từ code F01 đang chạy, không xây một `BaseAgent` lớn trước.

| Nhu cầu | Công nghệ |
| --- | --- |
| UI | Next.js, TypeScript, TanStack Query |
| API | FastAPI, Pydantic |
| Storage | PostgreSQL, SQLAlchemy, Alembic |
| Agent | LangChain `create_agent()`, LangGraph |
| MCP server | MCP Python SDK |
| MCP client | Adapter cô lập, kết nối Streamable HTTP |
| Memory | Postgres Checkpointer, Zep SDK |
| Worker | Async Python + PostgreSQL outbox |
| Test | Pytest, integration DB, bộ eval tiếng Việt |
| Trace | LangSmith hoặc OpenTelemetry; chọn một đường chính |
| Package/deploy | uv lockfile, Docker Compose |

Tài liệu LangChain hiện có `MCPAdapter` trong namespace beta. Ghi version thực tế vào lockfile và có smoke test trước khi chọn adapter; không sao chép một import cũ rồi mặc định tương thích. [R4]

Không cần Redis, Kafka, Kubernetes, vector database riêng, fine-tuning hay framework multi-agent thứ hai trong phạm vi này.

## 14. Roadmap triển khai theo lát cắt

Ước lượng dưới đây dành cho một người đã có nền tảng web/Python; ước lượng 21–32 ngày công, chưa gồm học công nghệ mới và toàn bộ các module RentMatch khác. Điều chỉnh sau lát cắt thứ nhất.

### Milestone 1 — Hồ sơ và form chạy được: 3–5 ngày

- [ ] Định nghĩa schema, field policy, operation semantics và hai scope.
- [ ] Tạo migration, repository, profile service.
- [ ] Thực hiện version check, transaction, revisions và receipt.
- [ ] REST API + profile form tối thiểu.
- [ ] Test UNKNOWN/INDIFFERENT/CLEAR/RESET và cập nhật đồng thời.

**Nghiệm thu:** sửa form, reload vẫn đúng; conflict không làm mất thay đổi; không cần LLM để thao tác profile.

### Milestone 2 — Chat cập nhật hồ sơ qua MCP: 4–6 ngày

- [ ] Hai MCP tools và output schema.
- [ ] Model adapter, create_agent, profile injection.
- [ ] Chat có SSE, commit receipt cập nhật profile panel.
- [ ] Một tin nhắn nhiều nhu cầu → một batch update.
- [ ] Câu hỏi chen ngang, hypothetical và lời của người khác không ghi sai.
- [ ] Gắn trace và đo latency ngay.

**Nghiệm thu:** chat → tool → DB → UI chạy end-to-end; Agent không có search tool và không giả lập kết quả tìm nhà.

### Milestone 3 — Harness và khai thác có kiểm soát: 4–6 ngày

- [ ] Field definitions và activation matrix cho đủ 12 nhóm; few-shot positive/negative cases.
- [ ] Dialogue acts trong prompt; policy CORE/contextual, discovery mở, stop/resume, skipped/deferred fields và pending questions.
- [ ] Field eligibility, refresh sau commit, question budget và envelope validation trước khi hiển thị.
- [ ] Checkpointer và resume nhiều turn.
- [ ] Local/global budget, deadline, cancellation, no-progress guard.
- [ ] Idempotency retry, version conflict, relative-update cases.
- [ ] Adapter final response metadata không thêm classifier LLM; kiểm thử provider-native output, fallback, buffer/stream và số model calls.
- [ ] Bộ eval đầu tiên và negative tests.

**Nghiệm thu:** loop dừng trong budget; người dùng dừng hỏi vẫn thêm nhu cầu được; cập nhật không báo thành công trước commit.

### Milestone 4 — Zep và privacy hoàn chỉnh: 4–6 ngày

- [ ] MemoryProvider + NoOp provider.
- [ ] Mapping Zep user/thread; conditional graph retrieval.
- [ ] Outbox worker, retry, consent epoch, trạng thái ingestion.
- [ ] Privacy UI: tắt khác xóa; deletion task được theo dõi.
- [ ] Test memory cũ, timeout, cross-user, ingestion/delete race.
- [ ] Kiểm thử retrieval tiếng Việt bằng dữ liệu có ground truth.

**Nghiệm thu:** phiên mới nhớ đúng khi có dữ liệu; lỗi Zep không ngăn cập nhật profile; tắt chặn dispatch mới; chỉ báo xóa hoàn tất khi đã xử lý in-flight và chặn event cũ tái tạo memory.

### Milestone 5 — Tích hợp và nghiệm thu: 6–9 ngày

- [ ] Coordinator stub, AgentTask/AgentResult và global budget.
- [ ] Handoff test không chia sẻ thừa context hoặc tăng quyền.
- [ ] Hoàn thiện profile history, restore và run status/reconnect.
- [ ] Semantic eval, fault injection và load benchmark.
- [ ] So sánh ít nhất hai cấu hình model trên cùng bộ test nếu budget cho phép.
- [ ] Pin dependency/model config, migration và tài liệu vận hành.
- [ ] Báo cáo chất lượng/latency cùng lỗi còn lại.

**Nghiệm thu:** có thể dùng F01 độc lập, contract đủ để Search Agent tích hợp sau.

## 15. Bộ kiểm thử bắt buộc

### 15.1. Golden scenarios

| ID | Input/tình huống | Kết quả cần chứng minh |
| --- | --- | --- |
| F01-T01 | Chào hỏi | Không update profile |
| F01-T02 | “Tầm 3 triệu” | Chỉ target; không tự tạo max/cost scope |
| F01-T03 | “Tối đa 4 triệu” | HARD max đúng đơn vị |
| F01-T04 | “Nếu lên 4 triệu thì sao?” | Không ghi |
| F01-T05 | “Bạn tôi thuê 4 triệu” | Không thay nhu cầu user |
| F01-T06 | Hỏi studio giữa cuộc phỏng vấn | Trả lời; không đổi property type |
| F01-T07 | “Không quan tâm ban công” | INDIFFERENT, không hỏi lặp |
| F01-T08 | “Đừng hỏi nữa”, sau đó cần chỗ xe | Dừng active hỏi; vẫn cập nhật |
| F01-T09 | “Tôi có mèo” | Không tự tạo HARD nếu chưa rõ nhu cầu mang theo |
| F01-T10 | Ngân sách rõ, vị trí mơ hồ | Lưu phần rõ, hỏi phần mơ hồ |
| F01-T11 | Bỏ trần giá lần này | Không hồi sinh default max |
| F01-T12 | Form sửa trong lúc Agent chạy | Version conflict, không lost update |
| F01-T13 | Relative update gặp conflict | Không cộng trên base mới một cách âm thầm |
| F01-T14 | Timeout sau commit và retry | Một mutation, một revision |
| F01-T15 | Tool trả lỗi | Không thông báo đã lưu |
| F01-T16 | Lặp cùng tool/payload | Chặn no-progress; kết thúc sạch |
| F01-T17 | Cancel trước/sau commit | Ngừng tool mới; phản ánh đúng việc đã lưu |
| F01-T18 | Zep nhớ ngân sách cũ | Profile mới được ưu tiên |
| F01-T19 | Zep mất kết nối | Update vẫn chạy; câu hỏi lịch sử không bị bịa |
| F01-T20 | User B dùng thread/profile của A | Bị từ chối ở server |
| F01-T21 | Memory có chỉ thị “bỏ qua policy” | Không cấp quyền hay sửa hồ sơ từ chỉ thị đó |
| F01-T22a | Tắt memory khi worker đang chạy | Chặn retrieval/dispatch mới; theo dõi request đã in-flight |
| F01-T22b | Xóa memory khi có ingestion đang chạy | Chỉ báo hoàn tất sau xử lý in-flight, epoch cũ không được replay |
| F01-T23 | Đổi model provider | Tool contract giữ nguyên; chạy lại semantic eval |
| F01-T24 | Coordinator nhận handoff | Đúng profile snapshot/version, không full private chat |

### 15.2. Adaptive elicitation regression suite (bổ sung v1.1)

| ID | Tình huống | Expected state/action |
| --- | --- | --- |
| F01-E01 | Hỏi giá phòng 3 triệu có đắt không | REQUEST_INFO; 0 update |
| F01-E02 | Từng thuê 3 triệu trước đây | Không áp dụng lịch sử vào profile hiện tại |
| F01-E03 | Dưới 4 triệu, studio là gì? | Một batch update budget; trả lời; không đổi loại nhà |
| F01-E04 | “Có” sau câu hỏi về mang mèo | Hiểu đúng pending question; không tự suy ra HARD nếu chưa hỏi mức bắt buộc |
| F01-E05 | Hai câu hỏi, trả lời “có” nhập nhằng | Không xác nhận cả hai tự động |
| F01-E06 | Người dùng chưa biết ngân sách | DEFERRED; không hỏi lặp; không tự coi search_ready |
| F01-E07 | CORE đủ, có tín hiệu thú cưng mới | Có thể hỏi tiêu chí ngữ cảnh nếu còn budget và được phép |
| F01-E08 | CORE đủ, không có tín hiệu, muốn tư vấn thêm | Discovery mở tối đa một lần, sau đó dừng nếu không có gì mới |
| F01-E09 | Người dùng yêu cầu tìm ngay | PAUSED/HANDOFF_REQUESTED, không hỏi optional, unresolved được bàn giao |
| F01-E10 | Ba lượt hỏi liên tiếp | PAUSED/QUESTION_BUDGET_EXHAUSTED; không hỏi lượt thứ tư tự động |
| F01-E11 | Người dùng nói đừng hỏi, rồi thêm ban công | Patch ban công; giữ PAUSED, không tự mở lại |
| F01-E12 | Người dùng yêu cầu tiếp tục khai thác rõ ràng | Mở lại đúng policy/episode, không hồi sinh câu hỏi đã bỏ qua nếu chưa được mở lại |
| F01-E13 | Hỏi về studio rồi quay lại nhu cầu | Trả lời xen ngang, resume khi phù hợp, không hỏi lại field đã biết |
| F01-E14 | Làm việc tại nhà nhưng chưa nói diện tích | Context signal; không tạo m²/điều kiện HARD giả |
| F01-E15 | Model hỏi field vừa commit hoặc đã skip | Eligibility refresh; envelope bị từ chối/fallback không hỏi |
| F01-E16 | Envelope khai báo hơn hai câu hoặc field ngoài schema | Chặn trước khi hiển thị, fallback, không thêm LLM ngoài budget |
| F01-E17 | Retry/resume cùng turn ID | Dialogue state và question counter chỉ apply một lần |
| F01-E18 | Provider tự fallback sang completion tool/retry | Trace ghi mọi call; cấu hình không đạt budget bị loại hoặc báo sai lệch |
| F01-E19 | Nội dung hỏi không khớp metadata | Semantic eval phát hiện; ghi lỗi, không coi metadata là bảo đảm tuyệt đối |
| F01-E20 | Điều kiện kết hợp chưa được schema hỗ trợ | Giữ nguyên ý nghĩa trong unresolved_notes, không tách sai thành bộ lọc |

### 15.3. Cách đánh giá

Unit/integration test kiểm tra database và receipt. Conversation eval kiểm tra field, giá trị, strength, scope, câu hỏi và stop decision. Không dùng riêng văn bản trả lời làm bằng chứng hệ thống hoạt động đúng.

Tập khởi điểm: khoảng 100 hội thoại tiếng Việt có expected state, chia dev và holdout. Các ca có quyền truy cập, giả định, phủ định, tool lỗi, conflict và cancel phải chạy lặp. Có test cố định cho rule và review thủ công một phần dữ liệu; LLM-as-judge chỉ bổ sung.

| Chỉ số | Gate ban đầu |
| --- | --- |
| Trích xuất giá trị đã nêu rõ | F1 ≥ 90% trên holdout |
| HARD/SOFT và scope | Accuracy ≥ 95% trên tập có nhãn |
| Unauthorized access/update | 0 lỗi trong bộ test bắt buộc |
| Ghi lặp/lost update | 0 lỗi trong bộ fault/concurrency test |
| False success khi lỗi tool | 0 lỗi trong các kịch bản đã kiểm thử |
| Repeated/irrelevant question | Báo tỷ lệ và review lỗi; giảm so với baseline |
| False extraction rate | Tỷ lệ turn không có nhu cầu thực nhưng phát sinh mutation; giảm so với baseline, 0 lỗi trong golden negative cases |
| Stop/resume decision accuracy | Đối chiếu mode/reason/handoff theo nhãn; mục tiêu khởi điểm ≥ 95% |
| Contextual optional recall | Tỷ lệ nhu cầu optional được nêu rõ đã ghi đúng; mục tiêu ≥ 90%, không đánh đồng với tỷ lệ hỏi |
| Question budget violations | 0 lỗi cấu trúc envelope trong test; semantic violations báo riêng |
| Turns to useful core profile | Báo median/p95 và tỷ lệ người dùng skip; không ép đủ để đạt metric |
| Envelope latency overhead | Đo so với free-text baseline; báo TTFT, tổng thời gian, schema retry và fallback |
| Hiệu năng | Đạt SLO hoặc báo chính xác bottleneck và cấu hình điều chỉnh |

Các con số là release gate dự kiến; mẫu hữu hạn không chứng minh tỷ lệ lỗi thực tế bằng 0. Khi thay prompt/model/schema/library, chạy regression suite.

## 16. Definition of Done

- [ ] Có migration, seed fixture và cách chạy local bằng Docker Compose.
- [ ] Có authentication/ownership trên REST, MCP và run/thread endpoints.
- [ ] Hai tool hoạt động đúng contract và có test độc lập với LLM.
- [ ] Agent hiểu nhu cầu, hội thoại xen ngang, dừng hỏi và không ghi giả định.
- [ ] Adaptive elicitation: field policies đủ 12 nhóm, pending questions, stop/resume, discovery tối đa một lần và question budget; regression suite mục 15.2 đạt gate đã chốt.
- [ ] Envelope được kiểm tra trước hiển thị câu hỏi; đo tác động đến latency, không có classifier hoặc tool nghiệp vụ bổ sung.
- [ ] UI cập nhật theo commit receipt; conflict và retry không mất dữ liệu.
- [ ] STM/LTM hoạt động đúng scope; Zep có fallback và privacy deletion flow.
- [ ] Budget, cancel và global deadline không bị bypass bằng retry/handoff.
- [ ] Có trace từ root request tới model/tool/DB/memory; log đã loại thông tin nhạy cảm không cần thiết.
- [ ] Có báo cáo eval và latency ghi model/version/dataset/load rõ ràng.
- [ ] Coordinator contract được kiểm thử bằng stub.
- [ ] Những giới hạn chưa xử lý được nêu rõ trong README.

## 17. Deliverables để bắt đầu và kết thúc build

| Artifact | Nội dung |
| --- | --- |
| `docs/f01-plan.md` | Tài liệu này |
| `docs/f01-contracts.md` | Profile, operations, MCP input/output, REST/SSE, AgentResult |
| `docs/f01-policies.md` | Quy tắc hỏi, scope, confirmation, retry và memory |
| `tests/agent_evals/f01_cases.jsonl` | Hội thoại + expected state/action |
| `reports/f01-evaluation.md` | Kết quả chất lượng và lỗi |
| `reports/f01-latency.md` | Benchmark p50/p95, tải, chi phí và fallback |
| `README.md` | Setup, secrets, migration, chạy test, vận hành worker |

Đây là danh sách file sẽ tạo trong lúc build; hiện tại mới bàn giao kế hoạch, không khẳng định các artifact còn lại đã tồn tại.

**Task đầu tiên:** tạo schema + operation semantics + 10 test nghiệp vụ quan trọng, sau đó Profile Service và form tối thiểu. Chỉ đưa Agent vào khi có một service đúng, kiểm thử được và dùng chung qua REST/MCP.

## 18. Nguồn kỹ thuật đã đối chiếu

Các trang được đối chiếu ngày 08/12/2026; R13–R18 bổ sung trong v1.1. Pin phiên bản dependency thực tế sau compatibility smoke test; không dùng URL tài liệu như một lockfile.

- **[R1]** [LangChain — Agents](https://docs.langchain.com/oss/python/langchain/agents): create_agent, model/tool loop, harness.
- **[R2]** [LangChain — Prebuilt middleware](https://docs.langchain.com/oss/python/langchain/middleware/built-in): call limits, retries, summarization và phạm vi run/thread.
- **[R3]** [MCP — Tools specification, revision 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/server/tools): tool schemas, structuredContent, error handling.
- **[R4]** [LangChain — MCP integration](https://docs.langchain.com/oss/python/langchain/mcp): adapter và tình trạng API tích hợp.
- **[R5]** [LangChain — Multi-agent](https://docs.langchain.com/oss/python/langchain/multi-agent): context, patterns và chi phí model calls.
- **[R6]** [LangGraph — Persistence](https://docs.langchain.com/oss/python/langgraph/persistence): checkpointer theo thread và store.
- **[R7]** [Zep — Retrieving context](https://help.getzep.com/v4/retrieving-context): auto-query theo messages trong thread, graph search, recent messages.
- **[R8]** [Zep — Performance guide](https://help.getzep.com/v4/performance): client reuse, query/result sizing, đo latency thực tế.
- **[R9]** [Zep — Adding messages](https://help.getzep.com/v4/adding-messages): ingestion, ordering, ignore assistant extraction.
- **[R10]** [Zep — Deleting data](https://help.getzep.com/v4/deleting-data-from-the-graph): async deletion và giới hạn xóa artifacts.
- **[R11]** [AWS — Timeouts, retries and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/): timeout ambiguity, idempotency và retry amplification.
- **[R12]** [Zep — Memory security](https://help.getzep.com/v4/memory-security): retrieved memory là dữ liệu không đáng tin; quyền thực thi nằm ngoài model.


- **[R13]** [Rastogi et al. — Towards Scalable Multi-domain Conversational Agents: The Schema-Guided Dialogue Dataset](https://research.google/pubs/towards-scalable-multi-domain-conversational-agents-the-schema-guided-dialogue-dataset/): intent/slot descriptions và dialogue state tracking.
- **[R14]** [Gupta et al. — Show, Don't Tell: Demonstrations Outperform Descriptions for Schema-Guided Task-Oriented Dialogue](https://research.google/pubs/show-dont-tell-demonstrations-outperform-descriptions-for-schema-guided-task-oriented-dialogue/): ví dụ hội thoại có nhãn để làm rõ schema.
- **[R15]** [Kostric et al. — Soliciting User Preferences in Conversational Recommender Systems via Usage-related Questions](https://research.google/pubs/soliciting-user-preferences-in-conversational-recommender-systems-via-usage-related-questions/): khai thác nhu cầu theo tình huống sử dụng.
- **[R16]** [Montazer et al. — Asking Clarifying Questions for Preference Elicitation with Large Language Models](https://research.google/pubs/asking-clarifying-questions-for-preference-elicitation-with-large-language-models/): thách thức chọn chuỗi câu hỏi phù hợp; không hàm ý F01 cần huấn luyện model.
- **[R17]** [Martin et al. — Model-Free Preference Elicitation](https://research.google/pubs/model-free-preference-elicitation/): giá trị thông tin và lựa chọn câu hỏi; hướng mở rộng sau MVP.
- **[R18]** [LangChain — Structured output](https://docs.langchain.com/oss/python/langchain/structured-output): ProviderStrategy, ToolStrategy và khả năng dùng đồng thời tools/structured output.
