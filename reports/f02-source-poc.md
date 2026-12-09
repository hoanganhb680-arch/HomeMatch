# F02 · Kiểm chứng nguồn tin thuê Hà Nội

Ngày 08/12/2026, giờ Việt Nam. PoC thử tìm URL, đọc chi tiết và lấy dữ liệu qua API được công bố. Chỉ đối chiếu trên một mẫu nhỏ, chưa đo độ phủ toàn Hà Nội hoặc xác nhận phòng còn trống. Các kết quả nhập tay dùng excerpt ngắn, không nhập ảnh, số liên hệ hay mô tả đầy đủ.

## Quyết định theo nguồn

| Nguồn | Bằng chứng và phạm vi có thể dùng | Job tìm và đọc tin |
| --- | --- | --- |
| DuLieu.dev | API tìm tin Hà Nội trả JSON thực. Điều khoản yêu cầu ghi nguồn DuLieu.dev khi dùng lại dữ liệu, quy định hạn mức qua API key và nói rõ không đại diện các nguồn gốc. Tài liệu hướng dẫn dùng key cho mọi request. Có thể dùng kết quả thử để kiểm chứng metadata và đối chiếu link thủ công. Phạm vi lưu và hiển thị các trường của tin bên thứ ba còn cần xác nhận. [Tài liệu API](https://dulieu.dev/api/docs) · [Điều khoản](https://dulieu.dev/page/terms-of-service) · [Nguồn dữ liệu](https://dulieu.dev/page/about) | Chưa đạt. Chưa có lần thử bằng key do DuLieu.dev cấp. Dữ liệu trả về có nhiều nguồn hơn mô tả và có lỗi phù hợp nhu cầu như bên dưới. |
| GiayToNha | Có OpenAPI cho danh sách và chi tiết. Key đọc theo workspace được chủ tài khoản chọn. Tin thuê lấy từ danh mục đã công khai của workspace. Tài liệu mô tả tình trạng theo hợp đồng và cho phép cache ngắn. Embed có phạm vi hiển thị riêng. Đọc OpenAPI được HTTP 200, danh sách thiếu Bearer trả 401. [Hướng dẫn](https://giaytonha.com/developers/) · [OpenAPI](https://api.giaytonha.com/public/openapi.json) | Ưu tiên thử với workspace Hà Nội có tin thật và chủ nguồn đồng ý cho HomeMatch dùng. Chưa có key/workspace được cấp. |
| Trọ Hà Nội | CSV thống kê công bố CC BY 4.0. Hai trang chi tiết đọc được. Tin Nguyễn Khang có nguồn tổng hợp và phí chỉ là giá trị ước tính trong công cụ tính. Tệp Markdown cho AI chứa tổng hợp thị trường, địa bàn và hướng dẫn. Giấy phép CSV áp dụng cho số liệu tổng hợp theo khu vực. [CSV và phương pháp](https://trohanoi.com/bao-cao-gia-thue-ha-noi) · [Tệp dành cho AI](https://trohanoi.com/llms-full.txt) · [Giới thiệu](https://trohanoi.com/gioi-thieu) | CSV phù hợp tham chiếu giá có ghi nguồn. Chưa thấy quyền đồng bộ hoặc lưu lại nội dung từng tin. |
| Nhà Tốt | Mở được danh mục và trang tin. Điều khoản có hạn chế tái sử dụng, hiển thị lại và đưa nội dung vào hệ thống truy xuất ngoài sử dụng cá nhân khi chưa được phép. [Điều khoản Nhà Tốt](https://trogiup.chotot.com/nguoi-ban/dieu-khoan-su-dung-cua-nhatot-com/) | Chưa có thỏa thuận cho worker hoặc feed chính thức đã kiểm được. |
| Phongtro123 | Đọc được trang tin thật, gồm cả trang đã hết hạn. Quy chế nêu bảo hộ sở hữu trí tuệ. Chưa tìm thấy API đọc tin hoặc giấy phép thu thập và tái sử dụng phù hợp với HomeMatch. [Quy chế](https://phongtro123.com/quy-che-hoat-dong) | Xem thủ công. |
| Batdongsan.com.vn | Có URL thật từ API tổng hợp. Điều khoản bên nguồn có giới hạn sử dụng lại nội dung. Chưa xác minh quyền thông qua dịch vụ API thu thập của bên thứ ba. [Điều khoản](https://trogiup.batdongsan.com.vn/docs/dieu-khoan-thoa-thuan?openApp=false) | Chưa cấp quyền tự động cho HomeMatch. |
| Ngân hàng nhà trọ HOU | Trường xác nhận cổng được giới thiệu cho sinh viên. Hướng dẫn đã đọc mô tả danh sách xem không cần đăng nhập. Lần xác minh lại trực tiếp trong PoC không phân giải được hostname từ máy local. [Thông tin từ HOU](https://hou.edu.vn/tin-tuc-su-kien/hon-4-000-tan-sinh-vien-truong-dai-hoc-mo-ha-noi-nhap-hoc/) · [Hướng dẫn cổng](https://nganhangnhatro.hou.edu.vn/huongdan) | Chưa tìm thấy feed/API và chưa có lần đọc ổn định. |
| HanoiMLS | Trang công khai đọc được. Một kết quả ở Cầu Giấy chuyển URL, giá khối tóm tắt 7 triệu và giá phần mô tả 6,8 triệu/tháng. Chính sách mô tả dữ liệu từ tin tự đăng và bài Facebook công khai. [Tin chi tiết](https://hanoimls.com/listing/modern-loft-room-with-parking-at-your-doorstep-16x91c) · [Chính sách](https://hanoimls.com/privacy-policy) | Chưa thấy API hoặc giấy phép đồng bộ tin. |

## Bằng chứng tìm và đọc

- `GET https://dulieu.dev/api/realestate` với `province=ha-noi&transaction=cho-thue`, không dùng key, trả HTTP 200. Lượt lấy 5 hàng có snapshot ngày 08/12/2026 và `meta.total=12693` cho mọi loại hình thuê. Tổng này là số đếm của snapshot. Mẫu có nhà ở, căn hộ, ki-ốt và văn phòng. `meta.source` ghi Batdongsan.com.vn và Guland.vn, nhưng hàng riêng còn có nguồn khác. Phải đọc nguồn theo từng hàng.
- Thêm `district=Cầu Giấy&q=phòng trọ&limit=4` trả 4 hàng, trong đó 2 hàng là văn phòng. Thêm `district=Đống Đa&type=nha-rieng&source=guland.vn&limit=4` trả 4 hàng nhà riêng. Đây là hai truy vấn khác nhau, lọc ở API, không giả lập JSON và không dùng URL của tin cố định để tìm trước.
- Mở hai trang chi tiết tìm được từ API. Tin Guland khớp giá 24 triệu/tháng nhưng mô tả nói chỉ cho thuê sử dụng kinh doanh, không cho thuê để ở. Một hàng phía Alonhadat ghi 17 triệu/tháng, trong khi trang nguồn là nhiều căn, nhiều giá và 17 triệu là mức từ cho một lựa chọn. Một URL thứ ba trên MeeyLand không đọc được bằng công cụ web trong lượt thử. `last_seen` là thời điểm API quan sát, không xác nhận còn cho thuê. [Guland](https://guland.vn/post/cho-thue-nha-ngo-151a-thai-ha-dong-da-50m-x-5t-9-phong-o-to-kd-24-trieu-3279800) · [Alonhadat](https://alonhadat.com.vn/sunshine-center-pham-hung-du-an-moi-cao-cap-hien-dai-bac-nhat-2-3-4pn-full-cb-gia-tot-9571211.html)
- CSV Trọ Hà Nội tải trực tiếp qua HTTPS, trả 200 `text/csv`. Sau khi bỏ dòng chú thích và dòng trống, Python `csv.DictReader` đọc 56 hàng và 11 cột. Có số phòng, số quan sát có giá, phân vị giá theo khu vực và URL danh mục. Không có hàng cho từng tin. [CSV có ghi nguồn Trọ Hà Nội, CC BY 4.0](https://trohanoi.com/bao-cao-gia-thue-ha-noi/csv)

## Kiểm thử HomeMatch với dữ liệu quan sát

Nhập tay ba tin vào preview 13035 qua Chromium và API thật của nhánh F02. Hồ sơ thử có giới hạn HARD 4 triệu/tháng. Kiểm tra kết quả API, tiêu đề hiển thị và version hồ sơ giữ nguyên sau mỗi lần xem trước.

| Tin và cách so | Kết quả |
| --- | --- |
| Trọ Hà Nội, Nguyễn Khang, giá thuê 3,5 triệu/tháng. So riêng tiền thuê. | Khớp tiêu chí giá thuê theo dữ liệu đã nhập. [Tin nguồn](https://trohanoi.com/ha-noi/cau-giay/phong-khep-kin-3-5-trieu-tai-ngo-315-nguyen-khang-co-cua-so-thoang.273b77f6e4a0) |
| Cùng tin Nguyễn Khang. So tổng chi phí. | Cần xác minh. Các khoản trang nguồn điền sẵn chỉ là ước tính. |
| Nhà Tốt, Cầu Giấy. Giá tiêu đề 3,9–4,1 triệu/tháng, nội dung có khoản thêm từ hai người. | Cần xác minh vì khoảng giá cắt qua trần 4 triệu ngay cả trước khi tính phụ phí. [Tin nguồn](https://www.nhatot.com/thue-phong-tro-quan-cau-giay-ha-noi/136195052.htm) |
| Phongtro123, Phạm Tuấn Tài. Mức 3,9 và 4,2 triệu cùng xuất hiện. Trang đánh dấu đã hết hạn từ 26/08/2026. | Loại khỏi nhóm khớp theo trạng thái hết hạn có đoạn chứng cứ. Không chọn một trong hai mức giá để thay cho mức còn mâu thuẫn. [Tin nguồn](https://phongtro123.com/cho-thue-phong-tro-gia-re-3-9-pham-tuan-tai-gan-dai-hoc-quoc-gia-bao-chi-su-pham-dien-luc-pr701700.html) |

Trạng thái hết hạn hoặc đã cho thuê được nhập rõ dưới dạng giá trị có cấu trúc kèm chứng cứ. Backend kiểm tra đoạn trích và áp dụng giống nhau cho mọi ngôn ngữ. Nếu thiếu trạng thái thì vẫn hiển thị chưa xác minh. Đây là đối chiếu dữ liệu do người dùng cung cấp. Preview không tải URL từ server.

## Điều kiện nối job

### Kết quả rà soát agent và nguồn cộng đồng

Preview bản đồ phát sự kiện fixture trong trình duyệt. Bộ đối chiếu chạy thật có 11 ca domain đã chạy đạt. Một phép thử bổ sung đặt trần HARD 4 triệu/tháng. Trích dẫn 3,5 triệu với giá nhập 3,5 triệu cho PASS, trích dẫn 8 triệu với giá nhập 8 triệu cho FAIL. Khi giữ trích dẫn 8 triệu và nhập giá 3,5 triệu, kết quả lại PASS. Backend kiểm tra sự hiện diện của trích dẫn và tin vào số do người nhập cung cấp. Khi có extractor tự động, cần kiểm tra số tiền, đơn vị, kỳ tính và đối tượng tính với chính đoạn bằng chứng trước khi đưa tin vào shortlist.

HanoiMLS cho biết có nhận tin từ các nhóm Facebook công khai. Meta đã gỡ Groups API cũ cho mọi phiên bản vào 22/04/2024, yêu cầu cấp phép khi tự động thu thập, và xét duyệt riêng người dùng Content Library theo mục đích nghiên cứu. Đường thử cho HomeMatch là tin tự nguyện gửi trực tiếp bởi người đăng hoặc feed đối tác có quyền phân phối. Bài từ nhóm riêng do người dùng cung cấp chỉ dùng trong phạm vi được phép. [HanoiMLS](https://hanoimls.com/privacy-policy) · [Groups API](https://developers.facebook.com/documentation/development/graph-api/changelog/version19.0) · [Meta về thu thập tự động](https://about.fb.com/news/2021/04/how-we-combat-scraping/) · [Content Library](https://developers.facebook.com/documentation/meta-content-library/get-access/mcl-application-guide)

Để đo giá trị bổ sung, so sánh nguồn nền với nguồn nền cộng tin cộng đồng trên cùng hồ sơ, khu vực, khung thời gian và ngân sách. Gắn nhãn theo căn/phòng. Giữ riêng lần cập nhật và các phòng khác nhau trong cùng tòa. Báo số phòng phù hợp mới sau khử trùng, độ chính xác top 5, số tin hết hạn hoặc sai điều kiện bắt buộc lọt vào top 5, thời gian và lượt gọi model trên một phòng phù hợp. Chưa có kết quả so sánh hai nguồn.

### PoC tiếp theo

Chưa bật job tự động. PoC tiếp theo dùng key của workspace GiayToNha có tin thuê thật ở Hà Nội và quyền dùng các trường cần thiết. Dùng danh sách và chi tiết cùng quyền, kiểm tra mẫu có ID ổn định, thời điểm quan sát và trạng thái, cùng trường hợp tin bị ẩn, hết hạn hoặc đổi giá. Ghi phạm vi cache, hiển thị và nguồn ghi công. Sau khi xác minh mới lưu job cùng hai version và bắt đầu worker từ receipt đã commit. Phương án DuLieu.dev có thể thử với key chính thức cho discovery metadata, sau khi xác nhận quyền và cách đọc chi tiết theo từng nguồn.
