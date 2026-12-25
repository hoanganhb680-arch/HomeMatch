# F02 · Một đối tượng thuê, nhiều câu dẫn chứng

Ngày 25/12/2026, giờ Hà Nội. Đối chứng là bản `linked` v8 chụp từ cây làm việc trước khi sửa. Ứng viên là `linked` v9. `corroborated` v7 vẫn là cấu hình mặc định. Không dùng kết quả này để kết luận v9 đã thắng v7. Chỉ chạy Qwen3.5 4B Q4 tại cổng 17827. Không dùng Gemini.

## Cách đọc kết quả

- Chỉ chấm việc đọc tin đã chọn và xếp Top 5 cho yêu cầu khu vực và tiền thuê riêng. Tối đa 10 lần mở chi tiết mỗi vùng, lấy theo thứ tự nguồn đến tối đa 6 tin trong 3.000 ký tự nguồn theo bộ lọc cũ. Có 35 tin từ 6 khu. Thử thứ tự gốc và đảo cả khi nhập hàng đợi lẫn lúc đưa nội dung vào các ô của mô hình. Mỗi thứ tự có một lần đủ lượt và ba lần lần lượt bỏ lời gọi 1, 2, 3. Mỗi lần bỏ đều tính vào trần ba lượt. Giữ tối đa 240 token đầu ra mỗi lần đọc, timeout HTTP 6 giây và giới hạn ngoài 7 giây. Dùng lại phản hồi cùng gói chính xác trong cùng bản để đo lỗi có kiểm soát. Đây là số cơ hội lặp lại trên cùng tập nhỏ, không phải các mẫu độc lập hoặc số phòng vật lý.
- Chỉ tính đúng khi tin trong Top 5 được gắn `MATCHES_LISTING` và nhãn cho phép. Mẫu số tối đa năm tin đúng mỗi lượt. Tin địa lý chưa rõ được phép xuất hiện trong nhóm cần xác minh, không được tính đạt. Có lưu riêng số tin xác minh được trước khi cắt Top 5. Mất lượt do thí nghiệm khác lỗi truyền phát sinh ngoài dự kiến. Không suy ra latency từ các lượt phát lại.
- Nguồn [Trọ Hà Nội](https://trohanoi.com/llms-full.txt). Các tệp nhãn chứa URL gốc, thời điểm quan sát, hash của tiêu đề, thân bài và giá, cùng số lượt đọc. Không lưu HTML hoặc thân tin. Nhãn do cùng một trợ lý AI đặt trước khi xem đầu ra của tập mới, không đưa vào prompt. Đây chưa phải chấm mù có người duyệt độc lập. Hà Nội chỉ là địa bàn thử nghiệm.
- Thanh Xuân là hồi quy, Cầu Giấy và Hai Bà Trưng dùng để điều tra sai sót về phí. Tây Hồ chuyển thành hồi quy khi phát hiện lỗi địa lý. Ba Đình dùng để đối chiếu độ ổn định. Hoàng Mai là tập giữ riêng cuối, cả sáu tin đều là tin dương. Các ca âm khó nằm ở các tập còn lại và bộ tổng hợp. Không ngoại suy từ sáu tin này sang toàn thị trường.

## Kết quả tin thật

| Địa bàn | HARD đúng đủ lượt v8 → v9 | HARD đúng mất lượt v8 → v9 | HARD sai v8 → v9 | Cặp đổi thành viên Top 5 v8 → v9 |
|---|---:|---:|---:|---:|
| [Thanh Xuân](thanhxuan.json) | 8 → 8/8 | 12 → 24/24 | 5 → 0 | 3 → 0 |
| [Cầu Giấy](caugiay.json) | 2 → 4/6 | 11 → 12/18 | 0 → 0 | 2 → 0 |
| [Ba Đình](badinh.json) | 10 → 10/10 | 30 → 30/30 | 0 → 0 | 1 → 0 |
| [Hai Bà Trưng](haiba.json) | 4 → 10/10 | 12 → 30/30 | 0 → 0 | 0 → 0 |
| [Tây Hồ](tayho.json) | 6 → 8/8 | 18 → 24/24 | 8 → 0 | 1 → 0 |
| [Hoàng Mai](hoangmai.json) | 9 → 10/10 | 28 → 30/30 | 0 → 0 | 3 → 3 |
| Gộp các lần chạy | 39 → 50/52 | 111 → 150/156 | 13 → 0 | 10 → 3 |

[Kim Giang](https://trohanoi.com/ha-noi/thanh-xuan/phong-tro-full-do-2-5-trieu-tai-kim-giang-thanh-xuan-ban-cong-rong.da29a1382f5b) có miễn một kỳ tiền phòng. V8 gắn đạt 5/8 lần, v9 không gắn đạt lần nào. Một tin khác có hai tên hành chính cùng tồn tại ở cấp phường và quận trong hai phiên bản danh mục. V8 báo đạt cả 8 lần. V9 giữ tin với `NEEDS_VERIFICATION` và thiếu `location.area`. Đây là cách xử lý bảo thủ khi không có bảng đối chiếu địa giới giữa hai phiên bản.

Trên cả sáu nhóm có 144 lượt logic mỗi bản, gồm 36 lần mất lượt có chủ đích. Không có lỗi vận chuyển ngoài dự kiến trong bảng tin thật cuối. Các bước sửa được kiểm tra lần lượt theo nhánh chịu ảnh hưởng. Thanh Xuân và Ba Đình được đối chiếu lại thông tin địa lý sau thay đổi, không đổi kết luận. [Manifest](manifest.json) ghi hash bản đối chứng, mã cuối và bộ đo.

Hoàng Mai đủ năm vị trí qua cả tám lần nhưng thành viên thay đổi ở 3/4 cặp đảo thứ tự. Một tin có cọc và kỳ thanh toán bị model gắn giá có giới hạn ở một số lượt. Tại Cầu Giấy, một tin 4 triệu có nhiều phí theo người vẫn bị giữ lại cả tám lượt do thiếu xác nhận riêng cho các đơn giá. Bản thử trước đó từng đọc được tin này nhưng bỏ cả bốn tin có phí ở Hai Bà Trưng. Không dùng kết quả tốt nhất của từng cấu hình để ghép thành điểm chung.

## Kiểm tra tiếng Việt và tiếng Anh

| Bộ | Đúng khi đủ lượt v8 → v9 | Đúng khi mất một lượt v8 → v9 | HARD sai chung v8 → v9 |
|---|---:|---:|---:|
| [Câu khác nhau](../f02-linked/renewal.json) | 4 → 6/6 | 15 → 18/18 | 0 → 0 |
| [Ca khó cũ](../f02-linked/probe.json) | 11 → 12/12 | 12 → 35/36 | 0 → 0 |
| [Tổ hợp mới](new.json) | 2 → 5/6 | 0 → 16/18 | 8 → 0 |
| [Tập giữ riêng](unseen.json) | 6 → 5/6 | 6 → 15/18 | 1 → 0 |

Hai hàng đầu dùng file đo v8 trước đó. Ở tổ hợp mới, v8 có một timeout ngoài dự kiến. Trên tập giữ riêng, v9 bỏ sót một phòng có ưu đãi internet ở thứ tự đảo, kể cả khi đủ lượt. Trên tổ hợp mới, một lượt đọc nhầm căn có hai giường là thuê ghép. Một ca cũ bị nhầm phạm vi phí nước. Không bỏ qua phiếu phản đối để lấy điểm. Các lỗi này cản trở việc nâng bản mặc định.

## Vì sao thay đổi

- V8 dùng chỉ số câu như mã căn. V9 kiểm riêng quan hệ một đề nghị thuê, sau đó xác minh trích dẫn trong chính bài đó. Ưu tiên đoạn chứa giá, tiếp đến đoạn được chỉ ra độc lập, rồi thứ tự xuất hiện. Không ghép thuộc tính giữa các tin. Khi có bằng chứng nhiều đối tượng, giá thay đổi, giao dịch đã kết thúc hoặc quan hệ chưa rõ, không nâng thành đạt. Một trích dẫn đúng nguyên văn vẫn có thể bị model diễn giải sai.
- Mô hình xem cả tiêu đề, điều khoản ở các câu khác và cập nhật cuối. Một tin có nhiều đơn giá cần phân biệt dịch vụ và giá thuê, độc lập với việc có ưu đãi hay không. Điều kiện số học và trích dẫn giới hạn những gì được xét. Hai giá thuê tháng cạnh tranh không được xác nhận bằng phiếu dịch vụ. Không thêm từ khóa tiếng Việt, regex, tên khu, URL hay mã tin vào đường quyết định.
- Bước kiểm tra giá là bắt buộc cho nhánh này. Nếu mất lần đọc đầu, thử lại đúng một lần trong ngân sách cũ, có khóa riêng cho lần truyền và có thể khôi phục từ receipt. Kết luận chưa rõ hoặc dữ liệu trả về sai hợp đồng không mua thêm phiếu. Chứng cứ được gắn phiên bản để tách cache cũ. Tin đủ điều kiện không bị chuyển sang đường đọc khác chỉ vì ở cạnh tin thiếu giá. Đổi lại, các tin còn lại có thể phải chờ xác minh. Yêu cầu ở ghép, tổng phí và tin nhiều căn ngoài phạm vi phép đo này.

## Chạy lại từ thư mục gốc

```powershell
$py=(Resolve-Path backend/.venv/Scripts/python.exe).Path
$r="reports/f02-evidence-9"
$b="$env:TEMP/hm-evidence-9"
$env:PYTHONPATH="backend;backend/tests;reports/f02-tenure-1225;tools"
& $py "$r/score.py"
& $py reports/f02-linked/score.py reports/f02-linked/recurring.jsonl "$r/probe-after.jsonl" reports/f02-linked/renewal-v8.jsonl "$r/renewal-after.jsonl" "$r/new-before.jsonl" "$r/new-after.jsonl" "$r/unseen-before.jsonl" "$r/unseen-after.jsonl"
& $py reports/f02-linked/trial.py linked "$r/unseen.json"
& $py "$r/paired.py" $b hoangmai "Hoàng Mai" 6000000 --variant after
```

Chấm lại tệp có sẵn không cần Qwen hay snapshot. Để chạy cặp live cần bản v8 trong thư mục tạm đã chụp và Qwen đang chạy. Lần thu mẫu dùng `--inspect` với tên tập mới để khóa nội dung rồi gắn nhãn. Bộ chạy từ chối chấm nếu hash hoặc thứ tự thay đổi. Không dùng lại nhãn cũ cho tin đã sửa. Việc xác minh nguồn chỉ nói về bài đăng, không xác nhận phòng còn trống.
