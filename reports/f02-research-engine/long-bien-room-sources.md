# Long Biên · xác minh nguồn có mã phòng

Ngày 10/12/2026, 15:57 giờ Hà Nội. Hồ sơ dev-02 dùng địa bàn Long Biên và trần 5.000.000 VNĐ tiền thuê nguyên phòng theo tháng, trước phí.

## Lượt đối chứng P02

Chạy `uv run --project backend --no-sync python tools/f02_discovery_trial.py --area 'Long Biên' --ceiling 5000000 --case dev-02 --output reports/f02-research-engine/long-bien-room-source-trial.json` với SearXNG local. Hai nhánh dùng chung phản hồi nhà đăng và cùng giới hạn 8 lượt khám phá, 20 lượt đọc chi tiết, 1 quyết định model, 45 giây pha đọc, 120 giây toàn lượt.

| Nhánh thực chạy | Khám phá | Đọc chi tiết | Gemini | Tin trả về | Phòng đủ bằng chứng bổ sung |
|---|---:|---:|---:|---:|---:|
| Baseline đã khóa, Trọ Hà Nội và eno | 3 | 0 | 0 | 0 | Mốc so sánh |
| Hai nguồn trên và SearXNG/Mwmbl | 4 | 0 | 0 | 0 | 0 |

Hai nhà đăng đều phản hồi thành công. Mwmbl trả một hit, không có URL chi tiết nào qua kiểm tra nguồn. SearXNG đã dừng sau phép thử. [Dữ liệu lần chạy](long-bien-room-source-trial.json) · [Ngân sách](protocol.json)

## Quyền nguồn và danh tính phòng

Những kiểm tra dưới đây thuộc nghiên cứu chọn nguồn ngoài hai nhánh kể trên. Kết quả từ trang công khai không được cộng vào Top 5 hay số đo tăng trưởng.

| Nguồn | Bằng chứng quan sát | Quyết định |
|---|---|---|
| GiayToNha | OpenAPI công khai trả HTTP 200. Chi tiết tài sản có `units[].id`, `name`, `rentPrice`, `billingCycle`, `availability`. Tài liệu cho phép dùng API bằng khóa đọc có phạm vi workspace. Endpoint danh sách trả 401 khi không có khóa. Không tìm thấy khóa GiayToNha trong cấu hình đã kiểm tra của HomeMatch. | Đúng loại hợp đồng dữ liệu. Chưa đo được có bao nhiêu phòng ở Long Biên trong một workspace được cấp. Cần xác minh mã còn trỏ cùng phòng khi đăng lại. [API](https://giaytonha.com/developers/) · [OpenAPI](https://api.giaytonha.com/public/openapi.json) |
| MixStay | Trình duyệt mở ba trang studio Lâm Hạ, 25 m², giá niêm yết khác nhau dưới 5 triệu. Cả ba UI đều ghi “Mã tin” và dùng mã đó để hẹn xem. Chưa thấy bằng chứng nối các mã này tới ba phòng vật lý riêng, hoặc tài liệu cấp quyền feed cho HomeMatch. | Ba đầu mối cho người thuê tra cứu. Quan hệ trùng/chưa trùng chưa xác định. [Danh mục](https://mixstay.vn/thue-phong-tro/long-bien) · [Tin 1](https://mixstay.vn/tin/cmswpieb500038kgv7d84cn89) · [Tin 2](https://mixstay.vn/tin/cmrkge0tz0001f2vwiat8a2hj) · [Tin 3](https://mixstay.vn/tin/cmrkcsfkh0005rcklzf8siai7) |
| Thuê Nhà Toàn Quốc | Trang Bồ Đề ghi 1/10 căn trống và mô tả giá **từ** 3,4 triệu/tháng. Thiếu mã phòng đang trống và giá tháng riêng cho phòng đó. Điều khoản mô tả sự đồng ý của chủ nhà để bên môi giới đăng tin. | Giữ làm đầu mối công khai. Chưa xác minh quyền dùng feed hoặc trần giá của căn trống. [Tin chi tiết](https://thuenhatoanquoc.vn/tin/phong-tro-20m-gia-3-4-trieu-thang-phuong-bo-de-long-bien-ha-noi-cd0aca48) · [Điều khoản](https://thuenhatoanquoc.vn/dieu-khoan) |
| VietRent và Nest Living | VietRent có trang danh mục Long Biên, chưa xác minh quan hệ giữa mã tin và phòng vật lý. Nest Living nêu hạn chế tự động thu thập. | Không đưa vào nhánh thu tin tự động. [VietRent](https://vietrent.app/en/rent/hanoi/long-bien/rooms) · [Điều khoản Nest Living](https://nestliving.vn/terms) |

Số tăng đã đo của nhánh web hiện tại là 0. Số tăng của một feed có mã phòng vẫn chưa đo được. Để chạy đối chứng đó, cần workspace thực do bên quản lý cấp quyền hoặc bản xuất được phép dùng với định danh phòng ổn định, địa bàn, giá, chu kỳ thu tiền và trạng thái. Khi đối chiếu nhiều workspace hoặc nhà đăng, hai bản ghi thiếu căn cứ liên kết cùng phòng vẫn thuộc nhóm chưa rõ danh tính. Không đưa URL hay số phòng trống của cả tòa vào tử số.
