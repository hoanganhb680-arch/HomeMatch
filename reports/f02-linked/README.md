# HomeMatch · Kiểm chứng F01 và F02 linked · 25/12/2026

**Giữ corroborated v7 làm mặc định.** Nhánh thử nghiệm F02_READER_POLICY=linked dùng phiên bản bằng chứng 8. Checkout hiện tại gồm sửa đổi sẵn có trên main a1b8ea3. Đã chụp 55 tệp Python của cây trước sửa và kiểm tra lại hàm băm trong [manifest](manifest.json). Git HEAD riêng lẻ không tái tạo được bản đó.

## Điều đã thay đổi

- F01 tôn trọng Retry-After của Gemini với 429 và 503, gồm số giây hoặc thời điểm HTTP. Trạng thái chờ do dịch vụ yêu cầu độc lập với bộ đếm 503. Tài khoản khác đang nhận phản hồi thành công không làm mất khoảng chờ của cùng cấu hình model. Không đổi khóa, không tăng giới hạn thử lại. Hai ca giả lập HTTP thất bại trước sửa đều qua sau sửa, kiểm tra cả số lần gửi và việc không tạo job.
- Các vòng đọc trong cùng tiến trình dùng chung client HTTP và hàng đợi vào Qwen. Tài nguyên được cấp trước khi đặt chỗ cho lần gọi, sau đó kiểm tra lại quyền, lease, deadline và ngân sách. Hủy khi còn chờ không tạo lượt giả. Giới hạn tổng của job vẫn bao gồm thời gian đợi. Không đồng bộ giữa các tiến trình gọi Qwen độc lập.
- Linked xử lý nhóm có một giá xác định mỗi bài. Đối chiếu vai trò, giao dịch, đối tượng được thuê và tính lặp lại của mức giá. Trích đối tượng từ toàn thân bài, ràng buộc ID, phiên bản, vị trí và nguồn trong receipt. Liên kết khác câu cần thêm căn cứ. Phủ quyết chặn kết luận. Không dựa vào danh sách từ khóa địa phương hay địa danh trong code.
- Khi không đủ chỗ, tái sử dụng phép chiếu xếp hạng của scheduler để chọn tin đáng kiểm tra trước. Phép chiếu chỉ quyết định thứ tự đọc. Đo tokenizer của Qwen local với bản ghi dài cho kết quả 21 token cho vai trò và 25 cho loại thuê kèm kỳ giá, dùng dự trù 28 cộng độ dài mã tin. Đây là ước lượng dung lượng. Trần giải mã vẫn 240 token ở đường mới. Đường nhiều căn, tổng phí và ở ghép tiếp tục sử dụng bộ đọc chuyên biệt hiện có.
- Các ngưỡng cứng còn lại bảo vệ tài nguyên, trích dẫn và quyền. Còn tối đa 8 lần khám phá, 20 lần mở chi tiết, 3 lần suy luận, 6 giây theo pha HTTP và 7 giây bao ngoài. Không thêm Gemini cứu sau Qwen.

## So sánh trên Qwen local

Các số là lượt xuất hiện đúng trong Top 5 trên tổng số vị trí có thể lấp, thử thứ tự gốc và đảo trên dây. Mất lượt nghĩa là chủ động gây TimeoutError ở một trong các vị trí 1, 2, 3. Script vẫn tính chi phí logic khi phát lại cùng gói trong mỗi lần chạy. Bộ nhãn không xuất hiện trong prompt. Các biến thể này không phải các căn hay nhu cầu độc lập.

| Tập | Trạng thái | Đúng v7 → linked | Sai v7 → linked |
| --- | --- | --- | --- |
| [Probe](probe.json), 12 tin tổng hợp | Bình thường | 3/12 → 11/12 | 1 → 0 |
| Probe | Mất một lượt | 6/36 → 12/36 | 0 → 0 |
| [Renewal](renewal.json), 6 tin giữ riêng | Bình thường | 6/6 → 4/6 | 0 → 0 |
| Renewal | Mất một lượt | 0/18 → 15/18 | 0 → 0 |
| [Thanh Xuân](portal-final.json), 4 tin thông thường | Bình thường | 6/8 → 8/8 | 0 → 0 tin ghép |
| Thanh Xuân | Mất lượt 2 | 4/8 → 4/8 | 0 → 0 tin ghép |

Probe có một lần chờ quá hạn thực ở v7 trong nhánh không tiêm lỗi. Bản linked đầu trong [v8.jsonl](v8.jsonl) lọt giá khuyến mại 1 lần khi bình thường, 3 lần khi mất lượt. Sau khi thêm bước kiểm tra giá lặp lại, [recurring.jsonl](recurring.jsonl) là số đo phát triển trên cùng tập. [Renewal v7](renewal-v7.jsonl) và [Renewal linked](renewal-v8.jsonl) được chạy sau khi cố định thay đổi đó. Trên Renewal, hai lượt cùng trích những đoạn khác nhau của một bài làm mất một phòng trong cả hai thứ tự. Khi gây lỗi, tập kết quả khác nhau ở 3/3 cặp đảo. Không suy ra tỷ lệ toàn thị trường từ mẫu này.

