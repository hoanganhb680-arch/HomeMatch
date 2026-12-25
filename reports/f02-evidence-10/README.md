# P02 · Qwen đọc một tin và đọc theo nhóm

Ngày 25/12/2026. Thử nghiệm local Qwen3.5 4B Q4, không gọi Gemini. So sánh linked v9 đã chụp trước khi sửa với ứng viên linked v10. Chưa thay bản mặc định corroborated v7. Các phép thử bên dưới chỉ đo đọc tin, xác minh và Top 5 trên các tài liệu được đưa vào hàng đợi.

## Khác biệt và giới hạn

- Đánh số câu trong lượt kiểm tra giá thuê và giữ nguyên thứ tự, kể cả cập nhật cuối bài. Với đúng một biểu thức giá tháng, chỉ đến dòng chứa số tiền để model phân biệt đối tượng cho thuê và kỳ thanh toán. Không chọn thay khi mơ hồ. Không có quy tắc dựa vào từ tiếng Việt, khu vực, giá mẫu hay mã tin. Dùng lại bộ phân tích số tiền hiện có. Tăng phiên bản để không nhận lại quyết định cũ.
- Phép thử đổi cấu trúc phản hồi riêng theo từng tin trong nhóm nhiều phí làm kết quả kém ổn định. Ví dụ ở Hai Bà Trưng, một lần thử xác minh được 2/6 tin và khi đảo thứ tự được 6/6. Đã bỏ thay đổi đó. V10 giữ nguyên đường đọc nhiều khoản tiền của v9 khi có khoản phụ cần kiểm. Không quy kết việc Qwen hiểu sai cho duy nhất một trường hay một câu lệnh.
- Mỗi job tối đa ba lượt, 240 token sinh mỗi lượt, 3.000 ký tự nguồn, HTTP 6 giây và hạn ngoài 7 giây mỗi lần. Hai chiều nhập và hoán đổi nội dung giữa các vị trí lúc gọi thật. Mỗi chiều chạy đủ, rồi bỏ lần lượt lời gọi 1, 2, 3. Bỏ lượt vẫn tính vào giới hạn. Có phát lại gói giống hệt trong cùng thử nghiệm nên đây là các cơ hội lặp lại, không phải mẫu độc lập. Không dùng số đo này để kết luận tốc độ.

## Tập tổng hợp

[12 tin mới](holdout.json) đã có nhãn trước khi sửa, 6 dương, 6 âm. Mỗi nhóm 6 tin có ba tin dương. Mẫu số chỉ tính vị trí dương kỳ vọng. HARD sai được đếm riêng. Nhãn do cùng một trợ lý lập, không có giám khảo độc lập.

| Bộ | HARD đúng đủ lượt v9 → v10 | HARD đúng thiếu lượt | HARD sai đủ lượt | HARD sai thiếu lượt |
|---|---:|---:|---:|---:|
| Mới | 11 → 11/12 | 33 → 33/36 | 2 → 1 | 7 → 7 |
| Hồi quy new | 5 → 6/6 | 16 → 18/18 | 0 → 0 | 0 → 0 |
| Hồi quy unseen | 5 → 5/6 | 15 → 15/18 | 0 → 0 | 0 → 0 |
| Hồi quy renewal | 6 → 6/6 | 18 → 18/18 | 0 → 0 | 0 → 0 |

V9 có một timeout ngoài dự kiến ở nhóm conditions đủ lượt, v10 không gặp. Không thể quy giảm một lỗi cho thay đổi code. Trên nhóm roles, tin bán từng giường được duyệt sai ở chiều gốc nhưng bị loại khi đảo thứ tự. Với lỗi mất lượt còn lọt tin đã giao phòng, giá ưu đãi có điều kiện và người đi tìm phòng. Cả tám cặp hoán vị của tập mới đổi thành viên.

### Đối chứng từng tin

[Chạy từng tin](solo.jsonl) với cùng bộ đọc và [quyết định từng lượt](solo-votes.json) cho 8/12 phân loại đúng, 29 lần suy luận thành công, không mất lượt. Đây là thí nghiệm chẩn đoán tốn nhiều job hơn, không cộng vào điểm so sánh cùng ngân sách. Bộ thử cũ gán tiêu đề chung “Private flat” và loại căn hộ, kể cả khi thân tin mô tả giao dịch khác. Chỉ lượt đầu được xem tiêu đề. Hai lượt còn lại đọc thân tin riêng và vẫn có thể sai giống nhau.

| Tin, chỉ số từ 0 | Lỗi đọc riêng |
|---|---|
| conditions 0 | Phí Wi-Fi bị gán vào tiền thuê, bỏ sót phòng nguyên căn |
| conditions 3 | Ưu đãi một kỳ khi trả cả năm được coi là giá thường |
| conditions 5 | Bỏ qua cập nhật đã giao chìa khóa và ngừng hẹn |
| roles 2 | Từng giường cho thuê riêng bị coi là giá cả phòng |

