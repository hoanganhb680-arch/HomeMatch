# HANDOFF.md — HomeMatch

## 1. Hiện trạng — đọc đầu phiên

| Thuộc tính | Giá trị tại lần bàn giao này |
| --- | --- |
| Cập nhật | 09/12/2026, Asia/Ho_Chi_Minh |
| Bộ hướng dẫn | v1.0, dành cho giai đoạn trước build |
| Feature | F01 và lát cắt đầu F02 — Đối chiếu nhà thuê |
| Baseline sản phẩm | [docs/f01-plan.md](docs/f01-plan.md), phiên bản 1.1 |
| Trạng thái implementation | F01 và F02 được tích hợp cho bản chính. F02 tìm tin thật từ chat và màn đối chiếu, đồng thời có bản đồ mô phỏng |
| Repo đích / branch | hoanganhb680-arch/HomeMatch, nhánh chính `main` |
| Stack/auth/database | FastAPI, PostgreSQL 17, cookie session local, MCP SDK Python 2.3, LangGraph, Next.js 16 |
| Build / unit / integration | Build Compose và frontend, test backend với PostgreSQL thật và Playwright đã chạy |
| Benchmark / eval | Đã đo fixture và chạy bộ eval F01. Gemini và Graphiti local đã chạy smoke live. Chưa nghiệm thu OpenAI hoặc Zep Cloud |
| Task kế tiếp | F02 — đo nguồn bổ sung có giá và diện tích theo từng phòng (§3) |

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

### Kiểm tra live sau khi merge c5dc2ed

Chromium trên 3030 đã xác minh danh sách chat và bảng màu mới, tìm lại chat Gò Vấp, mở chat mới với hồ sơ riêng và tải lại để kiểm tra hồ sơ. Chat cũ giữ nguyên hai tin nhắn, khu vực Gò Vấp, ngân sách 5,5 triệu và version hồ sơ. Lượt Gemini đầu timeout sau một HTTP request. Lượt thử lại hoàn tất với một HTTP request và không gọi tool. Đã dùng form lưu 6,2 triệu trong chat thử, rồi xác minh qua UI/API sau reload. Tổng hai HTTP request Gemini. Ca lưu ngân sách bằng model chưa đạt trong lượt kiểm tra này.

### Bố cục ba cột

Preview ở http://localhost:13032 mở thanh lần tìm bên trái, chat giữa và hồ sơ bên phải trên desktop từ 1200 px. Có tìm theo tên lần tìm hoặc cuộc trò chuyện đang tải, thu gọn độc lập hai cột và mở hồ sơ chi tiết ngay cạnh chat. Mobile dùng hộp thoại. Trạng thái thu gọn lưu theo tài khoản trong tab.

Bản tinh chỉnh dùng tông tối xanh của HomeMatch. Cột trái có lối tắt chat, tìm kiếm và bộ nhớ, nhóm lần tìm mở/thu gọn được. Kết quả tìm kiếm hiện tạm thời trong nhóm đang thu gọn. Cột phải là bảng nổi với khu vực tiêu chí đang áp dụng, lịch sử và thao tác. Playwright xác nhận mở/thu gọn nhóm, giữ bản nháp và các luồng cũ.

Build `docker build -t homematch-three-panel-web ./web` đạt. `HOMEMATCH_TEST_URL=http://localhost:13033` và `npm run test:e2e` chạy 15/15 ca với fixture riêng. Mở lại hội thoại và hồ sơ cũ trên preview thật, kiểm tra không tràn ngang ở 320, 390, 768, 1024, 1280 và 1440 px. Không phát sinh lượt gọi model. Tại mốc ba cột ban đầu, cổng 3030 phục vụ bản trên main. Task ưu tiên ở §3.

### Cập nhật localhost:3030 từ main

Deploy local commit `d815183` bằng `docker compose -f compose.yaml -f compose.graphiti.yaml build api worker web`, sau đó `docker compose -f compose.yaml -f compose.graphiti.yaml up -d --no-deps --no-build --wait --wait-timeout 55 api worker web`. Cả hai lệnh trả exit 0. PostgreSQL và FalkorDB giữ container và volume, schema vẫn ở 0002. Đối chiếu dấu vân tay trước và sau deploy, trước khi gửi dữ liệu smoke, cho cùng 137 hội thoại, 390 tin, 67 hồ sơ và 112 revision. Cấu hình consent cũng khớp.

Chromium trên cổng 3030 mở lại một hội thoại cũ và đối chiếu hồ sơ hiệu lực. Trong một lần tìm thử mới, Gemini ghi khu vực và ngân sách qua một lần gọi tool, tổng hai request, không fallback. Đã sửa ngân sách và reload, mở lịch sử, kiểm tra hồ sơ mobile 390 px và quyền giữa hai tài khoản. Graphiti được xác nhận qua cấu hình privacy. Lượt smoke này kiểm tra chat và hồ sơ, còn ca truy xuất memory live là bằng chứng ở trên. Task tiếp theo giữ ở §3.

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

### F02 · Lát cắt đầu, 08/12/2026

