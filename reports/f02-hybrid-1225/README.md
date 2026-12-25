# HomeMatch · Gemini và F02 hybrid · 25/12/2026

## P01 trên Gemini 3.1 Flash Lite

Đo từ hook gửi HTTP của SDK. Tất cả mốc dưới đây là mili giây kể từ đầu cùng một request. Cột HTTP 200 đo đến lúc có header phản hồi. Hạn toàn lượt vẫn 10 giây, dành 500 ms để kết thúc. Không tăng số lần gọi hay xoay khóa.

| Ca | Byte gửi | Token vào / ra | Gửi xong | HTTP 200 | Kết quả |
| --- | ---: | ---: | ---: | ---: | --- |
| Chẩn đoán trực tiếp qua graph, hồ sơ tổng hợp | 36.322 | 6.566 / 251 | 167 | 1.583 | Chỉ đo vận chuyển. Script chẩn đoán lỗi khi đọc thuộc tính và đóng transport tạm, không tính E2E |
| UI Tây Hồ trước sửa | 36.322 | 6.563 / 312 | 90 | 6.805 | Đã ghi nhưng không tạo job, E2E lỗi |
| UI sau sửa tham chiếu | 36.110 | 6.467 / 302 | 92 | 8.230 | 1 receipt, 1 job, mặc định không đổi |
| UI sau rút gọn cùng yêu cầu | 33.026 | 6.017 / 275 | 96 | 1.410 | 1 receipt, 1 job, mặc định không đổi |
| UI tổng cả phí 4,5 triệu | 33.105 | 6.024 / 336 | 112 | 2.052 | 1 receipt, 1 job, TOTAL_COST, Top trống |
| UI tiền thuê riêng 4,5 triệu, hybrid | 33.070 | 6.025 / 308 | 110 | 1.405 | 1 receipt, 1 job, RENT_ONLY, Top trống |

Trong các lượt đo, phần chờ lâu nằm sau khi gửi body, trước khi có header. Độ trễ còn bao gồm đường truyền và phía dịch vụ. Cùng cỡ dữ liệu cũng có lượt phản hồi rất nhanh. Chín timeout ở [lần trước](../f02-ranking-1225/README.md) thiếu các mốc này, chưa thể quy kết cho quota hay tách thời gian xếp hàng của Google. Chưa đủ mẫu để ước lượng p95 hoặc kết luận tốc độ tăng bao nhiêu do từng thay đổi. Đã kiểm thử ngoại tuyến cả kẹt trước header và kẹt sau HTTP 200. Trace chỉ lưu giai đoạn, mã, độ dài và thời gian, không lưu văn bản hay địa chỉ request.

Lỗi mất yêu cầu tìm có bằng chứng riêng trong checkpoint tạm. Gemini gửi tham chiếu lượt hiện tại dưới dạng chuỗi JSON. Hợp đồng cũ cho phép cả trích dẫn chuỗi lẫn đối tượng nên chuỗi bị kiểm tra như câu nói của khách, kết quả UNBOUND. [Hợp đồng sinh](../../backend/app/gemini_wire.py) giờ chỉ đề nghị đối tượng tham chiếu lượt hiện tại hoặc null. Khi đọc checkpoint cũ, trích dẫn chuỗi vẫn phải xuất hiện trong lời người thuê. Không tự nâng chuỗi JSON hoặc trích dẫn cũ thành quyền tìm. Quyền ghi vẫn đòi bằng chứng riêng cho từng tiêu chí.

[Adapter](../../backend/app/chat_model.py) rút gọn ký hiệu lặp trong catalog, giữ loại, đơn vị, ưu tiên, ngữ cảnh, tùy chọn và ví dụ. [Middleware](../../backend/app/chat_middleware.py) chỉ bỏ danh sách trường được hỏi khi tiếp tục nếu trùng khít danh sách hiện tại. Không cắt lịch sử. Bản cuối giảm 546 token vào ở ca lặp lại. Bốn ca UI đầu dùng reader compact phía sau A2A. Ca cuối dùng hybrid. Tổng sáu HTTP attempt Gemini, gồm một lần chẩn đoán trực tiếp và năm lần qua giao diện.

## F02

