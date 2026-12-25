# F02 · Kiểm thử mất lượt đọc và phân biệt hợp đồng thuê

Ngày 25/12/2026. Qwen3.5 4B Q4_K_M chạy local qua Loopback cổng 17827. Không dùng Gemini. Không đổi engine, mặc định standard, thời hạn, số token sinh tối đa, cửa sổ đọc nguồn hoặc hạn mức ba lượt model. Hybrid vẫn là nhánh thử nghiệm. Không triển khai lên cổng 3030.

## Tại sao bỏ sót

- Một số hướng dẫn đồng nhất giường với một chỗ cho thuê. Mô tả nội thất thường nằm trước điều khoản thuê. Khi đảo vị trí tin, có lần cùng một phòng được Qwen trích câu mô tả hai giường và đánh dấu ở ghép. Đã tách đối tượng trả tiền, trạng thái bài và căn cứ, giữ trích dẫn trong đúng tin. Các nhãn nguồn, giá và tiêu chí HARD vẫn qua bộ kiểm tra của server.
- Khi mất lượt sàng lọc, standard có thể dành hai lượt còn lại cho một bài. Hybrid thu hẹp gói về sáu vị trí và mất phần đuôi. Với gói có giá đối chiếu được, lượt hai đọc cả nhóm, lượt ba kiểm tra lại các ứng viên bằng một góc đọc khác. Phân biệt thuê nguyên căn với tiền một chỗ, tin tìm nhà, thanh lý, rút tin và giá khác kỳ. Chỉ phục hồi ứng viên cần xác minh. Thử lại đúng khóa đã mất vẫn bị chặn. Khi tiêu đề trùng nội dung, dùng phép kiểm giá độc lập.
- Trước đây một ứng viên được chọn để đọc sâu có thể mất ngay bằng chứng phạm vi đã có ở các tin cùng nhóm. Nay chỉ giữ ứng viên tạm khi câu được trích gắn đúng số tiền trong bài. Nếu hai lần đọc đồng ý về căn và giá nhưng tên căn nằm ở câu khác thì vẫn không xác nhận giá. Không chuyển một mâu thuẫn hoặc bài nhiều căn thành xác nhận. Khi mất lượt đọc chi tiết và còn lượt trống, dùng lượt này để kiểm tra riêng kỳ giá. Một lần phủ định có thể loại ứng viên, không nâng thành HARD.
- Bằng chứng và receipt đổi từ phiên bản 5 sang 6. Worker phục hồi cùng phiên bản phát lại kết quả đã lưu. Có kiểm thử mô phỏng mất lượt đầu rồi khởi động lại với nhật ký STARTED và hai receipt. Giới hạn của job cha vẫn có hiệu lực.

## Cách đo

Dữ liệu tổng hợp song ngữ, tự gắn nhãn trước, không chuyển nhãn cho model. Không có người chấm độc lập. Các bài sử dụng thẻ thử 3,5 triệu/tháng, 30 m², trần 4 triệu, tối thiểu 20 m², tiêu đề có thể gây hiểu sai. Bộ đo chạy từ đọc tài liệu qua xác minh và snapshot Top 5. Không đánh giá khâu lấy tin ngoài mạng, cuộc trò chuyện hoặc UI.

Đảo cả thứ tự đưa tin vào hàng đợi và vị trí nội dung gửi Qwen rồi ánh xạ kết quả ngược lại. Chỉ đảo thứ tự nạp sẽ bị phép sắp xếp của hàng đợi triệt tiêu. Nhóm nhỏ chạy standard, nhóm lớn chạy hybrid. So từng nhóm với chính nó trên bản trước sửa, lấy bản sao mã đang làm việc trước phiên này trên main a1b8ea3, có thay đổi chưa commit. Không coi đây là so sánh standard và hybrid trên cùng tập.

- `loss=0` là chạy tự nhiên, có thể vẫn gặp timeout thật. Các giá trị 1, 2, 3 làm mất đúng một lần gọi tại vị trí tương ứng bằng TimeoutError ngay trong adapter. Bộ chấm chỉ ghép các lượt thật sự đi đến vị trí đó trên cả hai bản. Không mô phỏng thời gian chờ khi chủ động gây lỗi. Đã quan sát timeout tự nhiên 6.391 ms ở bản trước và một lần 6.313 ms ở bản thử trung gian phục hồi 3/3 ứng viên duplex, chưa đủ đo tỷ lệ timeout thực tế.
- `live` là lần chạy Qwen. `replay` dùng lại kết quả cùng policy, tác vụ, dữ liệu theo đúng thứ tự và schema trong mỗi lần chạy script. `drop` là lượt chủ động làm mất. Cả ba đều tính vào hạn mức. Không dùng thời gian replay để tính tốc độ.
- Mẫu số là số lần tin tích cực xuất hiện ở hai thứ tự và các vị trí mất lượt. Đây là phép thử lặp trên cùng tin. Tìm đúng tính cả ứng viên còn cần kiểm tra. HARD là số được đánh giá đủ theo tin. Sai là tin ngoài nhãn phù hợp lọt Top 5, dù chỉ được ghi cần xác minh. Không có bằng chứng phòng còn trống ngoài đời.

