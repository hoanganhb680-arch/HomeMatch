# HomeMatch · Kiểm chứng P00, P01.5 và P02.5

24/12/2026 · Windows local, nhánh codex/architecture-verification. [Kế hoạch gốc](../../docs/superpowers/plans/2026-12-24-homematch-roadmap.md) · [Hợp đồng](../../docs/f02-research-ui.md) · [Phạm vi mã nguồn và SHA-256](manifest.json).

Đầu phiên có 187 mục Git theo cách đếm nhóm của porcelain. HEAD 4eb7ed0 không chứa toàn bộ bản đang khảo sát. Đã sao chép backend/app trước khi sửa vào thư mục thử ngoài Git để so cặp. Manifest ghi SHA-256 file trước/sau và dấu vết tổng hợp năm thư mục code, test và tool. Manifest chỉ giúp nhận diện đúng bản, không khôi phục được nội dung chưa commit. Bảo toàn công việc đang dở, không xóa API cũ hoặc tệp ngoài phạm vi. Không triển khai F03.

## Lỗi tái hiện được

1. **Đếm trễ ở bộ chấm P01 → P02.** Cho worker nhận job trước khi hàm đọc status trả kết quả thì cả hai ca replay đều báo P02_READER_COUNT dù hai job đã COMPLETED. Đặt quan sát ở biên đọc trước runtime.start, kiểm tra đúng owner, job, số lần thực thi, chứng cứ và nội dung. Ép thứ tự sớm và muộn trên hai ca replay. Thêm ca hai bên tranh lease PostgreSQL dùng sự kiện đồng bộ. 100 lượt mỗi thứ tự bên nhận trước, 200/200 đạt. Đây là kiểm tra quyền nhận việc, không phải đo tải nhiều máy.
2. **Job hết hạn ở đầu hàng đợi.** Ca live ban đầu để lại một job thử chưa được chạy. Một lượt offline dùng chung DB sau đó có hai lỗi cạnh tranh. Đã tái hiện độc lập với hai tài khoản. Khi xử lý đầu hàng đợi hết hạn, worker từng trả về như khi hết việc. Giờ worker nhả khóa, nhường event loop và duyệt tiếp. Lệnh nhắm một job vẫn chỉ xét job đó. Smoke live dọn job của chủ thử sau khi kiểm snapshot. Các test nhắm một handoff dùng ID cụ thể. Test toàn hàng đợi kiểm riêng việc chuyển giữa hai tài khoản.
3. **Ngân sách.** Tái hiện reset trần làm sót RENT_ONLY trên mặc định TOTAL_COST, và so sai mục tiêu tổng với trần tiền thuê. Dùng quan hệ do backend ghi khi cùng đặt mức tiền và phạm vi trong lần sửa hiện tại. Sửa tiền, reset, replay, receipt, cả hai version, snapshot và kết quả PASS/DIFFERS được kiểm qua PostgreSQL. Giữ nguyên phạm vi thiết lập riêng. Bộ đọc Gemini chỉ bổ sung từ chứng cứ trong tin mới của đúng scope và cùng căn cứ đồng ý.
4. **Dữ liệu nhà đăng.** Kiểm diện tích trên cùng chủ thể, tách giá theo tháng khỏi giá cả phòng. Bổ sung cách đọc bản ghi có đơn vị thuê, diện tích, địa chỉ và giá với đối chiếu metadata. Có kiểm tra giá mỗi người, cận mở, giá mâu thuẫn, kỳ tính và nhiều diện tích. Chỉ áp dụng ngữ pháp trường nguồn ở adapter, không dùng từ khóa để quyết định ý định hay mức HARD. Trong một trang eno Đà Nẵng 20 mục, 1 mục là văn phòng. Loại danh mục ngoài nhà ở trước khi kiểm schema giá nhà ở. Tin nhà ở hỏng vẫn làm nguồn PARTIAL.
5. **Tin cũ.** Chỉ đánh giá lại dữ kiện còn hạn theo từng tin khi hồ sơ đổi, không xếp hạng lại tập cũ. Có kiểm tra quyền, dữ liệu thiếu hoặc trùng, version, digest, thay đổi hồ sơ và hết hạn. Các báo cáo trước bản này không có dấu vết chính sách nên cần tìm lại. Chỉ hỗ trợ đánh giá lại nguồn công khai tương thích. Không lưu thêm bản sao tin.
6. **UI.** Lượt chạy đầu thiếu biến DEMO_PASSWORD cho ca hủy và phát hiện lỗi phân loại eno. Lượt tiếp theo bắt lỗi Playwright đóng context khi còn interceptor đọc phiên. Chờ kết thúc handler thật trước khi đóng, giữ assertion và bổ sung kiểm tra đường tạo job hiện tại. Ca bản đồ lặp 8/8 đạt.