[Chỉ bỏ ràng buộc đầu ra ở lượt cuối](counterparty.jsonl) và giữ nguyên hai message của local_counterparty. Các trường hợp conditions 3, conditions 5, roles 2 vẫn lần lượt ra ROOM/REGULAR, HOME/REGULAR, ROOM/REGULAR. Với [câu hỏi mở bằng tiếng Việt](plain.jsonl), model nêu được cả ba chi tiết quyết định nhưng lại tự suy diễn ở roles 5 và mô tả mâu thuẫn phí Wi-Fi của conditions 0. Câu hỏi mở thay đổi đồng thời cách hỏi, ngôn ngữ và cách trình bày dữ liệu. Không quy kết nguyên nhân cho việc dùng tiếng Anh hay JSON riêng lẻ. Các ca đã được mở nhãn để chẩn đoán, từ đây chỉ dùng làm hồi quy.

[Đối chứng chỉ thay lời hướng dẫn](prompt-control.jsonl) tại bước cuối, mỗi thân tin chạy riêng hai lần với cùng cách đánh số câu, trường dữ liệu, model và giới hạn. Cách hỏi tiếng Việt xác định đúng việc ngừng nhận khách ở conditions 5 và chuyển CLOSED thành SHARE ở conditions 1. Nó vẫn trả ROOM và REGULAR cho tin từng giường và tin ưu đãi. Tại roles 4, billing lại chuyển từ LIMITED sang REGULAR dù kind vẫn là CONDITIONAL. Không đưa bản thử này vào ứng dụng. Chưa có bằng chứng rằng chỉ dịch prompt hoặc bỏ schema sẽ giải quyết triệt để. Các đối chứng chẩn đoán dùng lượt local riêng, không bổ sung lời gọi vào job benchmark.

## Tin thật

[Trọ Hà Nội](https://trohanoi.com/llms-full.txt), 31 bài lọt bộ lọc một giá tại sáu khu. Chỉ tính HARD đúng trong tối đa năm vị trí ở mỗi lượt. Giữ nguyên mã tin, thời điểm, URL và hash nội dung, không lưu thân bài. Bốn khu dùng nhãn và kết quả v9 từ [lần trước](../f02-evidence-9/README.md), hai khu [Đống Đa](dongda.json) và [Hà Đông](hadong.json) chạy lại cả hai bản. Bốn trong sáu bài Đống Đa có thể trùng các đợt thí điểm cũ. Hà Đông chỉ chấm được 1/8 bài mở chi tiết. Long Biên không thu được bài ở lần này, không tính vào mẫu. Không coi bảy bài dương ở hai khu bổ sung là bằng chứng bao phủ thị trường hay thử mù hoàn toàn.

| Chỉ số qua 48 job cho mỗi bản | v9 | v10 |
|---|---:|---:|
| Đạt đúng khi đủ lượt | 44/46 | 44/46 |
| Đạt đúng khi bỏ một lượt | 132/138 | 132/138 |
| Đạt sai trong Top 5 | 0 | 0 |
| Lượt xác minh đúng trước khi cắt Top 5 | 189/208 | 192/208 |
| Cặp đổi thành viên khi đảo thứ tự | 3/24 | 0/24 |
| Tổng lượt tính phí theo ngân sách, gồm 36 lượt cố ý bỏ | 144 | 144 |

Chênh lệch đến từ Hoàng Mai. Vẫn có một bài ở Cầu Giấy và một bài ở Đống Đa chưa phân biệt được giá thuê với khoản phụ. Tin miễn một kỳ ở Thanh Xuân không được gắn đạt trong cả tám lần ở mỗi bản. Không dùng các lần lặp để suy ra số căn độc lập, tình trạng còn trống hay recall toàn nguồn.

## Chạy lại

```powershell
$py=(Resolve-Path backend/.venv/Scripts/python.exe).Path
$r="reports/f02-evidence-10"
$b="$env:TEMP/hm-evidence-10"
$env:PYTHONPATH="backend;backend/tests;reports/f02-tenure-1225;tools"
& $py "$r/compare.py"
& $py reports/f02-linked/trial.py linked "$r/holdout.json" --trace
& $py "$r/isolate.py" "$r/holdout.json" --trace
& $py "$r/plain.py"
& $py "$r/plain.py" --counterparty
& $py "$r/prompt_control.py"
& $py "$r/paired.py" $b dongda "Đống Đa" 6000000
& $py "$r/paired.py" $b haiba "Hai Bà Trưng" 6000000 --variant after --labels reports/f02-evidence-9
```

Chấm log có sẵn chỉ cần compare.py. Script kiểm tra đủ nhóm và ma trận thứ tự × lỗi. Chạy live cần llama-server cổng 17827. Chạy tin thật cần bản v9 tạm ở máy đã thu mẫu, từ chối chấm lại khi thứ tự hoặc hash bài thay đổi. Không dùng --trace với bài thật.