[Hàng đợi](../../backend/app/research_queue.py) giữ thứ tự theo khả năng giải quyết thiếu sót HARD, tính mơ hồ của giá và chi phí đọc. Chính sách thử `F02_READER_POLICY=hybrid` hoạt động trên cả API và worker với engine normalized và Qwen local.

- Nhóm nhỏ tiếp tục qua đường đọc compact. Nhóm lớn chỉ có thẻ giá dùng hai trang và một lượt đọc lại mô tả. Tin thiếu căn cứ trả kèm khoảng trống RENT_BASIS.
- Khi có giá trong mô tả, lọc theo ngữ nghĩa thuê thực sự và điều kiện hưởng giá. Phải có đúng một cụm giá phù hợp với công bố trước khi xét theo nhánh này. Mã vị trí do hệ thống cấp. Không có bảng từ khóa theo vùng hoặc phép gán HARD dựa vào chữ trong tin.
- Với nhiều ứng viên có giá, chọn một tin để hai lần đọc sâu độc lập chỉ thấy cùng tin đó. Các tin còn lại có bằng chứng duy nhất và được phân loại giá cố định có thể vào nhóm cần xác minh. Chúng chưa qua lần đọc sâu, vẫn có rủi ro nếu model phân loại sai. Tin chỉ có thẻ cần thêm lần đọc mô tả. Nếu còn duy nhất một tin có giá và các tin khác đều thiếu giá trong mô tả, có thể ghép bước kiểm tra mô tả với nhận định về kỳ thanh toán. Khi cần tổng phí, giữ bước xem xét đầy đủ phí riêng.
- Mọi kết luận giá thuê đạt phải qua kiểm tra trích dẫn gốc, căn, giá, kỳ thuê, thông tin nguồn và lần trích xuất độc lập. Trạng thái đề xuất cần xác minh không được dùng để ghi đè bất đồng. Kết quả đọc lại dựa trên dấu vân tay đầu vào, giá trị đóng và chỉ số ký tự. Mất lượt vẫn tính ngân sách.
- Các thử nghiệm thất bại cũng được lưu. [Ghép toàn bộ inventory](prototype.jsonl) làm ba lượt quá hạn. [Bản thu gọn](prototype2.jsonl) và [biến thể](prototype3.jsonl) bỏ qua điều kiện trả trước dài hạn. [Tách mức giá có điều kiện](prototype4.jsonl) khắc phục ca đó. [Lần ghép cặp đầu](first-paired.jsonl) chỉ có 3 HARD so với 5, gồm hai lỗi UNBOUND_PERIOD. Đo riêng một trường hợp thấy model trích một đoạn không có trong thân tin. [Dùng đoạn giá sẵn có](second-paired.jsonl) vẫn chỉ có 1 HARD khi nhiều tin cùng vào bước chuyên sâu. Vì vậy bản cuối tách các tin có giá. Nhóm phát triển được dùng để sửa, không gộp vào holdout.

## Phương pháp đo

[Dev](challenge.py) gồm 36 tin. [Holdout](holdout.py) gồm 27 tin tổng hợp khác, được đặt nhãn trước lần chạy đầu tiên. Mỗi nhóm 9 tin có 3 tin đáng xem, phần còn lại gồm điều kiện giá, đặt cọc, thuê ghép, mặt bằng, tin đã rút hoặc sai kỳ. Mỗi vị trí là một tin riêng, thẻ có giá 3,5 triệu và diện tích 30 m². Hồ sơ thử có trần tiền phòng 4 triệu và diện tích tối thiểu 20 m². Qwen chỉ nhận tin, không thấy nhãn. Chấm theo ID xuất hiện trong Top 5. Precision tính số tin đúng chia số đã hiện, recall tính số đúng chia số đáng xem. Tin có nhãn lead không đủ để xác nhận HARD. Các mẫu cùng họ giữa dev và holdout, một người soạn nhãn, chưa có giám khảo ngoài hoặc tập độc lập theo họ nhu cầu.

