# F02 · Đối chiếu tin thật ngày 24/12/2026

**Giữ baseline.** Bản thử lấy được nhiều tin phù hợp hơn bản gốc trong mẫu đã chấm. Bộ thích ứng cũ bằng điểm này và tự xác nhận được nhiều hơn. Không có căn được định danh bởi một kho của bên quản lý. Chưa đạt điều kiện phát hành.

## Đo cái gì

Dùng [sáu ca chẩn đoán cũ](../f02-verification-1224/cases.json). Ba yêu cầu bắt buộc là địa bàn, giá thuê riêng tối đa và diện tích tối thiểu. Kiểm 39 file của bản cũ trong thư mục tạm theo [manifest](../f02-verification-1224/before.json). Trong mỗi đợt, các nhánh dùng chung nội dung mỗi HTTP request trong RAM, tối đa 4 lượt khám phá và 5 lượt chi tiết mỗi ca. Mỗi đợt có 47 request nguồn phân biệt. So trần lượt đọc, không giả định chi phí model bằng nhau.

Lần đầu 15:47 giờ Việt Nam, [tập trộn](../f02-bound-live/packet.json) gồm 26 URL và 28 cặp nhu cầu–URL, gồm cả tin đã đọc ngoài Top 5. Xem chứng cứ đã ẩn nhánh và thứ tự. Một AI đã tham gia phát triển gán [nhãn](../f02-bound-live/labels.csv) trước khi mở khóa thứ hạng. Một số tin đã thấy khi chẩn đoán. Nhãn P là đủ bằng chứng theo tin, U là chưa rõ, F là không đạt. Áp dụng cùng nhãn khi một tin có trong hai ca vì đã đối chiếu cả hai ngưỡng và địa bàn. Giá có điều kiện số người, mức giá riêng lẻ chưa rõ căn và tiền ngoại tệ quy đổi xấp xỉ sát trần đều giữ U. Diện tích chỉ có ở tiêu đề giữ U. SHA-256 của CSV khi khóa là `71EE6CB20C6439C4482E6454449D6A6D56DDE3F878B200743B70C6F03CBA35DE` trên Windows.

Lần sau 15:49 dùng lại nhãn. So [dấu băm trường nguồn và nội dung](packet.json), URL và danh sách ca khớp 26/26. Đây là chấm mù thứ hạng trên tập phát triển. Chưa có giám khảo thứ hai, tập holdout độc lập, bằng chứng lợi thế thống kê hay kết quả đối đầu với các sản phẩm khác.

| Nhánh | Vị trí hiển thị | Đủ ba HARD theo nhãn | URL đạt phân biệt | Máy tự xác nhận đúng | Lượt khám phá / chi tiết |
|---|---:|---:|---:|---:|---:|
| Baseline đóng băng | 17 | 3 | 3 | 1 | 14 / 18 |
| Baseline cây làm việc | 17 | 3 | 3 | 1 | 14 / 18 |
| Adaptive | 17 | 7 | 6 | 2 | 14 / 18 |
| Verified với đọc theo dòng | 18 | 7 | 6 | 1 | 14 / 20 |

Không quan sát HARD được cho đạt thiếu căn cứ hoặc tin vi phạm trong Top 5 theo nhãn này. 0 căn định danh trong cả bốn nhánh. Cùng một URL có thể góp một vị trí cho Hà Nội và một cho Cầu Giấy. Kết quả [máy chấm](score.json) và [thứ hạng, ngân sách, tình trạng nguồn](masked-key.json).

| Nhu cầu | Tin đủ theo nhãn cũ / adaptive / verified | Verified hiển thị | Verified tự xác nhận |
|---|---:|---:|---:|
| Hà Nội | 0 / 1 / 1 | 4 | 0 |
| TP.HCM | 0 / 1 / 1 | 5 | 1 |
| Hà Đông | 1 / 1 / 1 | 5 | 0 |
| Hải Phòng | 0 / 0 / 0 | 0 | 0 |
| Huế | 0 / 0 / 0 | 0 | 0 |
| Cầu Giấy | 2 / 4 / 4 | 4 | 0 |

