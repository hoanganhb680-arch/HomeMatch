# HomeMatch · Kiểm định M0–M4 · 25/12/2026

**Quyết định giữ bản a1b8ea3 đang phục vụ ở 3030.** Các sửa P01 và kiểm tra bằng chứng P02 có kết quả riêng. Bộ đọc gọn chưa đạt điều kiện thay thế. Không phát hành từ kết quả thăm dò này.

## M0 · Đo đúng thứ cần sửa

Đối chứng là cây mã của commit a1b8ea358686e1d32fb9aa5bb86e6e9f7e886cb9, chạy trong cùng môi trường Python với bản thử. [Báo cáo đầu vào](../qa-a1b8ea3-2026-12-24/README.md) có hai lỗi live về yêu cầu chờ và điểm mù khi đánh giá ở ghép. Giữ nguyên dữ liệu cũ. Kiểm thử mới tách hồ sơ cần phòng riêng, chấp nhận ở ghép và không nêu. Tách trần tiền thuê khỏi trần tổng. Các kịch bản không yêu cầu loại hình thuê không tự tạo điều kiện HARD thuê riêng.

Bộ chấm [test_paired_pilot](../../backend/tests/test_paired_pilot.py) cố tình cho tin sai, trùng, thiếu nguồn, mất lượt và một lượt timeout để kiểm tra các mẫu số. Các thử nghiệm offline dùng fixture tổng hợp, bao gồm tiêm lỗi. Thử nghiệm với Qwen và đọc nguồn được ghi riêng dưới đây.

## M1 · Yêu cầu tìm trong P01

Trong [6 lượt có dấu vết từ DB](live.jsonl), hai lượt đầu trả WAIT_FOR_CLARIFICATION, có câu hỏi, thiếu trích dẫn và khi chuyển đổi mất directive, không có pending. Chỉ cho phép tham chiếu cả lượt hiện tại chưa khắc phục được lỗi. Runtime hiện có thể dùng một lần đánh giá ngữ nghĩa trong ngân sách còn lại khi thiếu căn cứ hoặc yêu cầu chạy ngay có vế sau chưa được giải thích. Không dùng từ khóa để kích hoạt. Không biến trích dẫn lạc lượt thành quyền tìm. Không cho lần đánh giá nâng WAIT thành NOW. Ghi mã lý do cùng trạng thái trước và sau khi hoàn tất, không lưu câu gốc trong trace.

| Nhánh Gemini qua UI tách biệt | Receipt và version hiện tại / mặc định | Kết quả |
|---|---|---|
| Yêu cầu Đống Đa rồi trả lời “4 triệu nhé” | SUCCESS 1/0 rồi SUCCESS 2/0, ngân sách 4.000.000 | Có yêu cầu chờ trước câu trả lời, sau đó 1 job, snapshot khớp |
| Yêu cầu chờ rồi “để mai tìm” | SUCCESS 1/0 rồi không phát sinh receipt, vẫn 1/0 | Có pending trước hoãn, sau hoãn hết pending, 0 job |

Tổng 9 HTTP attempts Gemini gồm 2 lượt chẩn đoán, 4 cho nhánh trả lời và 3 cho nhánh hoãn. Bản P02 trong lần thử này còn đang phát triển. Sau đó thu hẹp tình huống gọi sửa và kiểm lại offline. Chưa thử đủ live hồ sơ có mặc định, chủ đề chờ khác, hoặc trường hợp model bỏ sót hoàn toàn thành KEEP. Không tự gọi lại mọi KEEP.

Kiểm PostgreSQL riêng với quyết định ngữ nghĩa giả lập. Giữ tab thứ nhất đang trả lời về ngày dọn, tab thứ hai bị RUN_ACTIVE. Khi gửi lại bằng request ID khác với lượt thứ nhất, không có job thứ hai. Yêu cầu tìm mới chủ động được chấp nhận. Giữ khóa và kiểm version hiện có. Kiểm riêng worker phát lại, sửa hồ sơ và hai scope. Không có migration.

