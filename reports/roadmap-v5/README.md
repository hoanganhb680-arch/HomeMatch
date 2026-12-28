# Kết quả vòng duyệt HomeMatch v5 · 26/12/2026

[Nhóm 3 · Tài khoản và khám phá phòng trọ](group3.md)

[Kiểm thử cuối nhóm 2 và nghiệm thu Gemini · 27/12](final-redteam.md) · [Kết quả theo từng lượt chạy](final-redteam.json)

[Thiết kế và kịch bản duyệt](../../docs/roadmap-v5/README.md) · [42 nhóm rủi ro](../../docs/roadmap-v5/matrix.md) · [Baseline Git](baseline.json)

[Bàn giao tìm kiếm, thời hạn và hạn mức Gemini](handoff-recovery.md) · [Số liệu hai lần phục hồi](handoff-recovery.json)

[Thời gian chờ Gemini và ngân sách xác minh tin](timeout-budget.md) · [Số đo, tiêu chí và liên kết tin thật](timeout-budget.json)

[Kiểm tra lại Gemini, quyền lưu và phục hồi khi đang đọc tin](regression-decisions.md) · [Ba lần restart](regression-decisions.json)

[Kết quả sửa luồng hỏi giá, hoãn tìm và phục hồi](stabilization.md) · [Số liệu kiểm tra](stabilization.json)

[Đợt kiểm tra nền trước nhóm 3](foundation-audit.md) ghi các lỗi mới, kết quả chạy thật và [đối chiếu sau restart](foundation-restart.json).

Xem [vòng kiểm thử tiếp theo trên Decision-7 và v5](flow-review.md) để biết kết quả sau sửa. Số liệu dưới đây thuộc vòng duyệt ban đầu.

## Kết luận

Bản mẫu đủ để duyệt giao diện và cách giao tác vụ đọc. Chưa có quyết định phát hành. Không thay ứng dụng, cấu hình hoặc DB ở cổng 3030. Không gọi Gemini. Không gửi tin cho bên ngoài. Các phép đo dưới đây trên Windows, Python 3.11, PostgreSQL 17 trong container riêng và Chromium của Playwright thuộc web, cùng máy đang có dịch vụ HomeMatch.

### M0 · Đối chứng

- Mốc Git 793f24a. Kiểm hash các đối tượng Git và diff ứng dụng với mốc trước replay. Khóa nguồn tin và quyền đọc theo tài liệu tại commit. Đây là rà phạm vi đã ghi trong dự án, chưa xin hoặc xác minh lại điều khoản cấp quyền mới của nhà cung cấp.
- Trước khi thêm kiểm thử, chạy offline với MODEL_MODE=fixture và F02_DECISION_SUPPORT=1. 1.300 qua, 3 bỏ qua, 13 live không chọn, 194,17 giây. Có cảnh báo cấu hình Pydantic deprecated từ Graphiti. Số đếm không cộng 38 ca riêng của tests/agent_evals. Kiểm tra cấu trúc 111 hội thoại, 169 lượt, 54 dev, 57 holdout. Đây không phải điểm Gemini.
- Kiểm tra cũ có 25 vị trí trong 8 lượt, 10 ghim, 20 cận dưới chi phí và 0 tổng chi đầy đủ. Không chấm lại được từng tin từ số liệu tổng hợp. e2e-final.jsonl trong thư mục tradeoffs có nhãn decision-6 nên không dùng làm bằng chứng Decision-7.
- Replay mô phỏng sau bước đọc, seed có sẵn trong reports/f02-decision/pool.py. Không gọi web, không gọi model. Đo một lượt sau import, đơn vị thời gian ms. Không cộng thời gian model và worker vào phép đo này.

