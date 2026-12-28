# HomeMatch V5 · Các việc cần làm tiếp theo

Đã kiểm tra nhóm 1 và nhóm 2. Đã triển khai luồng nhóm 3, chờ duyệt với người tìm trọ. Chốt trải nghiệm và cách giao việc trước khi thay đường xử lý thật. Kiểm thử ngay trong từng nhóm, sau đó chạy lại toàn hệ thống ở nhóm 7.

## 1. Sửa lỗi hiểu nhu cầu và giao tìm · F01–F02

- [x] Tái hiện `test_live_single_write_audit`. Tách lỗi tự gán ROOM từ cách gọi chung khỏi sai khác về RENT_ONLY trong bộ chấm cũ. Giữ bộ chuẩn gốc, bổ sung đối chứng theo hợp đồng hiện hành.
- [x] Thử câu chọn loại nhà rõ ràng, đổi từ thuê riêng sang ở ghép khi đang hỏi giá, đổi ý và hoãn tìm. Kiểm tra cả hai phạm vi hồ sơ, biên nhận và dữ liệu giao cho tác vụ tìm kiếm.

**Đạt khi** câu chung không tự thêm loại phòng, câu cụ thể giữ đúng lựa chọn, yêu cầu tìm tạo một tác vụ và hoãn tìm tạo 0.

[Đối chứng nhóm 1](../../reports/roadmap-v5/group1.md) · Đã qua 9 lượt Gemini ở hai bộ đối chứng, 7 ca web live và thử khôi phục sau restart. Vẫn cần theo dõi biến động giữa các lần gọi model.

## 2. Hợp nhất điều phối và phục hồi · M1a

- [x] Nối Agent trung tâm với F01 qua MCP và F02 qua A2A. Gom đường nhận việc từ chat, form, thử phương án và làm mới. Kiểm tra quyền, vòng lặp, gọi trùng và hạn mức.
- [x] Lưu bước đang chạy, phiên bản hồ sơ, hạn xử lý và biên nhận vào PostgreSQL. Thử mất mạng sau khi ghi, hủy, restart và kết quả đến muộn.

**Đạt khi** gửi lại cùng yêu cầu không ghi trùng, lệnh mới vẫn chạy, khởi động lại không làm mất việc hoặc cấp lại ngân sách.

[Kiểm thử nhóm 2](../../reports/roadmap-v5/group2.md) · [Các lần restart](../../reports/roadmap-v5/group2-live.json). Một tác vụ khôi phục có thể trả kết quả một phần khi hết thời gian hoặc hạn mức đọc.

### Kiểm tra nền trước khi chuyển nhóm

[Kiểm tra lại bàn giao và hạn mức Gemini](../../reports/roadmap-v5/handoff-recovery.md). Đã sửa kiểm chứng ngân sách, xác minh thời điểm và đọc thời gian chờ từ nhà cung cấp. [Đã nghiệm thu theo cụm](../../reports/roadmap-v5/final-redteam.md). Còn biến động khi chờ header và xác minh tổng chi phí.

[Đo thời gian chờ Gemini và phân bổ lại lượt đọc](../../reports/roadmap-v5/timeout-budget.md). Với cùng trần 8 lượt khám phá, 20 lượt chi tiết và 3 lần phân tích, ca Đống Đa có 4 tin đạt đủ bốn điều kiện sau khi khởi động lại. Kết quả còn một phần và chưa xác nhận còn phòng. Cần tiếp tục theo dõi lỗi theo từng lượt live.

[Kiểm tra nền](../../reports/roadmap-v5/foundation-audit.md) · [Sửa luồng hỏi giá và hoãn tìm](../../reports/roadmap-v5/stabilization.md) · [Đối chứng bằng Gemini trên hồ sơ mới và hồ sơ có mặc định](../../reports/roadmap-v5/regression-decisions.md). Đã kiểm tra lại ba lần restart. Còn hiện tượng chờ Gemini quá hạn và kết quả tìm một phần khi hết hạn mức đọc.

## 3. Nối tài khoản, giao diện V5 và nguồn tin thật · M0.5–M1b

- [ ] Duyệt [các luồng mẫu](README.md) và ứng dụng với 5–8 người tìm trọ. [Phiếu quan sát](duyet-nhom-3.md).
- [x] Phiên khách, tạo tài khoản, khôi phục bằng mã dùng một lần, thu hồi phiên và cách ly dữ liệu.
- [x] Nối trang chủ, chat, bộ lọc, danh sách, bản đồ và chi tiết với dữ liệu thật. Kiểm tra tin đăng lại, hai phòng cùng địa chỉ, thiếu ghim, thiếu phí và nguồn lỗi.

**Đạt khi** tìm → xem → hỏi → quay lại vẫn đúng phòng, kể cả sau khi sắp xếp lại danh sách. Đổi tài khoản không lộ dữ liệu cũ.

[Kết quả nhóm 3](../../reports/roadmap-v5/group3.md) · [Kiểm thử lại với Gemini, nguồn thật và restart](../../reports/roadmap-v5/group3-audit.md) · [Độ ổn định Gemini và chọn vùng](../../reports/roadmap-v5/group3-reliability.md). Chưa mở thử công khai. Cần chính sách dọn dữ liệu khách hết hạn và giới hạn lượt dùng nguồn hoặc model theo khách.

## 4. Gom, lưu và so sánh phòng · M2, F03

- [ ] Lưu theo tài khoản, nhập từ URL, văn bản hoặc nhập tay. Thêm ghi chú, so sánh, loại và khôi phục. Thử F09 đọc ảnh riêng, cho phép sửa trước khi lưu.

**Đạt khi** mở lại trên thiết bị khác sau 24 giờ vẫn đúng danh sách, ghi chú và quyền truy cập.

## 5. Tính chi phí và hỗ trợ chọn phòng · M3, F04

- [ ] Tính tiền thuê, điện nước, phí, cọc, ưu đãi, tháng đầu và tháng thường. Mô phỏng ngân sách và ở ghép mà không sửa hồ sơ.
- [ ] Ưu tiên câu hỏi có thể đổi lựa chọn, ghi phản hồi đúng căn, tính lại thứ hạng, giải thích và cho phép hoàn tác.

**Đạt khi** thẻ, ghim, chat và bảng so khớp số liệu. Phí chưa biết không được tính là 0. Thay phí một căn không làm đổi dữ liệu căn khác.

## 6. Liên hệ, đi xem và chốt lựa chọn · M4, F05

- [ ] Soạn câu hỏi, ghi phản hồi, tạo hoặc hủy lịch, nhắc việc, ghi nhận thực địa và đánh dấu phòng đã chọn.

**Đạt khi** người thuê hoàn tất bằng giao diện hoặc qua AI, phân biệt được lịch cá nhân với lịch chủ trọ đã xác nhận.

## 7. Kiểm thử toàn hệ thống và quyết định mở thử · M5–M6

- [ ] Chuẩn bị sớm tập đánh giá độc lập. Hoàn thiện quản trị và báo sai. Kiểm tra các mục còn thiếu trong [ma trận 42 nhóm](matrix.md), quyền, tải và phục hồi.
- [ ] Chạy backend, web, Gemini và nguồn thật trên cùng bản dựng. Đối chiếu với Decision-7, chấm mù, thử với người thuê và kiểm tra cách quay lại bản cũ.

**Đạt khi** có kết quả theo từng nhóm và không còn lỗi chặn mở thử theo Roadmap V5.

**Để sau luồng chính** — F06 cổng chủ trọ, F07 theo dõi và thông báo, F08 cùng tìm phòng.
