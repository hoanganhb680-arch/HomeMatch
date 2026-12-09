# F02 · Thử tìm phòng quanh PTIT Hà Đông ngày 08/12/2026

Chạy qua web proxy của HomeMatch lúc 23:05 giờ Việt Nam. Hồ sơ thử là một người cần phòng khép kín, quanh Km 10 Nguyễn Trãi trong bán kính 3 km, tiền thuê cả phòng tối đa 4 triệu đồng/tháng. Chưa tính chi phí sinh hoạt. Ngân sách và bán kính là giả định của lượt thử.

## Tin thực tế

Trọ Hà Nội trả 17 thẻ tin ở trang trường. Ba thẻ có giá tháng trong ngân sách. HomeMatch mở cả ba trang chi tiết. MCP công khai của eno.vn trả 0 phòng cho thuê ở truy vấn Hà Đông với cùng trần. Trang trường cung cấp phạm vi địa lý theo nguồn. Ba trang chi tiết chưa cho bằng chứng vị trí chính xác, khả năng ở một người và tình trạng còn trống tại thời điểm chạy. [Trang trường](https://trohanoi.com/gan-ptit-ha-dong) · [MCP eno.vn](https://eno.vn/developers/mcp)

| Tin | Giá trên thẻ | Sau khi đọc mô tả |
| --- | ---: | --- |
| [Ngõ 68 Triều Khúc](https://trohanoi.com/ha-noi/thanh-xuan/cho-thue-can-1n1k-tai-ngo-68-trieu-khuc-gia-3-8-trieu.bae675079ef0) | 3,8 triệu/tháng | Mô tả gắn số tiền này với căn 1 ngủ 1 khách. Chương trình hỗ trợ trước 30/11 đã qua. Giữ làm đầu mối. |
| [460 Khương Đình](https://trohanoi.com/ha-noi/thanh-xuan/phong-30m2-ban-cong-thoang-tai-460-khuong-dinh.aa7e8eeeb378) | 3,8 triệu/tháng | Mức khởi điểm dành cho các phòng khác. Giá riêng của phòng 30 m² chưa rõ. |
| [236 Khương Đình](https://trohanoi.com/ha-noi/thanh-xuan/chung-cu-mini-moi-xay-full-do-co-ban-cong-tai-236-khuong-dinh.43c7e72aeada) | 4 triệu/tháng | Mô tả chỉ ghi giá từ 4 triệu. Tổng chi phí trong công cụ tính của nguồn có cả phí ước lượng. |

Hai tin cuối nằm ngoài danh sách ưu tiên. Tin ở Cầu Bươu có giá đăng 8,3 triệu, bị loại ngay khi đọc trang trường. Hiệu quả quan sát được so với chỉ đọc thẻ là tránh ưu tiên sai hai trong ba đầu mối. Số phòng đã xác minh đủ mọi điều kiện là 0.

Để kiểm tra đường đọc chi tiết của eno.vn khi truy vấn Hà Đông trả rỗng, một lần gọi riêng tới `get_listing_details` bằng ID tìm được ở Hà Nội trả căn Watermark Tây Hồ, 46.410.000 VNĐ/tháng. Đây là mẫu kiểm tra kết nối nằm ngoài phạm vi PTIT. [Tin trên eno.vn](https://eno.vn/listings/cmwrqlumh000408q4pu3444yj)

## So sánh với tìm kiếm rộng

Kiểm tra độc lập bằng tìm web cho thấy khoảng trống về độ phủ. Trang trường của MixStay hiển thị thêm năm đầu mối dưới đây. Đây là các liên kết đọc tham khảo; lượt chạy tự động của HomeMatch chỉ dùng hai nguồn nêu trên. Khoảng cách là số xấp xỉ do MixStay công bố. Thẻ tin và trang chi tiết được trình tìm kiếm đọc ở các thời điểm khác nhau, chưa xác nhận còn phòng. [MixStay quanh PTIT](https://mixstay.vn/phong-tro-gan/buu-chinh-vien-thong)

| Đầu mối | Giá đăng/tháng | Cách trường theo nguồn |
| --- | ---: | ---: |
| [58 Thanh Bình](https://mixstay.vn/tin/cmrh9tzer0007kfgw9a5bjxve) | 3,7 triệu | 0,7 km |
| [Ngõ 1 Trung Văn](https://mixstay.vn/tin/cmrcu5fni00038n2jr3x3fl7t) | 4 triệu | 1,2 km |
| [21/50 Yên Xá](https://mixstay.vn/tin/cmrh8ja9u0005kfgw7s1kk4km) | 3,5 triệu | 1,4 km |
| [Ngõ 87 Yên Xá](https://mixstay.vn/tin/cmr7aynw2000110mhu5azo855) | 3,45 triệu | 1,5 km |
| [Ngõ 215/17/8 Triều Khúc](https://mixstay.vn/tin/cmsfv2pd90003uzq27x70155s) | 3,5 triệu | 1,6 km |

## Đối chứng ChatGPT và Gemini

| Hệ thống | Quan sát | Kết quả có thể chấm |
| --- | --- | --- |
| HomeMatch | Đọc nguồn thật qua UI và HTTP. Quy trình giữ tối đa năm đầu mối theo mức bằng chứng rồi giá thuê. | 1 đầu mối có số tiền theo tháng trong mô tả, 2 tin giá chưa rõ, 0 phòng xác minh đủ. |
| ChatGPT Search | Công cụ điều khiển trình duyệt dừng vì chưa hỗ trợ chính sách URL trên trình duyệt Windows hiện có. | Chưa có danh sách độc lập từ ChatGPT. |
| Gemini | Gemini Developer API dùng Gemini 3.1 Flash-Lite và Google Search grounding trả HTTP 429 RESOURCE_EXHAUSTED. | Chưa có danh sách từ cấu hình API. Ứng dụng Gemini cũng chưa được đo. |

Chưa có kết luận so sánh giữa ba sản phẩm. Khi chạy lại, đưa cùng đề bài vào một chat mới trên từng sản phẩm trong cùng khung giờ. Đối chiếu link gốc, giá cả phòng mỗi tháng, khoảng cách, ngày kiểm tra, tình trạng và trùng phòng. Báo số đầu mối kiểm chứng được trên số kết quả mỗi hệ thống thực sự trả về, số vi phạm điều kiện bắt buộc cùng độ phủ trên hợp các kết quả. Phản hồi lỗi/quota có trạng thái thiếu lần chạy.

> Tìm tối đa 5 phòng trọ khép kín cho 1 người quanh PTIT cơ sở Hà Đông (Km 10 Nguyễn Trãi), bán kính 3 km, tiền thuê cả phòng tối đa 4 triệu VNĐ/tháng, ngày 08/12/2026. Tìm web và xét cả nguồn cộng đồng nếu được phép. Ghi URL chi tiết từng phòng, giá, bằng chứng khoảng cách, còn trống hay chưa xác minh. Tách tin cần xác minh, không điền đủ 5 nếu thiếu. Không liên hệ ai.

## Phạm vi nguồn và giá

Trọ Hà Nội công bố tài liệu cho AI đọc và trích dẫn có ghi nguồn, dẫn tới trang trường. Pilot đọc theo yêu cầu, dẫn link từng tin, không lưu nội dung nguồn và không đồng bộ định kỳ. Giấy phép CSV liên quan đến thống kê tổng hợp. eno.vn công bố riêng MCP tìm kiếm. [Trọ Hà Nội dành cho AI](https://trohanoi.com/llms-full.txt) · [eno.vn dành cho agent](https://eno.vn/developers/mcp)

Cả ba trang chi tiết ghi nguồn Facebook. UI dùng thông tin do nhà xuất bản ghi và có lối mở tìm kiếm bài viết trực tiếp trên Facebook. Người dùng có thể dán phần được phép chia sẻ vào form. Quyền tự động thu thập nội dung nhóm phải do Meta cấp. Đường cấp feed riêng từ người đăng hoặc đối tác có quyền phân phối cần thỏa thuận riêng. [Meta về thu thập tự động](https://about.fb.com/news/2021/04/how-we-combat-scraping/)

Bộ kiểm tra giá đối chiếu số tiền trong nguyên văn và đoạn trích với hai cận được cung cấp. Nhiều mức tiền hoặc cách viết không xác định có thể làm tin hợp lệ chuyển sang cần xác minh. Trên form nhập tay, kỳ tính và đối tượng tính là khai báo của người nhập. Trên nguồn live, dấu vết giá theo tháng chỉ đủ để giữ một đầu mối. Pilot chưa xác minh từng phòng bằng tọa độ, chưa gộp hai URL khác nhau của cùng một phòng và chưa xác minh còn trống từ chủ nhà.
