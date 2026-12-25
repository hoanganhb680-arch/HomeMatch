# F02 · Truy nguyên chênh lệch recall trong nhóm tin hỗn hợp

## Đối chiếu trước khi sửa

Cả hai bản compact ở [đợt kiểm định trước](../f02-harness-1225/README.md) có cùng Top 5 và cùng 14/19 cặp hữu ích sau loại cụm cũ, Git có 16/19. Trước lọc, compact đạt 54/62 và Git đạt 52/62. Mẫu sau lọc nhỏ và khác phân bố nguồn. Chỉ hai cặp thay đổi đã tạo chênh lệch 10,5 điểm phần trăm. Không có bằng chứng bản phục hồi OTHER làm giảm recall so với compact ngay trước nó.

[Đo lại trên cùng phiên bản tin](repro.jsonl) bằng [probe.py](probe.py). Lượt dò đầu gặp một lỗi sàng lọc ở truy vấn 3, lưu riêng trong [before.jsonl](before.jsonl). Lượt kế tiếp tái hiện đúng số lượt gọi, số token và danh sách trước sửa. Dùng mã băm ghép truy vấn, cụm tin, phiên bản nội dung và giá. Hai bản ghi có mã bắt đầu bằng b45c58 và 967816 đều từ eno.vn.

- **Quận 1.** Ba bài ngắn và một bài có số tiền lặp đúng đã chiếm 1.843 ký tự. Bài tiếp theo cần 1.734 ký tự nên không lọt gói 3.000 ký tự. Hai lần gọi còn lại dùng để kiểm tra giá thẻ và tình trạng của ba bài ngắn. Bài có giá khớp chưa được model nhìn thấy.
- **Quận 11.** Bài đã qua sàng lọc loại căn. Bài dùng giá gốc theo tháng và nêu tỷ giá, còn thẻ dùng VNĐ làm tròn. Chênh lệch cách biểu diễn làm bộ đối chiếu giá không tìm thấy con số trên thẻ trong mô tả. Bài cũng không thể đi đường dành cho mô tả không có số tiền. Hai lượt còn lại dành cho nhóm giá thẻ.
- Cùng có BUDGET vì bước đọc sâu cuối ghi đè lý do cũ. Git có điều kiện hiển thị lỏng hơn khi chưa có căn cứ. Giữ nguyên điều kiện kiểm chứng của compact.

## Cách sửa

[Hàng chờ](../../backend/app/research_queue.py) so sánh cách đóng gói theo thứ tự xếp hạng với cách chia việc theo bằng chứng. Chỉ chia khi chứa đủ mọi tin gói ban đầu và thêm được tin. Nhóm giá lặp đúng nhận một lượt sàng lọc toàn bài. Nhóm giá tháng có cấu trúc nhận hai lượt kiểm tra độc lập. Bỏ dòng trống và khoảng trắng đầu cuối khi lập gói có đánh số, không cắt đuôi tin. Vẫn giới hạn 3 lượt, 3.000 ký tự nội dung mỗi gói sàng lọc, 6 tài liệu mỗi gói. Không tiếp tục gọi đọc sâu vô ích khi đã hết lượt và không có phiếu kết quả để phát lại. Giữ nguyên mã PACKET_LIMIT, PRICE_UNBOUND và kết quả theo bước để chẩn đoán.

[Đối chiếu tỷ giá](../../backend/app/research_binding.py) chỉ tạo ứng viên khi có một cặp số duy nhất trên hai dòng riêng, có ký hiệu tiền tệ chung, có tỷ giá VNĐ trong bài và phép nhân phù hợp với số công bố. Dùng độ chính xác suy từ số 0 tận cùng của giá thẻ, không làm tròn thô hơn ba chữ số có nghĩa. So với trần cả trước và sau làm tròn. Đây là giả định kiểm tra tính nhất quán, không thay cho xác nhận giá. Phạm vi hiện tại là số nguyên đi sau ký hiệu tiền tệ và tỷ giá có đơn vị, không suy đoán tỷ giá hiện hành hoặc tự tra tỷ giá ngoài.

Trong thử nghiệm phát triển, một phiếu chỉ trả nhãn quy đổi có thể đồng ý cả khi có tiền cọc. Vì vậy [adapter](../../backend/app/research_local.py) yêu cầu Qwen chỉ đúng hai dòng trong bài mà không cho biết cặp số đã tính. Chỉ khi đúng căn riêng, kỳ tháng cố định, hai dòng trùng khớp, không có phủ quyết hết phòng và thẻ khớp dữ liệu chi tiết mới được đề xuất. Kết quả vẫn UNCERTAIN_DETAIL, ngân sách UNKNOWN. [Nhật ký](../../backend/app/research_intelligence.py) chỉ giữ nhãn đóng và chỉ số. Không nạp nội dung tin vào nhật ký.

[Chạy lại trên hai truy vấn](after.jsonl) cho kết quả 5/5 vị trí ở cả hai nơi, từ 4/5. Tin Quận 11 có tham chiếu dòng 18 và 19. Chưa khẳng định giá còn hiệu lực hay phòng còn trống. Bài thứ sáu ở Quận 1 vẫn không được đọc. Việc hai tin quay lại Top được kiểm tra riêng với bộ 24 bên dưới.

## Chạy lại đủ 24 truy vấn

[Đối chiếu bằng nhãn đã khóa](market/summary.json) sử dụng [bộ chấm cũ](../../tools/f02_pilot_score.py). Đã dùng hai truy vấn trong tập để sửa, vì vậy đây là kiểm tra hồi quy. Chỉ chạy lại nhánh mới trên nguồn thật. Điểm hai nhánh đối chiếu lấy từ đợt trước. Không chứng minh hiệu quả trên thị trường mới hoặc xếp hạng cao hơn một hệ thống khác.