## Kết quả

Mỗi ô là số lượt tin phù hợp vào Top 5 chia cho số lượt tin phù hợp trong nhóm. Cột sai đếm tin lọt không phù hợp trên mọi lượt có chủ động gây lỗi.

| Nhóm | Phiên bản | Tự nhiên | Mất 1 | Mất 2 | Mất 3 | Sai khi mất lượt | HARD tự nhiên |
|---|---|---:|---:|---:|---:|---:|---:|
| Phát triển, 21 tin | [Trước](baseline.jsonl) | 7/12 | 2/12 | 10/12 | 10/12 | 0 | 1 |
| | [Sau](dev_final.jsonl) | 12/12 | 12/12 | 12/12 | 12/12 | 0 | 2 |
| Giữ riêng lần một, 21 tin | [Trước](sealed_base.jsonl) | 10/12 | 0/12 | 8/12 | 8/12 | 0 | 3 |
| | [Sau](sealed_final.jsonl) | 10/12 | 11/12 | 10/12 | 10/12 | 0 | 4 |
| Hồi quy cũ, 23 tin | [Trước kiểm tra kỳ giá bổ sung](old_final.jsonl) | 16/16 | 14/16 | 16/16 | 14/14 | 1 | 5 |
| Bổ sung, 15 tin | [Trước](transfer_base.jsonl) | 10/12 | 4/12 | 10/12 | 10/12 | 2 | 1 |
| | [Sau](transfer_final.jsonl) | 12/12 | 12/12 | 12/12 | 12/12 | 3 | 0 |
| Kiểm tra cuối, 6 tin | [Trước](independent_base.jsonl) | 6/6 | 2/6 | 6/6 | 6/6 | 0 | 2 |
| | [Sau](independent_final.jsonl) | 6/6 | 6/6 | 6/6 | 6/6 | 0 | 2 |

Không có HARD sai trên các ma trận trên. Khi mất lượt, bản mới không có tin nào đạt HARD. Bản cũ có hai lượt đạt ở bộ kiểm tra cuối khi mất lượt đầu. Không được dùng số ứng viên còn cần xác minh làm số phòng được xác nhận. Nhóm phát triển có một timeout tự nhiên ở bản trước nên không dùng chênh lệch nhóm này để tuyên bố hiệu quả chung. Tập giữ riêng lần một và tập bổ sung trở thành hồi quy sau khi đã xem kết quả.

- Trong lần giữ riêng đầu, khi mất một lượt, 16/36 tăng lên 31/36. Khi không gây lỗi, vẫn mất cùng một tin cả hai thứ tự. Qwen gán SHARE cho bài nói về giường gia đình trước khi nêu giá thuê cả phòng. Trên nhóm tenure cũ, từ kết quả cũ 2/3 theo báo cáo trước phiên, lần này đạt 3/3 ở cả hai thứ tự khi không gây lỗi. Mất lượt đầu và đảo vị trí còn 1/3.
- Bản đầu có một giá tuần lọt khi mất lượt đọc hai. [Chạy lại sau khi dùng lượt trống để phủ quyết](rerun.jsonl) cho tenure và update đạt 10/10 ở cả hai thứ tự cộng lại, 0 lọt. Chạy lại mất lượt hai trên [residence](rerun_dev.jsonl) đạt 6/6 và [cohousing](rerun_hold.jsonl) đạt 4/6, không lọt. Không thay bản ghi của các lần trước bằng kết quả chạy lại.
- Tập bổ sung có cùng tin nhượng chỗ lọt khi đảo thứ tự ở cả ba vị trí mất lượt. Trước sửa, mất lượt đầu loại sạch nhóm nên che khuất lỗi này. Không có trường hợp nào được chấm đạt. Số HARD tự nhiên giảm từ 1 xuống 0 do lượt đọc sâu đi vào tin không đủ điều kiện. Không kết luận chất lượng tăng toàn diện.
- Đã bác bỏ các phương án đánh dấu câu giá, đổi toàn bộ cách mô tả phân loại, tách từng câu trong gói rộng, yêu cầu sinh thêm chỉ số câu cho từng nhận xét rộng và thay bằng phép kiểm giá rút gọn. Có phương án tìm lại được nhiều tin nhưng để lọt chỗ thuê lẻ hoặc tin đã rút. Việc thay prompt để nhấn mạnh quyền sử dụng còn làm cả nhóm tin thành WANTED ở một thứ tự. Không dùng các phương án này để lấy điểm.

