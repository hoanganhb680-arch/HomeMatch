# Chọn lượt đọc có thể thay đổi Top 5

Quyết định ngày 10/12/2026 là giữ `baseline` trên cổng 13045. Bộ thích ứng dùng ngân sách đúng quy định. Lượt chạy này chưa chứng minh nó tìm được thêm căn có đủ bằng chứng cho từng điều kiện HARD.

## Bản thử

Sau mỗi hành động, runner thử xếp lại ứng viên đang chờ đọc với năm kết quả hiện tại bằng cùng hàm xếp hạng. Phép thử giả sử có thể xác minh các dữ kiện còn thiếu của ứng viên và giữ nguyên mâu thuẫn, giá trị khác biệt đã quan sát. Ước tính này chỉ dùng để quyết định đọc trang nào tiếp. Thuật toán thử cả nhánh mới, ưu tiên tác vụ trả tồn kho có định danh từng căn và thu hồi điểm của nhánh ban đầu khi bằng chứng sau đó mất hiệu lực. Đây là ước tính lạc quan. Chưa có mô hình dự báo xác suất nhà đăng thực sự cung cấp dữ kiện còn thiếu.

## Nguồn và phạm vi phép đo

OpenAPI GiayToNha trả HTTP 200, danh sách tin Hà Nội trả 401 khi thiếu khóa. Đã kiểm tra cấu hình worker, môi trường shell và các file môi trường local dự án. Chưa có khóa, workspace và URL được chủ kho cấp. API cung cấp thông tin còn trống theo hợp đồng của nguồn và mã `units[].id`. Chế độ embed công khai phục vụ hiển thị trong khung của nhà cung cấp. Quyền thu thập, lưu và chấm dữ liệu riêng phải phù hợp với thỏa thuận của workspace. [Tài liệu nhà cung cấp](https://giaytonha.com/developers/) · [Danh mục nguồn](../../../docs/f02-source-permissions.md)

Cả bốn phương án dùng cùng snapshot và ngân sách cho mỗi kịch bản, tối đa 8 lượt khám phá, 20 lượt đọc chi tiết và 45 giây pha đọc. Capture dùng chung phản hồi của nguồn cho cùng request. Số lượt dưới đây là chi phí tính cho từng nhánh, kể cả phản hồi dùng lại. Không dùng thời gian replay để so độ trễ mạng. Không gọi model. Đối chứng gồm commit đã đóng băng, bản baseline đang phục vụ, runner luân phiên và runner thích ứng mới.

| Tập | Phương án | Vị trí có tin | Ca đủ 5 tin | Khám phá | Chi tiết |
|---|---|---:|---:|---:|---:|
| 12 dev | Đóng băng / đang phục vụ, mỗi bản | 36 | 6 | 43 | 121 |
| 12 dev | Luân phiên / thích ứng, mỗi bản | 47 | 9 | 96 | 240 |
| 24 holdout | Đóng băng / đang phục vụ, mỗi bản | 64 | 10 | 84 | 212 |
| 24 holdout | Luân phiên / thích ứng, mỗi bản | 89 | 17 | 192 | 480 |

Luân phiên và thích ứng cho đúng cùng thứ tự URL ở 21/24 kịch bản holdout. Mỗi phương án có 3 vị trí chứa URL nằm ngoài danh sách phương án kia khi cộng theo kịch bản. Long Biên ở mức tối đa 5 triệu có 0 tin ưu tiên ở cả bốn phương án. [Nhật ký](runs.jsonl) · [Chi phí, trạng thái nguồn](collection.jsonl)

## Chấm mù chẩn đoán

Trước khi mở thứ hạng, chọn 3 kịch bản holdout theo thứ tự hash cố định, hợp Top 5 của ba phương án đang so và thêm một ứng viên ngoài hợp Top mỗi kịch bản. Gói chỉ chứa nhu cầu, từng điều kiện và dữ kiện nhà đăng. Codex đọc gói và ghi nhãn từng HARD cùng căn cứ trước khi mở ánh xạ chiến lược. Người chấm đồng thời tham gia viết code, nên đây là chẩn đoán nội bộ. Mẫu ẩn hạng (tệp cục bộ `review-sample.json`) · [Nhãn trước khi mở hạng](review-grades.jsonl)

| Nhu cầu | Quan sát đã chấm | Số thẻ Top ở từng phương án | Dữ kiện còn thiếu |
|---|---:|---:|---|
| Ba Đình, lối vào xe ba bánh | 6 | 5 | Khả năng đưa xe đến cửa. Tin ngoài Top ghi Hoàng Mai. |
| Thanh Trì, cọc tối đa 2 triệu và trả thuê hàng tháng | 2 | 1 | Mức cọc và kỳ thanh toán. Giá theo tháng chưa xác nhận kỳ trả tiền. |
| Cầu Giấy, nhận phòng ngày 5 tháng tới | 6 | 5 | Xác nhận ngày vào ở cho căn cụ thể. |

Cả ba phương án có 11 vị trí trong mẫu, cả 11 thiếu ít nhất một điều kiện và 0 căn có mã được xác minh đạt đủ HARD. Chấm theo dữ kiện thu được, chưa có xác nhận trực tiếp từ chủ nhà.

Toàn bộ 144 lượt thu được 2.918 cặp nhu cầu–tin và 476 URL khác nhau, tất cả quan sát trong gói đến từ Trọ Hà Nội. 394 URL giao nhau giữa dev và holdout. Chưa có mã căn hoặc nhãn độc lập toàn bộ holdout. Gate trả `promote=false`, điểm chênh lệch và khoảng tin cậy để trống. Hai bản mới có cùng số vị trí có tin trên holdout; để chọn chính sách, cần đo số căn đạt bằng chứng ở cùng ngân sách. [Gate](release.json)

## Tái lập

Chạy từ gốc worktree có commit baseline ghi trong protocol. Dùng thư mục mới cho đợt thu khác để giữ nguyên mẫu đã chấm.

```powershell
uv run --project backend --no-sync python tools/f02_scheduler_eval.py --serving-comparison --output <thu-muc-moi>
uv run --project backend --no-sync python -m tools.f02_review_sample <thu-muc-moi>
uv run --project backend --no-sync python -m tools.f02_review_sample reports/f02-research-engine/top5-impact --grades reports/f02-research-engine/top5-impact/review-grades.jsonl
uv run --project backend --no-sync python tools/f02_scheduler_eval.py --score-only --output reports/f02-research-engine/top5-impact
```

Chỉ dùng `--authorized-inventory` với workspace có quyền benchmark và giữ dữ liệu. Truyền thư mục kết quả riêng ngoài repo, khóa chỉ đọc giới hạn trong workspace và mẫu URL của chủ kho. Luân phiên và thích ứng khi đó có cùng adapter kho căn. So với bộ cũ đo cả tác động thay nguồn lẫn thay chính sách. Giới hạn lưu phải theo quyền workspace. Ca có tranh chấp HARD và nhận diện trùng cần giám khảo độc lập trước khi phát hành.
