# Kiểm chứng P01 → P02 trên localhost ngày 23/12/2026

Bản làm việc `codex/architecture-verification`, nền Git `4eb7ed0` cùng các thay đổi local chưa commit. Cổng 13045 dùng PostgreSQL và Gemini 3.1 Flash Lite. Giữ nguyên volume và tài khoản. API cùng worker được cập nhật từ backend/app vào container hiện có rồi khởi động lại. Tạo lại container cần build lại từ worktree này.

## Mốc trước khi sửa

[Audit](p01-p02-hardcode-audit.md) và [ca hồi quy](../backend/tests/test_research_invariants.py). Hai lượt chạy trên code cũ có tổng cộng 29 ca đỏ trong 38 ca đầu. Sau đó có thêm ca về truy vấn rộng, mốc địa lý chưa phân giải, lỗi một phần, tiêu đề chứa điều kiện giá và phục hồi job. HTTP giả lập cho phép chủ động đưa tin sai vùng, xáo trộn nguồn và mô phỏng lỗi. Các kiểm tra live bên dưới dùng nguồn thật.

## Hành vi đã thay đổi

1. [Địa lý](../backend/app/publisher_locality.py) đối chiếu địa bàn độc lập với việc bật nguồn. Tách tên địa phương khỏi tỉnh, thành. Dữ liệu địa danh dẫn xuất từ [danh mục mới](https://github.com/thanglequoc/vietnamese-provinces-database/tree/8b78ba5118715e1fa81769286724db79346abf52) và [danh mục quận huyện cũ](https://github.com/thanglequoc/vietnamese-provinces-database/tree/fc33b7411ec4e3697817fab8118718a8d39ef090) theo [giấy phép MIT](../backend/app/vn_places.LICENSE). [Dữ liệu local](../backend/app/vn_places.json) lưu đường dẫn nguồn mỗi phiên bản. Thứ tự cột mỗi vùng là mã, tên, tên đầy đủ, tên tiếng Anh, danh sách quận huyện cũ, danh sách phường xã mới. Chỉ suy ra tỉnh từ địa phương khi chỉ mục cho đúng một tên tỉnh. Chưa đối chiếu các đa giác địa giới hay ánh xạ đầy đủ những vùng sáp nhập. Điểm đến dùng kết quả cùng thành phố từ Photon để chọn nguồn, không khẳng định khoảng cách.
2. [Đối chiếu giá](../backend/app/rent_evidence.py) chỉ nhận số tiền từ trường giá hoàn chỉnh, tách khoản khác có nhãn và tiền theo đơn vị đo. Dùng cả tiêu đề và dữ liệu thẻ để tránh mất điều kiện đi kèm. Vẫn có quy ước đơn vị và nhãn trường, không phân loại ý định chat bằng từ khóa. Câu tự do chưa giải nghĩa được giữ chưa xác minh. Một số tin có giá thật vì vậy có thể chưa được chấm đạt.
3. [Chat](../backend/app/chat_research.py) hiển thị trạng thái nếu không còn câu hỏi có thể hỏi. Câu hỏi bị lọc không cấp quyền tìm. Yêu cầu ngừng hỏi độc lập với việc hoãn. Đã sửa hướng dẫn model về địa bàn ở mọi cấp và những gì P02 thực sự nhận sau commit.
4. [Bộ lọc](../backend/app/listing_evidence.py) chỉ dùng loại nhà bắt buộc để thu hẹp truy vấn. HelpRent đánh giá lại mức giá mục tiêu sau khi đọc chi tiết. Cần Thơ Land có thể khảo sát nhiều danh mục từ chỉ mục được phép. Trường loại nhà hiện biểu diễn một tập giá trị và một mức ưu tiên chung, không có thứ tự giữa các lựa chọn trong cùng tập.
5. [Điều phối](../backend/app/research_scheduler.py) dùng chung hành động, hạn mức 8 lượt khám phá và 20 lượt chi tiết, checkpoint, đối chiếu tiêu chí và chính sách bổ sung tin chưa đủ dữ liệu. Baseline hiện là lịch cố định, dùng cùng đường chạy với luân phiên và thích ứng. Đây là baseline mới cho đối chứng thuật toán. Muốn so với sản phẩm trước thay đổi cần giữ kết quả cũ riêng. Chưa có phép chấm mù chứng minh lịch thích ứng tốt hơn. Vẫn dùng lịch cố định.

## Nhật ký live

Playwright Chromium vào trang đăng nhập, mở chat mới, gửi bằng Enter, đọc SSE, tra run, thread và job, đếm thẻ hiển thị rồi tải lại trang. Kiểm tra chéo PostgreSQL bằng run_id và snapshot. Trước thử nghiệm không có job nào lưu area chứa Chí Minh hoặc HCM trong DB nghiệm thu. Không thể xác nhận mọi lần thử ở môi trường khác.

- Hai request đầu có HTTP 200. Gemini hỏi thu hẹp địa bàn nhưng bỏ sót tỉnh thành khi ghi hồ sơ. Lượt tiếp theo tạo một job không có area và trả 3 tin Hà Nội. Lỗi này dẫn đến sửa catalog, hướng dẫn bàn giao và bỏ mặc định chọn nguồn Hà Nội khi thiếu địa bàn. Chat thử cũ vẫn được giữ.
- Hai request tiếp theo hết deadline khi chưa nhận phản hồi HTTP, không có receipt hay job. Chưa đủ căn cứ kết luận do quota hay nhà cung cấp.
- Hai request cuối mỗi lượt HTTP 200 một lần, không fallback. Cả hai đều có receipt SUCCESS cho location.area, budget.max, budget.cost_scope và property_type ở CURRENT_SEARCH. Snapshot và job cùng phiên bản persistent 3, current_search 1. Mỗi chat đúng một job, 5 thẻ khi hoàn tất và sau reload. Phát lại P02 bằng hai snapshot trên bản cuối vẫn giữ đủ URL và thứ tự. Tổng cộng 6 request model.

| Ca chat | Run và job | Nguồn | Kết quả |
|---|---|---|---|
| Căn hộ ở thành phố Hồ Chí Minh, tối đa 9 triệu tiền thuê cả căn | `dfc65099-d987-4d5e-b796-60c4d8ddee15` | eno.vn, 1 khám phá, 10 chi tiết | 5 tin căn hộ đúng thành phố |
| TP. Hồ Chí Minh, tối đa 12 triệu, thích căn hộ nhưng chấp nhận phòng trọ | `232b5cf7-ed55-445b-b321-878eb9169613` | eno.vn, 1 khám phá, 12 chi tiết | 4 căn hộ và 1 phòng, đúng thành phố |

Hai ca cùng thiếu bằng chứng về giá thuê cả căn, phạm vi chi phí và nhà vệ sinh riêng được kế thừa. UI hiện “Chưa xác minh giá tháng” trên cả 5 thẻ mỗi lượt. Mức ghi dưới đây là số trên thẻ nguồn, chưa kết luận đạt ngân sách. Hai chat có tin trùng nhau. Không đếm thành 10 phòng phân biệt. Model gửi strength=null cho loại nhà ở cả hai ca. Ca thứ hai lưu cả hai lựa chọn nhưng chưa biểu diễn ưu tiên nội bộ.

| Hạng | Trần 9 triệu | Trần 12 triệu |
|---|---|---|
| 1 | [Tân Sơn Nhất, 5 triệu](https://eno.vn/listings/cmxzpmhjn000j01s2c8x2bick) | [Tân Sơn Nhất, 5 triệu](https://eno.vn/listings/cmxzpmhjn000j01s2c8x2bick) |
| 2 | [Quận Tân Bình, 3,9 triệu](https://eno.vn/listings/cmxpbdob00028zwq4gahpj4dq) | [Xuân Hoà, 5,3 triệu](https://eno.vn/listings/cmy00dt6n000m01pm0crbxfn7) |
| 3 | [Quận Tân Bình, 4,6 triệu](https://eno.vn/listings/cmxpbeh56002ozwq4t3tvchyk) | [Quận Tân Bình, 3,9 triệu](https://eno.vn/listings/cmxpbdob00028zwq4gahpj4dq) |
| 4 | [Quận Tân Bình, 5,9 triệu](https://eno.vn/listings/cmxpbf8wm0032zwq4rtu6rhkt) | [Quận Tân Bình, 4,6 triệu](https://eno.vn/listings/cmxpbeh56002ozwq4t3tvchyk) |
| 5 | [Quận 1, 8,5 triệu](https://eno.vn/listings/cmww4r0nr001v5kq40a5r9lvh) | [Quận Tân Bình, 5,9 triệu](https://eno.vn/listings/cmxpbf8wm0032zwq4rtu6rhkt) |

## Đối chiếu P02 trực tiếp

Các lượt sau gọi bộ đọc thật bằng hồ sơ thử, không qua chat hay Gemini. Đà Nẵng có 5 tin tháng từ 6,9 đến 8,5 triệu, gồm một tin vượt mục tiêu mềm 8 triệu. Ca Đại học Cần Thơ có 3 tin ở lượt đầu, một phần nguồn bị lỗi. Đã thêm test cho trạng thái PARTIAL. Lượt đọc lại có 5 tin giá từ 1,5 đến 3,2 triệu, toàn bộ còn thiếu bằng chứng gần trường. Không xác nhận tin còn phòng.