[Quyết định sau khi phản biện đề xuất v4](docs/f02-plan.md). Kiểm thử trước sửa tái hiện 4 lỗi bàn giao trên hai loại envelope và hai scope. Sau sửa, yêu cầu tìm bị chặn khi một mutation chưa xác nhận, kể cả khi thao tác sau đã lưu phần khác. Snapshot phải còn khớp cả hai version. Thêm API và panel **Đối chiếu tin thuê** cho dữ liệu người dùng nhập. Ca giá từ trả **Cần xác minh**.

- Build `npm run build` đạt. `HOMEMATCH_TEST_URL=http://localhost:13034 npm run test:e2e` đạt 16 ca trên preview SQLite fixture. Mở preview dùng cấu hình `AUTH_ORIGIN=http://localhost:13034`, `API_INTERNAL_URL=http://127.0.0.1:18034`. Backend fixture khởi tạo bằng `python -m app.bootstrap` và phục vụ bằng `python -m uvicorn app.main:app --host 127.0.0.1 --port 18034`. Next dev phục vụ từ worktree ở cổng 13034.
- `pytest -q -m 'not live'` với `TEST_DATABASE_URL` trỏ PostgreSQL 17 dành riêng cho test đạt 124 ca, 1 skip do integration fixture tùy chọn và 1 live tách khỏi lệnh. Ruff và TypeScript đạt. Bản F01 tại 3030 trả HTTP 200 sau khi khởi động lại dịch vụ sẵn có.
- Thay đổi chưa commit. Chưa có worker nghiên cứu, nguồn tìm tự động hoặc chứng cứ cho định tuyến Hà Nội. Ca model thật của F01 chưa được chạy lại trong lượt F02.

### F02 · PoC nguồn Hà Nội, 08/12/2026

- [Báo cáo PoC](reports/f02-source-poc.md). Tìm API DuLieu.dev ra dữ liệu hiện hành theo snapshot. Mở trang nguồn thấy trần, đơn vị, mục đích thuê và tình trạng thường cần đọc chi tiết. GiayToNha có API chính thức theo quyền workspace, chưa có key thử mẫu Hà Nội. CSV Trọ Hà Nội đọc được 56 hàng tổng hợp CC BY 4.0. Gate nguồn cho job chưa đạt.
- Thêm `listing.availability` vào API và panel. Tin có trích dẫn hết hạn hoặc đã cho thuê ra nhóm `LISTING_UNAVAILABLE`. Tái hiện trước sửa với HTTP 422 khi gửi trường này. Sau sửa, Chromium trên preview xác nhận 4 ca từ 3 tin thật, gồm tin hết hạn có giá mâu thuẫn. Không dùng Gemini.
- `python -m pytest -q -m 'not live'` với `TEST_DATABASE_URL` tới PostgreSQL 17 dành cho test đạt 124 ca, 1 skip tích hợp tùy chọn, 1 deselected live. `ruff check`, `ruff format --check`, `npm run typecheck` và `npm run build` đạt. `HOMEMATCH_TEST_URL=http://localhost:13035 npm run test:e2e` đạt 16 ca. Preview dùng SQLite fixture riêng tại cổng 18035 và `npm run dev -- --port 13035`. F01 ở 3030 trả HTTP 200. Thay đổi F02 còn chưa commit.

### F02 · Preview chat và bản đồ, 08/12/2026

- [Thiết kế và nguồn nghiên cứu UI](docs/f02-research-ui.md). Trên 13035, tài khoản fixture có nút **Xem thử tìm nhà**. Panel phải nhận các ghim theo tiến độ mô phỏng, có chọn điểm, phóng to/thu nhỏ, toàn cảnh và hoạt động. Chat nhận thẻ khớp và cần xác minh sau đối chiếu. Chọn thẻ hoặc ghim đồng bộ hai phía. Mobile mở bảng bản đồ và trả focus vào thẻ. Có nhãn mô phỏng ở cả hai phía. Luồng mẫu dừng được và không ghi hồ sơ hoặc tin nhắn.
- `npm run typecheck` và `npm run build` đạt. `HOMEMATCH_TEST_URL=http://localhost:13035 npm run test:e2e` đạt 18/18, gồm hai ca F02 mới. Chromium tải 9 tile OpenStreetMap HTTP 200 ở 1440 px. Kiểm tra không tràn ngang ở 1280, 1024, 390 và 320 px. Ca lỗi tile trong Playwright vẫn xem và chọn được ghim từ tọa độ mẫu. F01 ở 3030 vẫn trả HTTP 200.
- Preview chạy dữ liệu tổng hợp cục bộ và nền bản đồ thật. Chưa có job, stream backend F02, geocoder hoặc tài liệu cấp quyền sử dụng tin mới. Không gọi model. Chưa commit hoặc triển khai lên 3030.

### Độ mượt giao diện — 09/12/2026

