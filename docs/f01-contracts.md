# Hợp đồng HomeMatch F01

## Hồ sơ và thao tác ghi

`GET /v1/preferences/catalog` là catalog dùng để dựng form. Hồ sơ trả `scope`, `versions: {persistent, current_search}` và `profile: {schema_version, items, unresolved_notes}`. Mỗi mục có trạng thái, giá trị, đơn vị, mức cần thiết, phạm vi, nguồn, căn cứ và thời điểm cập nhật. `schema_version` dành cho schema dữ liệu. Hai version còn lại dành cho nội dung đã lưu.

`PATCH /v1/preferences?search_id=…` nhận `operation_id` UUID, `scope`, `expected_versions`, `operations` và tùy chọn `unresolved_notes`. Tập operation là `SET`, `CLEAR`, `MARK_INDIFFERENT` và `RESET_TO_DEFAULT`. Relative `SET` dùng `relative_delta` và `expected_base` thay cho `value`. Ghi chú chưa có cấu trúc giữ nguyên câu và bằng chứng trong cùng batch. Restore nhận `revision_id`, operation ID và hai expected versions, rồi lưu một revision mới.

Kết quả nghiệp vụ gồm `status`, `operation_id`, `versions`, `committed_changes`, `snapshot` và `detail`. Thành công hoặc giữ nguyên trả HTTP 200. Validation/clarification trả 422, conflict trả 409 và snapshot được phép, từ chối quyền trả 403, dịch vụ lỗi hoặc kết quả ghi chưa rõ trả 503. Giữ operation ID khi gửi lại đúng payload sau sự cố kết nối. Đổi operation ID khi người dùng xác nhận payload mới sau conflict.

## REST

| Nhóm | Endpoint |
|---|---|
| Phiên local | `POST /v1/auth/login`, `POST /v1/auth/logout`, `GET /v1/auth/session` |
| Hội thoại | `GET/POST /v1/conversations`, `GET /v1/conversations/{id}` |
| Run | `POST /v1/conversations/{id}/messages:stream`, `GET /v1/conversations/{id}/runs/by-request/{request_id}`, `GET /v1/runs/{id}`, `POST /v1/runs/{id}:cancel` |
| Hồ sơ | `GET/PATCH /v1/preferences`, `GET /v1/preferences/catalog`, `GET /v1/preferences/revisions`, `GET /v1/preferences/revisions/{revision_id}/restore-preview`, `POST /v1/preferences:restore` |
| Memory | `GET/PATCH /v1/privacy`, `DELETE /v1/memory/long-term`, `GET /v1/memory/deletion-status` |

Cookie xác thực phiên. Web gửi thêm `X-HomeMatch-Account` theo dashboard đang mở. Nếu phiên hiện tại thuộc tài khoản khác, API trả `409 AUTH_SESSION_CHANGED` trước khi xử lý yêu cầu. Client khác có thể bỏ header này. Web lấy lại phiên khi gặp lỗi này hoặc `401`.

Khi đọc chi tiết hội thoại, mỗi tin của assistant có thêm `profile_written`. Giá trị bằng `true` khi cùng run và cùng tài khoản có receipt `SUCCESS` đã commit. Lượt chỉ đọc và lượt chỉ có `NO_CHANGE` trả `false`. Tin của người dùng bỏ trường này. UI đọc lại trạng thái từ lịch sử sau reload.

`GET /v1/conversations` trả tối đa 100 cuộc chat gần đây. Truyền `q` để tìm trong tên và nội dung hội thoại của phiên hiện tại, áp dụng bộ lọc trước giới hạn 100 kết quả. Trường tùy chọn `preview` chứa đoạn rút gọn tối đa 72 ký tự từ tin đầu của người dùng để nhận diện chat trong danh sách.

Tạo thread có thể nhận `search_id` đang thuộc tài khoản. Khi bỏ trống, API tạo đợt tìm mới với tên `search_title` nếu có, mặc định dùng `title`. Phản hồi tạo, danh sách và chi tiết đều trả `search_title` và `search_created_at` cùng các trường thread hiện có.

`GET /v1/preferences/revisions/{revision_id}/restore-preview?search_id=…` trả `scope`, hai `versions`, `changes` trong phạm vi khôi phục và `effective_changes` trong lần tìm đã cấp quyền. Cả hai bộ diff có `old` và `new`, kể cả ghi chú. Bản xem trước chỉ đọc. POST restore dùng hai version từ bản xem trước; khi phiên bản đổi, người dùng xem lại trước khi xác nhận.

POST chat nhận `request_id` UUID cùng `content`. Cùng request ID và nội dung trả lại luồng event của run cũ. Thay nội dung dưới cùng ID trả 409. Trước khi gửi lại sau gián đoạn, UI tra run theo request ID.

## MCP và SSE

Streamable HTTP MCP nội bộ dùng SDK v2. `get_preferences` nhận `scope`. Adapter phía model có thể yêu cầu `recall_context` trong cùng lần đọc, sau đó runtime tra bối cảnh nếu consent của lượt vẫn hợp lệ. `update_preferences` nhận scope, versions, operations và notes như service. Mỗi mục trong mutation chat `PERSISTENT` có `scope_evidence`, là trích dẫn riêng về phạm vi từ tin hiện tại. Runtime ký thông tin theo run, chọn operation ID và đối chiếu các trích dẫn với tin nhắn người dùng của run đã xác thực. MCP trả `structuredContent` theo schema đã công bố.

