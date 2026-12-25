# F02 · Chọn bộ đọc trên máy 4 GB VRAM

25/12/2026 • Windows, i7-12700H, RAM 16 GB, RTX 3050 Laptop, llama.cpp Vulkan1. Chỉ sử dụng suy luận local. Đây là phép thử đọc từ tài liệu vào hàng đợi F02, qua kiểm tra bằng chứng, đến danh sách Top 5. Không đo khả năng phát hiện nguồn mới hay toàn bộ luồng từ chat.

## Cấu hình đã chốt

Bản phát hành dùng Qwen3.5 4B Q4_K_M và Linked v10 theo quyết định ưu tiên độ phủ. Ma trận dưới đây giữ nguyên cách chấm trước khi chọn bản phát hành. Cặp này có hai lần gắn HARD sai cho cùng một tin khi thiếu lượt 1 hoặc 3. V7 còn dùng để đối chứng. Mã Grounded, công cụ chạy các model thử và bản sao mã lúc đo ở mốc lưu trữ Git local `fc9948de`. Bảng và các log lưu tại đây có thể chấm lại mà không cần trọng số model.

## Kết quả so sánh

Ưu tiên hạn chế báo đạt sai. **Ministral 3 3B Instruct Q4_K_M với grounded** đứng đầu trong 9 cặp đã chạy. Không có cấu hình đạt đủ điều kiện thay mặc định. Hai lượt đọc đầu của Ministral grounded ở Thanh Xuân và Hai Bà Trưng timeout rồi phục hồi bằng lượt dự phòng. Có 12/20 cặp đổi tập tin được gắn đạt khi đảo thứ tự. Không cộng điểm cho Qwen grounded từ việc không trả được tin nào.

| Model | Bộ đọc | Tin thật /16 | Ca khó /12 | Đúng khi thử bỏ lượt /84 | Báo đạt sai đủ lượt + thử bỏ lượt | Lỗi kỹ thuật đủ lượt | Cặp đổi /20 | Trung vị đủ lượt |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Ministral 3 3B | grounded | 12 | 7 | 57 | 0 + 0 | 2 | 12 | 5.71 s |
| Ministral 3 3B | linked | 2 | 0 | 10 | 0 + 0 | 1 | 8 | 4.19 s |
| Qwen3.5 4B | linked | 16 | 6 | 66 | 0 + 2 | 0 | 8 | 7.32 s |
| Gemma 4 E2B | corroborated | 3 | 4 | 22 | 0 + 2 | 0 | 4 | 4.83 s |
| Gemma 4 E2B | linked | 6 | 5 | 35 | 2 + 7 | 2 | 4 | 4.16 s |
| Ministral 3 3B | corroborated | 3 | 1 | 14 | 3 + 9 | 0 | 11 | 8.18 s |
| Qwen3.5 4B | corroborated | 4 | 3 | 20 | 4 + 12 | 0 | 6 | 7.35 s |
| Gemma 4 E2B | grounded | 7 | 7 | 48 | 5 + 18 | 3 | 16 | 4.29 s |
| Qwen3.5 4B | grounded | 0 | 0 | 0 | 0 + 0 | 4 | 0 | 6.91 s |

Qwen linked có độ phủ cao nhất khi đủ lượt, nhưng trả tin đã nhận cọc ở hai lần mất lượt. Ministral grounded không đưa tin âm nào vào Top 5 của ma trận chính. Nó vẫn bỏ sót căn nhượng trọn hợp đồng và nhầm miễn phí mạng với miễn tiền nhà. Trong 20 lần thực sự bỏ được một lời gọi ở cấu hình này, có 38/56 vị trí đúng. Mười tổ hợp giả định mất lượt thứ ba không tạo ra lỗi khi quy trình đã hoàn thành ở lượt hai. [Đầy đủ chỉ số](summary.json).

### Kiểm tra ứng viên sau refactor

Đối chiếu 20 payload của 10 tác vụ với hai thứ tự trường trước và sau khi tách bộ tạo payload khỏi HTTP. Nội dung gửi đi giống nhau. Xem [bộ tám ca xác nhận](confirmation.json), [kết quả thô](confirmation/ministral-grounded.jsonl) và [bộ kiểm dữ liệu chấm](validate.py). Phép thử bổ sung diễn ra cùng lúc bộ kiểm thử PostgreSQL đang chạy nên không dùng để so sánh tốc độ với ma trận chính.

| Lần chạy xác nhận | Gọi thật bị timeout | HARD đúng đủ lượt | HARD đúng khi thực sự bỏ một lượt | HARD sai | Cặp đổi khi đảo |
|---|---:|---:|---:|---:|---:|
| [Đang chạy test PostgreSQL](confirmation-summary.json) | 24/24 | 0/8 | 0/16 | 0 | 0/8 |
| [Sau khi test xong, khởi động lại riêng tiến trình thử](isolated/summary.json) | 0/8 | 6/8 | 12/16 | 0 | 8/8 |

Cùng trọng số, prompt và ngân sách. Ở lần sau, khi đưa tin theo thứ tự ban đầu, bộ đọc loại nhầm tin chuyển hợp đồng cả căn và thiếu dẫn chứng cho studio có tiền cọc. Khi đảo, cả hai đều được giữ. [Log sau khi tách tải](isolated/confirmation/ministral-grounded.jsonl). Việc không báo sai ở lần đầu không có giá trị vì không giữ được tin nào.

Tốc độ sinh ở lần làm nóng thứ hai tăng từ 5,8 lên 57,5 token/giây. Đã thay đổi cả tải và tiến trình, chưa quy được nguyên nhân cho riêng PostgreSQL hoặc GPU. Qwen của ứng dụng vẫn chiếm bộ nhớ trong cả hai lần. [Thông số và mã băm lập sau khi chạy](manifest.json). Cần đo lại khi chỉ nạp một model và kiểm tra độ ổn định qua các hoán vị trước khi đổi mặc định.

