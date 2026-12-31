# F02 · Tìm và đối chiếu nhà thuê Hà Nội

Ngày 08/12/2026. Đối chiếu đề xuất v4 với `main` tại `c5dc2ed4a6005f5068287f68f0fc15e11491f2b3`. Nhánh triển khai `codex/f02-hanoi`. Tài liệu này ghi các quyết định đã kiểm chứng và thứ tự build.

## Bàn giao P01 → P02

A2A là kiến trúc đã chốt. P01 gửi một `SendMessage` có tham chiếu snapshot và hai version cho P02 trong transaction hoàn tất lượt chat. API JSON-RPC và đường gọi nội bộ dùng chung bộ kiểm tra quyền, idempotency và tạo ResearchJob. Worker đọc sau commit. Mỗi lượt tìm có một ID dùng chung trong chat, A2A và lịch sử UI. Hướng dẫn khám phá Agent Card và danh sách operation hiện có nằm trong [README](../README.md#bàn-giao-a2a).

## Bản local ngày 24/12/2026

P01 lưu số tiền và phạm vi chi phí thành hai trường có căn cứ riêng. Khi cùng đặt hai trường trong một mutation hiện tại, hệ thống ghi quan hệ `bound_amounts` phía máy chủ trên phạm vi mới tạo. Sửa số tiền giữ quan hệ. Reset mức cuối cùng trong nhóm trả cả phạm vi đi kèm về mặc định trong cùng receipt. Phạm vi riêng do người thuê đã đặt độc lập và dữ liệu cũ thiếu quan hệ vẫn theo thao tác từng trường. Không suy ra quan hệ từ cùng giá tiền, ngày sửa hoặc từ khóa. CLEAR và MARK_INDIFFERENT không có tác dụng reset.

Nếu mức mục tiêu và trần kế thừa hai phạm vi khác nhau, hồ sơ hiệu lực có thể mang `cost_scope` ngay trên mức tiền kế thừa. Trường này được ưu tiên hơn phạm vi chung kể cả khi null. Không so trực tiếp số tiền thuê riêng với tổng chi phí. Với trần tổng, giá thuê và phí bắt buộc đã biết chỉ cung cấp cận dưới. Cận dưới vượt trần cho phép loại tin. Còn thiếu khoản chi chưa đủ căn cứ để xác nhận tổng đạt.

Reader kiểm tra loại đối tượng trước khi đọc giá ở danh mục cho thuê nhiều ngành. Tin nhà ở sai định dạng vẫn làm nguồn báo thiếu dữ liệu. Một số mô tả có thể bổ sung bằng chứng diện tích khi đúng chủ thể và số đo ở tiêu đề. Giá tháng trên metadata chưa đủ để xác nhận giá cả phòng. Cần đoạn giá đồng nhất với đúng phòng và các đơn vị, địa chỉ, số đo liên quan. Điều kiện xác minh cụ thể tùy loại cấu trúc nguồn. Lịch mặc định giữ nguyên. Xem tổng hợp tại [Báo cáo Kỹ thuật HomeMatch](../reports/HomeMatch-Final-Report.md).

## Kết luận rà soát v4

| Đề xuất | Quyết định triển khai |
| --- | --- |
| Tách F02 khỏi hai tool F01, xác nhận từ receipt | Giữ. Code nền có thể bàn giao sau khi một lần ghi đã lỗi hoặc khi hồ sơ đổi sau khi chốt snapshot. Đã tái hiện cả hai. Giữ nguyên mỗi scope và operation ID, chặn bàn giao khi còn lần ghi chưa xác nhận. |
| Có nguồn web ngay khi đã cài SearXNG | Tách gate khám phá, đọc nội dung và giữ/trình bày dữ liệu. SearXNG chỉ là lớp tìm URL. Nhà Tốt, Phongtro123 và HOU là ứng viên cần xác nhận quyền và phương thức đọc. |
| Dùng dữ liệu Hà Nội và đo tuyến xe máy | Giữ cả địa chỉ gốc, tên lịch sử và mã địa giới có phiên bản. Nominatim tự host hoặc provider được cấp quyền là lựa chọn cần đo. Valhalla có hai costing cho xe máy và xe tay ga. Chọn sau khi thử tuyến với hạn chế đường, chiều đi/về và độ chính xác tọa độ. |
| MVP có job bền vững, worker riêng và kết quả dần | Giữ. Thêm job khi đã có executor xử lý được ít nhất một luồng. Chốt snapshot, kiểm tra quyền, grant và ghi job trong cùng transaction. Đường chat và research dùng ngân sách riêng. |
| Dừng sau một số kết quả phù hợp, báo độ phủ | Báo số truy vấn đã thử theo nguồn và khu vực, số ứng viên thực, số đọc lỗi và các nhánh chưa thử. Điều kiện dừng dùng dữ liệu trong job. Không suy tỷ lệ của cả Hà Nội từ mẫu quan sát. |

HOU có cổng nhà trọ thật và giới thiệu cổng cho sinh viên nhập học năm 2026. Hướng dẫn HOU mô tả danh sách xem được khi chưa đăng nhập và các bộ lọc dành cho tài khoản. Hướng dẫn xác nhận trải nghiệm đọc thủ công. Bước đọc tự động còn cần API hoặc quyền từ nguồn. Nhà Tốt và Phongtro123 cần rà theo từng hành động. Chỉ thử dữ liệu có quyền sử dụng. [HOU](https://hou.edu.vn/tin-tuc-su-kien/hon-4-000-tan-sinh-vien-truong-dai-hoc-mo-ha-noi-nhap-hoc/) · [Hướng dẫn cổng nhà trọ](https://nganhangnhatro.hou.edu.vn/huongdan) · [Điều khoản Nhà Tốt](https://trogiup.chotot.com/nguoi-ban/dieu-khoan-su-dung-cua-nhatot-com/) · [Quy chế Phongtro123](https://phongtro123.com/quy-che-hoat-dong)

SearXNG cần bật JSON. Cú pháp truy vấn phụ thuộc engine. Mỗi URL tìm được vẫn cần kiểm tra domain và đường đọc được cấp quyền. Policy Nominatim công cộng giới hạn tuyệt đối 1 request/giây và cấm autocomplete, quét hàng loạt. Geofabrik có tệp Việt Nam dạng PBF có thể cắt khu vực thử nghiệm. PMTiles cần kiểm thử HTTP Range riêng với tile hosting đã chọn. [SearXNG](https://docs.searxng.org/dev/search_api.html) · [OSMF Nominatim](https://operations.osmfoundation.org/policies/nominatim/) · [Geofabrik](https://download.geofabrik.de/asia/vietnam/) · [PMTiles](https://docs.protomaps.com/pmtiles/) · [Valhalla](https://valhalla.github.io/valhalla/api/route/api-reference/) · [Nghị quyết 1656](https://vanban.chinhphu.vn/?classid=2&docid=214008&pageid=27160)

## Lát cắt đầu tiên

- Coordinator kiểm tra chủ sở hữu và hai version hiện hành dưới cùng khóa tài khoản mà cập nhật F01 dùng. Bước này là kiểm tra tại chỗ. Khi thêm job, việc kiểm tra phiên bản và ghi job phải nằm cùng transaction. Không sử dụng kết quả preflight cho một dispatch xảy ra sau đó.
- Lượt chat có yêu cầu bàn giao đã kiểm tra bằng chứng nhưng còn lần ghi chưa xác nhận trả `handoff_requested=false` và `handoff_blocked_reason=UNCONFIRMED_PROFILE_WRITE`. Lượt ghi lại đúng nội dung với version mới có thể giải quyết lỗi trước. Lượt ghi phần khác không xóa trạng thái đó. Receipt đã commit vẫn được báo bình thường.
- `POST /v1/research/assessments:preview?search_id=…` đọc hồ sơ hiệu lực đã cấp quyền. Hai version kỳ vọng và tin do người dùng cung cấp là đầu vào bắt buộc. Giá và loại nhà là các tiêu chí được đối chiếu ở bản này. Link tùy chọn dùng làm tham chiếu, không được gọi từ server. Nội dung và kết quả xem trước chưa lưu thành job.
- Bộ đánh giá dùng giá cận dưới/cận trên, kỳ tính, đối tượng tính, phạm vi chi phí và đoạn trích do người dùng cung cấp. Giá từ chỉ có thể chứng minh vượt trần nếu cận dưới vượt trần. Phạm vi tổng chi phí chưa rõ thì trả `UNKNOWN`. Loại nhà dùng catalog F01. Điều kiện HARD chưa kiểm được và ghi chú mở ngăn nhóm khớp. Thiếu HARD trả `SUGGESTION`. Kết luận là đối chiếu trên dữ liệu đã nhập, chưa kiểm tra ngữ nghĩa trích xuất, vị trí Hà Nội hoặc tình trạng còn phòng.
- Bảng bên phải có `Đối chiếu tin thuê`. Trên desktop vẫn thấy chat. Mobile dùng hộp thoại hiện có. Lỗi đổi version yêu cầu đối chiếu lại và giữ dữ liệu đang nhập.
- Sau PoC nguồn, tin đã hết hạn hoặc đã cho thuê có thể được ghi nhận bằng `listing.availability` với trạng thái và đoạn trích. Khi có bằng chứng này, API trả nhóm `LISTING_UNAVAILABLE` kể cả khi ngân sách khớp. Nếu thiếu thông tin thì hiển thị chưa xác minh. Đối chiếu vẫn chỉ đọc hồ sơ và không gọi URL.

PoC nguồn Hà Nội (tổng hợp tại [Báo cáo Kỹ thuật HomeMatch](../reports/HomeMatch-Final-Report.md)) ghi kết quả tìm qua API DuLieu.dev, đọc trang nguồn và nhập tay ba tin thật. CSV mở của Trọ Hà Nội chỉ cấp phép số liệu tổng hợp. PoC chưa đạt điều kiện để bật job. Ưu tiên API chính thức GiayToNha qua workspace có tin Hà Nội được cấp quyền.

[Thiết kế chat và bản đồ](f02-research-ui.md) mô tả preview dữ liệu mô phỏng và điều kiện nối sự kiện từ job thật sau gate nguồn.

## Thứ tự tiếp theo

| Mốc | Đầu ra và gate |
| --- | --- |
| 1. Proof of concept nguồn | Dùng một feed, API hoặc tập tin được cấp quyền. Đo discovery, read, trường có evidence và tỷ lệ lỗi trên mẫu Hà Nội. Kiểm tra chính sách lưu/hiển thị từng trường trước khi cho worker đọc tự động. Mẫu nhập tay dùng cho validator, không tính vào gate nguồn. |
| 2. Job và receipt | Thêm idempotency, deadline mới, ownership, khóa và two-version check cùng transaction. Kiểm tra crash, replay, cancel, job cũ và trường hợp ghi nhu cầu thất bại. F01 chỉ xác nhận bắt đầu từ job receipt. |
| 3. Worker và geo | Nối nguồn đã qua gate với reader và validator. Bắt đầu geocoder từ bộ địa chỉ có nhãn, gồm ngõ/ngách và địa giới cũ. Chọn costing sau PoC xe máy ở Hà Nội. Đo thời gian, RAM, độ chính xác và các trường hợp không tìm được tuyến. |
| 4. Kết quả và đánh giá | Lưu observations, assessments và diagnostics trong job để phát event và mở lại trên UI. So sánh chiến lược tìm theo tầng dưới cùng ngân sách và nguồn. Dùng tập giữ lại theo kịch bản, đo false PASS, tỷ lệ cần xác minh, precision trên kết quả đọc được, độ đa dạng, lỗi nguồn và chi phí. |

Chỉ hiển thị “đang tìm” khi có job đã commit và executor được cấu hình. Khi chat đổi nhu cầu, kết quả từ version trước cần dấu cũ và đánh giá lại theo profile mới.
