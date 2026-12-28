# HomeMatch

HomeMatch ghi nhận nhu cầu thuê nhà bằng hội thoại tiếng Việt và cho phép người dùng quản lý hồ sơ theo từng đợt tìm hoặc làm mặc định. PostgreSQL giữ hồ sơ đã lưu. Chat, form chỉnh sửa và Coordinator dùng chung hợp đồng F01 v1.1. F02 tìm tin thuê ở Hà Nội, đối chiếu với nhu cầu ở thời điểm tìm và trình bày cả những điều kiện nguồn chưa xác minh. Bản đồ mẫu dùng dữ liệu mô phỏng.

## Chạy local

Yêu cầu Docker Engine và Docker Compose. Từ thư mục repo:

```powershell
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

Mở [HomeMatch](http://localhost:3030). Dùng tài khoản thử nghiệm **An** hoặc **Bình**, mật khẩu mặc định **homematch-demo**. Chọn **Chat mới** rồi gửi thử “Ngân sách tối đa 4 triệu”. Khi hồ sơ cập nhật, thử sửa giá, mở lịch sử, khôi phục và bật/tắt bộ nhớ. Hai tài khoản có hồ sơ riêng.

Demo mặc định chạy một tập câu mẫu cố định và chạy offline sau khi tải dependencies. Câu ngoài kịch bản được hướng về các gợi ý hoặc form. Fixture để mức cần thiết ở trạng thái chưa xác định. Người dùng có thể chọn mức trong form, còn chế độ live dùng model để hiểu hội thoại tự do. Môi trường dùng dữ liệu tổng hợp. Lần khởi tạo đầu tiên lấy mật khẩu demo từ cấu hình seed. PostgreSQL lưu dữ liệu local trong volume của Compose. Để dừng các container và giữ dữ liệu, chạy `docker compose stop`.

## Kiểm thử

Backend trong container:

```powershell
docker compose run --rm api python -m pytest -q -m "not postgres and not live"
docker compose exec -T db createdb -U homematch homematch_test
docker compose run --rm -e TEST_DATABASE_URL=postgresql+psycopg://homematch:homematch-local-only@db:5432/homematch_test api python -m pytest -q -m postgres
docker compose run --rm api alembic check
```

Lệnh `createdb` tạo database kiểm thử một lần. Dùng user và password của Compose nếu đã thay cấu hình. Với Python tại máy, có thể chạy `uv sync --project backend --frozen` rồi vào `backend` chạy `uv run pytest -q`. PostgreSQL Compose mở tại `127.0.0.1:55432` cho kiểm thử local.

Frontend, với Node 24 và Compose đang chạy:

```powershell
cd web
npm ci
npm run typecheck
npm run build
npx playwright install chromium
npm run test:e2e
```

Workflow [Offline checks](.github/workflows/offline.yml) chạy trên pull request và push vào main. Job backend kiểm tra dependency đã khóa, Ruff, PostgreSQL và bộ chấm eval. Job web build Compose ở chế độ fixture, kiểm tra kiểu TypeScript và chạy Playwright. Cài dependency và image cần mạng. Các bài test của workflow dùng dịch vụ local và dữ liệu thử, không cần khóa model hoặc nguồn tin thật.

Để thử Gemini với ngân sách nhỏ, chọn trước vài ID từ split holdout và chạy trên API live dùng DB thử riêng. Lệnh dưới đây có hai hội thoại, mỗi hội thoại một lượt. Báo cáo có số lần gửi HTTP thực tế, gồm retry.

```powershell
uv run --project backend python tools/f01_evaluate.py --url http://localhost:13035/api/v1 --mode live --split holdout --case F01-VI-009 --case F01-VI-013
```

## Model và bộ nhớ dài hạn

Sao chép `.env.example` thành `.env`. Đặt `MODEL_MODE=live` và cấp `OPENAI_API_KEY` để dùng snapshot `gpt-5.4-mini-2026-03-17`. `OPENAI_STRATEGY=provider` là mặc định, `tool` là cấu hình smoke-test thứ hai. Tạo lại API sau khi đổi cấu hình. Các kết quả model thật cần nghiệm thu trên bộ eval tiếng Việt.

Với Gemini, đặt `MODEL_MODE=live`, `F01_MODEL_PROVIDER=gemini` và cấp `GEMINI_API_KEY` cho server. Mặc định dùng `gemini-3.1-flash-lite` qua SDK native. Có thể giới hạn bộ eval bằng `python tools/f01_evaluate.py --mode live --split holdout --limit 1`. Bộ eval kiểm tra chế độ live của server và dùng tài khoản demo để gọi ứng dụng.

`MEMORY_PROVIDER` nhận `graphiti`, `zep` hoặc `none`. Compose có overlay Graphiti chọn `graphiti` mặc định. Với cấu hình cũ bỏ trống biến này, một provider đã cấu hình vẫn được nhận diện. Nếu cả hai cùng có mặt, chọn provider rõ ràng. Kiểm tra chế độ model qua `/api/v1/auth/session` và provider cùng consent qua `/api/v1/privacy` sau khi đăng nhập.

Để đổi dịch vụ đang chứa dữ liệu, giữ provider cũ hoạt động cho đến khi xóa bộ nhớ ở tài khoản cần chuyển và thấy `COMPLETED`, rồi bật lại ở provider mới. API và worker phải dùng cùng cấu hình. Migration `0003_memory_provider` xác định dịch vụ từ mapping cũ đã lưu. Tài khoản từng bật bộ nhớ nhưng chưa có mapping cần bật lại. Tin cũ đang xếp hàng ở tài khoản đó bị hủy. Yêu cầu đã gửi mà chưa xác định được provider được giữ để đối soát. Hồ sơ và lịch sử chat vẫn nằm ở PostgreSQL.

### Tài khoản cá nhân và phiên khách

Khi không cấu hình `DEMO_USERNAME`, chọn **Tiếp tục với tư cách khách** rồi **Khám phá phòng trọ**. Tại thanh bên, mở **Tài khoản và phiên** để tạo tên đăng nhập, đặt mật khẩu và lưu mã khôi phục một lần. Hồ sơ và lịch sử tìm của phiên khách được giữ nguyên. Khi đã thoát hoặc hết phiên, khách chưa đăng ký không thể mở lại hồ sơ đó. Hết phiên không tự xóa dữ liệu trong cơ sở dữ liệu.

Từ màn hình đăng nhập, chọn **Quên mật khẩu?** để dùng tên tài khoản, mã khôi phục và mật khẩu mới. Tất cả phiên cũ sẽ kết thúc. Đăng nhập lại và tạo mã mới trong **Tài khoản và phiên**. Mã chỉ áp dụng cho tài khoản cá nhân. Tài khoản dùng chung của bản demo vẫn do cấu hình quản lý.

Khi nâng cấp, dịch vụ migrate cần chạy tới `0006_personal_access` trước API và worker. Môi trường cho khách dùng chung các dịch vụ tìm tin và mô hình đã cấu hình. Chỉ dùng trên môi trường thử có kiểm soát cho đến khi có chính sách hạn mức khách và thời gian lưu dữ liệu. [Phiếu quan sát](docs/roadmap-v5/duyet-nhom-3.md).

### Một tài khoản cho bản nghiệm thu local

Đặt `DEMO_USERNAME` và `DEMO_PASSWORD` trong tệp môi trường của stack nghiệm thu, sau đó chạy lại Compose để bootstrap áp dụng cấu hình. Tên đăng nhập mới trỏ tới tài khoản thử chính, giữ nguyên chat và hồ sơ của tài khoản đó. Bootstrap chỉ cập nhật mật khẩu khi giá trị đổi và hủy phiên cũ của tài khoản thử chính khi đổi mật khẩu.

### Graphiti local với Gemini

Đặt `MEMORY_PROVIDER=graphiti` và khóa Google dành cho memory ở `GRAPHITI_GEMINI_API_KEY` trong `.env` để chọn bộ nhớ dài hạn local. Khóa cho Agent chat vẫn ở `GEMINI_API_KEY`. Worker dùng khóa memory để tạo dữ kiện và embedding khi ghi graph. Hạn mức Gemini áp dụng theo Google Cloud project, nên hai khóa cùng project dùng chung quota.

```powershell
docker compose -f compose.yaml -f compose.graphiti.yaml up -d --build --wait
```

FalkorDB lưu graph trong volume riêng của HomeMatch và chỉ nhận kết nối từ mạng Compose. Cấu hình này dùng Graphiti tự host, không cần khóa Zep Cloud. Bộ nhớ mặc định tắt. Khi người dùng bật, worker gửi nội dung cần ghi graph tới Gemini. Khi đọc, HomeMatch tìm toàn văn trên dữ kiện và tin gốc trong FalkorDB rồi đưa kết quả vào ngữ cảnh của Agent. Tắt chặn lượt ghi và đọc mới. Xóa áp dụng cho graph bộ nhớ, theo dõi kết quả trong mục Bộ nhớ.

Kiểm thử live tối thiểu với dữ liệu tổng hợp trên một project Compose riêng:

```powershell
docker compose -f compose.yaml -f compose.graphiti.yaml -p homematch-graph-check up -d --wait falkordb
docker compose -f compose.yaml -f compose.graphiti.yaml -p homematch-graph-check run --rm --no-deps --build -e HOMEMATCH_TEST_GRAPHITI=1 api python -m pytest -q -s tests/test_memory.py -k ingests_recalls_and_deletes
docker compose -f compose.yaml -f compose.graphiti.yaml -p homematch-graph-check down --volumes
```

Với Zep Cloud, đặt `MEMORY_PROVIDER=zep`, dùng Compose mặc định và cấp `ZEP_API_KEY` cho API và worker. Trạng thái **Cần kiểm tra kết quả với dịch vụ bộ nhớ** cho biết worker chưa xác minh được kết quả ghi hoặc xóa. Kiểm tra bằng `docker compose logs worker`.

## Tài liệu

- [Đặc tả F01 v1.1](docs/f01-plan.md)
- [Hợp đồng hồ sơ, REST, MCP, SSE và Coordinator](docs/f01-contracts.md)
- [Quy tắc hội thoại, giao dịch và memory](docs/f01-policies.md)
- [Đánh giá hội thoại](reports/f01-evaluation.md) và [benchmark local](reports/f01-latency.md)
- [Bàn giao và bằng chứng](HANDOFF.md)

## Kiểm chứng nguồn tìm phòng Hà Nội

Lệnh bật SearXNG local, chạy đối chứng với baseline, dựng gói chấm mù và xem kết quả theo từng địa bàn nằm trong [báo cáo nghiên cứu P02](reports/f02-research-engine/README.md). Tra phạm vi từng nhà đăng trong [danh mục quyền nguồn](docs/f02-source-permissions.md).

### F02 mặc định và khởi động model local

F02 mặc định dùng `normalized` với chính sách `decision-8` trên bộ đọc `linked` và Qwen3.5 4B Q4_K_M local. Cấu hình này bật xác minh trạng thái tin, phân tích chi phí và phương án thử một lần. Tuyến đi lại chỉ để tham khảo. Ma trận tự động cần thêm Photon và Valhalla local. Khi đã kết nối bộ đọc local, bộ đọc đối chiếu vai trò người đăng, quyền thuê và giá tháng. Tin nhiều căn, nhu cầu ở ghép hoặc tổng chi phí vẫn có bước đọc chi tiết riêng. Khi timeout, một số tin đúng có thể vắng mặt trong Top 5. Xem [kết quả và giới hạn](reports/f02-reader-contest/README.md).

Muốn quay lại chính sách v10, chờ hết job đang chạy, giữ `F02_READER_POLICY=linked`, đặt `F02_DECISION_SUPPORT=0` cho cả API và worker rồi tạo lại hai dịch vụ. Bật lại bằng `F02_DECISION_SUPPORT=1`. Không dùng biên nhận đọc tin của chính sách cũ cho lần đánh giá mới. `F02_DECISION_READER` và `F02_DECISION_RANKING` cho phép tách riêng thí nghiệm về bộ đọc và xếp hạng.

Chế độ `F02_RESEARCH_ENGINE=evidence` chỉ dành cho thử nghiệm, [xem số đo và giới hạn](reports/f02-evidence-1224/README.md). Đặt cùng cấu hình ở API và worker. Để đọc nghĩa giá bằng model local, khởi động dịch vụ tương thích llama.cpp trong cùng môi trường mạng và đặt `F02_PORTAL_LOCAL_PORT` bằng cổng loopback của dịch vụ đó. Trong container, 127.0.0.1 trỏ về chính container. Không mở cổng model ra mạng ngoài. Khi bỏ trống cổng hoặc model lỗi, hệ thống vẫn đối chiếu các dữ kiện độc lập còn dùng được. Nhánh này không chuyển sang Gemini. Đặt `F02_RESEARCH_ENGINE=baseline` nếu cần quay về bộ cũ.

**Mặc định là `F02_RESEARCH_ENGINE=normalized`.** API ghi lựa chọn này vào job mới. Worker dùng engine đã lưu cho cả lượt đọc và khi khôi phục. Job cũ chưa có trường engine giữ cách xử lý baseline. Reader kiểm tra đối tượng thuê trước khi đối chiếu giá. Kiểm tra `audit.reader_outcomes` để phân biệt thiếu lượt, chưa rõ chứng cứ và lỗi đọc. [Kết quả chấm mù và các giới hạn](reports/f02-source-audit/README.md). Tin cần kiểm tra có thể vẫn xuất hiện khi chưa xác minh được tiền thuê. Phân loại thuê ghép có thể giữ nhầm cả phòng riêng.

Trên Windows với Docker Desktop và bộ nhớ Graphiti, đặt binary llama.cpp kèm DLL trong `%LOCALAPPDATA%\HomeMatch\reader\vulkan` và tệp trọng số GGUF trong `%LOCALAPPDATA%\HomeMatch\reader`. Mặc định giữ tệp `35.gguf` của Qwen3.5-4B Q4_K_M. Từ thư mục chứa bản mới, chạy PowerShell dưới đây với đường dẫn tới tệp cấu hình local. Thêm `-Build` khi cần dựng lại image. Script khởi động reader nếu chưa chạy, chờ kiểm tra sức khỏe và kiểm tra kết nối từ API. Dùng lại project Compose `homematch` và volume hiện có.

```powershell
.\tools\start-homematch.ps1 -EnvFile .\.env -Build
```

Đổi tệp bằng `-ModelFile`, chọn quy trình đọc bằng `-ReaderPolicy` và chỉnh số lớp trên GPU bằng `-GpuLayers` (giữ mặc định `99`, có thể chọn `auto`). Khi cần giảm bộ nhớ tạm lúc xử lý prompt, đặt `-MicroBatchSize` lúc khởi động reader mới. Script kiểm tra đường dẫn model qua `/props` và cấp `F02_READER_SHA256` cho Compose. Khi đổi model, chờ xong các job cũ rồi dừng reader cũ trước khi khởi động model mới. Trên máy VRAM ít, hai tiến trình cùng nạp trọng số có thể khiến Windows chuyển một phần dữ liệu GPU sang RAM và làm việc đọc bị timeout. Khi tự khởi động ngoài script, đặt cùng SHA-256 của tệp model trong API và worker để tách biên nhận cùng kết quả kiểm tra lại giữa các phiên bản. Nếu để trống biến này, cơ chế cũ chỉ phân biệt phiên bản bộ đọc. Không tái sử dụng cổng cho model khác khi một phiên còn hoạt động.

Trong ma trận đánh giá, v10 với Qwen có độ phủ cao nhất nhưng có hai lần gắn đạt sai khi mất lượt đọc. Tin vẫn cần được xác minh với bên cho thuê. Grounded đã được lưu trữ cùng thử nghiệm, không dùng trong ứng dụng. Đặt cùng lựa chọn trên API và worker. Hệ thống không tự gọi Gemini khi đổi tệp GGUF.

Reader chỉ mở trên 127.0.0.1, mặc định cổng 17827. Dùng `-Port` và `-Device` để chọn cổng và GPU. Script đặt `F02_READER_NETWORK=docker-desktop` để API gọi máy chủ qua `host.docker.internal`. Khi chạy backend ngoài Docker, dùng `loopback` với `F02_PORTAL_LOCAL_PORT` tương ứng. Không cấu hình cổng sẽ chỉ đối chiếu được dữ kiện độc lập với model. Không tự gửi tin sang Gemini khi reader offline. Sau khi khởi động lại máy, chạy lại script để khởi động cả model và ứng dụng.

Đặt `F02_RESEARCH_ENGINE=federated` cho API và worker để thử [tìm đa nguồn](reports/f02-multisource/README.md). Chế độ này giữ hạn mức theo job, có thêm Hausto, tìm theo địa danh mà nguồn công bố và có thể dùng SearXNG. Tùy chọn `F02_MODEL_PLANNER=1` cho phép model đề xuất thêm cụm truy vấn khi còn ngân sách và thiếu bằng chứng. Mặc định tắt. Không cần khóa Gemini cho tìm theo danh mục. Cấu hình `F02_WEB_ENGINES` chỉ dùng với overlay SearXNG và engine đã bật, đủ quyền. Không bật truy cập trực tiếp nhóm Facebook.

Để thử chiến lược khác, đặt `round_robin` hoặc `adaptive` trong môi trường Compose rồi tạo lại API và worker bằng cùng tên project và các file override đang dùng. Chọn chat mới hoặc tạo lượt tìm mới để thấy số lượt đọc, kết quả tạm và phần nguồn còn chưa khảo sát. Để quay về baseline, đặt lại cờ và tạo lại hai service. Mỗi job giữ chiến lược đã chọn khi được tạo.

Đọc [danh mục quyền nguồn](docs/f02-source-permissions.md) trước khi cấu hình nguồn riêng. Feed từng phòng cần đủ `GIAYTONHA_API_KEY`, `F02_INVENTORY_WORKSPACE` và `F02_INVENTORY_PUBLIC_URL` (URL HTTPS có `{listing_id}`, tùy chọn `{unit_id}`). Bỏ trống cả ba cho bản chỉ đọc nguồn công khai.

Bộ so sánh dùng `uv run --project backend python tools/f02_scheduler_eval.py --output reports/f02-research-engine/m5-paired` ở thư mục gốc, với commit đóng băng trong Git local. [Phương pháp và kết quả M2–M5](reports/f02-research-engine/m2-m5.md)

## Bàn giao A2A

Mở `/.well-known/agent-card.json` trên cổng web HomeMatch để lấy URL JSON-RPC công khai. URL dùng `AUTH_ORIGIN` trong cấu hình. Client đăng nhập với phiên HomeMatch và gửi header `A2A-Version: 1.0`. Binding phục vụ ba operation cho tìm nhà Hà Nội theo [đặc tả A2A 1.0.1](https://a2a-protocol.org/v1.0.1/specification/).

- `SendMessage` nhận message UUID, role `ROLE_USER`, một JSON data part chứa `profile_snapshot_ref` và `versions` gồm `current_search`, `persistent`. Snapshot thuộc tài khoản đăng nhập. Nếu truyền `contextId`, giá trị phải khớp search ID của snapshot.
- `configuration.returnImmediately: true` trả task để poll bằng `GetTask`. Nếu bỏ cấu hình, server đợi đến khi có kết quả. Gửi lại cùng message ID và snapshot sẽ trả task cũ. `CancelTask` hủy công việc còn hoạt động. Worker kiểm lại version trước khi công bố kết quả trong artifact JSON.
- Đường gọi P01 nội bộ dùng cùng kiểu message và cùng transaction với snapshot. Các consumer qua HTTP dùng địa chỉ trong Agent Card. Scope triển khai hiện tại gồm submit, poll và cancel. UI dùng REST để phân trang lịch sử.
