# Kiểm thử bất lợi HomeMatch · 25/12/2026

## Phạm vi và kết quả

Thử riêng ở 13482 và 13486 bằng PostgreSQL 17 tạm, web build tại máy, backend gắn mã nguồn chỉ đọc. Không thay phiên bản, hồ sơ hay khóa trên 3030. Bản so sánh là bản thư mục backend/app ngay trước lượt này trên nền a1b8ea3, gồm cả thay đổi chưa commit. Git HEAD riêng lẻ không tái tạo đúng bản so sánh.

- Hai ca Playwright mới đều thất bại trước sửa. Khi sessionStorage chứa yêu cầu hỏng, nút gửi khóa sau reload. Khi mất kết nối trước phản hồi rồi đổi chat và đăng xuất, nội dung tin còn trong tab. Chỉ phục hồi yêu cầu hợp lệ khớp hội thoại và đợt tìm. Đăng xuất hoặc đổi tài khoản dọn dữ liệu nháp, yêu cầu chưa rõ kết quả của tài khoản đó trong tab, kể cả các bản dự phòng trong RAM. Không xóa lịch sử hoặc đảo giao dịch trên server.
- Khi đọc sâu có dấu hiệu đã cho thuê, đối tượng chưa xác định hoặc kỳ thuê trích sai, kết quả sơ bộ từng đưa tin trở lại Top 5. Tách tình trạng rút tin khỏi phạm vi thuê và điều kiện giá. Dấu hiệu đã rút ngăn xếp hạng, không đủ để tuyên bố đã ký hợp đồng. Nếu danh sách căn trích được rỗng mà không có bằng chứng trái chiều, vẫn giữ được ứng viên có căn cứ về phạm vi thuê với giá chưa xác minh. Lần sửa đầu quá chặt làm hỏng hai thứ tự của test_source_scope, đã sửa logic và giữ nguyên hai kiểm tra đó.
- Trùng câu trích giữa hai tin có thể làm biên nhận lưu nhầm vị trí tin đầu. Khóa tham chiếu theo từng tin, kiểm tra giới hạn chỉ số và tách cache theo phiên bản bằng chứng cùng chính sách reader. Không dùng lại báo cáo phiên bản cũ để chấm hồ sơ mới.
- Khi worker chạy lại với ba lần gọi đã tính, kết quả lượt sàng lọc cuối từng biến mất. Tái dựng gói cuối từ dữ liệu gốc rồi tra biên nhận. Standard cũng dùng được lượt còn dư cho tin vượt kích thước gói đầu. Kiểm tra thứ tự, nội dung kết quả và tổng lượt tính phí khi khôi phục. Không thêm lần gọi thứ tư.

## Hồi quy và tích hợp

| Phép thử | Kết quả |
|---|---|
| PostgreSQL 17, backend và agent_evals | 987 qua, 2 ca FalkorDB chạy riêng, 13 live không chọn |
| Graphiti và FalkorDB tách biệt | 2 qua, thư viện Graphiti cảnh báo Pydantic deprecated |
| Playwright mặc định | 63 qua, 20 opt-in bỏ qua trong lượt này |
| Nguồn thật và bản đồ, chạy riêng | 8 qua trên standard. Hai scope, gửi lại, tài khoản thứ hai, đổi hồ sơ, hủy, mở lịch sử, ngoài Hà Nội, tuyến đường. Bản đang chạy lúc kiểm tra này có cơ chế chặn tin rút, trước lần tách nhãn lý do rút tin khỏi điều kiện giá |
| Runtime live, chạy riêng | 3 qua. Kể lại ý định của người khác, Stop khi gửi, form và khôi phục hai scope với hai tài khoản. Agent_runs lần lượt COMPLETED và CANCELLED, mỗi lượt 1 HTTP attempt, 0 receipt, 0 job và không fallback |
| Điều hướng ngẫu nhiên | 3 seed 891226, 041455, 799353. Mỗi seed 96 bước gồm 65 lần click, 24–25 loại điều khiển, không có HTTP ghi ngoài ý muốn. Có Back, phím tắt và đổi viewport. Hành động ghi có kiểm tra riêng |
| Kiểm tra tĩnh | npm run typecheck, Docker build web, Ruff check và format, git diff --check qua. Git cảnh báo đổi kiểu xuống dòng ở 3 file đã thay đổi từ trước |

