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

## Coordinator

Coordinator giao lượt chạy qua thread/search đã cấp quyền và deadline, budget cha. Kết quả chứa trạng thái, tham chiếu snapshot bất biến, hai version, các trường chưa rõ, yêu cầu bàn giao và operation ID đã commit. Stub kiểm tra quyền, version và budget khi phân giải snapshot. Snapshot giữ ghi chú chưa giải quyết để module Search xác định độ sẵn sàng của đầu vào.
