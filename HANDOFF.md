# HANDOFF.md — RentMatch F01

## 1. Hiện trạng — đọc đầu phiên

| Thuộc tính | Giá trị tại lần bàn giao này |
| --- | --- |
| Cập nhật | 08/12/2026, Asia/Ho_Chi_Minh |
| Bộ hướng dẫn | v1.0, dành cho giai đoạn trước build |
| Feature | F01 — Preference Elicitation & Management |
| Baseline sản phẩm | [docs/f01-plan.md](docs/f01-plan.md), phiên bản 1.1 |
| Trạng thái implementation | Lịch sử chat và bảng màu mới chạy trên 3030 và 13032. Kiểm tra mở lại chat và hồ sơ cũ đạt. Ca câu hỏi chờ riêng ở §3 |
| Repo đích / branch | hoanganhb680-arch/HomeMatch, bản lịch sử chat từ nhánh `codex/f01-aqua-calm` |
| Stack/auth/database | FastAPI, PostgreSQL 17, cookie session local, MCP SDK Python 2.3, LangGraph, Next.js 16 |
| Build / unit / integration | Build Compose và frontend, test backend với PostgreSQL thật và Playwright đã chạy |
| Benchmark / eval | Đã đo fixture và chạy bộ eval F01. Gemini và Graphiti local đã chạy smoke live. Chưa nghiệm thu OpenAI hoặc Zep Cloud |
| Task kế tiếp | Chạy lại một ca Gemini sau bản sửa câu hỏi chờ |

**Đã có**. Ứng dụng chạy ở http://localhost:3030, với tài khoản fixture An và Bình. Migration 0002, API và web đã healthy. Port 3030 được chọn vì 3000 đang dùng bởi một dịch vụ khác. Scope triển khai local dùng dữ liệu tổng hợp.

**Bằng chứng**. Xem [đánh giá](reports/f01-evaluation.md), [độ trễ](reports/f01-latency.md) và [README](README.md). Benchmark 120 lượt/cấu hình với fixture nhằm đo đường local. Accepted và Profile API chưa đạt mục tiêu p95 trong lượt đo này.

HANDOFF ghi hiện trạng. Các quyết định đầy đủ nằm trong plan; không dùng file này để âm thầm đổi scope hoặc ngưỡng nghiệm thu.

**Quyết định theo yêu cầu mới nhất**. Bỏ giá trị mặc định HARD/SOFT theo field và suy luận mức cần thiết bằng từ khóa trong fixture. Live Agent đánh giá ngữ cảnh, service chỉ lưu enum được gửi rõ trong mutation, form cho người dùng tự chọn. Khi không có mức, hồ sơ giữ null.

**Rà soát nhận diện ý định**. Live Agent phát chỉ thị có cấu trúc và trích dẫn để dừng, mở lại, bỏ qua hoặc handoff. Lưu mặc định yêu cầu bằng chứng phạm vi riêng cho từng mục trong tin hiện tại. Model quyết định có cần tra memory qua adapter đọc, runtime xác minh consent. Fixture chỉ chạy kịch bản nguyên câu đã định nghĩa.