Hai địa bàn rỗng chỉ phản ánh nguồn và ngân sách đã thử. Sáu vị trí đạt theo nhãn còn thiếu xác nhận máy đến từ năm URL [Trọ Hà Nội (trohanoi.com)](https://trohanoi.com/llms-full.txt) đánh dấu xuất xứ Facebook. Không mở quyền chuyển tiếp. Xem [đánh giá từng nguồn](../../docs/f02-source-permissions.md).

## Vì sao 0/18

1. [Lần cũ](../f02-verification-1224/final-paired.txt) chạy verified cấu trúc, cố ý tắt model. 18 là số vị trí hiển thị. Không thể suy ra không tìm thấy tin hữu ích. Đường đọc giữ giá theo tháng mà chưa xác nhận phạm vi người trả. Khi bật model, một con số khớp vẫn chỉ kế thừa trạng thái chưa rõ. Diện tích văn bản chỉ được dùng để phát hiện xung đột.
2. [Tái hiện](../f02-bound-live/score.json) có [hai lượt Gemini](../f02-bound-live/calls.json) tốn 461 và 1.379 token. Một phản hồi không hợp lệ. Log khi ấy thiếu mã lỗi cụ thể. Không suy diễn trường gây lỗi. Tái hiện riêng các lỗi số tiền phân nhóm, cắt một phần số, mã phòng và bằng chứng giao nhau bằng test.
3. Bản mới lập chỉ mục dòng đầy đủ từ nội dung. Với giá tháng đã đối chiếu, cần hai dòng khác nhau, ít nhất một dòng viết đầy đủ số tiền. Model chọn dòng nêu đơn vị nhà, giá và kỳ, dòng độc lập trong cùng bài ghi giá, diện tích và mã nếu có. Backend xác thực tham chiếu, số, phạm vi tin, tiêu đề và mâu thuẫn. Cùng một nhà đăng có thể lặp lại thông tin sai. Hai dòng không phải hai nguồn độc lập. Không thêm bộ từ khóa tiếng Việt. Dùng lại bộ nhận dạng đơn vị m².
4. [Một request cuối](calls.json) chạy gemini-3.1-flash-lite với chế độ chỉ kiểm theo dòng, 977 token, 1.187 ms. Tổng hai đợt 3 request, 2.817 token. Bốn dấu băm đã duyệt cho thử nghiệm sau khi rà nội dung, ngoài Git. Có tin bị loại khỏi tập được gửi vì chứa thông tin người đăng. [Tin eno.vn](https://eno.vn/listings/cmxzpmhjn000j01s2c8x2bick) căn hộ tại Tân Bình có mã cục bộ, 40 m², giá riêng 5 triệu đồng/tháng và phí dịch vụ tách riêng. Kiểm thử tổng tiền vẫn giữ chưa rõ. Không xác nhận trống hoặc giá ngoài thực tế.
5. Sau lượt model, siết kiểm tra số rời, mã cắt và bản ghi trùng UUID. Phát hiện phản hồi TP.HCM có nhà thuê theo ngày làm nguồn báo PARTIAL. Tách phạm vi dữ liệu thuê theo ngày khỏi lỗi cấu trúc, vẫn báo xung đột khi cùng ID khác kỳ. Đọc lại 20 thẻ trực tiếp, 15 thẻ thuê nhà tháng hợp lệ, không còn cờ invalid_card. Năm chi tiết trong tập chấm vẫn khớp băm, có hai dòng giá và hai dòng diện tích cho tin đạt. File kết quả giữ nguyên tín hiệu PARTIAL tại thời điểm đo. Không chạy lại Gemini sau các kiểm tra bổ sung này.

## Chạy lại

Dùng Python của backend, chạy từ gốc worktree. Đối chiếu số liệu đã lưu không tiêu tốn request.

```powershell
$b = 'backend/.venv/Scripts/python.exe'
& $b tools/f02_masked_score.py reports/f02-bound-live reports/f02-bound-live
& $b tools/f02_masked_score.py reports/f02-bound-live reports/f02-bound-final
$tmp = Join-Path $env:TEMP 'hm-f02-proof-1224'
& $b tools/f02_paired_sources.py --before $tmp --verify --cases reports/f02-verification-1224/cases.json --masked "$tmp/new-round"
```

Lệnh cuối cần bản sao backend/app gốc tại `$tmp/app`, mạng và thư mục đích mới. Mặc định 0 request Gemini. `--preview` dành cho người chấm cục bộ, tránh lưu log. `--approved-eno` nhận file ngoài Git chứa mỗi dòng một SHA-256 theo `digest([title, description])` sau khi đã kiểm quyền và dữ liệu cá nhân. Cần key riêng qua môi trường. Thêm `--review-only` giới hạn toàn lượt đo ở một request. Không dùng lại nhãn nếu dữ liệu thay đổi. Báo cáo chỉ giữ số liệu, liên kết, dấu băm và nhãn.

Để thử trong ứng dụng độc lập cần `F02_RESEARCH_ENGINE=verified`, `F02_MODEL_REVIEW=1` và nguồn được cấp phép trong `F02_MODEL_SOURCES`. Cờ nguồn trong ứng dụng có phạm vi rộng hơn file duyệt từng tin của benchmark. Giữ trống khi chưa được phép xử lý cả nguồn. Không thay đổi môi trường đang chạy.

## Tách ảnh hưởng của model

[Đo lại sau khi sửa kỳ giá](post-check.json) dùng riêng ca thứ hai của cases.json, cùng trần 4/5, 0 request Gemini. 7/7 URL trong tập hợp có dấu băm khớp với lần chấm. Nguồn TP.HCM chuyển từ PARTIAL trên bản đóng băng sang OK ở cả ba nhánh hiện tại. Verified vẫn hiển thị 5 tin và tự xác nhận 0 khi tắt model. Adaptive xác nhận 1. Lần chạy này đo ảnh hưởng tại TP.HCM, không cộng vào mẫu sáu ca.

## Lệnh và phạm vi kiểm tra

Dùng backend/.venv, PostgreSQL cục bộ riêng trên 127.0.0.1 cổng 55478, database homematch_test, MODEL_MODE=fixture. Không cài lại dependency. Không thử giao diện hoặc thay cấu hình localhost:3030.

```powershell
Set-Location backend
uv run --no-sync pytest -q -rs -p no:cacheprovider -m 'not live' tests ../tests/agent_evals --tb=line
```

Tại thư mục gốc đã chạy `docker compose config --quiet`, Ruff check và format --check trên 13 file Python đã chạm. Lệnh lấy số liệu live dùng `--masked`, `--approved-eno` và thêm `--review-only` cho đợt thứ hai. Khóa, HTML, body gốc và đầu ra thô model không lưu trong báo cáo.

Kết quả cuối 699 đạt, 2 bỏ qua vì cần FalkorDB, 13 ngoài marker, 1 cảnh báo Pydantic từ graphiti_core, 158,35 giây, exit 0. Ruff và cấu hình Compose đạt, exit 0. Đã dừng PostgreSQL thử nghiệm.