### Quyết định giữ mặc định

Cộng mô tả ba lần đo đầu tiên trên dữ liệu mới tại từng thời điểm, bỏ tập phát triển và hồi quy cũ. Tổng cộng 42 bài, 15 bài tích cực. Lúc mất một lượt có 54/90 → 85/90 lượt tin phù hợp, 2 → 3 lượt lọt sai. Không chủ động gây lỗi có 26/30 → 28/30 và 6 → 6 lượt đạt HARD. Đây là số đo tuần tự của các bản ứng viên, không phải 90 phòng độc lập hoặc một đánh giá mù duy nhất. Chỉ nhóm 6 bài cuối chưa dùng trong quá trình sửa tại thời điểm chốt mã. Bản này giữ đủ ứng viên nhưng chưa lấy lại được bằng chứng HARD khi mất lượt, chưa giải quyết hoàn toàn sai lệch do vị trí tin. Chưa thay bộ mặc định, chưa phát hành.


## Chạy lại

Từ gốc repo trên Windows, đã cài backend theo lockfile. Dùng Qwen đang phục vụ ở cổng local, không khởi động thêm bản sao. Chạy tuần tự từng lệnh để tránh tranh chấp.

```powershell
$py="backend/.venv/Scripts/python.exe"
$env:PYTHONUTF8="1"
$env:PYTHONPATH="backend;backend/tests;tools;reports/redteam-1225;reports/f02-hybrid-1225"
$d="reports/f02-tenure-1225"
& $py -u "$d/matrix.py" --port 17827
& $py -u "$d/matrix.py" --port 17827 --dev --only furniture tenure update
& $py -u "$d/matrix.py" --port 17827 --sealed
& $py -u "$d/matrix.py" --port 17827 --transfer
& $py -u "$d/matrix.py" --port 17827 --independent
& $py -u "$d/matrix.py" --port 17827 --dev --only tenure update --loss 2
& $py -u "$d/matrix.py" --port 17827 --sealed --only cohousing --loss 2
& $py -u "$d/matrix.py" --port 17827 --only residence --loss 2
& $py "$d/score.py" "$d/baseline.jsonl" "$d/dev_final.jsonl"
& $py "$d/score.py" "$d/sealed_base.jsonl" "$d/sealed_final.jsonl"
& $py "$d/score.py" "$d/transfer_base.jsonl" "$d/transfer_final.jsonl"
& $py "$d/score.py" "$d/old_final.jsonl"
& $py "$d/score.py" "$d/independent_base.jsonl" "$d/independent_final.jsonl"
& backend/.venv/Scripts/ruff.exe check backend/app backend/tests $d
& backend/.venv/Scripts/ruff.exe format --check backend/app backend/tests $d
git diff --check
```

Bản trước dùng cùng script với thư mục backend tạm thay cho backend ở đầu PYTHONPATH. [Mã băm các tệp đã thay](readers.json). Để chấm lại không cần giữ bản sao tạm hoặc chạy model, dùng score.py với các tệp JSONL. Chạy lại inference có thể lệch do timeout hoặc thời điểm nạp model. Trên các nhóm đo cũ, file hậu tố final ghi lại lần đo trước khi bổ sung phép phủ quyết riêng lúc mất lượt hai. Các lượt kiểm tra lại ghi ở tệp rerun riêng. Không cộng chồng các lượt thử.

Bộ backend chạy từ /repo/backend trong hm-m04-backend:trial, mã và test gắn chỉ đọc, PostgreSQL 17 tạm, dữ liệu tmpfs, mạng riêng trong Docker. Exit 0 cho các lệnh cuối.

```text
python -m pytest -v --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m "not live" -rs
python -m pytest -q -p no:cacheprovider --tb=short tests/test_memory.py -k "local_graphiti_retrieval or recall_distinguishes"
```

1.014 ca qua, 2 ca cần FalkorDB qua riêng trên container 6.2.1-redis, 13 live không chọn. Một cảnh báo deprecation từ Graphiti. Lần chạy trung gian bắt được lỗi bỏ cả ứng viên khi trích dẫn chỉ gồm danh từ nhưng giá vẫn có trong cùng câu. Đã sửa để kiểm tra câu gốc và chạy lại, giữ nguyên assertion của test_price_disagreement.