## Benchmark trước và sau trên tin thật

Dùng [Trọ Hà Nội](https://trohanoi.com/llms-full.txt) và [eno](https://eno.vn/developers/mcp) qua adapter hiện có. Chia sẻ phản hồi trong RAM theo request, 24 request HTTP khác nhau ở lần đối chứng cuối, trần 4 khám phá và 5 chi tiết mỗi lịch mỗi ca. Không lưu trang gốc. Mỗi ô ghi trước → sau trên cùng lịch baseline. [Đầu ra](paired.txt).

| Điều kiện bắt buộc | Vị trí | Diện tích có căn cứ | Giá thuê có căn cứ | Đạt cả 3 |
|---|---:|---:|---:|---:|
| Hà Nội, ≤5 triệu, ≥20 m² | 5 | 0 → 0 | 0 → 0 | 0 → 0 |
| Hà Đông, ≤4,8 triệu, ≥18 m² | 2 | 1 → 1 | 0 → 1 | 0 → 1 |
| TP.HCM, ≤7 triệu, ≥18 m² | 5 | 1 → 3 | 1 → 1 | 1 → 1 |
| **Tổng** | **12** | **2 → 4** | **1 → 2** | **1 → 2** |

Cả 12 vị trí có nhắc giá tháng. Chỉ 2 đủ chứng cứ giá thuê theo bộ chấm. Còn 10 cần xác minh. TP.HCM trả PARTIAL. Lịch thích ứng sau sửa đạt 2/12 và có 5 vị trí có diện tích. Chỉ số theo vị trí, khu vực có thể trùng nhau, không suy ra số căn mới. Các mẫu đã dùng chẩn đoán nên đây là regression, chưa có chấm mù. Không đổi lịch mặc định.

[Replay tổng hợp 24 seed](synthetic.json) đếm vị trí có bằng chứng giá và diện tích. Trần 5 lượt đọc cho kết quả baseline / round_robin / adaptive là 73 / 73 / 104 trên 114 lượt đọc và 162 HTTP logic mỗi lịch. Trần 12 cho 97 / 97 / 107 trên 196 lượt đọc và 244 HTTP. Không ghi nhận vi phạm, đạt giả hay trùng theo fixture. Transport giả lập không cho phép suy ra thời gian truy cập nguồn thật.

## Chi phí đánh giá lại

Dùng httpx ASGITransport gọi endpoint với phiên fixture hợp lệ, PostgreSQL 17 tạm trên Docker. Một tài khoản và một job STALE chứa 5 quan sát thật từ lượt E2E. Tính thời gian từ lúc được cấp chỗ theo mức đồng thời đến lúc có phản hồi, gồm khóa tài khoản và DB. Không gồm mạng trình duyệt hoặc thời gian đợi trước semaphore. Lượt đầu 22,1 ms. Mỗi mức chạy 100 lượt tiếp theo.

| Đồng thời | p50 | p95 |
|---:|---:|---:|
| 1 | 17,2 ms | 27,4 ms |
| 5 | 56,7 ms | 72,4 ms |
| 10 | 115,0 ms | 136,6 ms |

300 lượt thành công, đúng cặp version, job gốc vẫn STALE và số job đã hoàn tất giữ nguyên. Không có lượt đọc nguồn mới hoặc chi phí model trong đường đánh giá lại. Số đo chỉ cho stack local dùng chung máy với bộ test.


## Cách kiểm tra lại

Dùng database PostgreSQL thử riêng có tên homematch_test. UI chạy với DB tạm khác và API tại 127.0.0.1:13188, web tại localhost:13189. Không dùng phiên đăng nhập hay dữ liệu HomeMatch thường ngày. Các lệnh dưới đây là registry của đợt kiểm chứng.

| Thư mục | Lệnh và điều kiện |
|---|---|
| backend | `uv pip check`, `uv run --no-sync ruff check app tests --no-cache --statistics`, `uv run --no-sync python ../tools/f01_evaluate.py --validate-only --split all` |
| backend | Với MODEL_MODE=fixture và TEST_DATABASE_URL tách riêng, `uv run --no-sync pytest -q -rs -p no:cacheprovider -m 'not live' tests ../tests/agent_evals --tb=line` |
| backend | `uv run --no-sync pytest --keep-duplicates -p no:cacheprovider -q -k competing_readers_observe_one_lease --tb=line` với tests/test_postgres.py lặp 100 lần |
| backend | `uv run --no-sync pytest -q -s tests/test_budget_live.py --tb=short -p no:cacheprovider` với F01_LIVE_COST=1, TEST_DATABASE_URL và khóa Gemini ngoài source. Giới hạn 4 request qua transport. Trên Windows dùng SelectorEventLoop. |
| web | `npm run typecheck -- --incremental false`, `npm run build`, `playwright test --trace off --output=<temp>` bằng binary local với HOMEMATCH_TEST_URL, DEMO_PASSWORD của fixture và LIVE_RENTAL_SOURCES=1 |
| web | `playwright test tests/research-map.spec.ts -g "live sessions never" --repeat-each=8` bằng binary local, trace off |
| root | Python của backend chạy `tools/f02_paired_sources.py --before <bản sao backend trước sửa>`, `tools/f02_offer_benchmark.py --engine <từng lịch> --spend reports/f02-offer-reference.json` |

**Giới hạn đánh giá.** Gemini 3.1 Flash Lite chạy ca hai lượt tổng 5,6 triệu mặc định, hoãn rồi chuyển sang tiền thuê 4,3 triệu ở Hà Đông. 3 HTTP 200, không fallback. Đã so receipt với SSE, profile, snapshot và số job 0 rồi 1 khi replay. Dừng kiểm chứng Gemini tại ranh giới handoff. Đường đọc nguồn thật, render và đối chiếu qua trình duyệt chạy riêng với backend fixture. Chưa có bằng chứng một phiên Gemini xuyên suốt tới Top 5 live. Không tính lần lỗi cấu hình event loop trước khi gửi HTTP vào số gọi model. Bước thu dọn job trong test live được thêm sau lần gọi này, chưa gọi lại để tránh tốn ngân sách. Không chạy Graphiti live, không đo điện thoại vật lý. Không dùng mẫu này để thăng cấp lịch adaptive hoặc kết luận hơn Deep Research.


## Kết quả chạy cuối

- Backend exit 0, 645 đạt trong 128,33 giây. Hai ca cần FalkorDB bỏ qua, 11 ca live ngoài marker offline. Một cảnh báo Graphiti dùng kiểu config Pydantic cũ. Smoke Gemini ở trên chạy riêng.
- Web exit 0, Playwright 62 đạt, 13 bỏ qua trong 2,7 phút. Có danh mục 27 trường, chuỗi 65 click qua 23 kiểu control, Stop, retry, lịch sử, Back, hai tài khoản, sửa và reset trần, Đà Nẵng, Đống Đa, đối chiếu lại ở Hà Đông. Các ca phụ thuộc tùy chọn live khác không nằm trong kết quả đạt.
- TypeScript, Next build, Ruff, 101 dependency và git diff --check đạt. Bộ chấm xác thực cấu trúc 111 hội thoại, 169 lượt. Không chấm lại toàn bộ bằng model.
- Đã dừng hai tiến trình test và gỡ PostgreSQL tạm. Web có sẵn tại localhost:13045 HTTP 200 vẫn chạy bản cũ. Chưa commit, push hay thay container người dùng.

**Quyết định** — Giữ baseline. Trước F03, chấm mù các trường hợp giá và diện tích có thể đổi Top 5 trên tập mới có định danh phòng và bằng chứng nguồn được phép. Mẫu hiện tại chưa chứng minh khả năng tăng số phòng phân biệt.
