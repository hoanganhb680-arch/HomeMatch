# Thử tìm thêm tin P02 ở Hà Nội

Bản M2–M5 đã chạy đối chứng sáu cấu hình. [Kết quả, giới hạn và hướng dẫn tái lập](m2-m5.md)

## Kết quả M0–M1 ngày 10/12/2026

| Hồ sơ dev | Thẻ Trọ Hà Nội / eno | Hit Mwmbl / đủ điều kiện đọc thêm | Top cũ / thử web | URL mới trong Top 5 |
|---|---:|---:|---:|---:|
| Đống Đa, tiền phòng ≤ 4,5 triệu | 48 / 0 | 6 / 0 | 5 / 5 | 0 |
| Long Biên, tiền phòng ≤ 5 triệu | 0 / 0 | 1 / 0 | 0 / 0 | 0 |

Hai lần dùng cùng phản hồi của nhà đăng cho mỗi cặp. Một truy vấn SearXNG bổ sung trong cùng trần ngân sách. Mỗi phương án đọc 14 trang chi tiết cho Đống Đa. Không dùng Gemini. Một tin có giá 3,3 triệu và địa bàn Đống Đa lấy từ địa chỉ có cấu trúc và giá trong mô tả. Không có xác nhận độc lập về việc còn phòng hoặc số căn riêng biệt. Do phản hồi được phát lại trong RAM, thời gian của hai nhánh không dùng làm benchmark latency. [Đống Đa và sổ request](dev-live.json) · [Long Biên](dev-long-bien.json)

Giữ bộ tìm chuyên ngành làm mặc định. Lát cắt đã có bộ đọc URL, chặn lấy bằng chứng từ snippet, đối chiếu tiêu chí kèm căn cứ trên thẻ, phân biệt lỗi nguồn, và sổ lượt đọc trong một lần chạy thử. Sổ này thuộc báo cáo job đã hoàn tất, chưa khôi phục ngân sách dở dang qua crash. SearXNG bổ sung URL cùng bộ đọc được phép. Chưa có nguồn cung cấp định danh phòng đủ tin cậy để gộp giữa các trang. Chưa bật lập lịch thích ứng, đánh giá ETA hoặc gọi Deep Research.

Một phép kiểm tra riêng dùng MCP eno.vn với `province=Ha Noi`, `subcategory=room-rental`, `price_max=5000000` và bỏ q. Nhà đăng trả tổng số 0, không có trang kế tiếp. Phép kiểm tra này nằm ngoài ngân sách so sánh cặp. Bộ đọc chi tiết dành cho hit web cũng được thử riêng với một URL thật lấy từ baseline Đống Đa. Trang trả HTTP 200 và bằng chứng giá tháng 3,3 triệu. URL này không tính là phát hiện của SearXNG.

## Chạy lại

Baseline là Git object local `00ca090e9a0f8103b29a569b8bebf49f18136baa`, ref `refs/homematch/baselines/p02-pre-research-v1`. Object đóng băng phần code, dependency và bộ chấm cũ trong worktree có thay đổi. Khi chuyển sang máy khác cần chuyển cả ref này. Từ gốc worktree trong PowerShell:

```powershell
$env:F02_SEARX_SECRET = [guid]::NewGuid().ToString("N")
docker compose -p homematch-research -f compose.yaml -f compose.searxng.yaml up -d --no-deps searxng
uv run --project backend --no-sync python tools/f02_discovery_trial.py --area 'Đống Đa' --ceiling 4500000
uv run --project backend --no-sync python tools/f02_replay_rank.py
uv run --project backend --no-sync pytest tests/agent_evals/test_research_gate.py -q
docker compose -p homematch-research -f compose.yaml -f compose.searxng.yaml stop searxng
```

Compose thử nghiệm chỉ bind search ở loopback. Muốn thử trong job local, khởi chạy stack thử nghiệm với overlay `compose.searxng.yaml`. Khi bỏ overlay, biến `F02_WEB_SEARCH_URL` mặc định trống. Hai tài liệu nguồn là [quyền đọc và giữ dữ liệu](../../docs/f02-source-permissions.md) và [protocol](protocol.json).

## Kiểm tra tích hợp

Đã kiểm tra UI bằng Playwright với `LIVE_RENTAL_SOURCES=1`, `HOMEMATCH_TEST_URL=http://localhost:13045` và tài khoản nghiệm thu, chạy `npm --prefix web run test:e2e -- listing-evidence-live.spec.ts`. Ca này thực sự tạo job từ form, đợi worker đọc nhà đăng và mở/đóng/mở lại căn cứ trên thẻ.