## M2–M3 · Phạm vi đề nghị, giá và lịch đọc

- Reader tách tín hiệu có thể hiển thị và bằng chứng được xác nhận. Cùng một hàng đợi cho yêu cầu có hoặc không có trần. Nếu không phân biệt được đối tượng thuê sau lỗi, tin đi vào mục kiểm tra riêng. Không sử dụng mã BUDGET làm chứng cứ. Xét lại lựa chọn ở ghép khi hồ sơ đổi, kiểm quyền, hạn và chính sách bằng chứng phiên bản 4. Phạm vi khôi phục giới hạn ở các quan sát còn lưu và hợp lệ, gồm cả mục cần kiểm tra, chưa có kho tất cả ứng viên.
- Không nâng giá gợi ý thành chi phí cả căn. Đối chiếu phần số với câu gốc, kỳ thu, phép chia nguyên và giá nguồn. Dùng [num2words](https://pypi.org/project/num2words/) bản 0.5.14 đối chiếu cách viết số chuẩn. Tách phí theo người và điều kiện thuê. Không mặc định khoản thiếu bằng 0. Chỉ nối thuộc tính trong cùng đề nghị.
- F02_READER_POLICY=compact bật đọc nhóm có chỉ số dòng, khôi phục đoạn ở server, sắp thứ tự đọc và giữ địa danh nhiều tỉnh chưa rõ ngoài Top 5. Giá trị mặc định trong cây sửa là standard. Cả hai cùng dùng một số thay đổi an toàn. Muốn quay về đối chứng nguyên trạng cần image a1b8ea3. Chưa thay image chính.
- Thiết lập tối đa 3 lần gọi. Theo dõi token, thời gian gọi và xác thực, số tài liệu trong lần sàng lọc và các trường timing số do llama.cpp cung cấp. Không coi toàn bộ thời gian dư là hàng đợi GPU. Worker kiểm tra ngân sách đã tiêu, dự báo bằng lần cùng loại trong job nếu có và trừ 100 ms ghi sổ trước deadline cha. Timeout HTTP vẫn 6 giây. Đợt đầu Đống Đa có hai ReadTimeout 6026 và 6069 ms. Lần chạy lại thành công. Chưa xác định được phần thời gian chờ bên trong server hay bảo đảm cold start.

### Red team local

Qwen3.5-4B Q4_K_M qua llama.cpp trên máy local. Tin tổng hợp không trộn với đánh giá nguồn thật.

| Phép thử | Kết quả |
|---|---|
| [Hai nhóm 6 tin, thứ tự thuận và đảo](finalchallenge.jsonl) | 3/5 tin riêng xuất hiện ở mỗi chiều, 2 xác nhận và 1 cần kiểm thêm. Không đưa suất ghép, văn phòng hoặc giá cũ vượt trần vào Top 5. Bản gốc ở chiều thuận có 5 tin riêng, 2 suất ghép và 1 giá cũ trong 8 vị trí. |
| Đọc từng tin và [đối chứng bổ sung](controls.jsonl) | 5/5 tin riêng được xác nhận khi có ngân sách riêng từng tin. Hai tin mất trong nhóm là STUDIO và SECURITY. Đọc lẻ tốn nhiều lượt hơn nên không lấy tỷ lệ này làm chất lượng theo job. |
| [Ép timeout](fault.jsonl) | 16 kịch bản không đưa tin chưa đọc vào danh sách chính. Đây là kiểm thử suy giảm, không tính là truy vấn thành công. |
| [16 tình huống giá × 2 phạm vi](prices.jsonl) | 6/10 kết luận PASS cần có, 26/32 UNKNOWN, 0 PASS sai trên tập này. Bản gốc 5/10 và 27/32 UNKNOWN. Vẫn thiếu 1 DIFFERS. |

Qwen gán tổng tiền thu nhiều tháng thành giá một tháng trước bước chia. Với phí theo đầu người, một lượt nói không có phí, lượt khác gán sai số hoặc cơ sở thu. Số bằng lời có phần lẻ ngoài dạng chuẩn chưa quy đổi được. Một số biến thể prompt thử ở dev giúp ca trả gộp nhưng giảm ổn định khi xử lý phí, nên không đưa vào bản chạy. Chưa đạt ba ca khóa gồm 7 triệu hai tháng, tổng 4,14 triệu cho hai người và cách nói “ba triệu rưỡi”. Giữ UNKNOWN nếu thiếu chứng cứ.

## M4 · Đánh giá nội bộ có ẩn phương pháp

[24 nhu cầu](queries.json) × 4 cấu hình. Mỗi cấu hình tối đa 5 lượt khám phá, 6 lượt đọc chi tiết, 3 lượt model và 45 giây mỗi nhu cầu. Xoay thứ tự cấu hình. Dùng cùng phản hồi nguồn trong RAM nếu cùng yêu cầu trong một ca. Không dùng kết quả xếp hạng để gợi ý cho cấu hình khác. [197 yêu cầu đến nguồn](wire.json), dừng đọc thêm HelpRent sau giới hạn. Tập chấm có Trọ Hà Nội, eno.vn và HelpRent. Không gọi Gemini cho P02. Số lượt đọc logic gồm lượt được phục vụ từ cache. Thời gian các cấu hình không độc lập với cache.

| Cấu hình | Tin hữu ích tạm tính / vị trí | Tin hữu ích / yêu cầu | Đủ HARD có căn cứ trong mẫu | Rỗng / 24 | Lượt đọc / model | Token báo về | Trung vị ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| frozen · a1b8ea3 | 64/65 | 2,67 | 4 | 9 | 172 / 37 | 20.675 | 7.657 |
| safety · kiểm tra mới, đọc chuẩn | 20/20 | 0,83 | 5 | 16 | 172 / 38 | 21.937 | 6.250 |
| rotation · luân phiên, đọc gọn | 9/9 | 0,38 | 2 | 20 | 173 / 28 | 16.107 | 2.110 |
| candidate · thích ứng, đọc gọn | 28/28 | 1,17 | 5 | 16 | 172 / 40 | 24.162 | 7.672 |

[Điểm](score.json) · [Dữ liệu đo](results.json) · [Nhãn](labels.json) · [Thử gộp](sensitivity.json) · [Manifest lúc chạy](manifest.json).

- Xem các gói dữ kiện sắp theo mã băm, ẩn thứ hạng, phương pháp và điểm. Chốt nhãn trước khi mở bảng kết quả. Một lượt chấm nội bộ bằng AI. Chưa có người phân xử riêng. Hợp Top 5 có 67 cặp, thêm 17 ngoài danh sách, tổng 84 cặp từ 78 cụm URL và mã căn nếu có. 39 P có căn cứ sơ bộ theo tin, 34 A còn thiếu diện tích, 8 D nhỏ hơn yêu cầu, 1 S ở ghép, 1 R mâu thuẫn hoặc nhiều điều kiện, 1 M không đủ dữ liệu chấm. M xuất hiện trong frozen, không tính là âm.
- Thước đo tạm P+A đếm theo cặp nhu cầu và cụm đăng. Người chấm chỉ xét dấu hiệu trong nội dung và giá tháng công bố, chưa kiểm chứng đủ mọi khoản hoặc việc UI ghi thiếu trên từng thẻ. Vì vậy số hữu ích là ước lượng rộng. Không có mã phòng vật lý được xác minh, không suy số phòng thật. Trong 73 cặp P+A có 64 được frozen đưa vào Top 5 và 28 được candidate đưa vào, tương ứng 87,7% và 38,4% recall trong pool. Gộp thử ba nhóm nghi đăng lại cho kết quả 59 và 28. Không nhóm nào hiển thị tin D trong mẫu.
- Candidate có 47 kết quả đọc mang lý do BUDGET. Trong các cặp P+A thực sự lấy mẫu ngoài Top của nó có 12 BUDGET. Không đủ dữ liệu để gán nguyên nhân cho tất cả 45 cặp bỏ lỡ. Nhóm tin có giá tháng ở trường cấu trúc và không nhắc lại tiền trong mô tả đặc biệt dễ bị giữ. Không hạ yêu cầu chứng minh giá để lấy thêm tin.
- Candidate so với safety tăng 0,33 tin/yêu cầu, khoảng bootstrap thăm dò 95% [0,00 đến 0,94]. So với frozen giảm 1,50, khoảng [−2,58 đến −0,25]. Chỉ có 7 cụm tỉnh thành. Safety và candidate khác cả bước đọc, nên dùng rotation và candidate để so lịch trên cùng reader. Chưa có cận dưới dương. Token thực dùng cũng tăng. Không xem đây là thắng đối chứng.
- Chưa phải holdout xác nhận cuối. Không có khóa theo họ nhu cầu và mọi cụm liên nguồn, không có người chấm thứ hai, chưa khóa mức tăng tối thiểu và trần tổng token độc lập. Bảng dùng lần chạy tại manifest. Đã chỉnh mã và định dạng công cụ sau khi khởi chạy nên hash hiện tại khác. Không dùng bảng này để xác nhận bản cuối. Đã bổ sung phép thử gộp, recall và xử lý timeout sau khi chấm, không thay nhãn. Lần thử kế tiếp cần đóng băng lại ứng viên và dùng tập khác.

[400 replay](replay.json) dùng 100 lượt mỗi cấu hình và tải, 6 tin mỗi lượt với hàm mô hình mô phỏng. p95 xử lý cục bộ ở tải 1/2 là 4,36/5,89 ms cho standard và 4,25/5,27 ms cho compact. Không gồm HTTP, GPU hay DB. 24 lượt thật mỗi cấu hình chưa đủ báo p95. Chưa đo riêng RAM/VRAM, lạnh/nóng và thời gian tới tin hữu ích đầu tiên với tải đồng thời.


## Kiểm chứng và lặp lại

Chạy từ root trên Windows với Docker Desktop, database test tách biệt và môi trường Python khóa bằng uv. Không chạy pytest vào DB người dùng. Đợt đầu trộn cấu hình Graphiti vào toàn suite gây lỗi thu thập, đã tách server Graph riêng. Đợt đầu P01 và UI bắt được regression, đã sửa và chạy lại. Lỗi typecheck trên Windows do cây module tại chỗ thiếu phụ thuộc, kiểm lại trong image cài từ npm lock.

- Trong backend, `uv sync --frozen --offline` và `ruff check app tests ../tools/f02_paired_pilot.py ../tools/f02_pilot_score.py ../reports/m04-a1b8ea3/replay.py` thành công. Ruff format check 99 file. `git diff --check` thành công với cảnh báo LF/CRLF.
- Trong container có PostgreSQL thử, `python -m pytest -q --tb=short -o faulthandler_timeout=40 tests ../tests/agent_evals -m 'not live' -rs` qua 888, bỏ qua 2 ca FalkorDB, loại 13 ca live, 1 cảnh báo Pydantic từ Graphiti. Với HOMEMATCH_TEST_FALKORDB=1, bộ test_memory riêng qua 21 gồm cả 2 ca này, 19 trùng bộ trước. Tổng 890 ca backend khác nhau. Chạy bổ sung test_paired_pilot sau khi bổ sung lỗi timeout.
- Web image dựng lại từ lock. `docker run --rm hm-m04-web:trial npm run typecheck` thành công. Trong web, `npm run test:e2e` ở 13056 với model fixture qua 56/76, bỏ qua 20 theo biến môi trường. Các nhóm cần điều kiện riêng gồm chat-research, cost-scope-live, evidence-stack, journey-live, listing-evidence-live, live-audit, pending-search, rental-choices, research-adversarial và research. Các phép thử live riêng không tương đương chạy trọn 76 ca.
- Đợt đầu không có reader, nguồn vẫn có tin nhưng không có đề xuất. Sửa UI cho phép xem căn cứ của các tin giữ ngoài, kèm lý do. Bật Qwen trên stack fixture. Địa danh Hà Đông có hai tỉnh thành trong dữ liệu hành chính, do đó ca kiểm chấm lại sử dụng địa chỉ đầy đủ Hà Đông, Hà Nội và giữ assertion về danh sách không rỗng. Đã thấy 0 tin chính khi nhập địa danh mơ hồ và có test riêng cho địa danh nhiều tỉnh. Hai scope Đống Đa, cách ly tài khoản, khôi phục thông tin nguồn và chấm lại sau đổi diện tích được kiểm trên nguồn thật bằng `npm run test:e2e -- evidence-stack.spec.ts listing-evidence-live.spec.ts -g "two scoped|changed profile reassesses|actual publisher observations"` với LIVE_RENTAL_SOURCES=1 và ISOLATED_F02_STACK=1. Cả 3 đã qua lần chạy cuối. [Các lần gọi gần nhất](ui-attempts.json) theo thứ tự mới nhất trước. Trong lần cuối ở Đống Đa, Hà Nội, sàng lọc hết 6014 ms nhưng hai lượt đọc chi tiết sau đó thành công. Chỉ còn 1 tin chính thay vì 5 như lần trước. Qua kiểm thử luồng chưa bảo đảm độ phủ ổn định.

### Chấm lại không gọi mạng

Từ root, dùng Python của backend. Đặt PYTHONPATH gồm backend và backend/tests khi chạy replay. Copy script replay vào thư mục thử nếu muốn giữ số đo lịch sử vì nó ghi cạnh script.

```powershell
$python = "backend/.venv/Scripts/python.exe"
& $python tools/f02_pilot_score.py reports/m04-a1b8ea3
$env:PYTHONPATH = "backend;backend/tests"
$env:PYTHONUTF8 = "1"
$env:F02_READER_POLICY = "compact"
& $python reports/qa-a1b8ea3-2026-12-24/challenge.py --timeout
```

Thử Qwen thực bằng cách bỏ --timeout và dùng --port 17827, thêm --suite controls để chạy đối chứng. Bộ giá dùng `reports/f02-harness-redteam-1224/reader.py 17827 <đường-dẫn-mới>` với dữ liệu tổng hợp. Loại trường responses trước khi lưu báo cáo.

Đợt nguồn mới cần thư mục riêng chứa backend đã xuất từ Git. Dùng `tools/f02_paired_pilot.py --old <backend-đối-chứng> --queries <tập-mới.json> --out <thư-mục-chưa-tồn-tại> --port 17827 --live`. Chỉ chạy khi đủ quyền và nguồn hết giới hạn. Đưa stdout trực tiếp cho người chấm, không ghi nội dung nguồn thành log. Khóa quy tắc, phiên bản, nhãn và cụm trước khi mở kết quả. Kiểm lại giới hạn nguồn, chi phí và chống trùng theo điều kiện triển khai.

**Ưu tiên tiếp theo** là giảm số tin đúng bị giữ khi đọc nhóm. So trên cùng quan sát được phép giữa giá công bố theo tháng, căn cứ xác nhận đơn vị thuê và trường hợp giá đổi theo thời gian. Giữ phép thử đối chứng phòng riêng, giường và giá cũ. Chỉ chạy holdout xác nhận mới sau khi khóa lại mã, ngân sách và tiêu chí.
