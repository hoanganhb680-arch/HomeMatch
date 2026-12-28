# Kiểm tra chức năng ngoài luồng · M0.5

Chạy Chromium qua Playwright ở http://127.0.0.1:13055 với context trống. Tab cùng context chia sẻ dữ liệu minh họa. Chỉ ghi số liệu quan sát từ lượt thử, không ghi cookie, nội dung chat hoặc dữ liệu tài khoản. Không thực hiện khai thác lỗ hổng.

| Hiện tượng | Căn nguyên và xác minh sau sửa |
|---|---|
| Hai tab lưu hai phòng nhưng chỉ còn một | Bản cũ ghi toàn bộ bản sao trong RAM. Bản mới dùng Web Locks khi đọc lại và ghi thao tác trên dữ liệu hiện hành. Reload giữ cả hai. |
| Hai tab sửa hai phí, mất khoản trước | Dùng dữ liệu lúc mở form, bản mới nhất và phần thực sự thay đổi để gộp. Kiểm lại giá sau reload. |
| Hai tab cùng sửa một khoản, bên sau đè bên trước | Chặn ghi xung đột, giữ nháp và cho đọc bản đã lưu. Số tiền và phạm vi ngân sách là một lựa chọn chung. |
| Trần 0 trở thành vô hạn | Tách giá trị trống và 0. Trần phải dương nếu nhập. Phí vẫn cho nhập 0. |
| Phản hồi 503 có JSON làm lỗi trang | Kiểm HTTP và dạng danh sách trước khi gán, giữ lối thêm tay và nút thử lại. |
| Bản đồ tiếp tục lỗi khi mạng trở lại | Hủy cache lần tải lỗi. Cho tải lại khi mở lại trang khám phá hoặc nhấn thử lại. |
| Back trong lúc chờ khóa ghi | Chỉ chuyển màn nếu còn ở đúng đích. Khi đã quay lại, cập nhật danh sách hiện tại và xóa nháp đã ghi. |

Sáu ca đầu tái hiện trước sửa. Ba ca bổ sung kiểm trần và phạm vi giữa tab, hết dung lượng và Back trong khi chờ khóa. Lỗi kết nối, 503, đầy bộ nhớ và chờ khóa được tạo có kiểm soát trong trình duyệt thử. Các ca khác dùng UI trực tiếp. Web Locks cần trình duyệt hỗ trợ trên localhost hoặc secure context. Bản mẫu không đồng bộ giữa thiết bị. Khi chưa ghi được thì báo lỗi, không xác nhận thành công.

- [Trace trước](interruptions-before.jsonl) và [sau](interruptions-after.jsonl) từ `node prototype/checks/interruptions.cjs`. Sau sửa 9/9.
- `node prototype/checks/browser.cjs --local` qua 18/18 sau khi sửa lỗi Back. Ca so phí từng dừng ở giới hạn chờ 4 giây của test trong khi server có hạn 10 giây. Đã đồng bộ phép đo với test AI còn lại, chờ tối đa 12 giây và kiểm HTTP 200 cùng tập ID, giá và khoản thiếu. Không đổi timeout của ứng dụng. Lần cuối nhận header sau 1.495 ms.
- `backend/.venv/Scripts/python.exe -m pytest -q prototype/checks -o asyncio_default_fixture_loop_scope=function` qua 51/51.
- 3030 chỉ kiểm màn đăng nhập với hai khổ 390 và 1440, mỗi lượt có một phản hồi 401 trong phiên chưa đăng nhập, không có lỗi JavaScript hay tràn ngang. Không thấy ERROR, Traceback hoặc 5xx trong cửa sổ log API, worker và web đã xem (10 phút, giới hạn 250 dòng mỗi dịch vụ). Chưa kiểm toàn bộ luồng có đăng nhập của Decision-7, chưa đánh giá bảo mật toàn hệ thống.