| Tập hồi quy | Ca | Vị trí đủ chứng cứ đúng | HARD sai | Vi phạm vào Top 5 | Recall | nDCG | p50 / p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dev cũ | 12 | 39 | 0 | 0 | 0,9722 | 1,0000 | 1,26 / 1,77 |
| Holdout cũ | 36 | 122 | 0 | 0 | 0,9526 | 1,0000 | 1,25 / 1,53 |

### M0.2 · Điều phối

- Chạy lại toàn bộ backend sau khi thêm 6 ca. 1.306 qua trong 195,79 giây, 13 live tách riêng, 3 ca FalkorDB bỏ qua ở lượt này. Chạy riêng đủ 3/3 qua trong 3,57 giây với container tạm falkordb/falkordb-server:6.2.1-redis trên loopback 16375. Còn cảnh báo Graphiti như trên. Ruff và uv pip check qua. Đã tắt cả hai container thử.
- Chạy lại cùng sáu phép thử đổi ID và thứ tự bằng Qwen, qua 6/6. Lần đầu 5,52 giây, các lần sau 0,97–1,39 giây. Chưa loại trừ độ trễ máy nguội. Không tính hai lần chạy là 12 kịch bản độc lập.
- 26 kiểm thử A2A và PostgreSQL chọn riêng qua trong 14,09 giây. Có 6 ca bổ sung, những ca còn lại thuộc bộ cũ. Mười lượt SendMessage với id truyền khác nhau và cùng messageId, tải 5, tạo một ResearchJob. p95 nội suy 85 ms trên TestClient và DB thử. Hai lệnh hủy cạnh tranh chỉ một thành công. Cả năm client dùng chế độ chờ nhận trạng thái đã hủy.
- Cửa sổ đo chờ và hủy có 76 câu SQL, 20 FOR UPDATE. p95 thời gian thực hiện câu lệnh có khóa 36,04 ms, gồm truy vấn cùng thời gian chờ. Không phải 36,04 ms chờ khóa thuần. Số lần poll phụ thuộc lịch chạy. Khi nối M1a ưu tiên trả task sớm và đo giảm số lần lấy khóa.
- 51 kiểm thử mô hình và API mẫu qua, gồm 16 chuỗi ngẫu nhiên 70 thao tác, hủy một nhánh đang đọc chung, kết quả muộn, thay phiên bản, phủ định quyền, timeout, lỗi JSON, xung đột và hai phiên. Đây không phải 51 ca A2A. Từng dòng trong ma trận 42 được ghi mức kiểm riêng.
- Qwen local qua llama.cpp, tệp 35.gguf. Bốn ca thăm dò đầu gồm Đống Đa, hoãn, so hai phòng và địa bàn không có trong mẫu. Lần đầu 7,3 giây, ba lần kế tiếp 1,16–1,20 giây, gồm chờ máy. Bản mẫu giới hạn mỗi yêu cầu một lượt model và tối đa ba bước đọc. Không kết luận về p95 provider từ số đo này.
- Tái hiện lỗi trình bày. Model chọn đúng hai mã nhưng đề xuất giải thích, giao diện ban đầu chỉ mở căn đầu. Thử gộp nhãn hành động làm hai ca live sai. Đã bỏ thay đổi đó. Hiện giữ nguyên phân loại theo ngữ cảnh, khi trình bày phân tích thì bao phủ toàn bộ tập đích. Lệnh so thiếu đối tượng bị từ chối. Thử ba căn với cả hai thứ tự và hai kiểu đề xuất, bao gồm bản sửa phí. Thử thêm ba yêu cầu khác với kho gốc và kho đảo thứ tự, thay mã toàn bộ phòng, giữ nguyên chọn lựa theo ID tương ứng. 6/6 lượt Qwen qua, 0,97–1,64 giây. Không suy rộng thành độ chính xác chung.

### M0.5 · Trải nghiệm