## Mẫu và cách chấm

- [Quy trình](protocol.md), [12 ca bất lợi](cases.json), [5 tin Thanh Xuân](../f02-evidence-9/thanhxuan.json) và [6 tin Hai Bà Trưng](../f02-evidence-9/haiba.json). Nguồn [Trọ Hà Nội](https://trohanoi.com/llms-full.txt). Mỗi lượt thu lại phải khớp mã, thứ tự và hash tiêu đề, thân tin và giá. Tin thứ sáu của Thanh Xuân trong mẫu cũ đã đổi trước khi chạy. Không lưu nội dung thật vào kho mã. Không xác nhận phòng còn trống ngoài thực tế.
- Mỗi cấu hình có 40 lượt. Hai chiều nhập và hoán vị ô khi gọi model nhân với năm nhóm, mỗi nhóm thử đủ lượt và ba vị trí bỏ cuộc gọi. Các ca lặp dùng cache trong RAM cho cùng gói. Tổng 360 lượt trên 23 bài. Trong 912 lần gọi logic có 276 yêu cầu suy luận thật, 427 lần phát lại cùng đầu vào và 209 lỗi mất lượt chủ động. Trong 276 yêu cầu có 16 timeout và 16 phản hồi chưa hoàn tất. Tập nhỏ, cùng trợ lý gắn nhãn, không thể coi là 360 quan sát độc lập hoặc bằng chứng thống kê vượt các sản phẩm khác.
- Đủ lượt có 16 vị trí dương khả dụng ở tin thật và 12 ở ca bất lợi, mỗi nhóm tối đa năm. Cột sai đếm tất cả lần gắn đạt sai khi chạy bình thường và khi thử mất lượt. Cột đổi đếm cặp thay thành viên đạt trong 20 cặp đảo. Cột thời gian chỉ đo phần xác minh từ lúc xử lý hàng đợi, lấy trung vị của các lượt đủ không dùng cache, tính cả lượt thất bại. Dữ liệu p95 quá ít để xem như cam kết tốc độ.
- Cách đọc v7 đối chiếu vai trò và hợp đồng. v10 liên kết giá tháng và căn qua nhiều câu. Bản grounded yêu cầu số dòng hỗ trợ đối tượng và điều kiện, sau đó đọc lại thân bài theo chiều ngược giữa các tin, không cho thấy kết luận trước. Chỉ sử dụng lượt thứ ba để phục hồi lỗi truyền. Không lấy hai phán đoán từ cùng model làm hai nguồn độc lập. Việc số dòng tồn tại chưa chứng minh model đã hiểu đúng câu.
- Trường hợp quy trình dừng sau một hoặc hai lượt, bỏ lượt thứ ba không tạo ra lỗi. Vì vậy cần xem cả số lần thực sự ngắt trong summary.json. Đếm riêng lỗi hạ tầng, lỗi phản hồi chưa hoàn tất và lượt mất có chủ đích. Không cộng token cho phản hồi thiếu usage.

## Điều kiện thực thi

[Qwen3.5 4B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/e87f176479d0855a907a41277aca2f8ee7a09523) chạy trên cổng ứng dụng 17827. [Ministral 3 3B Instruct Q4_K_M](https://huggingface.co/unsloth/Ministral-3-3B-Instruct-2512-GGUF/tree/7564922f37fa5bbb62b87f09a55c12f1f91d7a6a) và [Gemma 4 E2B QAT Q4_0](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/tree/675cff42a74c774d6cb76f76d8eacb49b48c9b93) dùng cổng thử 17829, chạy tuần tự. Xem manifest.json để đối chiếu tệp. Không tải phần xử lý hình ảnh.

Gemma gặp bốn timeout khi đọc nhóm đầu ở [lần chạy dở](gemma-initial.partial.ndjson). Dừng lần đó và chạy lại từ đầu với kích thước microbatch 128, giữ trần ba lượt, 240 token sinh mỗi lượt và timeout 6 giây. Có timeout cả ở lần chạy lại. Chưa tách được ảnh hưởng của bộ nhớ, việc làm nóng và thay đổi microbatch. Tiến trình bộ đọc mặc định vẫn được nạp khi model thử suy luận. Áp lực RAM/VRAM và thứ tự chạy có thể ảnh hưởng độ trễ.

## Tái hiện

Chấm lại log đã lưu không cần model. Dùng Python trong môi trường backend đã cài qua uv.

```powershell
$py=(Resolve-Path backend/.venv/Scripts/python.exe).Path
$r="reports/f02-reader-contest"
$d="$env:LOCALAPPDATA/HomeMatch/reader"
$env:PYTHONPATH="backend;backend/tests;reports/f02-tenure-1225;tools;reports/f02-lease-1225"
& $py "$r/score.py"
& $py "$r/validate.py"
& $py "$r/validate.py" --out "$r/isolated"
```

Kiểm tra bản phát hành với reader đang chạy ở cổng 17827, khai báo biến như phần trên. Dữ liệu nguồn phải còn khớp dấu vân tay đã lưu. Nếu nội dung thay đổi, lập bộ nhãn mới trước khi so sánh tiếp.

```powershell
$out=Join-Path $env:TEMP ("hm-" + [guid]::NewGuid())
& $py "$r/bench.py" 35 linked --out $out
```

[Đối chứng Qwen](35-diagnostic.ndjson) trên các bài tổng hợp cho thấy có lần Qwen trả HOME hoặc ROOM và REGULAR cùng trích dẫn rỗng. Backend từ chối cấp bằng chứng thay cho model.