Mỗi frame SSE có `run_id`, `event_id`, `sequence`, `timestamp` và `type`. Các event lưu lâu dài gồm `run.accepted`, `tool.started`, `tool.finished`, `profile.updated`, `message.delta`, `message.completed`, `run.failed` và `run.cancelled`. `profile.updated` mang `receipt`. Runtime viết xác nhận lưu từ receipt và kiểm tra chỉ thị dừng, mở lại hoặc handoff từ `user_directive` có trích dẫn. Event terminal mang `result` và nội dung nếu có. Run có thể tiếp tục khi luồng HTTP đóng. API trạng thái và hồ sơ cho biết kết quả sau reconnect.

Đối với tìm trọ Hà Nội, `REQUEST_SEARCH` mở một yêu cầu theo thread. Search dùng địa bàn hoặc điểm mốc và trần tiền thuê. Trạng thái INDIFFERENT cho phép để mở. Khi thiếu dữ liệu, `pending_search` ghi run gốc và trường đang chờ. `CONTINUE_SEARCH` cho phép đánh giá lại. Receipt chỉ chứng minh cập nhật hồ sơ. `DEFER_SEARCH` hủy yêu cầu đang chờ dù cùng lượt có ghi thêm tiêu chí. `HANDOFF` dùng khi người thuê muốn xem ngay với dữ liệu hiện có. Lượt lỗi diễn giải hoặc yêu cầu tìm bị chặn do ghi chưa xác nhận đánh dấu yêu cầu chờ là gián đoạn. Cần một yêu cầu tìm rõ ràng để kích hoạt lại.

Schema sinh cho Gemini yêu cầu `search_decision` và `listing_request_quote` (trích nguyên văn hoặc null). `REQUEST_LISTINGS` cần câu người dùng giao việc trong tin hiện tại. Runtime kiểm tra trong đoạn được chỉ định hoặc định vị đoạn duy nhất chứa trích dẫn. Với một đoạn xác định nhưng không có trích dẫn hợp lệ, runtime bỏ quyết định mở tìm và lời xác nhận tương ứng, vẫn xét patch hồ sơ riêng. `CONTINUE` và `POSTPONE` có thể tham chiếu đoạn duy nhất của một tin hoặc dùng chỉ số khi có nhiều đoạn. `KEEP_SEARCH_STATE` giữ trạng thái. Chỉ số ngoài phạm vi bị từ chối. Cùng lượt có thể có chỉ thị riêng về quyền hỏi. Runtime kiểm căn cứ và áp dụng quyền hỏi trước khi xét câu hỏi bổ sung của F02.

Với `REQUEST_LISTINGS`, `search_timing=USE_AVAILABLE_CRITERIA` biểu thị người thuê muốn tìm ngay và dùng tiêu chí hiện có. Backend chuyển quyết định đó thành `HANDOFF`. Yêu cầu tìm thông thường vẫn theo luồng bổ sung tiêu chí.

Mỗi operation hoặc note Gemini phải có `basis`. Chỉ mục `STATED` được đưa vào patch chuẩn F01. Mục `EXPLORATORY` trong phản hồi cuối bị loại riêng để mục đã chốt cùng tin vẫn lưu được. Khi cần lọc patch, backend thay phần lời đáp có thể xác nhận nhầm bằng lời phản hồi an toàn và receipt thực tế. Đường gọi tool ghi trực tiếp yêu cầu batch đã lọc trước. Hai đường ghi đều kiểm tra schema, evidence, scope và version qua service hiện có.

Adapter gửi khai báo hàm qua `parameters_json_schema` của SDK Google để giữ các kiểu giá trị trong catalog, kể cả danh sách và các object có cấu trúc. Schema tạo phản hồi hướng dẫn thứ tự sinh các trường và lược bớt giới hạn độ dài, miền số và định dạng. F01 vẫn kiểm tra đầy đủ các giới hạn, chứng cứ, quyền và version trước khi ghi. [Hợp đồng FunctionDeclaration của Google](https://ai.google.dev/api/caching#FunctionDeclaration)

Lượt kích hoạt tiêu thụ yêu cầu chờ và ghi `search_request_run_id`, trạng thái QUEUED, lời báo phạm vi tìm cùng snapshot trong transaction chốt run. Việc phát lại cùng request_id, đọc lại SSE hay mở lịch sử không tạo tác vụ mới. Sau crash khi đang đọc nguồn, dispatcher có thể đọc lại sau khi lease hết hạn nhưng vẫn chỉ có một tác vụ và một kết quả trong hội thoại.

Nếu người dùng đặt `budget.max` là SOFT, F02 xem ngân sách đã được trả lời và để truy vấn nguồn mở về giá. Form có thể nhận trần mới do người dùng nhập riêng cho truy vấn đó. Khi đọc lại lịch sử hoặc run, thay đổi ở một trong hai version sẽ chiếu kết quả đã hoàn tất của phiên bản cũ thành STALE và ẩn danh sách cũ. Event terminal của chat giữ kết quả tại thời điểm commit.

## Coordinator

Coordinator giao lượt chạy qua thread/search đã cấp quyền và deadline, budget cha. Kết quả chứa trạng thái, tham chiếu snapshot bất biến, hai version, các trường chưa rõ, yêu cầu bàn giao và operation ID đã commit. Stub kiểm tra quyền, version và budget khi phân giải snapshot. Cả version hiện tại lẫn mặc định phải còn khớp với hồ sơ hiệu lực. Lượt có yêu cầu bàn giao hợp lệ và lần ghi chưa xác nhận trả `handoff_requested=false` với `handoff_blocked_reason=UNCONFIRMED_PROFILE_WRITE`. Snapshot giữ ghi chú chưa giải quyết để module Search xác định độ sẵn sàng của đầu vào.