- Playwright 18/18 ở lượt cuối. Bốn màn 320, 390, 768, 1440 chạy ba hành trình cho mỗi cỡ. Kiểm ghim → phòng → Back → tin thiếu vị trí, so sánh → đổi trần → sửa phí → hoàn tác, nhập tin → lịch → reload → hủy → bỏ lưu.
- Bốn ca bổ sung gồm mất map và model, phản hồi sau khi người dùng đã rời màn, giữ nháp thêm tin qua Back và đối chiếu ghim với thẻ khi đổi trần từ thuê riêng sang tổng chi. Mất kết nối và phản hồi muộn dùng chặn mạng chủ động của Playwright.
- Hai ca UI gọi Qwen thật trên kho mẫu. Màn hẹp sửa phí xe thành 215.000 rồi so hai phòng, chi phí ít nhất 3.965.000 đồng còn thiếu điện nước. Desktop tìm Đống Đa rồi hoãn, màn danh sách không tự mở tìm mới. Không phát job sản xuất.
- Chưa đánh giá với 5–8 người dùng, chưa có mẫu kín độc lập, chưa có TCK và chưa chạy vòng đời bền của Coordinator mới qua restart. Prototype là trang web riêng, một lượt ngôn ngữ có ngữ cảnh phòng, không có hội thoại nhiều lượt F01 trên bản mẫu. Dữ liệu trình duyệt không đồng bộ và không có đăng nhập. Ảnh, tin và ghim chỉ minh họa.

## Chạy lại từ gốc repo

Cần backend/.venv theo uv.lock, npm ci tại web, trình duyệt Chromium của Playwright. Không dùng DB cá nhân cho các lệnh thử. Đặt HM_REVIEW_MODEL_PORT bằng cổng loopback thực của llama.cpp. Nếu bỏ trống, vẫn xem và thao tác thủ công. Không có chuyển sang cloud.

```powershell
python prototype/baseline.py
backend/.venv/Scripts/python.exe prototype/replay.py
backend/.venv/Scripts/python.exe -m pytest -q prototype/checks -o asyncio_default_fixture_loop_scope=function
$env:HM_REVIEW_MODEL_PORT = (Get-NetTCPConnection -State Listen -OwningProcess (Get-Process llama-server).Id).LocalPort
backend/.venv/Scripts/python.exe -m prototype.checks.semantic
backend/.venv/Scripts/python.exe -m uvicorn prototype.server:app --host 127.0.0.1 --port 13055 --no-access-log
```

Từ terminal thứ hai, dùng node prototype/checks/browser.cjs cho kiểm thử không cần model. Thêm --local cho vòng đủ 18 ca.

```powershell
docker run --rm -d --name hm-v5-m0-db -e POSTGRES_USER=homematch -e POSTGRES_DB=homematch_test -e POSTGRES_PASSWORD=local-test-only -p 127.0.0.1:15475:5432 postgres:17
$env:TEST_DATABASE_URL='postgresql+psycopg://homematch:local-test-only@127.0.0.1:15475/homematch_test'
$env:MODEL_MODE='fixture'
$env:F02_DECISION_SUPPORT='1'
Set-Location backend
uv pip check
uv run --no-sync ruff check app tests ../prototype
uv run --no-sync pytest -q -m 'not live'
uv run --no-sync pytest -qs tests/test_review_a2a.py tests/test_research_a2a.py tests/test_postgres.py
uv run --no-sync pytest -q ../tests/agent_evals -o asyncio_default_fixture_loop_scope=function
uv run --no-sync python ../tools/f01_evaluate.py --validate-only --split all
docker stop hm-v5-m0-db

docker run --rm -d --name hm-review-falkor -p 127.0.0.1:16375:6379 falkordb/falkordb-server:6.2.1-redis
$env:GRAPHITI_HOST='127.0.0.1'
$env:GRAPHITI_PORT='16375'
$env:HOMEMATCH_TEST_FALKORDB='1'
uv run --no-sync pytest -q tests/test_memory.py -k 'local_graphiti_retrieval_uses or recall_distinguishes or original_episode_survives'
docker stop hm-review-falkor
```