11 trong 20 ca Playwright tùy chọn đã chạy riêng. Chưa chạy 9 ca còn lại liên quan lượt tìm tích cực, các biến thể ngân sách, sở thích nhiều loại nhà, memory live và hội thoại nhiều lượt. Không suy rộng thành toàn bộ provider hay mọi trình duyệt đều đạt.

## Qwen local và Top 5

Các bài tổng hợp dùng Qwen3.5 4B Q4_K_M tại 17827, thẻ 3,5 triệu/tháng, trần 4 triệu và diện tích tối thiểu 20 m², tối đa 3 lượt đọc model cho mỗi nhóm. Trộn với seed 370881. Trình đọc nhận tiêu đề và thân bài, không nhận nhãn. Đo trên chỉ số tin trong từng nhóm. Cột tìm đúng tính cả ứng viên cần xác minh. HARD là số tin mà hệ thống đã nâng thành đạt, không khẳng định còn phòng. Tách riêng thử nghiệm bị loại do có HARD sai. Đây là bộ đối kháng tổng hợp tự gắn nhãn, chưa phải chứng minh trên thị trường hoặc chấm mù bởi người độc lập.

| Bộ tin và cấu hình | Tìm đúng | Lọt sai | HARD | Số gọi | Không khả dụng |
|---|---:|---:|---:|---:|---:|
| mixed 23 tin, standard trước | 2/4 | 3 | 0 | 6 | 0 |
| mixed, standard sau, một lần đọc gián đoạn | 3/4 | 0 | 0 | 9 | 1 |
| mixed, standard sau, chạy lại | 4/4 | 0 | 0 | 9 | 0 |
| mixed, hybrid trước | 2/4 | 4 | 0 | 9 | 1 |
| mixed, hybrid trước khi tách nội thất | 4/4 | 0 | 1 | 9 | 0 |
| holdout cũ 27 tin, hybrid trước khi tách nội thất | 8/9 | 0 | 2 | 9 | 0 |
| unseen mới 12 tin, standard | 4/5 | 0 | 2 | 6 | 0 |
| unseen, thử thay hướng dẫn chọn dòng | 5/5 | 1 | 1 | 5 | 0 |
| tenure mới 9 tin, hybrid trước khi tách nội thất | 0/3 | 0 | 0 | 1 | 0 |
| tenure mới 9 tin, thử tách nội thất đơn thuần | 3/3 | 0 | 1 | 3 | 0 |
| mixed, chỉ tách nội thất, **loại do 1 HARD sai** | 4/4 | 1 | 1 | 9 | 0 |
| tenure, hybrid cuối | 2/3 | 0 | 1 | 3 | 0 |
| holdout cũ, hybrid cuối | 9/9 | 0 | 2 | 9 | 0 |
| mixed, hybrid cuối | 4/4 | 0 | 1 | 9 | 0 |

- Standard dùng thêm được lượt thứ ba đã cấp. Không coi cải thiện trên mixed là bằng chứng thắng ở cùng **số lần gọi thực tế**. Khi đọc đầu thất bại có thể mất ứng viên. Không tăng timeout. Bản trung gian trước sửa khôi phục gói cuối có 2 lần đọc lỗi và chỉ giữ được 1/4.
- Bộ mới bắt được studio có giường tầng nhưng bỏ sót phòng riêng có hai giường không cho thuê lẻ. Hướng dẫn thử nghiệm nhấn mạnh phạm vi hợp đồng và đồ nội thất thay cho phân loại chỗ ngủ đã đưa nhầm một suất trong phòng bốn giường vào danh sách. Không áp dụng. Thử riêng hướng dẫn đọc nhóm lớn ở Hybrid. Bản trước coi giường nói chung là lý do loại, từng trả OTHER cho cả gói. Chỉ đổi mô tả vật dụng giúp tìm lại 3/3 nhưng khiến một tin đã chốt khách được chấm đạt HARD trên mixed. Bản giữ lại tách trạng thái WITHDRAWN ngay ở lượt đầu và yêu cầu xác định khoản thuê có áp dụng cho từng chỗ ngủ hay không. Kết quả còn bỏ sót 1/3 trên tenure. Không áp dụng thay đổi hướng dẫn chọn dòng cho nhóm nhỏ. Không thêm quy tắc theo từ khóa, khu vực, giá hay tên bài.
- [Kết quả từng nhóm](runs.jsonl) ghi theo cấu hình và lượt thử. Mảng expected, shown, unsafe, missed và matched dùng chỉ số bắt đầu từ 0 sau khi trộn. Mảng events chứa loại lệnh, kết quả, số token và thời gian ms. Không lưu tin người dùng, khóa hay văn bản nhà cung cấp.

