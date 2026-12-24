# Kiểm chứng ghim phòng và ETA Hà Nội, 10/12/2026

**Quyết định: tiếp tục cho người thuê so tuyến. Chưa dùng ghim, độ lệch tới đường hay ETA để cộng điểm, trừ điểm hoặc loại tin trong P02.** Mẫu có tin thiếu ghim đứng đầu một danh sách. Ngay cả khi dịch vụ tìm được đường gần ghim, vị trí cửa vào và khả năng đi đúng giờ vẫn có thể chưa rõ.

## Mẫu thực tế

Gọi `discover` của sản phẩm với giới hạn 6 triệu đồng/tháng, giữ nguyên thứ tự và toàn bộ tin trong shortlist. Đợt đầu gồm Đống Đa, Cầu Giấy, Hà Đông, Long Biên, Hai Bà Trưng. Ba khu cuối có 0 tin vào shortlist trong lượt chạy này. Đợt bổ sung dùng cùng điều kiện ở Thanh Xuân, Nam Từ Liêm, Bắc Từ Liêm và Tây Hồ. Hai nguồn đều phản hồi cho cả chín lượt. Cả 28 URL riêng biệt vào shortlist lần này đều từ Trọ Hà Nội. Trong đó 23 tin có tọa độ do nguồn ghi và 5 tin thiếu tọa độ.

Ở mỗi khu có tin, chọn **hai tin có ghim đầu tiên theo thứ tự P02** để tra địa chỉ bằng Photon và gọi Valhalla với ô tô và xe máy. Thu được 24/24 tuyến từ 12 ghim tới cùng một điểm công cộng trong Học viện Ngân hàng (21.0095119, 105.8290569). Điểm đích nằm trong khuôn viên, cổng vào chưa được kiểm tra thực địa. Các đoạn từ ghim tới mạng đường được tính riêng. Tọa độ đầu tuyến ô tô cách ghim đăng tin 0–41 m trên 12 mẫu.

## Đối chiếu độc lập bằng giao diện Google Maps