| Chỉ số | Git a1b8ea3 | Compact đầu phiên | Compact sau sửa |
|---|---:|---:|---:|
| Recall sau loại cụm cũ | 16/19 | 14/19 | 16/19 |
| Recall trên toàn tập chấm | 52/62 | 54/62 | 56/62 |
| Cặp hữu ích trên tổng lượt hiển thị | 52/56 | 54/55 | 56/57 |
| Gộp cả nghi đăng lại trên toàn tập | 49 | 51 | 53 |
| Khẳng định đủ có căn cứ trên toàn tập | 5 | 5 | 4 |
| Lượt model | 36 | 44 | 44 |
| Token báo về | 19.739 | 23.909 | 24.362 |

- [Lượt chạy lại](market/candidate.json) có 183 yêu cầu nguồn, 184 lượt đọc logic, 5 khám phá và 6 chi tiết tối đa mỗi truy vấn, hạn 45 giây. Giới hạn model 3 lượt, HTTP 6 giây. Không có chênh lệch tập khóa tin có vết đối chiếu trong từng truy vấn giữa hai bản compact, không phát sinh mục chưa chấm. Hai tin thêm đúng hai mã bị mất, không rớt tin cũ. Cả hai chỉ là đề xuất cần xác minh. Cặp hữu ích tính theo truy vấn và cụm tin P hoặc A, kể cả còn thiếu diện tích. Không phải số căn đã xác nhận.
- Một ReadTimeout ở lần sàng lọc truy vấn 2, 6.203 ms. Giữ đủ 4 vị trí nhưng giảm một khẳng định. local_statement ở truy vấn 16 vẫn trả thiếu nội dung như trước. Tổng có 42 lượt OK, 2 lượt không báo token đầy đủ. Không khẳng định sai trong mẫu. Một tin chưa rõ quận vẫn hiển thị. 10 truy vấn rỗng. Trung vị 7.828 ms, lần trước 5.891 ms. Cache giữa các nhánh không giống nhau, có chạy test Docker trong một phần thời gian, không quy toàn bộ chênh lệch thời gian cho thuật toán.
- Sau khi loại cụm cũ còn 3 cặp trong tập chấm chưa vào Top. Khoảng bootstrap 95% cho chênh lệch trung bình so với compact đầu phiên từ 0 đến 0,1875 cặp mỗi truy vấn. Cần kiểm định độc lập trước khi thay bản chính.

## Kiểm tra lại

- [11 ca hồi quy](../../backend/tests/test_mixed_reader.py) có nhóm vượt kích thước, bài giống nhau, bằng chứng trích sai dòng, khác đơn vị, số tiền vượt trần trước làm tròn và mất phản hồi. Sáu ca thất bại trước sửa. Sau sửa chạy riêng 11 qua, cả sau khi bổ sung kiểm tra cọc và trần chính xác.
- [Red team](redteam.jsonl) dùng Qwen local trên 6 cặp tin tổng hợp. Chỉ ứng viên quy đổi hợp lệ được đề xuất trong sáu tin mục tiêu. Không nhận nhầm cọc, giường, khuyến mại tháng đầu, đã cho thuê hay giá theo tuần. Không tin nào được khẳng định đạt đủ. Đã có bài thử phát triển trên các nội dung này, không coi là tập mù.
- Chạy python -m pytest -q --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m 'not live' -rs với mã nguồn hiện tại trong hm-m04-backend:trial, PostgreSQL 17 riêng, 922 qua, 2 FalkorDB bỏ qua, 13 live loại khỏi lệnh này. Một cảnh báo Pydantic của Graphiti. Ruff check và format check qua. Chưa chạy E2E giao diện hoặc P01 live.
- Bản vá so sánh (tệp `prior.patch` ở mốc Git local `fc9948de`) khôi phục bốn module trước sửa từ bản cuối để kiểm tra trên bản sao. Hash bản trước đúng với trial trong [manifest cũ](../f02-harness-1225/holdout/manifest.json). Tất cả thay đổi luồng đọc ở compact. Không nâng hạn mức gọi hoặc timeout, không dùng Gemini.
- [Vết thăm dò sau sửa](after.jsonl) thu trước khi thắt kiểm tra nhiều ký hiệu trên một dòng và nhận diện số tiền không phân nhóm. [Bản chạy đầy đủ](market/candidate.json) và [hash](market/manifest.json) tương ứng với mã ứng dụng cuối cùng. File thăm dò đối chiếu bằng nội dung trong RAM nên có thể thấy nhiều ID cùng văn bản, xếp hạng vẫn đối chiếu từng mã băm riêng.
- Từ thư mục gốc, đặt PYTHONPATH gồm backend, backend/tests và tools, PYTHONUTF8=1, F02_READER_POLICY=compact. Lệnh chấm dưới đây chỉ dùng file ẩn danh. Không lưu bản sao mô tả tin thật.

```powershell
$py = "backend/.venv/Scripts/python.exe"
$d = "reports/f02-recall-1225"
& $py "$d/score.py"
```

Chạy [redteam.py](redteam.py) với --port 17827 khi có llama.cpp local. Để đọc lại nguồn, [probe.py](probe.py) nhận --case 3 --case 9 --port 17827 --skip-host helprentdanang.com --live. [recheck.py](recheck.py) nhận --out <thư mục mới> --port 17827 --skip-host helprentdanang.com --live. Chỉ đọc theo [quyền nguồn](../../docs/f02-source-permissions.md). Không kỳ vọng dữ liệu thị trường giữ nguyên qua các lần chạy.
