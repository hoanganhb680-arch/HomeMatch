# P02 đối chiếu nguồn thật ở Đà Nẵng và Cần Thơ

Ngày 10/12/2026. P02 baseline dùng cùng hợp đồng hồ sơ, ngân sách đọc tối đa 8 lượt khám phá và 20 lượt chi tiết mỗi job. Đà Nẵng phát lại hồ sơ với loại căn hộ và mục tiêu mềm 8 triệu. Ca Cần Thơ dùng phòng, tiền thuê tối đa 4 triệu, điểm đến Đại học Cần Thơ và đi bộ. Kiểm thử trực tiếp bộ đọc trước, sau đó tạo hai chat thử, ghi tiêu chí qua REST và bấm Tìm tin thật trên localhost:13045. Mỗi chat có một job hoàn tất và UI hiển thị từng tin cùng phần cần kiểm tra. Dùng 0 request Gemini.

## Đà Nẵng

Trước khi sửa, eno.vn đưa năm tin vào mục cần xem lại giá. Ba tin thuộc nhóm nhà nguyên căn và cả năm vượt mục tiêu 8 triệu. Chi tiết pha giá làm tròn hoặc tỷ giá quy đổi với giá thẻ. Parser cũng bỏ sót định dạng số tiền theo triệu viết bằng tiếng Anh. Kết quả mới đọc 10 thẻ HelpRent, kiểm tra 7 chi tiết và xếp 5 tin có bằng chứng giá tháng. Một tin HelpRent công bố 7.999.000 đồng ở thẻ và 8.000.000 đồng trong mô tả vẫn nằm ngoài danh sách giá đã đối chiếu.