Dùng **tin có ghim đầu tiên mỗi khu** làm mẫu chính. Nhập đúng cặp tọa độ, chọn ô tô, kiểm tra cùng chiều từ phòng tới trường, đặt ngày thứ Sáu **11/12/2026** trên UI ở múi giờ Việt Nam. Đọc tuyến gợi ý đầu tiên cho 08:00, 12:00 và 18:00. Khoảng trong bảng là dự báo thời điểm kiểm tra ngày 10/12, đơn vị phút. HomeMatch hiển thị một giá trị làm tròn vì yêu cầu Valhalla hiện tại không chứa giờ khởi hành. Google có thể chọn một tuyến khác giữa cùng hai điểm. Link chỉ đường mở cặp ghim, ngày và giờ cần chọn lại. [Hướng dẫn Google Maps](https://support.google.com/maps/answer/144339?hl=en)

| Khu | Có ghim / số tin | Tin so sánh | HomeMatch | Google 08:00 | Google 12:00 | Google 18:00 |
|---|---:|---|---:|---:|---:|---:|
| Đống Đa | 4/5 | [ngõ 1194 đường Láng](https://trohanoi.com/ha-noi/dong-da/phong-3-3-trieu-tai-ngo-1194-duong-lang-co-ban-cong-va-dieu-hoa.537393507adb) · [mở hai ghim](https://www.google.com/maps/dir/?api=1&origin=21.026929,105.801349&destination=21.0095119,105.8290569&travelmode=driving) | 16 | 18–35 | 16–30 | 20–40 |
| Cầu Giấy | 4/5 | [ngõ 32 chùa hà](https://trohanoi.com/ha-noi/cau-giay/phong-tro-2-trieu-tai-ngo-32-chua-ha-dieu-hoa-khong-chung-chu.18d2037e70f9) · [mở hai ghim](https://www.google.com/maps/dir/?api=1&origin=21.036831,105.795595&destination=21.0095119,105.8290569&travelmode=driving) | 20 | 20–40 | 18–35 | 24–50 |
| Thanh Xuân | 3/3 | [Ngõ 190 Nguyễn Trãi](https://trohanoi.com/ha-noi/thanh-xuan/cho-thue-can-ho-1n1k-full-noi-that-tai-ngo-190-nguyen-trai.a57048ed48c8) · [mở hai ghim](https://www.google.com/maps/dir/?api=1&origin=21.001942,105.816682&destination=21.0095119,105.8290569&travelmode=driving) | 11 | 10–16 | 7–12 | 9–18 |
| Nam Từ Liêm | 3/5 | [177 Cầu diễn](https://trohanoi.com/ha-noi/nam-tu-liem/phong-rong-25m2-full-noi-that-tai-177-cau-dien-gia-4-trieu-thang.01841275fc18) · [mở hai ghim](https://www.google.com/maps/dir/?api=1&origin=21.033,105.761832&destination=21.0095119,105.8290569&travelmode=driving) | 30 | 30–60 | 24–45 | 35–65 |
| Bắc Từ Liêm | 5/5 | [Ngõ 297 Trần Cung](https://trohanoi.com/ha-noi/bac-tu-liem/phong-tang-2-ngo-297-tran-cung-dieu-hoa-cua-so-gia-2-5-trieu.34043692ec2a) · [mở hai ghim](https://www.google.com/maps/dir/?api=1&origin=21.052799,105.788624&destination=21.0095119,105.8290569&travelmode=driving) | 25 | 26–55 | 22–50 | 30–60 |
| Tây Hồ | 4/5 | [Ngõ 535 Lạc Long Quân (thông ngõ 26 Xuân La, Hà Nội)](https://trohanoi.com/ha-noi/tay-ho/phong-xuan-la-3-3-trieu-thang-co-noi-that-khong-chung-chu-vao-o-ngay.2cef89317f70) · [mở hai ghim](https://www.google.com/maps/dir/?api=1&origin=21.069142,105.81203&destination=21.0095119,105.8290569&travelmode=driving) | 28 | 26–55 | 22–45 | 28–60 |

Ở độ phân giải phút người dùng nhìn thấy, HomeMatch nằm dưới đầu thấp của khoảng Google ở 2/6 tuyến buổi sáng, 0/6 buổi trưa và 4/6 buổi chiều. Đây là 6 tuyến lặp ở 3 giờ, cùng một đích. Không thể suy ra sai số hành trình thực tế, chất lượng xếp hạng toàn thành phố hay một hệ số bù cao điểm từ mẫu này.

Kiểm tra thêm 242 Đường Láng cho thấy Photon trả đúng số nhà, gần như trùng ghim, trong khi Google Maps gắn ghim gần số 244. Hai hệ thống tham chiếu có thể dùng vị trí lân cận. Với tin 177 Cầu Diễn, ứng viên Photon đầu tiên là một **ngõ** cách ghim khoảng 1,7 km, và Google nhận điểm xuất phát tại một địa danh ở Mỹ Đình. Với ngõ 32 Chùa Hà, ứng viên Photon đầu tiên lại thuộc Chùa Láng. Các đối chiếu này chưa xác định được cửa đúng, cũng chưa đủ để tự dịch chuyển ghim của người đăng. Photon và Valhalla cùng dựa trên OpenStreetMap, nên sự trùng khớp giữa hai dịch vụ chỉ là một nguồn chứng cứ.

Xe máy đã đo được đường từ cả 12 ghim bằng Valhalla. Link hai bánh trên Google Maps web desktop trong lần kiểm tra mở ở chế độ chọn phương tiện tốt nhất. Giao diện web di động thử nghiệm không cung cấp số ETA xe máy dùng được để so cặp. Google hướng dẫn bộ chọn giờ của ứng dụng tiêu dùng cho lái xe và phương tiện công cộng. Đối chiếu xe máy cao điểm, hành trình chiều về và thời gian đi thử thực tế vẫn để mở. [Trợ giúp Google Maps](https://support.google.com/maps/answer/6291839?co=GENIE.Platform%3DAndroid&hl=en) · [Phạm vi dịch vụ Routes API hai bánh](https://developers.google.com/maps/documentation/routes/coverage-two-wheeled)

## Ảnh hưởng tới sản phẩm

Thẻ tin trong chat và form dùng chung nhãn chỉ rõ thiếu tọa độ hoặc ghim nguồn còn cần xác minh cửa vào. Tuyến người dùng tự chọn có nhãn thời gian chưa xét giờ khởi hành và liên kết mở đúng hai ghim, đúng phương tiện yêu cầu trên Google Maps. Kết quả đối chiếu Google chỉ phục vụ lần đánh giá này. Hệ thống xếp hạng không nạp dữ liệu Google hay tên khu trong mẫu. Kiểm thử hoán đổi việc có hoặc thiếu ghim khi hồ sơ có trần đi lại HARD và xác nhận cùng năm URL, cùng thứ tự và trạng thái UNKNOWN.

Để xét lại quyết định xếp hạng, ưu tiên tập giữ riêng có cửa vào do người thuê hoặc chủ nhà xác nhận và thời gian hành trình thực đo, ghi rõ phương tiện, chiều đi, ngày giờ. Chấm mức bỏ sót và mức báo nhầm đạt trần thời gian theo từng phương tiện, so cặp thứ hạng trước/sau với cùng tập ứng viên. Cần giữ riêng trường hợp không đủ chứng cứ, kể cả khi dịch vụ trả về một ETA.

### Chạy lại phần nguồn mở

Từ gốc repo, truyền các khu bằng cách lặp `--area`. Ví dụ cho một khu:

```powershell
uv run --project backend --no-sync python tools/f02_audit_commute.py --area "Cầu Giấy" --destination 21.0095119 105.8290569 --ceiling 6000000 --mode CAR --mode MOTORBIKE --output "$env:TEMP/hm-commute-repeat.json"
```

Kết quả ghi theo thời điểm, gồm nguồn, URL tin, hạng, tọa độ nguồn nếu có, các ứng viên địa chỉ và tóm tắt tuyến. Các lần chạy mới có thể có tin khác. Đường dẫn nguồn không xác nhận tình trạng còn phòng.