[Phép đo nguồn thật](paired.py) đọc theo [quyền nguồn](../../docs/f02-source-permissions.md), dùng chung phản hồi HTTP trong RAM cho mỗi yêu cầu giống nhau trên từng ca, luân phiên thứ tự ba chính sách. Đổi ca thì bỏ cache. Cùng trần giá 4 triệu, 8 lượt tìm, 20 lượt đọc chi tiết, 3 lượt Qwen, 45 giây. Số token thực tế có thể khác. Máy còn chạy kiểm thử nền, thứ tự truy vấn ảnh hưởng cache, không dùng các số đo này để kết luận SLO. Báo cáo chỉ có số tổng hợp. Lượt xuất hiện được tính theo truy vấn, có thể lặp giữa các truy vấn. Chưa có nhãn toàn thị trường, không suy recall từ số thẻ thật. HARD ở đây là kết quả đối chiếu của hệ thống với tin, chưa xác nhận với chủ nhà.

## Kết quả có nhãn

| Tập | Chính sách | Precision Top 5 | Recall Top 5 | HARD đúng / sai |
| --- | --- | ---: | ---: | ---: |
| Dev 36 tin | [compact](compact.jsonl) | 5/10 | 5/12 | 1 / 0 |
| | [coverage](coverage.jsonl) | 12/13 | 12/12 | 0 / 0 |
| | [hybrid](hybrid.jsonl) | 10/10 | 10/12 | 3 / 0 |
| Holdout 27 tin | [compact](holdout-compact.jsonl) | 6/7 | 6/9 | 1 / 0 |
| | [coverage](holdout-coverage.jsonl) | 8/9 | 8/9 | 0 / 0 |
| | [hybrid](holdout-hybrid.jsonl) | 8/8 | 8/9 | 2 / 0 |

Trên holdout, bản cũ đưa vào tin yêu cầu trả trước một năm, coverage lọt tin theo tuần. Hybrid giữ lại đúng tất cả tin nhận diện được và bỏ sót phòng khép kín có giường tầng cho gia đình tại nhóm facilities. Model trả OTHER ở lượt sàng lọc. Mã này không cho biết chắc vì sao. Không sửa theo câu đó sau khi mở kết quả. Trên dev, coverage có recall cao hơn hybrid. Chỉ ba nhóm holdout, nhãn do cùng người thiết kế thí nghiệm đặt, chưa đủ để thay mặc định hoặc so với agent thương mại.

## Kết quả nguồn thật

Trần tiền thuê 4 triệu. Mỗi ô là **lượt tin trong Top 5 / lượt tin đạt HARD**. Ba dòng đầu là khu bổ sung so với vòng đo trước. Nguồn có phản hồi thành công gồm eno.vn, Hausto và Trọ Hà Nội. Truy vấn bỏ khu chỉ có eno.vn.

| Truy vấn | compact cũ | coverage | hybrid | Lượt đọc mỗi nhánh |
| --- | ---: | ---: | ---: | ---: |
| Hai Bà Trưng | 1 / 1 | 1 / 1 | 1 / 1 | 14 |
| Thanh Xuân | 5 / 1 | 5 / 0 | 5 / 1 | 27 |
| Nam Từ Liêm | 4 / 1 | 5 / 0 | 5 / 1 | 26 |
| Bỏ khu | 0 / 0 | 5 / 0 | 5 / 0 | 23 |
| Cầu Giấy | 4 / 1 | 5 / 0 | 5 / 1 | 27 |
| Đống Đa | 4 / 1 | 5 / 0 | 5 / 1 | 19 |
| Tổng | 18 / 5 | 26 / 1 | 26 / 5 | 136 |

[Dữ liệu từng lượt](paired.jsonl). Mỗi nhánh có 18 lần gọi local, đều trả OK. Tổng token theo thứ tự bảng là 11.862, 12.631 và 11.931. Hybrid dùng thêm 69 token so với compact, khoảng 0,6%. Tổng thời gian quan sát lần lượt 76,22, 63,70 và 65,95 giây. Từng ca đều dưới 45 giây, không suy ra p95.

Ba trong tám lượt gợi ý tăng thêm đến từ các truy vấn có khu, năm lượt đến từ truy vấn bỏ khu. Có 21 lượt chưa xác minh phạm vi giá thuê, 5 lượt đủ bằng chứng HARD. Số lượng HARD giữ được theo từng truy vấn. Phép đo không lưu định danh tin nên chưa chứng minh giữ đúng từng căn hay phát hiện được thêm căn vật lý. Cả ba cách đều không xác minh được giá toàn căn nào khi bỏ khu.