| Hạng | Tin và địa bàn | Tiền thuê/tháng | Điểm còn thiếu |
|---|---|---:|---|
| 1 | Căn hộ Liên Chiểu, 60 m² theo tin | 7.500.000 ₫ | Quản lý thu riêng, chưa có số phí hoặc địa chỉ căn. Tin ghi nhận nhà từ 20/12. [Tin gốc](https://helprentdanang.com/danang/rentals/apartment/apartment-lien-chieu-347b7bd1/) |
| 2 | Căn hộ hai phòng ngủ, Hòa Phú 25, Liên Chiểu, 70 m² theo tin | 7.500.000 ₫ | Chưa có số nhà/căn và bảng phí. [Tin gốc](https://helprentdanang.com/danang/rentals/apartment/apartment-lien-chieu-e819b5b7/) |
| 3 | Căn P202 Mỹ An, 30 m² theo tin | 6.650.000 ₫ | Chưa có địa chỉ đầy đủ, tọa độ hay bảng phí. [Tin gốc](https://helprentdanang.com/danang/rentals/apartment/apartment-my-an-a35989c9/) |
| 4 | Căn một phòng ngủ, đường Ngô Quyền, Sơn Trà | 7.900.000 ₫ | Chưa có số nhà/căn, diện tích hay bảng phí. [Tin gốc](https://helprentdanang.com/danang/rentals/apartment/apartment-son-tra-046ba4d8/) |
| 5 | Căn một phòng ngủ, đường Ông Ích Khiêm, Hải Châu | 6.500.000 ₫ | Chưa có số nhà/căn, diện tích hay bảng phí. [Tin gốc](https://helprentdanang.com/danang/rentals/apartment/apartment-hai-chau-8668aebd/) |

Cả năm tin thuộc Đà Nẵng theo nguồn, thiếu tọa độ cửa vào và xác nhận còn phòng. Hồ sơ phát lại chưa có `budget.cost_scope`, nên đối chiếu mục tiêu 8 triệu vẫn báo thiếu phạm vi tính phí. Giá đã đối chiếu trong bảng là tiền thuê tháng theo tin.

## Đại học Cần Thơ

eno.vn trả 0 cho cả bộ lọc tên trường, truy vấn chữ và lần thử theo thành phố. Geocoder có nhiều kết quả cùng tên trường và cùng thành phố. Cần Thơ Land công bố danh mục theo tên trường. Lượt đọc trực tiếp tìm được 3 tin có giá tháng, còn lượt UI lúc 17:55 xét 9 thẻ trong danh mục chính, đọc 7 trang chi tiết trong trần và tìm được 5. Trạng thái cho thuê ở giao diện nhà đăng được ưu tiên khi JSON-LD đồng thời ghi `InStock`. Giá và diện tích JSON-LD của nguồn có đơn vị USD và SQFT sai. Mini House chỉ gắn nhãn nhà nguyên căn bị loại khi hồ sơ yêu cầu phòng. Hai tin mang đồng thời hai nhãn được ghi thiếu bằng chứng loại nhà.

| Hạng | Tin và địa bàn | Tiền thuê/tháng | Điểm còn thiếu |
|---|---|---:|---|
| 1 | Mã 14671, KDC 91B, An Khánh, Ninh Kiều | 1.500.000 ₫ | Chưa xác nhận phí, cửa vào, cơ sở trường, tuyến đi bộ và còn phòng. [Tin gốc](https://cantholand.net/san-pham/phong-tro-dai-7m-kdc-91b-an-khanh-ninh-kieu-can-tho-14671/) |
| 2 | Mã 14532, hẻm Nguyễn Văn Linh, Hưng Lợi, Ninh Kiều | 2.200.000 ₫ | Tin nêu đơn giá điện/nước. Tổng phí, số nhà, cơ sở trường, tuyến đi bộ và còn phòng cần xác nhận. [Tin gốc](https://cantholand.net/san-pham/phong-tro-tret-lung-mat-tien-hem-duong-nguyen-van-linh-hung-loi-ninh-kieu-can-tho-14532/) |
| 3 | Mã 14383, hẻm đường 30/4, Hưng Lợi, Ninh Kiều | 2.300.000 ₫ | Chưa xác nhận phí, cửa vào, cơ sở trường, tuyến đi bộ và còn phòng. [Tin gốc](https://cantholand.net/san-pham/phong-tro-tret-lung-hem-duong-30-4-hung-loi-ninh-kieu-can-tho-14383/) |
| 4 | Mã 14740, trục chính KDC đường 30/4, Hưng Lợi, Ninh Kiều | 2.600.000 ₫ | Nguồn gắn cả nhãn Phòng Trọ và Mini House. Địa chỉ khái quát trùng tin 14741. Cần xác nhận căn cụ thể, phí, cơ sở trường, đường đi bộ và còn phòng. [Tin gốc](https://cantholand.net/san-pham/phong-tro-truc-chinh-kdc-duong-30-4-hung-loi-ninh-kieu-can-tho-14740/) |
| 5 | Mã 14741, trục chính KDC đường 30/4, Hưng Lợi, Ninh Kiều | 3.000.000 ₫ | Nguồn gắn cả nhãn Phòng Trọ và Mini House. Địa chỉ khái quát trùng tin 14740. Cần xác nhận căn cụ thể, phí, cơ sở trường, đường đi bộ và còn phòng. [Tin gốc](https://cantholand.net/san-pham/phong-tro-co-ban-cong-moi-100-truc-chinh-kdc-duong-30-4-hung-loi-ninh-kieu-can-tho-14741/) |

©2015 Copyright by Cần Thơ Land Corp.

Cả năm tin ở Ninh Kiều theo nguồn. Giá tháng khớp giữa danh sách, trang chi tiết và dòng giá thuê có kỳ hạn. Mã trong bảng nhận diện bản đăng. Hai tin có cùng địa chỉ khái quát được gắn cảnh báo có thể trùng, và báo cáo không tính chúng thành hai phòng phân biệt đã xác minh. [Phạm vi quyền nguồn](../docs/f02-source-permissions.md)
