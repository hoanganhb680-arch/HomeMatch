# F02 · Thử tìm đa nguồn ngày 24/12/2026

**Giữ cấu hình mặc định cũ.** Nhánh federated tìm được các bản đăng thay thế có thông tin diện tích tốt hơn. Chưa chứng minh được có thêm căn đạt yêu cầu. Không bật thu thập Facebook hoặc đổi dịch vụ đang chạy.

## Homigo vận hành thế nào?

[Tác giả mô tả trên Viblo](https://viblo.asia/p/crawl-100000-tin-phong-tro-moi-tuan-va-phan-tich-bang-gemini-ai-K9Vy8Yd5LQR) hệ thống thu thập trước theo nhóm bằng trình duyệt tự động, kết hợp bộ đọc riêng cho Chợ Tốt và Batdongsan. Gemini chuẩn hóa trường dữ liệu. MongoDB lưu kết quả có chỉ mục để lọc và phân trang bằng con trỏ. Người thuê tìm trên kho tổng hợp. Số hơn 100.000 tin mỗi tuần do tác giả báo cáo tính cho tất cả các nguồn. Không thể dùng số này làm số căn phân biệt.

[Trang giới thiệu](https://home.homigo.life/) tự công bố hơn 500 nhóm. Chưa có danh mục kiểm toán từng nhóm hoặc số liệu thu hồi độc lập. Bản được công cụ tìm kiếm lập chỉ mục của [trang chính](https://homigo.life/) hiển thị thông báo đóng website do thiếu kinh phí. Khi thử lại trực tiếp từ máy, kết nối không thành công. Không suy ra tình trạng ứng dụng hay nguyên nhân chi phí cụ thể.

HomeMatch áp dụng việc tách bộ đọc theo từng nguồn, chuẩn hóa dữ kiện, truy vấn theo nhiều hướng và loại đọc trùng trong job. [Meta yêu cầu quyền cho truy cập tự động](https://about.fb.com/news/2021/04/how-we-combat-scraping/). [Điều khoản Homigo](https://homigo.life/terms-of-use) cũng giới hạn thu thập hàng loạt. Không có thỏa thuận đồng bộ nội dung nên chưa tạo kho bài bên thứ ba. [API Hausto](https://www.hausto.com/llms.txt) công bố cách dùng cho agent. Chỉ đọc danh mục và trang chi tiết chính chủ của dịch vụ, không theo liên kết tới người đăng. [Phạm vi nguồn](../../docs/f02-source-permissions.md).

## Thực nghiệm

[Manifest trước sửa](before.sha256) khóa nội dung Python trong worktree đang phát triển, kể cả file chưa commit. Dùng hai lịch cũ trên mã đóng băng, cùng hạn mức 5 lượt khám phá, 6 chi tiết mỗi nhu cầu và 0 lượt model. Dùng chung phản hồi HTTP thật trong RAM theo phương thức, URL, payload và Accept trong mỗi đợt. Mỗi nhánh được tính lượt riêng. Không dùng thời gian chạy lại làm độ trễ sản phẩm. Máy chấm theo ba HARD gồm địa bàn, trần tiền thuê riêng và diện tích tối thiểu. Không chấm độc lập bằng người và không gọi đây là chấm mù.

| Tập | Lịch | Vị trí Top 5 | Đạt địa bàn và diện tích | Đạt cả ba | Lượt khám phá | Lượt chi tiết |
|---|---|---:|---:|---:|---:|---:|
| [8 ca hồi quy](final.json) | Baseline | 29 | 7 | 4 | 19 | 36 |
| | Adaptive | 30 | 9 | 4 | 19 | 36 |
| | Federated | 30 | 16 | 4 | 25 | 36 |
| [6 truy vấn khác](fresh.json) | Baseline | 20 | 0 | 0 | 14 | 30 |
| | Adaptive | 20 | 3 | 1 | 14 | 30 |
| | Federated | 20 | 4 | 1 | 19 | 30 |

Hai đợt có 73 và 57 yêu cầu HTTP duy nhất tương ứng, chưa tính các vòng phát triển. Sáu truy vấn khác được đặt sau khi sửa trên tám ca đầu, có thể trùng cụm nhà và được chạy trước khi gộp hàm lập lại kế hoạch tùy chọn. Không có model trong các lần đo. Các URL của từng tin và kết luận theo từng trường nằm trong mục top của hai tệp.

- Federated có 50 vị trí với 49 URL phân biệt. So Adaptive, thêm 8 URL Hausto và mất 8 URL cũ. Cả 8 vị trí mới ở TP.HCM đều có địa bàn và diện tích. [Ví dụ 68 m²](https://www.hausto.com/property/8e496fff-020f-45b6-b7af-55d433ab655a) niêm yết 17,5 triệu. Chưa có bằng chứng độc lập về phạm vi thuê cả căn. 38/50 vị trí của mỗi nhánh còn thiếu căn cứ ngân sách. Không có ID căn đủ thẩm quyền trong Top 5.
- Có 19 vị trí do Trọ Hà Nội ghi xuất xứ Facebook, [ví dụ ở Thanh Xuân](https://trohanoi.com/ha-noi/thanh-xuan/phong-30m2-day-du-noi-that-tai-ngo-1-bui-xuong-trach-gia-4-8-trieu.d6dea7cd49c5). Số bài gốc Facebook được đọc trực tiếp là 0. Không biết số nhóm. Long Biên, Hải Phòng và Khánh Hòa đều chưa có kết quả. Hai lượt eno.vn ở đợt 8 ca trả dữ liệu một phần trên nhánh thử.
- Không có URL trùng trong cùng Top 5 hay trường DIFFERS do máy ghi trong kết quả cuối. Không đủ bằng chứng tuyên bố không có trùng căn hoặc sai ngữ nghĩa. Chưa chạy đối chứng Deep Research.
- [Thử lần đầu](trial.json) và [kiểm lại](retest.json) bộc lộ thẻ từ danh mục liên quan bị loại trước bước đọc, rồi nhánh phụ chiếm lượt của địa bàn chính. Đã chuyển kiểm tra sang trang chi tiết, bảo vệ lượt đọc trực tiếp và thêm test. Hausto làm tròn giá theo 0,1 triệu trên trang chi tiết, ví dụ [21,25 triệu hiển thị 21,3 triệu](https://www.hausto.com/property/1fda4f71-0d93-4ec6-8973-695671fbc478). Giữ giá nguyên VNĐ, chỉ đối chiếu cách hiển thị và từ chối mâu thuẫn. [Lần so trước khi dừng tìm khi hết lượt chi tiết](comparison.json) tốn thêm một lượt tại Đà Nẵng.

## Kiểm tra số liệu offline

Chạy `backend/.venv/Scripts/python.exe tools/f02_federated_score.py reports/f02-multisource/final.json reports/f02-multisource/fresh.json` để tính lại số URL, vị trí, lượt đọc và số trường có căn cứ. Công cụ kiểm tra ghép cặp, giới hạn, URL trùng, vi phạm đã biết và kết luận thiếu căn cứ theo dữ liệu máy. Không suy ra độ chính xác của nội dung nguồn.

## Tái lập trên máy kiểm thử

Từ gốc worktree PowerShell, cần bản đóng băng có thư mục old/app trong TEMP. Công cụ kiểm tra băm trước khi chạy. Không lưu HTML hay nội dung MCP thô. Dữ liệu trực tuyến thay đổi theo thời gian.

```powershell
$d = Join-Path $env:TEMP 'hm-f02-multi-v1'
$rp = 'reports/f02-multisource'
$env:PYTHONUTF8 = '1'
& backend/.venv/Scripts/python.exe tools/f02_federated_trial.py --live --snapshot $d --output "$rp/next.json"
& backend/.venv/Scripts/python.exe tools/f02_federated_trial.py --live --snapshot $d --cases "$rp/independent-queries.json" --output "$rp/next-fresh.json"
```

Chỉ bật `F02_RESEARCH_ENGINE=federated` để thử. Đặt lại `baseline` để quay về lịch mặc định. Cấu hình SearXNG và planner là tùy chọn, đã kiểm tra bằng test hợp đồng offline. Benchmark chỉ đo các kênh trực tiếp, không có SearXNG, Gemini hay kho tin riêng. Chưa thử qua toàn bộ worker và giao diện.