**Tin thật.** Đọc lại 6 bài từ [Trọ Hà Nội](https://trohanoi.com/llms-full.txt) với trần 5 triệu, bản cũ và mới dùng cùng tài liệu trong RAM. Nhãn theo [mã bài đã đánh giá](../f02-lease-1225/labels.json). Bốn tin thông thường có số HARD đúng tăng 4 → 8 trên 8 vị trí khi đủ lượt, khi mất lượt 2 giữ 4 → 4. Một bài tính theo người không lọt. Bài còn lại có giá thường và miễn tiền một tháng. Cả hai mức đều có thể trong trần, nhưng kết luận về giá hiệu lực theo từng tháng vẫn thiếu tin cậy. Bản mới còn xếp đạt theo giá thường 3/4 lượt so với 4/4 ở v7. Bài đó được báo riêng, không tính vào số đúng. Chỉ giữ số tổng hợp. Nguồn và nhãn không chứng minh còn trống.

**Giới hạn nghiệm thu.** Chưa có người chấm mù độc lập, chưa có mẫu nhiều cụm nhu cầu để kiểm định theo cặp. Độ phủ khi không lỗi còn giảm ở Renewal. Các số liệu ở trên đo bộ đọc qua snapshot. Không dùng kết quả E2E của đường đọc hỗn hợp để kết luận riêng về linked. Không có so sánh trực tiếp với ChatGPT hoặc Gemini Deep Research. Không chạy Gemini live.

## Thời gian, tích hợp và giới hạn

Trong [phép đo hàng chờ](latency.jsonl) trên Qwen3.5 4B local một slot, gói 6 tin dùng 420 token đầu vào, 178 token đầu ra. Gọi riêng hết 4.844 ms, riêng sinh kết quả 3.802 ms. Khi gửi đồng thời không điều tiết, một trong hai yêu cầu gặp ReadTimeout sau 6.188 ms. Khi dùng chung pool và điều tiết, hai yêu cầu đều thành công, mất tổng cộng 4.203 và 8.422 ms tương ứng. Lượt sau đã chờ 4.203 ms trước khi gửi HTTP. Việc đợi nằm trong thời gian đọc chung của job. Đây là một lần tái hiện, chưa phải số đo p95 và chưa chứng minh nguyên nhân timeout đơn lẻ sau khi nghỉ.

- PostgreSQL 17 cô lập trên Docker chạy 1.073 test qua, 2 ca FalkorDB chạy riêng đều qua, 13 live không chọn. Có cảnh báo Pydantic trong Graphiti. Windows trước đó gặp 21 timeout ở setup runtime. Đã làm cho fixture báo lỗi startup trực tiếp và dọn task khi hỏng, chạy lại nhóm liên quan đạt 111 qua, 4 bỏ qua. Chưa xác định được nguyên nhân hệ điều hành của các timeout đó.
- Build web lúc đầu thiếu route A2A, đã dựng lại từ source và xác nhận HTTP 200. Playwright 63 ca mặc định qua, 20 tùy chọn không chọn trong lượt đó. Đợt nguồn thật đầu có 4/8 lỗi. API test chưa được cấu hình Qwen, còn một ca nhập mật khẩu từ biến môi trường không tồn tại. Đã dùng helper đăng nhập chung, chạy lại 6 ca với Qwen local, 2 ca hủy trên stack riêng, tổng 8/8 qua. 12 ca tùy chọn khác chưa chạy. F01 trong E2E dùng fixture.
- Đống Đa có một job theo snapshot hai phạm vi và 5 đề xuất. Chỉ 1/5 ghim có tọa độ từ nguồn trong ca bản đồ. Trong DB E2E có cả các lượt Đà Nẵng, Hà Đông và Cầu Giấy. Các lô hỗn hợp này dùng local_tariff, local_screen hoặc local_catalog. Bộ linked đơn giá được đo qua thử nghiệm riêng ở trên. Không gán cho nó kết quả của toàn pipeline.

## Chạy lại từ thư mục gốc

```powershell
$py="backend/.venv/Scripts/python.exe"
$r="reports/f02-linked"
$env:PYTHONUTF8="1"
$env:PYTHONPATH="backend;backend/tests;reports/f02-tenure-1225;tools"
& $py "$r/score.py" "$r/v7.jsonl" "$r/v8.jsonl" "$r/recurring.jsonl" "$r/renewal-v7.jsonl" "$r/renewal-v8.jsonl"
& $py "$r/trial.py" linked "$r/renewal.json" --port 17827
& $py "$r/latency.py" --port 17827
```

Dòng chấm điểm chạy offline. Hai dòng tiếp theo cần Qwen local. So sánh tin thật dùng bản trước sửa đã lưu tại máy, không lưu log mô tả hay nội dung bài vào repo.

```powershell
$old="$env:TEMP/hm-v8-verification"
$h="reports/f02-lease-1225"
& $py "$h/live.py" --before $old --area "Thanh Xuân, Hà Nội" --port 17827 --portal --ceiling 5000000 --limit 10 --baseline corroborated --candidate linked --loss 0 2 > "$old/recheck.jsonl"
& $py "$r/aggregate.py" "$old/recheck.jsonl" "$h/labels.json"
```

Chấm lại nhãn nếu bài đổi nội dung. Không tính URL chưa chấm là phòng đúng. Không dùng trace trên dữ liệu thật.