## Kiểm tra cuối từ UI và xử lý địa danh chưa rõ

Ca UI với tiền thuê riêng tạo đúng một job theo receipt, current_search lên 1 và persistent giữ 0. Người dùng nêu Tây Hồ, chưa chỉ rõ tỉnh. Danh mục có nhiều địa phương cùng tên. Job hoàn tất với UNRESOLVED_REGION, giữ 5 tin cần đối chiếu địa bàn riêng, không có thẻ Top 5. Bước Qwen đọc giá ban đầu hết thời gian 6.027 ms, hai lượt còn lại thành công. Đây là reader local, Gemini đã trả xong trước đó.

[Scheduler](../../backend/app/research_scheduler.py) từng dùng điều kiện mơ hồ lúc xếp hạng nhưng vẫn đưa các tin chắc chắn bị giữ lại vào hàng đọc giá. Đã dùng chung phép kiểm tra này trước khi xếp hàng. Giá không giải quyết được địa danh. Giữ dữ liệu gốc để xét lại và không chặn khu vực SOFT. Thay đổi sau benchmark và UI chỉ tác động khi có nhiều tỉnh phù hợp và địa bàn bắt buộc chưa rõ. Sáu truy vấn ở bảng trên đều ghi tỉnh hoặc bỏ khu.

Chạy lại từ snapshot thật vừa tạo trong DB thử qua `compile_search` và `Search.run` trong container API, giữ phiên bản hồ sơ, không gọi Gemini và không tạo job phụ. Tây Hồ có 24 lượt đọc nguồn, 19 quan sát được giữ vì địa bàn, 0 lượt Qwen, 5 tin chờ kiểm tra, Top trống. Với cùng hồ sơ và bổ sung tên thành phố ở đầu vào tìm thử, Tây Hồ, Hà Nội có 27 lượt đọc nguồn, 3 gợi ý cần kiểm tra, 0 HARD, 2 tin chưa rõ. Lượt sàng lọc đầu không khả dụng, hai lượt phục hồi thành công. Chưa khắc phục được mọi gián đoạn của model local. Đây là kiểm tra logic đọc tin sau sửa, không tính thành một ca UI mới.

## Tái lập

Dùng Python từ backend theo uv.lock, cổng reader local 17827, llama.cpp và model 35.gguf trên máy. Cấu hình ưu tiên model local, nhiệt độ 0. Bộ chạy thật gỡ các biến nhà cung cấp và model cloud trong tiến trình đo. Cần mạng cho paired.py. Không lưu bản sao thô của nguồn nên lần đo khác thời điểm có thể ra tập tin khác.

Có hai bản vá để tạo thư mục đối chứng tạm từ backend/app hiện tại. Chỉ áp lên bản sao, mỗi thư mục chứa app. Với bản trước đợt tối ưu đầu tiên dùng compact.patch (tệp `compact.patch` ở mốc Git local `fc9948de`) và đối chiếu [hash](compact-hash.json). Với bản lúc đầu phiên dùng coverage.patch (tệp `coverage.patch` ở mốc Git local `fc9948de`) và [hash](coverage-hash.json). Hash tính theo UTF-8, LF. Đã kiểm tra cả hai bản vá bằng `git apply --check --directory=backend` tại gốc repo. Trong phép so nguồn thật nhánh coverage dùng chung mã hiện tại với cờ coverage. Nhánh compact dùng bản cũ. Trong phép chấm nhãn, cả hai nhánh đối chứng đều chạy từ bản sao tương ứng.

Chạy từ gốc repo, thay đường dẫn bản sao bằng thư mục đã chuẩn bị. Đặt kết quả mới ngoài thư mục báo cáo để giữ bằng chứng ban đầu.