**Smoke Gemini trước khi sửa**. Đường OpenAI-compatible gặp HTTP 400 do độ phức tạp schema. Harness native ghi được hồ sơ qua MCP/PostgreSQL, nhưng ca dừng hỏi rơi vào fallback envelope. Xem [báo cáo live Gemini](reports/f01-evaluation.md#smoke-test-gemini-31-flash-lite).

**Bản sửa Gemini**. LiveAgent có lựa chọn SDK native, schema giao tiếp gọn và kiểm tra payload qua cùng schema nghiệp vụ F01. Chỉ thị dùng chỉ số đoạn của tin hiện tại. Smoke thật ghi hai tiêu chí, dừng hỏi đúng và bỏ qua lời trích dẫn trong hai lượt với ba request thành công. Holdout còn chờ nghiệm thu.

**Graphiti local**. HomeMatch có cấu hình Compose riêng cho FalkorDB và dùng khóa Gemini dành cho memory. Smoke trên graph thử nghiệm đã ghi một tin tiếng Việt, tìm được dữ kiện với truy vấn 586 ms, kiểm chứng graph tài khoản khác rỗng, xóa và xác nhận graph biến mất. Lượt ghi mất 17,747 giây. Toàn bộ ca dùng 4 yêu cầu sinh nội dung và 11 yêu cầu embedding. Chưa đo p95 và chưa chạy toàn bộ fault suite trên Graphiti live.

**Xác minh sau khi chuyển cấu hình**. Web ở cổng 3030 trả HTTP 200. REST báo model `live`, memory provider `graphiti` và consent mặc định tắt. Hai khóa Gemini khác nhau và từng khóa đã qua smoke một yêu cầu. PostgreSQL chạy 91 test backend không live. Ruff, TypeScript, Compose build và `uv lock --check` đạt.

**Kiểm thử live hai thread qua web proxy và SSE**. Mỗi thread dùng một đợt tìm riêng trong tài khoản tổng hợp. Lần đầu graph đã ghi dữ kiện nhưng lượt tra vượt giới hạn 800 ms. Đo riêng trước khi gửi request cho thấy nạp thư viện và tạo client mất khoảng 844 ms ở tiến trình lạnh. Chuyển việc nạp thư viện sang khi API khởi động và giữ giới hạn tra cứu. Lần chạy lại, thread B trả chính xác tên hồ bơi chỉ có trong thread A. Xóa đến `COMPLETED`, graph cũ biến mất, bật lại rồi tra trả rỗng, và lịch sử local còn đọc được. Outbox thread B bị hủy khi xóa trước khi dispatch. Hai lượt chạy dùng tổng cộng 12 yêu cầu sinh nội dung và 13 yêu cầu embedding theo log HTTP. Ở cả hai lần, câu trả lời xác nhận của thread A dùng fallback envelope nhưng tin người dùng vẫn được ingest. Chưa đo p95 tra cứu cold/warm.

Backend với PostgreSQL kiểm thử sau bản sửa đạt 92 test không live. Ruff đạt và web trả HTTP 200. FalkorDB không còn graph của hai tài khoản thử, cả hai tài khoản đã tắt memory.

**Sửa fallback ở thread A**. Hai checkpoint live đều ghi câu xác nhận kèm câu hỏi trong `reply_text`, trong khi `questions` rỗng. Phát lại payload cho thấy lỗi `question count mismatch` từ bộ kiểm tra câu hỏi. Adapter Gemini giữ các câu trả lời không có dấu hỏi và chỉ ghép câu hỏi từ `questions` để backend kiểm tra. Kiểm thử hồi quy dùng lại cả hai payload và kiểm tra biên câu hỏi toàn chiều rộng Unicode. Chạy live lại đúng tin nhắn cũ với memory bật trên PostgreSQL thử nghiệm tách riêng. Gemini vẫn đưa câu hỏi vào `reply_text`, còn SSE chỉ trả “Vâng, tôi đã hiểu.”. Dùng một request Gemini, không gọi tool, không ghi hồ sơ, không fallback và không có câu hỏi chờ. Outbox đã nhận tin thử rồi được hủy trước dispatch, không dùng embedding. Bản sửa đang chạy trên API local.

Backend với PostgreSQL kiểm thử đạt 96 test không live. Ruff kiểm tra và format đạt. API chạy đúng image đã smoke-test, web trả HTTP 200.

**Nghiệm thu lại hai thread trên HomeMatch sau bản sửa**. Một lượt mỗi thread, cùng tài khoản tổng hợp và hai đợt tìm riêng. Thread A trả “Chào bạn, tôi đã ghi nhận thông tin này.” trong 1,65 giây, không fallback, câu hỏi chờ hay thay đổi hồ sơ. Worker xử lý outbox A thành công. Thread B gọi `get_preferences` với `recall_context=true`, nhưng đường tra hết hạn 800 ms. Checkpoint cho thấy Gemini nhận danh sách dữ kiện rỗng, nên ca nhớ giữa hai thread chưa qua ở lượt này. Xóa đạt `COMPLETED` sau 4,25 giây, graph không còn trong FalkorDB, bật lại tra rỗng và transcript còn đọc được. Outbox B bị hủy trước dispatch, memory của tài khoản thử được tắt. Log ghi 6 phản hồi sinh nội dung và 6 phản hồi embedding, cùng một lượt tra hết hạn. HomeMatch trả HTTP 200.

**Sửa điểm nghẽn tra memory**. Một probe trên graph tổng hợp đo 741,2 ms cho embedding từ xa, 760,8 ms cho toàn bộ đường đọc cũ và 3,8 ms cho hai truy vấn toàn văn local. Đường cũ chờ query embedding trước khi chạy tìm kiếm kết hợp. Adapter FalkorDB mới tìm toàn văn song song trên edge facts và nội dung episode, vẫn giữ cùng graph theo tài khoản và epoch, cùng giới hạn 800 ms. Regression dùng FalkorDB thật với embedder bị chặn và truy vấn ban đầu mất khoảng 7 ms. Phép đo này dùng graph nhỏ, chưa là p95 ở tải thực tế. Tra cứu local dựa vào độ khớp văn bản. Chưa đánh giá nhóm câu hỏi diễn đạt khác hoàn toàn với dữ kiện và lời gốc.

**Nghiệm thu live sau bản sửa tra memory**. Thread A trả “Vâng, tôi đã hiểu.” trong 1,47 giây, không fallback. Thread B nhớ đúng “hồ bơi Mây Đồng Hồ” trong 2,68 giây, không timeout. Xóa đạt `COMPLETED` sau 3,56 giây, graph vắng trong FalkorDB, bật lại vẫn tra rỗng. Lịch sử chat còn đọc được và tài khoản thử đã tắt memory. Log xác nhận 3 request sinh nội dung ở Agent, 3 request sinh nội dung và 6 embedding ở worker khi ghi, 0 embedding ở API khi đọc. Probe chẩn đoán dùng thêm 1 embedding. Web trả HTTP 200.

Suite backend với PostgreSQL đạt 96 test. Ca FalkorDB không dùng Gemini chạy riêng với `HOMEMATCH_TEST_FALKORDB=1` và đạt. Ruff kiểm tra và format đạt.

### Lịch sử chat và bảng màu mới

Bản local ở http://localhost:3030 và preview ở http://localhost:13032 liệt kê từng cuộc chat, lấy đoạn đầu của tin nhắn làm nhãn khi có, và tìm theo tên hoặc nội dung. Tạo chat mới tạo một hồ sơ hiện tại riêng. Các cuộc chat cũ vẫn mở lại theo ID và giữ liên kết hồ sơ cũ. Đối chiếu trước và sau khi thay container preview cho cùng nội dung hội thoại, tin nhắn và hồ sơ. Cổng 3030 dùng image của nhánh Aqua Calm trong Compose hiện có.

Mẫu lịch sử từ [Copilot](https://support.microsoft.com/en-US/Microsoft-365-Copilot/how-microsoft-365-copilot-chat-history-works), [Gemini](https://support.google.com/gemini/answer/13666746) và [ChatGPT](https://help.openai.com/en/articles/10056348-finding-your-chats-projects-and-files-in-chatgpt). Tách màu bề mặt, điều hướng và thao tác theo [Material Design](https://m3.material.io/styles/color/the-color-system/) và kiểm tra sáu cặp màu chữ chính theo [W3C](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html). Kết quả các cặp đã đo từ 6,44:1 đến 14,15:1.

Build `homematch-flat-api` và `homematch-flat-web` đạt. `pytest -q -m 'not live'` đạt 106 ca. `npm run test:e2e` đạt 15 ca trên fixture. Preview mở lại dữ liệu cũ bằng tìm kiếm, kiểm tra tràn ngang từ 320 đến 1440 px. Các lượt kiểm tra dùng fixture hoặc đọc dữ liệu có sẵn. Task ưu tiên vẫn ghi ở §3.

Khi cập nhật 3030, gắn image đã build cho API, worker và web rồi chạy `docker compose -f compose.yaml -f compose.graphiti.yaml up -d --no-deps --no-build --wait --wait-timeout 55 api worker web`. Trước và sau cập nhật, đối chiếu dấu vân tay của 138 hội thoại, 392 tin nhắn, 68 hồ sơ, 114 bản sửa và trạng thái privacy. Container và volume PostgreSQL/FalkorDB được giữ. Chromium xác nhận bảng màu, tìm kiếm, mở chat và hồ sơ cũ ở cả 3030 và 13032.

### Bố cục ba cột

Preview ở http://localhost:13032 mở thanh lần tìm bên trái, chat giữa và hồ sơ bên phải trên desktop từ 1200 px. Có tìm theo tên lần tìm hoặc cuộc trò chuyện đang tải, thu gọn độc lập hai cột và mở hồ sơ chi tiết ngay cạnh chat. Mobile dùng hộp thoại. Trạng thái thu gọn lưu theo tài khoản trong tab.

Bản tinh chỉnh dùng tông tối xanh của HomeMatch. Cột trái có lối tắt chat, tìm kiếm và bộ nhớ, nhóm lần tìm mở/thu gọn được. Kết quả tìm kiếm hiện tạm thời trong nhóm đang thu gọn. Cột phải là bảng nổi với khu vực tiêu chí đang áp dụng, lịch sử và thao tác. Playwright xác nhận mở/thu gọn nhóm, giữ bản nháp và các luồng cũ.

Build `docker build -t homematch-three-panel-web ./web` đạt. `HOMEMATCH_TEST_URL=http://localhost:13033` và `npm run test:e2e` chạy 15/15 ca với fixture riêng. Mở lại hội thoại và hồ sơ cũ trên preview thật, kiểm tra không tràn ngang ở 320, 390, 768, 1024, 1280 và 1440 px. Không phát sinh lượt gọi model. Tại mốc ba cột ban đầu, cổng 3030 phục vụ bản trên main. Task ưu tiên ở §3.

### Chat và hồ sơ sau nghiên cứu UI — 08/12/2026

[Báo cáo nghiên cứu và kiểm thử](reports/f01-ui-research.md) ghi 12 nguồn, lỗi trước sửa và đối chiếu live. Bản Aqua Calm gồm giao diện, lịch sử hội thoại, hướng dẫn cho model và kiểm thử đi kèm. Preview giữ database demo riêng tại http://localhost:13032. Chạy React/Next production build, 14 Playwright trên fixture độc lập, 105 backend offline trên PostgreSQL và các lượt trình duyệt Gemini. §3 giữ ca độc lập còn thiếu.

### Aqua Calm — 08/12/2026

- Bản xem thử tại [localhost:13032](http://localhost:13032). Dùng An hoặc Bình với mật khẩu local trong README. Preview chạy bằng image `homematch-aqua-web` và `homematch-aqua-api`, container có hậu tố `-preview`, database tổng hợp `homematch_aqua_demo`. Dịch vụ hiện có ở cổng 3030 vẫn trả HTTP 200. Nếu cần giải phóng RAM của preview, dùng `docker stop homematch-aqua-web-preview homematch-aqua-api-preview`.
- Giao diện gồm điều hướng theo lần tìm, lịch sử chat và bản nháp riêng theo thread, editor theo trường, tóm tắt nhu cầu, mặc định lâu dài, lịch sử với bản xem trước khôi phục và quản lý bộ nhớ. Bản sao giao diện trước và sau có 14 cặp ảnh, thêm ảnh editor mobile. Tài khoản, nội dung và trạng thái memory trong ảnh dùng fixture.
- `npm run typecheck` và `npm run build` trong web đều đạt. `HOMEMATCH_TEST_URL=http://localhost:13032` với `npm run test:e2e` chạy 12 ca Playwright, đạt 12. Chromium đã kiểm tra reflow tại 1440, 1280, 768, 390, 360 và 320 CSS px. Chưa kiểm tra bàn phím ảo trên Safari iOS hoặc Chrome Android bằng thiết bị thật.
- `python -m pytest -p no:cacheprovider -q -m 'not live' /src/tests` chạy trong image backend với PostgreSQL `homematch_test` và FalkorDB local. 105 ca đạt, một ca live loại khỏi lệnh, một cảnh báo deprecation từ Graphiti. Ruff và `git diff --check` đạt.
- Một request Gemini 3.1 Flash-Lite trên DB riêng đã nhận đúng version và khu vực mới, với 0 tool và 0 retry. Payload trả về có câu trả lời đúng và một câu hỏi cho field đã được form xử lý, khiến finalizer cũ dùng fallback. Sau khi sửa, phát lại chính payload này qua mock transport đã đạt cả hai ca lưu form trước và trong lúc model đang xử lý. Chưa gọi Gemini lại sau bản sửa để giữ giới hạn một request. Memory Graphiti/Zep live chưa chạy lại trong lần redesign này.

### Aqua Calm — nhập chat và điều hướng thu gọn

- Có thể nhập và gửi từ lần mở đầu tiên. Tin nhắn đầu tạo lần tìm và chat rồi gửi nội dung đã nhập. Các lượt đang gửi, chờ kiểm tra hoặc gửi lại được quản lý theo từng thread. Khung chat dùng ô nhập tự do. Thanh trái desktop rộng 64 CSS px và danh sách lần tìm mở trong drawer.
- TypeScript, Docker build web, `git diff --check` và 14/14 Playwright với fixture tại cổng 13033 đều đạt. Hai ca hồi quy thất bại trước khi sửa và đạt sau khi sửa. Container kiểm thử tạm đã dừng.
- Cổng 13032 hiện dùng Gemini 3.1 Flash-Lite trên database preview đã có. Kiểm thử nhập một câu hỏi tự do từ UI trả lời ở trạng thái `COMPLETED` với một request, 0 tool và 0 fallback. Memory preview vẫn offline. Cổng 3030 trả HTTP 200.
- Ảnh mới `HomeMatch-Chat-Compact.png` và `HomeMatch-Chat-Compact-Mobile.png` được chụp từ bản preview live với dữ liệu tổng hợp.

### 1.1. Cách đặt bộ tài liệu vào repository

| File trong gói | Đích |
| --- | --- |
| `AGENTS.md` | Root repo; nếu đã có file, hợp nhất các phần F01 phù hợp, không ghi đè quy tắc sẵn có |
| `LESSONS.md` | Root repo; nếu repo đã có journal thì hợp nhất theo ID/source rõ ràng |
| `HANDOFF.md` | Root repo; đây là trạng thái bàn giao ban đầu |
| `docs/f01-plan.md` | Bản plan v1.1 đi kèm, giữ nguyên nội dung nguồn |

Bản plan đi kèm được sao nguyên byte từ `rentmatch_f01_implementation_plan_v1.1.md`: **70.493 byte**, SHA-256 `97c069c8d9eee942aa323ec25d2352041508e6e1eb55b918056f3cb75ea00cff`. Hash này chỉ nhận diện baseline đi kèm; cập nhật version/hash khi một thay đổi đặc tả được chấp nhận, không dùng hash để cấm sửa hợp lệ.

Ba file Markdown không tự cài hook, MCP server hoặc runtime harness. AGENTS là entry point; LESSONS và HANDOFF được đọc theo chỉ dẫn của repo/tool. Chỉ thêm file cấu hình tương thích coding tool khi đã xác minh công cụ cần nó.

## 2. Command registry

| Mục đích | Working directory | Command | Trạng thái / bằng chứng |
| --- | --- | --- | --- |
| Cài backend theo lockfile | Root | uv sync --project backend --frozen | Đã khóa dependency; Compose build dùng uv sync --frozen |
| Cài frontend | web | npm ci | PASS trong Compose build |
| Khởi động DB, API, worker, web | Root | docker compose up -d --build --wait | PASS local |
| Khởi động với Graphiti local | Root | docker compose -f compose.yaml -f compose.graphiti.yaml up -d --build --wait | Cần khóa Gemini dành riêng cho memory trong .env |
| Migration | Root | docker compose exec -T api alembic current; docker compose exec -T api alembic check | 0002, schema đồng bộ |
| Backend unit, contract, PostgreSQL | backend | python -m pytest -q với TEST_DATABASE_URL theo README | PASS |
| Frontend typecheck và E2E | web | npm run typecheck; npm run test:e2e | PASS, 14 ca Playwright trên bản Aqua Calm |
| Agent eval tiếng Việt | Root | python tools/f01_evaluate.py --split all | Chạy fixture; xem báo cáo để biết ca sai và gate live |
| Benchmark fixture | Root | python tools/f01_benchmark.py --path optimized hoặc baseline | 120 lượt mỗi cấu hình |

## 3. Task ưu tiên — Smoke Gemini sau bản sửa câu hỏi chờ

Trên cơ sở dữ liệu thử riêng, mở một thread đã hỏi khu vực, lưu khu vực bằng form rồi gửi một câu hỏi về khu vực đang dùng. Dùng một request Gemini và kiểm tra SSE trả khu vực đã lưu, không tạo câu hỏi chờ mới cho khu vực và không ghi thêm nhu cầu.

## 4. Thứ tự triển khai và gate

Đây là phân rã thực thi của roadmap plan §14, không thay đổi phạm vi. Mỗi dòng chỉ chuyển `DONE` khi có bằng chứng nghiệm thu. Gate theo milestone; không bắt chạy toàn bộ suite cho mọi chỉnh sửa tài liệu.

| ID | Lát cắt | Phụ thuộc | Gate chính | Trạng thái |
| --- | --- | --- | --- | --- |
| F01-B00 | Khảo sát/bootstrap tối thiểu | Repo/workspace đích | Setup và command có bằng chứng | DONE — Compose healthy, migration 0002 |
| F01-B01 | Schema, field catalog, operation semantics | B00 | 12 nhóm được định nghĩa; 10 ca domain đầu tiên chạy | DONE — D01–D10 và hồi quy domain |
| F01-B02 | Migration, repository, Profile Service | B01 | Ownership, atomicity, versions, receipt/idempotency | DONE — test transaction/ownership PostgreSQL |
| F01-B03 | REST và editor tối thiểu | B02 | Sửa/reload đúng; form conflict không mất dữ liệu | DONE — Playwright chat, form và reload |
| F01-B04 | Hai MCP tool, Agent, chat/SSE | B03 | Chat → MCP → DB → UI; lời lưu dựa receipt | PARTIAL — wire MCP và provider mô phỏng PASS; live BLOCKED |
| F01-B05 | Adaptive elicitation, checkpoint, harness hoàn chỉnh | B04 | Stop/resume, envelope, local/global budget, cancel | DONE — policy, Stop, credential-free recovery |
| F01-B06 | Zep, outbox worker, privacy | B05 | Retrieval thật, fallback, consent và delete race | PARTIAL — vòng đời privacy offline PASS; Zep live BLOCKED |
| F01-B07 | Coordinator stub, history/restore/reconnect | B05; B06 cho integration đầy đủ | Snapshot/version đúng; không lộ full chat | DONE — handoff, history và restore/reconnect local |
| F01-B08 | Regression, load/eval, tài liệu vận hành | B06–B07 | Báo cáo chất lượng/latency có nguồn và giới hạn | PARTIAL — đo local và fixture; live/các gate thiếu còn mở |

Trong B04 đã phải có auth/ownership ở service, deadline/call guard tối thiểu và truthfulness theo receipt. B05 hoàn thiện policy và edge cases; không để một loop không giới hạn hoạt động chờ tới B05. B01–B03 không cần LLM/Zep live.

### 4.1. Mười ca domain đầu tiên cho B01

Đây là danh sách test cần triển khai, **chưa chạy**. B01 kiểm tra schema và phép biến đổi thuần; B02 mới chứng minh transaction/DB concurrency.

| ID | Ca | Expected |
| --- | --- | --- |
| D01 | SET giá trị hợp lệ, đúng unit/type | Value và metadata đúng field |
| D02 | Field lạ, sai type hoặc range | Bị từ chối, không thay state |
| D03 | Current-search có override | Effective dùng override |
| D04 | Không có override | Effective dùng persistent default |
| D05 | CLEAR trên field đang kế thừa | UNKNOWN che default, không hồi sinh giá trị cũ |
| D06 | RESET_TO_DEFAULT | Bỏ override và dùng lại default |
| D07 | MARK_INDIFFERENT | Khác UNKNOWN và không thành điều kiện lọc |
| D08 | SET tại scope đích: (a) giữ nguyên trạng thái đã lưu; (b) tạo override mới bằng default | (a) NO_CHANGE; (b) mutation vì đổi semantics kế thừa dù effective value chưa đổi |
| D09 | Một operation không hợp lệ trong batch | Toàn bộ batch không được áp dụng |
| D10 | Patch thuộc CURRENT_SEARCH | Không tự đổi PERSISTENT hoặc field không được nhắc đến |

B02 bổ sung test transaction/version cả hai scope, duplicate retry, lost update, rollback nguyên tử, ownership và relative update. Không dùng fake repository làm bằng chứng concurrency PostgreSQL. Phân biệt equality của trạng thái nghiệp vụ với request/audit metadata; xác định rõ khi tạo override mới, đổi strength/scope hoặc evidence có ý nghĩa được tính là thay đổi.

### 4.2. Chọn phần tài liệu cần đọc

| Công việc | Plan | Lessons |
| --- | --- | --- |
| Bootstrap/kiến trúc | §1–3, §13–14, §17 | L001–L004, L016–L018 |
| Schema/service/REST | §4, §6, §9, §11 | L005, L007–L009 |
| MCP/model adapter | §5.6, §6–7, §13 | L004, L008–L011 |
| Elicitation/prompt | §5, §15 | L002, L005–L007, L011 |
| Memory/privacy | §8–10, §15 | L003, L012–L015 |
| Multi-agent handoff | §3, §7, §12 | L001, L010, L016, L018 |
| Eval/benchmark/release | §10, §15–16 | L015, L017 |

## 5. Các quyết định cần giữ nguyên

Baseline v1.1 đã chốt; các dòng sau là mốc kiểm tra, chi tiết nằm tại plan:

1. Một Preference Agent, hai business MCP tools; không search/feasibility trong F01.
2. Hội thoại linh hoạt; khai thác trong model call hiện có, không thêm classifier.
3. PostgreSQL profile là dữ liệu hiệu lực; checkpoint cho thread; Zep cho long-term context.
4. Shared harness code, policy riêng, request state riêng; coordinator stub trước Supervisor.
5. REST/MCP dùng chung service; validation, authorization, versioning và transaction ở backend.
6. Unknown/indifferent, hard/soft, explicit/inferred, persistent/current-search là các trục riêng.
7. Không ép đủ 12 nhóm; stop active asking vẫn cho passive extraction; optional theo ngữ cảnh.
8. Final envelope được kiểm tra trước hiển thị câu hỏi; receipts không chờ final text.
9. Zep ingestion ngoài critical path; tắt khác xóa; mapping/consent/epoch do backend quản lý.
10. Các call limit/SLO là cấu hình và mục tiêu cần kiểm chứng, không phải kết quả đã đạt.

## 6. Mốc latency và compatibility

Nguồn chuẩn: plan §5.6, §7, §10. Các mốc dưới đây để agent kiểm tra drift; khi thay baseline phải cập nhật đồng bộ và ghi lý do.

| Chỉ số/giới hạn khởi điểm | Giá trị | Đã đo? |
| --- | --- | --- |
| Model decisions/turn | Tối đa 3 | Chưa |
| Logical business tool calls/turn | Tối đa 3; get 1, update 2 | Chưa |
| Runtime deadline | Tối đa 10 giây và không vượt phần còn lại của parent | Chưa |
| Câu hỏi | Ưu tiên 1, tối đa 2/turn; tối đa 3 turn hỏi liên tiếp | Chưa |
| Discovery mở | Tối đa 1/episode, nếu user cho phép/còn budget | Chưa |
| Ordinary chat path | Mục tiêu 1 model call, 0 business tool | Chưa |
| Simple update path | Mục tiêu 2 model calls, 1 business tool | Chưa |
| Chat thường, text hữu ích đầu tiên | Mục tiêu p95 ≤ 2 giây | Chưa |
| Chat thường / chat update hoàn tất | Mục tiêu p95 ≤ 5 / 8 giây | Chưa |
| Zep retrieval timeout | Khởi điểm 800 ms; điều chỉnh theo dữ liệu | Chưa |

Trước khi chốt provider/SDK, smoke-test tool calling cùng final structured response. Trace strategy thực tế và mọi retry; không tuyên bố số call trên nếu fallback làm vượt. Domain contract giữ nguyên khi đổi model; semantics và latency phải eval lại.

Benchmark: cùng model/dataset/output policy; có tải 1/5/10, warm/cold riêng, queue delay, lỗi, timeout và fallback. Baseline/optimized đều giữ ownership và transaction. Không dùng accepted event làm thời gian tới câu trả lời hữu ích. Chi tiết mẫu tối thiểu và release gate theo plan, không lặp toàn bộ ở đây.

## 7. Kiểm chứng và rủi ro còn mở

### 7.1. Trạng thái kiểm chứng hiện tại

| Nhóm | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Baseline | Đã đối chiếu hash | SHA-256 tại §1.1 |
| API, DB, UI | PASS local | Compose healthy, Alembic head 0002, TypeScript/build và Playwright |
| Domain/DB/MCP | PASS offline và PostgreSQL thật | Pytest, MCP v2 qua TCP, kiểm thử receipt/concurrency |
| Model live | BLOCKED | Thiếu OPENAI_API_KEY; adapter đã qua smoke với HTTP provider mô phỏng |
| Zep live | BLOCKED | Thiếu ZEP_API_KEY; consent, outbox và delete đã kiểm thử với fixture |
| Latency | PARTIAL | Kết quả fixture ở reports/f01-latency.md; chưa có số liệu nhà cung cấp thật |

### 7.2. Điểm cần giải quyết khi build

| Điểm chưa biết | Khi nào xử lý | Cách xử lý |
| --- | --- | --- |
| Repo, auth, migrations, test stack thật | B00 | Inspect/reuse; không giả định thiếu |
| Version SDK và adapter phù hợp | Trước B04 | Pin + compatibility smoke test |
| Provider/model và chi phí sử dụng | Trước live eval | Dùng cấu hình/credential đã được cấp; ghi model/deployment; không tự mua dịch vụ |
| Zep plan/API thực dùng và endpoint behavior | B06 | Xác minh adapter, lifecycle và retry theo tài liệu/version thực |
| Chất lượng semantic, stop/resume | B04–B05 | Golden/holdout có nhãn, review lỗi thực |
| SLO khả thi trên môi trường thật | B04–B08 | Đo rồi điều chỉnh với lý do; không hạ quality để đạt biểu đồ |

Đây là các điểm cần xác minh theo thời điểm, không phải lý do chặn toàn bộ build ngay từ đầu.

## 8. Quy trình bàn giao giữa các phiên/agent

### 8.1. Ownership khi triển khai song song

Hiện chưa phân công worker build. Khi dùng nhiều coding agent, owner tích hợp điền bảng dưới bằng task thật. Không cần dựng agent framework để làm việc này.

| Task | Owner | Phạm vi được sửa | File chung cần phối hợp | Trạng thái |
| --- | --- | --- | --- | --- |
| F01-B00 | Chưa phân công | Khảo sát/bootstrap trong repo được giao | Manifest, lockfile, README, HANDOFF | NOT_STARTED |

Worker báo kết quả cho owner; owner tích hợp sửa HANDOFF và file chung. Shared workspace phải trao đổi trước khi sửa cùng đoạn; worktree chỉ dùng khi phù hợp. Không ghi đè dirty edits không thuộc task.

### 8.2. Cập nhật cuối phiên

Ghi **delta** và trạng thái hiện tại; không chép toàn bộ transcript. Tối đa vài phiên gần nhất trong file này; lịch sử dài có thể chuyển vào Git/issues hoặc archive theo quy ước repo.

```markdown
### Session <ngày-giờ, timezone> — <task ID>

- Người/agent thực hiện: <owner>
- Repo / branch / commit hoặc diff: <đã xác minh>
- Mục tiêu phiên: <hành vi cụ thể>
- Kết quả: <DONE | IN_PROGRESS | BLOCKED, kèm lý do>
- File đã sửa: <đường dẫn thật và mục đích>
- Hành vi đã có: <quan sát được>
- Kiểm chứng: <cwd + command chính xác + exit/result + artifact nếu có>
- Chưa chạy: <test/integration/benchmark nào, vì sao>
- Dirty work / migration / process còn chạy: <trạng thái để phiên sau tiếp tục>
- Quyết định mới: <nguồn chấp thuận, ảnh hưởng, lesson nếu có>
- Blocker và bằng chứng: <hoặc không có>
- Next task: <một task ưu tiên, điều kiện hoàn thành, phần cần đọc>
```

Không lưu API keys, private chat, thông tin người thuê hoặc payload nhạy cảm trong handoff. Dùng ID giả/fixture hoặc liên kết tới log đã được xử lý phù hợp.

### 8.3. Prompt bắt đầu phiên build

```text
Hãy bắt đầu triển khai RentMatch F01 trong repository/workspace tôi đã giao.
Đọc AGENTS.md và HANDOFF.md; dùng docs/f01-plan.md v1.1 làm baseline,
đọc LESSONS.md theo task. Thực hiện F01-B00 trước, ghi nhận hiện trạng
và command thật. Khi đủ nền, tiếp tục F01-B01 và lát cắt đã được giao.
Giữ phạm vi hai business MCP tools và kiến trúc đã chốt. Chỉ báo DONE
khi có bằng chứng; cập nhật HANDOFF cuối phiên. Nếu thiếu credential
dịch vụ ngoài, làm phần offline trước và nêu chính xác phần bị chặn.
```

### 8.4. Prompt tiếp tục sau khi đổi phiên/model

```text
Tiếp tục công việc theo AGENTS.md và HANDOFF.md trong repo hiện tại.
Kiểm tra Git/diff và bằng chứng của phiên trước trước khi nhận trạng thái
DONE. Làm next task trong phạm vi đã giao, giữ thay đổi đang dang dở,
đọc đúng mục plan/lessons, kiểm chứng phần đã sửa rồi cập nhật HANDOFF.
Không bắt đầu thiết kế lại toàn bộ F01 nếu không có yêu cầu hoặc bằng chứng mới.
```

## 9. Nguồn xây bộ hướng dẫn

Đối chiếu ngày 08/12/2026. Các nguồn giải thích convention/capability, không chứng nhận code RentMatch đã chạy. Quy tắc và task cụ thể là thiết kế cho dự án này.

- [AGENTS.md — định dạng và cách sử dụng](https://agents.md/): Markdown hướng dẫn coding agent, nội dung setup/test và scope thư mục.
- [Factory — AGENTS.md](https://docs.factory.com/harness/agents-md): hướng dẫn ngắn, cụ thể, command đúng repo; dẫn chiếu tài liệu dài và tránh lặp nhiều instruction files.
- [Anthropic — Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents): làm việc tăng dần, lưu progress và bằng chứng để phiên sau tiếp tục.
- [MCP — Tools, revision 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/server/tools): tool schemas và structured results; không phải chuẩn cho file LESSONS/HANDOFF.
- [LangChain — Structured output](https://docs.langchain.com/oss/python/langchain/structured-output): strategy và yêu cầu tương thích khi dùng tools cùng output có cấu trúc.
- [Zep — Retrieving context](https://help.getzep.com/v4/retrieving-context), [memory security](https://help.getzep.com/v4/memory-security), [deleting data](https://help.getzep.com/v4/deleting-data-from-the-graph): retrieval, ranh giới instruction/data và vòng đời xóa bất đồng bộ.

Đặc tả chi tiết, nguồn nghiên cứu elicitation và tất cả test case F01 nằm trong [plan v1.1](docs/f01-plan.md).