- Worktree `codex/ui-motion` trên `b9f6f2c`. Rà màn đăng nhập, lịch sử chat, composer, hồ sơ hiệu lực và mặc định, chỉnh sửa và khôi phục, bộ nhớ, tìm tin thật, đối chiếu tin nhập tay và bản đồ mô phỏng. Chuyển động chủ yếu dùng opacity và translate, với 120–220 ms cho nút, kết quả và ngăn mở. Dialog giữ cơ chế native và hành vi focus. Tham khảo [Chrome I/O 2026](https://developer.chrome.com/blog/new-in-web-ui-io26), [Material 3 Motion](https://m3.material.io/styles/motion/overview/how-it-works), [Carbon Motion](https://www.carbondesignsystem.com/building-blocks/foundations/motion/overview) và [W3C Animation from Interactions](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions).
- Ca tái hiện trước sửa cho thấy kết quả F02 cập nhật vào cùng message khiến người đang theo cuối chat bị cách đáy 618 px. Ca hồi quy mới kiểm tra cả theo cuối chat và đang đọc phía trên. Composer tự tăng tới 170 px trên Chromium, nhập dài cuộn trong ô. Bộ nhớ phản hồi theo trạng thái đã lưu. Tìm thật hiện trạng thái đang đọc nguồn. Tiến độ dạng số lấy từ các mốc thực tế của luồng mô phỏng.
- Chromium của đợt thử trả `ERR_NAME_NOT_RESOLVED` cho nền OpenStreetMap. Đã kiểm tra ghim, thẻ, zoom và ca tải lại khi tile lỗi. Bản đồ mô phỏng dùng điểm tổng hợp. [Chính sách tile OpenStreetMap](https://operations.osmfoundation.org/policies/tiles/).
- Chromium Playwright trên preview với `LIVE_RENTAL_SOURCES=1` đạt 26 ca, gồm luồng đọc tin thật Cầu Giấy. Bốn ca cần model live hoặc replay được bỏ qua. Chạy lại hai ca bản đồ sau khi bổ sung kiểm tra phục hồi tile và focus, cả hai đạt. TypeScript và Next production build đạt. Đăng nhập kiểm tra từ 320–1440 px. Mở ngăn bằng Enter, đóng bằng Escape và trả focus ở cả hai chế độ chuyển động. Dùng 0 request Gemini.
- Preview fixture của nhánh `codex/ui-motion` tại http://localhost:13038. Bản chạy thật dùng `main` tại cổng 3030.

### Nền bản đồ cục bộ và trạng thái lỗi — 09/12/2026

- Tái hiện Chromium `ERR_NAME_NOT_RESOLVED` trên máy chủ tile đồng thời xác định bản xem thử tải tất cả nền qua máy chủ này. Gỡ phụ thuộc khi chạy bằng dữ liệu vector cục bộ thu gọn của khu vực trung tâm Hà Nội, bao gồm đường, mặt nước, công viên và tên địa danh. Nguồn ODbL có ghi ở asset và trên bản đồ. Điểm nhà vẫn dùng dữ liệu mô phỏng. [Giấy phép OpenStreetMap](https://www.openstreetmap.org/copyright)
- Asset `web/app/hanoi-overview.json` từ dữ liệu OpenStreetMap ngày 09/12/2026 03:51:35 UTC, lấy qua Overpass công khai có phạm vi giới hạn. Chạy `uv run --with shapely python tools/f02_export_hanoi_map.py --query` để lấy truy vấn và `uv run --with shapely python tools/f02_export_hanoi_map.py --input <response.json>` để tạo asset. GeoJSON 223.257 byte, khoảng 49 KB gzip. Gói cùng chunk Leaflet tải khi mở bản đồ. [Nguồn Overpass](https://wiki.openstreetmap.org/wiki/Overpass_API#Instances_with_global_data_coverage)
- Tìm tin phân biệt toàn bộ nguồn lỗi, chỉ một phần nguồn phản hồi, kết quả rỗng và có tin chỉ có giá trên thẻ. Nếu chưa đọc được hồ sơ, màn đối chiếu hiện trạng thái chờ hoặc nút thử lại. Luồng đọc hồ sơ vẫn giữ dữ liệu lúc lỗi refresh nếu đã có snapshot.
- Chromium chặn toàn bộ request ngoài origin vẫn vẽ 152 hình đường, hồ và ghim ở desktop. Xác nhận ngăn bản đồ tại 320 và 390 px. Chạy lại cả bộ Playwright trên preview với `LIVE_RENTAL_SOURCES=1`: 27 đạt, gồm tìm tin thật và ca phân biệt lỗi nguồn với tin chưa rõ giá. Bốn ca cần model live hoặc replay được bỏ qua. TypeScript, build production và Ruff cho script xuất bản đồ đạt. Dùng 0 request Gemini. Bản sửa chạy trên preview fixture cổng 13038 của `codex/ui-motion`.

Mở bản đồ trên bản chạy live bằng nút **Xem bản đồ mẫu**. Bản đồ đi cùng dữ liệu mô phỏng và không thực hiện lượt tìm hoặc gọi model. Luồng mẫu dùng chung mã UI với bản fixture. Build production và TypeScript đạt. Trên preview cổng 13038, chạy lại Playwright với `LIVE_RENTAL_SOURCES=1` đạt 28 ca, 4 ca model live được bỏ qua. Ca hồi quy cho chế độ live xác nhận nút mở được bản đồ và không gửi yêu cầu tìm hoặc chat.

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
| CI không cần dịch vụ live | GitHub Actions | [Offline checks](.github/workflows/offline.yml) | Lệnh backend và Compose được chạy lại local trên DB thử riêng |

## 3. Task ưu tiên — Đo nguồn bổ sung có giá và diện tích theo từng phòng

Ngày 09/12/2026, chat và form tìm thật trên `codex/f02-hanoi` đã thêm đối chiếu theo từng tin từ bản hồ sơ tại lúc tìm. Top 5 yêu cầu đã đối chiếu giá tháng, xếp ưu tiên theo bằng chứng, giữ tin thiếu thông tin và ghi rõ giá trị cần kiểm tra cùng mức bắt buộc/ưu tiên. Lượt chat cũ thiếu dữ liệu đối chiếu hiển thị hạn chế này. Tin chỉ có giá trên thẻ hoặc mâu thuẫn giá nằm trong mục mở riêng. Điều kiện mở hiện nguyên văn, tiêu chí không quan tâm được bỏ qua. Các trường chưa có bộ đọc bằng chứng riêng như thú cưng được hiển thị là chưa xác minh.

Kiểm thử trực tiếp trên Compose riêng qua trình duyệt, Đống Đa, tiền thuê tối đa 5 triệu, diện tích tối thiểu 22 m², cho nuôi mèo: Trọ Hà Nội trả 48 thẻ, eno.vn trả 0. Cả 5 tin trong top thiếu bằng chứng diện tích và cho nuôi mèo; giao diện hiện điều kiện nuôi mèo ở từng tin trong cả hai nhóm (5 + 5). Dùng 0 request Gemini. Chạy `npm run test:e2e` tại `web` trỏ tới port 13038: 21 passed, 5 skipped. Chạy từ `backend` với PostgreSQL test riêng: `uv run --no-sync python -m pytest tests ../tests/agent_evals -q -m "not live"` đạt 249 passed, 1 skipped, 3 deselected. Test khởi động Graphiti dùng subprocess import app và cần cwd backend. TypeScript, Ruff và replay thứ hạng gốc trên sáu snapshot đạt. Chưa đưa lên 3030.

Ngày 09/12/2026 đã chấm mù thứ hạng cho 80 tin trong sáu địa bàn, 240 nhãn HARD. Đọc hai nguồn thực tế, 246 thẻ, 100 URL qua bộ lọc. So trên cùng snapshot và 30 vị trí: giá thấp 1 tin đủ căn cứ và 4 vi phạm, F02 trước 2 và 1, F02 mới 5 và 0. Dùng 0 request Gemini. Một AI gán nhãn, chưa có người chấm thứ hai. Phần tăng nằm tại hai khu đã dùng để chẩn đoán. Thanh Xuân là khu mới lấy sau khi khóa bản cuối, không có cải thiện. [Báo cáo và dữ liệu theo từng tin](reports/f02-blind-hanoi/README.md)

Trên worktree đang có thay đổi từ các phiên trước, cập nhật reader diện tích, đơn giá công tơ, xếp hạng theo diện tích HARD từ hồ sơ vào worker và REST, cùng cách hiển thị tin thiếu bằng chứng ở chat và form. Chạy PostgreSQL riêng với `uv run --no-sync pytest -q -m "not live" --tb=short`: 235 passed, 1 skipped, 3 deselected. Ruff đạt. `uv run --project backend --no-sync pytest -q tests/agent_evals`: 12 passed. `uv run --project backend --no-sync python tools/f02_replay_rank.py` khớp đủ sáu ca và các biến thể. TypeScript, build Compose và Playwright đạt 20, 5 live/replay skip. Bản sửa local trên `codex/f02-hanoi`; chưa cập nhật 3030.

**Việc ưu tiên tiếp theo** là kiểm tra một nguồn được phép cấp giá tháng và diện tích theo cùng mã phòng, rồi đo số tin đủ HARD tăng thêm trên truy vấn giữ lại tại các khu còn 0 kết quả đạt.

Ngày 09/12/2026, rà soát F01/F02 và refactor trên worktree `codex/f02-hanoi`. Thay đổi nằm trong schema Gemini và điều khiển hội thoại, phép chiếu kết quả research theo version, nguồn eno.vn và kiểm chứng giá cho hai nguồn, form tìm và hai bộ chấm. Đã tách trường hợp SOFT khỏi bộ lọc trần giá. Worktree có cả các thay đổi F02 từ trước. [Báo cáo, giới hạn và nguồn đối chiếu](reports/f01-f02-logic-audit.md)

Chạy `uv run --no-sync ruff check app tests` và `uv run --no-sync pytest -q -m "not live" --tb=short` trong backend với PostgreSQL 17 riêng. Kết quả 222 passed, 1 skipped, 3 deselected. `uv run --project backend --no-sync pytest -q tests/agent_evals` đạt 11. Validate corpus có 111 hội thoại, 169 lượt. Build Compose fixture và chạy `npm --prefix web run test:e2e` trên 13038 đạt 20, bỏ qua 5 ca live/replay. Backend live trên 18039 dùng tổng 6 request Gemini, 3 lượt holdout khớp nhãn. So sánh `tools/f02_compare.py` với dữ liệu PTIT hiện có cho 0 cặp HomeMatch/ChatGPT/Gemini đủ dữ liệu. Chưa có đo tải mới, kiểm Zep live hay triển khai bản này lên 3030.

Phép thử chấm mù đề xuất ở phiên rà soát đã được thực hiện trong báo cáo trên.

Ngày 09/12/2026, sửa adapter Gemini để phân loại căn cứ theo từng operation và note. Adapter lọc ý giả định khỏi patch, giữ các mục thực sự xác lập cùng tin, và không hiển thị phần lời đáp có thể xác nhận nhầm mục đã bị lọc. Prompt hướng dẫn chọn HARD cho giới hạn thực tế và tách thời điểm tìm khỏi độ đầy đủ của hồ sơ. Các hợp đồng REST/MCP giữ schema nghiệp vụ.

Chạy dev trên ba tình huống và xác nhận trên ba hội thoại holdout khác lượt trước. Bản cuối khớp nhãn cả ba ca sau một lần gặp MODEL_DEADLINE. Tổng 14 lần gửi HTTP, trong đó lần đo holdout hoàn tất dùng 3 request HTTP 200. Bộ chấm nay ghi lỗi lượt kết thúc sớm và tiếp tục hội thoại độc lập khi thread mới chưa có state. [Kết quả và lệnh tái lập](reports/f01-evaluation.md#kiểm-tra-lại-quyết-định-ghi-và-tìm-ngay)

Quan sát trước đợt rà soát: F01-VI-010 chỉ đặt trần mà model mở yêu cầu tìm đang chờ. Bộ chấm cũ chỉ chấm phần hồ sơ ở ca này. Báo cáo rà soát trên ghi thay đổi hợp đồng và lượt kiểm tra bằng ca độc lập.

Ngày 09/12/2026, thêm workflow Offline checks trên PR và push vào main. Backend chạy lint, dependency, unit, PostgreSQL và kiểm tra corpus. Web build Compose ở chế độ fixture, kiểm tra TypeScript và chạy Playwright. `actionlint` 1.7.12 và kiểm tra lockfile đạt. Chưa có lượt GitHub-hosted cho thay đổi local này.

`uv run --no-sync pytest -q -m "not live"` với PostgreSQL 17 thử riêng đạt 203 passed, 1 skipped, 3 deselected. Trong đó có sáu ca mới. Gửi lại cùng request trong khi worker đọc nguồn vẫn giữ đúng một tác vụ. Hoãn khi hồ sơ đã đủ tạo 0 tác vụ. Đổi từng scope trước claim hoặc giữa lúc đọc đều trả STALE và bỏ dữ liệu cũ. Bộ test evaluator đạt 8/8 và corpus có 108 hội thoại hợp lệ. Compose build và khởi động thành công trên cổng thử 13038. `npm run typecheck` đạt. Playwright với `HOMEMATCH_TEST_URL=http://localhost:13038` đạt 19 passed, 5 skipped dành cho cấu hình live hoặc replay.

Đo Gemini 3.1 Flash-Lite trên bốn hội thoại holdout có sẵn qua API local với DB thử riêng. Tổng 5 request, tất cả HTTP 200, không fallback. Một hội thoại khớp toàn bộ nhãn. Ba ca lệch ở strength ngân sách, ghi từ câu giả định và handoff ngay. Mẫu nhỏ này không đạt gate chất lượng. Giữ nguyên mã agent, prompt và nhãn trong lượt đo. Xem [lệnh và kết quả theo ca](reports/f01-evaluation.md#mẫu-holdout-gemini-ngày-09122026).

Việc ưu tiên tiếp theo là xử lý việc ghi tiêu chí từ câu giả định, dùng các họ tình huống ở tập dev để phát triển và giữ một tập độc lập để xác minh.

Ngày 09/12/2026, bản F02 local ở 13035 đạt hai ca live với Gemini 3.1 Flash-Lite. Adapter cũ làm mất union của `Operation.value` khi xuất khai báo hàm qua HTTP, chỉ còn object thứ tự ưu tiên. Adapter mới gửi JSON Schema với đầy đủ kiểu dữ liệu và để F01 kiểm tra giới hạn nghiệp vụ. Một thử nghiệm chuyển nguyên mọi giới hạn Pydantic nhận HTTP 400 vì schema tạo quá nhiều trạng thái. Cũng tái hiện được lượt đã trả đúng quyết định nhưng không gửi chỉ số đoạn cho tin chỉ có một đoạn. Quy tắc tham chiếu duy nhất và regression cho tin nhiều đoạn nằm trong [hợp đồng](docs/f01-contracts.md).

Trong web, `LIVE_PENDING_SEARCH=1`, `HOMEMATCH_TEST_URL=http://localhost:13035`, `npm run test:e2e -- tests/pending-search.spec.ts --max-failures=1` đạt 2/2 trong 34,4 giây. Sau reload, chat 82828680-a1ef-423b-b391-eb0b0d3f31c9 nhận trần 4.000.000 VNĐ và hoàn tất đúng một tác vụ tại Đống Đa, hiển thị bốn tin. Chat 3ea40d83-cf64-4d13-b164-0c0f07bf35de đóng yêu cầu khi người dùng hoãn, tạo 0 tác vụ. Bốn lượt cuối đều HTTP 200, mỗi lượt một request, không fallback. Tổng cả chẩn đoán là 15 HTTP attempts. Ở lượt trả lời ngân sách, model trả REQUEST_LISTINGS khi đã có yêu cầu chờ. State machine dùng lại run gốc. Hai ca này chưa đo tỷ lệ chính xác ngữ nghĩa trên các cách nói khác.

Trong backend, `python -m pytest -q --tb=short` với TEST_DATABASE_URL PostgreSQL đạt 197 passed, 4 skipped, một cảnh báo deprecation Graphiti. Ruff đạt. Các sửa đổi nằm trong `app/chat_model.py`, `app/gemini_wire.py`, `tests/test_gemini_agent.py` cùng tài liệu ở worktree codex/f02-hanoi. Việc ưu tiên tiếp theo là đo quyết định tìm, hoãn, chỉ sửa hồ sơ và mức HARD/SOFT trên tập hội thoại giữ riêng.

Lượt đổi khóa ngày 09/12. Hai khóa mới và hai khóa cũ người dùng đã cấp được lưu bằng Windows DPAPI ngoài repository. Các khóa đang dùng trong cấu hình cũ được lưu thêm với nhãn riêng. Preview 13035 chạy Gemini 3.1 Flash-Lite với khóa mới thứ hai đọc từ kho được mã hóa. Cả hai khóa mới vượt qua phép thử generateContent tối giản. UI nhận HTTP 200 trên 3.1 với cả hai khóa nhưng lượt đầu fallback hoặc hỏi lại khu vực đã nêu do không có patch hồ sơ. Thử đối chứng 3.5 với khóa thứ hai thấy một 503 rồi hồi phục HTTP, nhưng cả hai lượt mở đầu vẫn fallback. Tổng 9 request tạo nội dung. Chưa qua gate hai hội thoại live. Không ghi khóa vào Git, log hay tài liệu.

Lượt chạy lại ngày 09/12. Probe trực tiếp 3.1 Flash-Lite trả 503 trong 1,66 giây với thông báo nhu cầu cao. Trong preview, sau hai HTTP 503 liên tiếp adapter chờ 15 giây và cho một request thử lại. Bộ đếm không tính request bị chặn tại adapter. Lỗi provider và lỗi deadline không tự tạo yêu cầu tìm. 3.5 Flash-Lite trả 200 trong 2,06 giây với probe tối giản, nhưng transcript UI thực tế gặp 503, deadline và lần trả HTTP 200 có patch chuỗi bị cắt còn dấu mở object.

GeminiReply hiện có `preference_patch` dạng object để ghi hồ sơ và trả quyết định trong cùng một lần model. Adapter chuyển patch qua MCP `update_preferences` với chính sách chứng cứ và version hiện có. Regression dựa trên transport kiểm soát xác nhận một quyết định tạo một receipt và lưu yêu cầu chờ. Preview chạy lại 3.1 Flash-Lite sau đối chứng.

Chạy `LIVE_PENDING_SEARCH=1` và `HOMEMATCH_TEST_URL=http://localhost:13035 npm run test:e2e -- tests/pending-search.spec.ts` trên cả hai cấu hình. 3.1 không qua lượt mở đầu. Sau khi áp dụng patch dạng object, 3.5 vẫn gặp 503 rồi deadline ở ca dương, và ca hoãn không nhận được envelope hợp lệ ngay lượt đầu. Tổng 15 request tạo nội dung, gồm hai probe trực tiếp. Bản này vẫn chưa qua gate live hai hội thoại.

Bản mới trên cổng 13035 tách quyết định tìm tin bắt buộc trong hợp đồng Gemini khỏi câu hỏi hồ sơ. Search chuyển trạng thái từ quyết định đã có bằng chứng. Việc ghi ngân sách thành công một mình không làm yêu cầu chờ chạy. Lượt tiếp tục bị từ chối ghi đánh dấu ý định tìm là gián đoạn để tránh chạy trên dữ liệu cũ. Mô tả hợp đồng nằm trong [F01 contracts](docs/f01-contracts.md).

Backend regression dùng PostgreSQL kiểm thử đạt 190 ca, bỏ qua 4. Ruff và TypeScript đạt. `SCRIPTED_PENDING_SEARCH=1` với `npm run test:e2e -- tests/pending-search.spec.ts` đạt 2 ca qua UI, adapter Gemini giả lập và nguồn tin thật. Ca ngân sách tạo đúng một tác vụ hoàn tất và bốn liên kết. Ca hoãn tạo 0 tác vụ. Preview đã quay lại Gemini 3.1 Flash-Lite.

Với `LIVE_PENDING_SEARCH=1`, cả hai ca UI dừng ở lượt mở đầu trên Gemini 3.1 Flash-Lite (4 request, đều 503) và 3.5 Flash-Lite (3 request, một deadline và hai 503). Chạy riêng hai câu trả lời ngắn qua `LIVE_PENDING_ANSWER=1` và `pytest -q -s tests/test_gemini_agent.py -k live_short_answer_from_seeded` dùng hai request, cả hai trả 503. Tổng 9 request thật trong phiên. Gate live vẫn chờ provider phản hồi.

Chẩn đoán Gemini ngày 09/12. Probe HTTP trực tiếp cùng khóa và model 3.1 Flash-Lite trả 200 trong 1,69 giây với yêu cầu tối giản. UI của HomeMatch nhận HTTP 503 trực tiếp sau 4,59 và 2,38 giây. Các lượt deadline đã có request đi nhưng chưa nhận trạng thái HTTP. Thử 3.5 Flash-Lite với cùng hợp đồng vẫn có các lần 503 hoặc deadline. Preview 13035 quay lại 3.1 Flash-Lite, deadline cha giữ 10 giây.

Chat ghi mã HTTP và thời gian tới response headers, dùng một lớp runtime retry tối đa một lần và chỉ khi còn thời gian. Có mã lỗi riêng cho provider 503 và deadline trong lúc đang đợi model. Hai lỗi sau HTTP 200 đã được xử lý: runtime cấp scope CURRENT_SEARCH khi Gemini bỏ qua, và runtime giữ chỉ thị tìm có căn cứ khi đã thay lời xác nhận do model tạo bằng trạng thái nghiệp vụ. REST/MCP vẫn kiểm tra scope, hai version và chứng cứ. Gemini khai báo enum directive trong schema tool. [Google về lỗi Gemini API](https://ai.google.dev/gemini-api/docs/troubleshooting)

`LIVE_PENDING_SEARCH=1`, `HOMEMATCH_TEST_URL=http://localhost:13035`, `npm run test:e2e -- tests/pending-search.spec.ts` trên bản cuối: ca ngân sách hồi phục sau 503 nhưng response 200 hỏi ngân sách mà thiếu chỉ thị bắt đầu tìm, nên test dừng khi không có yêu cầu chờ. Ca hoãn chạm deadline ngay lượt mở đầu. Cả hai chưa nghiệm thu live, và lượt lỗi không xếp tìm. Tổng 18 request Gemini trong phiên gồm hai probe trực tiếp. Bộ regression trước thay đổi enum đạt 185 ca, bỏ qua 4; các ca adapter chạy riêng trên schema mới. Next task giữ nguyên là qua gate live của hai hội thoại với provider phản hồi ổn định.

Regression backend ngày 09/12: `python -m pytest -q --tb=short` với TEST_DATABASE_URL trỏ tới PostgreSQL thử riêng đạt 183 ca, bỏ qua 4 ca có điều kiện. Các lần chạy model thật được ghi riêng bên dưới.

Ngày 09/12, preview 13035 giữ yêu cầu tìm qua các lượt và qua reload. Yêu cầu thông thường có thể chờ địa bàn hoặc trần tiền thuê. Backend kiểm tra snapshot đã lưu rồi ghi lời báo tìm và tạo tác vụ trong cùng transaction tiêu thụ ý định. Hoãn tìm xóa yêu cầu đang chờ. Không có tác vụ hẹn giờ cho ngày mai. Cách xử lý directive, lỗi và retry xem [hợp đồng hội thoại](docs/f01-contracts.md).

Hai ca Playwright trong `web/tests/pending-search.spec.ts` với backend thử riêng, Gemini transport kịch bản và nguồn thuê thật đạt 2/2. Sau reload, câu “4 triệu nhé” trả bốn liên kết Đống Đa trong một danh sách; “để mai tìm” xóa pending và tạo 0 danh sách. Backend kiểm tra thêm việc phát lại request và trường hợp ngân sách cùng lượt hoãn. Build web, TypeScript và Ruff đạt. Thay đổi còn ở worktree F02.

Live chưa đạt. Trong web, `LIVE_PENDING_SEARCH=1` và `HOMEMATCH_TEST_URL=http://localhost:13035` với `npm run test:e2e -- tests/pending-search.spec.ts`: cả hai ca dừng ở lượt mở đầu, tổng bốn HTTP 503 từ Gemini. Trong backend, `LIVE_PENDING_ANSWER=1` và `python -m pytest -q -s tests/test_gemini_agent.py -k live_short_answer_from_seeded` gửi riêng mỗi câu trả lời ngắn sau một lượt mở đầu kiểm soát, mỗi câu một HTTP attempt. Câu trả lời ngân sách hết thời gian, câu hoãn gặp GoogleAPIError. Tổng sáu request tới Gemini trong phiên.

Preview 13035 dùng Gemini 3.1 Flash-Lite ở chế độ live. Giữ DB hội thoại thử cũ, PostgreSQL riêng cho checkpoint qua `CHECKPOINT_DATABASE_URL` (mặc định dùng `DATABASE_URL`). Khi model phát HANDOFF có bằng chứng và trạng thái ghi đã xác định, backend xếp tìm nguồn vào hàng đợi trong cùng transaction chốt lượt. Dispatcher đọc snapshot, kiểm tra version trước và sau I/O, gắn kết quả vào đúng lời đáp. Reload đọc lại từ lịch sử. Fixture F01 chỉ dùng kịch bản test.

Lượt Gemini thật nhận ra yêu cầu xem phòng Tây Hồ 4 triệu nhưng payload thiếu version persistent. Bản sửa lấy cả hai version từ đúng context model đã thấy và từ chối version mâu thuẫn. Lượt phát lại chính hai tool call ấy sau sửa chạy qua UI, MCP và nguồn thật, xét 48 thẻ Trọ Hà Nội, eno.vn trả 0, hiển thị 4 tin và reload thành công. Những lần chạy đầu-cuối mới với Gemini thật gặp HTTP 503 hoặc timeout; ca chỉ thuật lại lời người khác chưa qua gate live. Việc thêm nguồn cấp phòng tại Long Biên vẫn trong backlog.

Kiểm chứng bản chat: trong backend, `python -m pytest -q --tb=short` với PostgreSQL test cho 180 passed, 2 skipped; `ruff check app tests` đạt. Trong web, `npm run build` đạt. Suite UI trực tiếp dùng `LIVE_CHAT_RESEARCH=1`, `HOMEMATCH_TEST_URL=http://localhost:13035` và `npm run test:e2e -- tests/chat-research.spec.ts`. E2E phát lại chỉ thay giao tiếp với model trong một backend thử riêng. Backend 18035 của preview dùng model thật.

Preview 13035 trên `codex/f02-hanoi` dùng `POST /v1/research/hanoi`. Form nhận khu vực, ngân sách và điểm đến từ hồ sơ, cho phép chỉnh theo lượt. Không nhập khu vực sẽ tìm toàn Hà Nội. API cũ của PTIT còn dùng được. Trên cùng trần 4 triệu, mở thêm tối đa ba địa bàn thiếu tăng độ đa dạng của top 5 từ ba lên bốn địa bàn theo nguồn. Tây Hồ và Đống Đa mỗi nơi có bốn đầu mối, Long Biên trả rỗng. Cần nguồn cấp phòng có quyền phân phối để đo số phòng còn trống ở vùng thiếu. [Kết quả và cách đo](reports/f02-rental-search-strategy.md)

Kiểm tra bản Hà Nội ngày 08/12: backend `python -m pytest -q --tb=short` với PostgreSQL test đạt 178 ca, bỏ qua 2. Web `npm run build` thành công; `npm run test:e2e -- tests/research.spec.ts` với HOMEMATCH_TEST_URL ở 13035 và LIVE_RENTAL_SOURCES=1 đạt 3 ca, gồm đọc tin Cầu Giấy rồi tìm toàn thành phố trong cùng giao diện. Phần F02 đang ở worktree, chưa phát hành lên 3030.

Pilot PTIT trước đây có tra API chi tiết eno.vn, đối chiếu Offer với mô tả, bỏ tin đã gỡ, xếp tin theo bằng chứng và độ mới, hiển thị địa chỉ, trích giá và đường đến trường. Chạy nguồn thật cho 1 và 3 đầu mối có giá tháng ở trần 4 và 5 triệu. Có 0 phòng xác minh đủ điều kiện và 0 lượt so sánh đủ ba sản phẩm. [Phương pháp và kết quả](reports/f02-deep-research.md)

Kiểm tra 08/12 trong backend bằng `python -m pytest -q --tb=short` với PostgreSQL test cho 171 passed, 2 skipped. Trong web, `npm run build` đạt và `npm run test:e2e -- tests/research.spec.ts` chạy với HOMEMATCH_TEST_URL trỏ tới 13035, LIVE_RENTAL_SOURCES=1 cho 3 passed. Tại root, `python -m unittest discover -s tests/agent_evals -p test_f02_compare.py` cho 2 passed. Bộ chấm đọc được hai lượt HomeMatch thật.

Pilot live ở cổng 13035, trong Đối chiếu tin thuê → Tìm tin thật. Đã thử qua UI và web proxy với Trọ Hà Nội và MCP eno.vn. Đối chiếu 17 thẻ và 3 chi tiết, giữ 1 đầu mối. Code và test trên worktree codex/f02-hanoi cùng các thay đổi F02 từ trước. Xem [báo cáo PTIT](reports/f02-ptit-pilot.md).

Sau lượt rà lỗi, F01 tính lại trạng thái từ hồ sơ hiệu lực khi mở chat, nạp model và chốt câu hỏi Gemini. F02 dùng chung bộ đọc số tiền, khoảng, cận mở và mẫu số cho nguồn live và tin nhập tay. Đã sửa chọn năm tin trước khi đọc, lỗi một bản ghi làm rớt nguồn, và trả kết quả tìm theo version cũ. Backend đạt 163 ca, UI đạt 20/20, gồm xóa memory trên DB thử riêng. Cùng bộ fixture có 80/108 hội thoại lệch nhãn trên cả hai nhánh. Hai lần gọi Gemini thật đều HTTP 503. Ca F01-VI-005 và kiểm tra receipt khi Gemini phục hồi vẫn nằm trong backlog F01. [Ma trận tái hiện và lệnh kiểm chứng](reports/f01-f02-regression.md)

Kiểm tra ngày 08/12/2026. Trong backend, `python -m pytest -q -m "not live"` với PostgreSQL test cho 138 passed, 1 skipped, 1 deselected. Ruff và kiểm tra uv lock đạt. Trong web, `npm run build` đạt, `npm run test:e2e -- tests/research.spec.ts` với HOMEMATCH_TEST_URL trỏ tới 13035 và LIVE_RENTAL_SOURCES=1 cho 2 passed, gồm kiểm tra nguồn live qua UI và ca điền giá sai. Cổng 3030 và 13035 cùng trả HTTP 200.

Ca Gemini liên quan câu hỏi chờ của F01 nằm trong backlog. Trên cơ sở dữ liệu thử riêng, mở một thread đã hỏi khu vực, lưu khu vực bằng form rồi gửi một câu hỏi về khu vực đang dùng. Dùng một request Gemini và kiểm tra SSE trả khu vực đã lưu, không tạo câu hỏi chờ mới cho khu vực và không ghi thêm nhu cầu.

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