```powershell
$py = "backend/.venv/Scripts/python.exe"
$dir = "reports/f02-hybrid-1225"
foreach ($arm in "compact","coverage","hybrid") {
  $env:F02_READER_POLICY = $arm
  $root = switch ($arm) {
    compact { "$env:TEMP/hm-all25/e0backend" }
    coverage { "$env:TEMP/hm-all25/coverage25" }
    hybrid { "backend" }
  }
  $env:PYTHONPATH = "$root;backend/tests;tools"
  & $py "$dir/challenge.py" --port 17827
  & $py "$dir/holdout.py" --port 17827
}
$env:PYTHONPATH = "tools;backend"
& $py "$dir/paired.py" --live --before "$env:TEMP/hm-all25/e0backend" --port 17827 --ceiling 4000000 --area "Hai Bà Trưng, Hà Nội" --area "Thanh Xuân, Hà Nội" --area "Nam Từ Liêm, Hà Nội" --area "-" --area "Cầu Giấy, Hà Nội" --area "Đống Đa, Hà Nội"
& $py "$dir/score.py"
```

[score.py](score.py) chấm bộ JSONL trong thư mục của chính nó. Tên tệp theo nhánh là `<arm>.jsonl` với dev, `holdout-<arm>.jsonl` với holdout và `paired.jsonl` cho nguồn thật. Đối chiếu cùng số lượt đọc và cùng khu. Tách số lần xuất hiện trong Top 5 khỏi số tin đủ HARD.

## Lệnh kiểm thử và phạm vi

- PostgreSQL 17 tạm, trong backend chạy `python -m pytest -v --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m "not live" -rs`. Lần đầu 962 qua, một ca hợp đồng còn gửi chuỗi thay cho đối tượng, exit 1. Giữ kiểm tra đọc trích dẫn lịch sử, bổ sung kiểm tra từ chối tham chiếu sai khi sinh. Lần cuối 972 qua, 2 bỏ qua, 13 live loại, exit 0. Các ca [Gemini](../../backend/tests/test_gemini_agent.py) và [reader](../../backend/tests/test_hybrid_reader.py) bao gồm deadline, receipt, mâu thuẫn, mất lượt, giữ HARD và địa danh.
- FalkorDB tạm riêng với HOMEMATCH_TEST_FALKORDB=1. `python -m pytest -q -p no:cacheprovider --tb=short tests/test_memory.py -k "local_graphiti_retrieval or recall_distinguishes"` qua 2, exit 0. Có cảnh báo Pydantic của Graphiti.
- Ruff check và format --check cho backend/app, backend/tests, reports/f02-hybrid-1225 qua 111 file. `git diff --check` exit 0, có cảnh báo đổi LF sang CRLF ở ba file đã thay đổi từ trước.
- Web Playwright cổng 13482 tách biệt với PostgreSQL tạm. `npm.cmd run test:e2e` với UI_STRESS_SEED=792557 có 61 qua, 20 opt-in bỏ qua, exit 0. Có 65 thao tác trên 26 biến thể điều khiển. Chạy trước khi chốt reader. Sau khi chốt đường đọc giá, bật LIVE_RENTAL_SOURCES, ISOLATED_F02_STACK, LIVE_MAP_PROVIDERS và reader hybrid. `npm.cmd run test:e2e -- -g "reads attributed Hanoi leads|two scoped receipts|routes between selected Hanoi|cancel, switch history|cancel a source job|actual publisher observations|a live search outside Hanoi|a changed profile reassesses"` qua 8, exit 0.
- UI Gemini cổng 13483 tách biệt. LIVE_CHAT_RESEARCH=1 với `npm.cmd run test:e2e -- chat-research -g "asks for actual options"` exit 1 trước sửa, hai lần exit 0 sau sửa. LIVE_COST_SCOPE=1 với `npm.cmd run test:e2e -- cost-scope-live -g "rental cost basis TOTAL_COST"` và `npm.cmd run test:e2e -- cost-scope-live -g "rental cost basis RENT_ONLY"` đều exit 0. Có 72 ca UI khác nhau qua tổng cộng, 9 opt-in không chạy. Phần tối ưu bỏ lượt đọc giá khi khu vực mơ hồ được kiểm tra lại bằng backend và snapshot sau UI.
- Các script benchmark và bộ chấm exit 0. Các stack 13482 và 13483 đã dừng, localhost 3030 giữ nguyên phiên bản trước và trả HTTP 200. Chưa commit, chưa thay cấu hình triển khai.