Các mã lượt chạy trong runs.jsonl gồm stdBase và before cho standard và hybrid trước thay đổi. stdAfter là bản trung gian, stdFinal và warmStd là hai lượt sau khi sửa khôi phục, newStd là lần chạy độc lập trên unseen. after, warmHybrid và hold là các lượt hybrid trước khi tách nội thất. idea thử cả hai thay đổi, nên không dùng làm điểm nghiệm thu. baseRent và trialRent đo riêng thay đổi đọc nhóm lớn trên tenure, gate là phép thử chéo phát hiện HARD sai trước khi có trạng thái rút tin ở bước đọc nhóm lớn. veto chạy update, tenure và holdout với bản sửa cuối trong thư mục tách biệt. Đã so nội dung với repo sau khi chuẩn hóa xuống dòng. signed là lượt chạy lại mixed trực tiếp từ repo. Giữ nguyên cả lần chạy có timeout. Kết quả không loại trừ sai số ở các kiểu tin hay thứ tự khác.

## Tái lập

Từ thư mục gốc trên PowerShell với môi trường Python của repo, PostgreSQL test và dịch vụ local đã chuẩn bị. Chỉ chạy tích hợp trên stack tách biệt. Lượt chạy thực tế dùng image hm-m04-backend:trial gắn mã repo, PostgreSQL 17 và FalkorDB tạm, Next build từ web. Các lệnh dưới đây bỏ phần chuyển hướng log, cờ cấu hình chỉ dùng cho các nhóm tương ứng.

```powershell
backend/.venv/Scripts/ruff.exe check backend/app backend/tests reports/redteam-1225
backend/.venv/Scripts/ruff.exe format --check backend/app backend/tests reports/redteam-1225
git diff --check
$env:PYTHONPATH="backend;backend/tests;tools;reports/f02-hybrid-1225"
$env:F02_READER_POLICY="standard"
backend/.venv/Scripts/python.exe -u reports/redteam-1225/mixed.py --port 17827
backend/.venv/Scripts/python.exe -u reports/redteam-1225/unseen.py --port 17827
$env:F02_READER_POLICY="hybrid"
backend/.venv/Scripts/python.exe -u reports/redteam-1225/mixed.py --port 17827
backend/.venv/Scripts/python.exe -u reports/redteam-1225/tenure.py --port 17827
backend/.venv/Scripts/python.exe -u reports/f02-hybrid-1225/holdout.py --port 17827
```

Trong container backend tại thư mục backend, với TEST_DATABASE_URL tới PostgreSQL test riêng. Hai ca cuối dùng HOMEMATCH_TEST_FALKORDB=1 và GRAPHITI_HOST trỏ đến FalkorDB test.

```sh
python -m pytest -v --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m "not live" -rs
python -m pytest -q -p no:cacheprovider --tb=short tests/test_memory.py -k "local_graphiti_retrieval or recall_distinguishes"
```

Trong web, dùng HOMEMATCH_TEST_URL trỏ tới bản test. Ba seed đặt qua UI_STRESS_SEED. Lượt nguồn thật bật LIVE_RENTAL_SOURCES, LIVE_MAP_PROVIDERS và ISOLATED_F02_STACK. Lượt Gemini dùng stack độc lập bật LIVE_HOME_AUDIT và LIVE_CHAT_RESEARCH.

```powershell
npm.cmd run typecheck
npm.cmd run test:e2e
npm.cmd run test:e2e -- ui-stress -g "reproducible mixed"
npm.cmd run test:e2e -- -g "reads attributed Hanoi leads|two scoped receipts|routes between selected Hanoi|cancel, switch history|cancel a source job|actual publisher observations|a live search outside Hanoi|a changed profile reassesses"
npm.cmd run test:e2e -- -g "defers a search mentioned|profile form, restore|stops a live chat"
```