Để chạy suite offline từ image API, dùng một container kiểm thử riêng, `MODEL_MODE=fixture` và `TEST_DATABASE_URL` chỉ đến DB `homematch_test`. Image được build từ thư mục backend nên cần mount đọc-only các thư mục repo `tests`, `reports` và `tools` lần lượt vào `/tests`, `/reports` và `/tools` trong container. Chạy `python -m pytest -q -m "not live"` từ `/app`. Trong checkout đầy đủ có thể chạy cùng lệnh bằng uv từ thư mục backend.

Bản build cuối đã chạy bộ backend trên container fixture tách riêng với PostgreSQL kiểm thử. Có 333 test đạt, 2 ca tích hợp tùy chọn được bỏ qua và 10 ca live tách khỏi suite. Thư mục eval có 18 test đạt. Replay tái tạo cả 6 thứ hạng lịch sử. Playwright đạt ca mở bằng chứng trên tin thật và ca phân biệt lỗi nguồn với danh sách rỗng.

## Gói chấm mù

Gói dev Đống Đa đã ẩn thứ hạng (tệp cục bộ `dev-sample/packet.jsonl`) có 14 ứng viên, gồm 9 tin ngoài Top 5. Nguồn gốc của gói là một lần thu phản hồi trực tiếp dùng chung cho cả hai nhánh. Chưa có nhãn người chấm. Tệp runs của dev để trống số liệu safety vì CLI tìm nguồn không chạy các bất biến của worker. Bộ chấm sẽ chặn phát hành khi thiếu bằng chứng đó. Có thể dựng lại dữ liệu dev bằng cách thêm `--case dev-01 --blind-dir <thư-mục>` vào lệnh đối chứng.

Bộ sáu ca cũ giữ làm regression. [12 nhu cầu dev và 24 holdout](scenarios.jsonl) chia theo họ nhu cầu, chưa chạy holdout. Chốt snapshot và danh sách HARD của từng ca trước khi thu dữ liệu. Kiểm tra chéo cụm phòng sau khi có dữ liệu. Nếu một cụm xuất hiện ở cả hai tập, cách ly và công bố trước khi mở nhãn. Khi đánh giá, tạo packet từ cùng tập bản ghi trung lập theo tin cho các nhánh, thêm mẫu ngoài Top 5. Chỉ đưa người chấm packet. Giữ tệp thứ hạng riêng.

- Mỗi dòng run có `case, arm, capture_id, environment_id, hard_fields, usage, documents, top5, safety`. Hai ID chỉ tới cùng đợt chụp và cấu hình ngân sách/model. `documents` ánh xạ ID trang sang danh sách HARD mà hệ thống đánh dấu đạt. Usage chứa đủ năm chiều ở protocol, deadline_s và read_phase_s là thời gian đã dùng. Safety chứa số lỗi duplicate_jobs, stale_results, false_merges từ kiểm thử.
- Mỗi quan sát chứa `case, doc, source, url, observed_at, facts`. `facts` là các trường hoặc trích dẫn gốc được phép kèm locator. Dùng cùng ID trung lập cho cùng bản chụp trang, không cài thứ hạng hoặc tên nhánh vào ID hay facts.
- Mỗi nhãn chứa `case, doc, room, hard, basis, reviewer, disputed, possible_merge, adjudicator`. Dùng null cho danh tính phòng chưa xác định, không điền URL thay thế. HARD nhận PASS, UNKNOWN, CONFLICT hoặc FAIL. Ca tranh chấp hoặc nghi gộp cần người phân xử độc lập.
- `python tools/f02_blind_pool.py runs.jsonl observations.jsonl --seed SEED --output packet.jsonl` dựng packet. `python tools/f02_blind_gate.py runs.jsonl judgments.jsonl --reference frozen --candidate adaptive` chấm theo cặp kịch bản. Chạy lần nữa với reference round_robin khi có hệ điều phối để đo riêng giá trị lập lịch. Phê duyệt triển khai vẫn cần kiểm nguồn nhãn, hai phép so sánh và các thí nghiệm bỏ từng thành phần.

Chưa có kết quả thắng holdout. Bước ưu tiên là chạy lại đúng phép thử bổ sung nguồn bằng feed có quyền dùng ở cấp phòng và có thể cung cấp mã căn ổn định.
