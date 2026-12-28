# Nhóm 3 · Kiểm tra tài khoản, khám phá và bàn giao tìm kiếm

Ngày 27/12/2026, giờ Việt Nam. Nhánh `codex/m1a-coordination`, HEAD `793f24a` với thay đổi chưa commit. [Số liệu theo ca](group3-audit.json) · [Phạm vi đã xây](group3.md) · [Kế hoạch](../../docs/roadmap-v5/ke-hoach-phan-nhom.md).

## Kết quả

| Phạm vi | Lượt đầu | Lần quan sát gần nhất |
| --- | --- | --- |
| Backend offline | 1.716 qua ở bản trung gian | 1.733 qua, 3 bỏ qua, 14 live tách riêng |
| Bộ nhớ và FalkorDB | 22/22 | Đã bao gồm 3 ca bỏ qua bên trên |
| Backend live | 11/14 | 14/14 khi gộp từng ca sau kiểm tra lại |
| Web mặc định | 76 qua, 22 bỏ qua | 76/76 ca mặc định |
| Web còn lại | 9/12 | 12/12 sau khi sửa |
| Web nguồn thật | 9/9 | 9/9 |
| Web khách hỏi Gemini | 1/1 | 1/1 sau một lần 503 |

**Nghiệm thu có điều kiện.** Bộ backend live chạy trọn lượt thứ hai đạt 12/14. Lần đầu có một 429 khi đọc tài liệu thử, một lượt trả lời ngắn không bàn giao và một ca hỏi thông tin cần thêm quyết định ngoài giới hạn một yêu cầu. Lần chạy thứ hai phát hiện sai phạm vi tiền và thiếu điều kiện. Các lần kiểm tra riêng giữ nguyên trần gọi, bộ đề và tiêu chí đánh giá. Một lượt model đổi chữ hoa của trích dẫn quyền lưu, backend từ chối ghi mặc định vì không còn khớp nguyên văn. Một lần lặp ca khách hỏi AI trên DB mới trả 503 sau 7.000 ms. Khi thử lại, API trả đúng tin và chủ đề sau 2.822 ms. Ca đại diện nhiều điều kiện có lần hết hạn ở quyết định thứ hai khi chờ tiêu đề phản hồi 7.873 và 7.996 ms. Lượt đối chứng riêng sau đó qua trong 10,22 giây. Không mở rộng quyền lưu, thêm lượt gọi ngầm hoặc thay dữ liệu thật bằng tin mẫu để vượt kiểm thử.

Các lệnh build, kiểm tra tĩnh cuối, backend offline, FalkorDB và Playwright mặc định trả mã 0. Các lượt có ca trượt trả 1. Chạy lại độc lập trên DB mới hai ca chờ và ba ca phạm vi chi phí đều qua. Chi tiết từng lượt và kết quả cuối theo tên ca có trong JSON. Không cộng dồn các lượt trùng nhau.

Mỗi ca chỉ tính một lần trong số liệu lần gần nhất. Cột này gộp các lần chạy khác nhau, kể cả lần chạy riêng sau sửa. Kết quả đầu giữ cả những lần trượt. Bản ghi XML tạm dùng để đối chiếu tên ca. Báo cáo chỉ giữ dữ liệu tổng hợp, không lưu cookie, khóa, nội dung cấu hình hay bản ghi hội thoại.

## Lỗi tái hiện và cách xử lý

- **Phiên đã thu hồi.** Mô phỏng đăng xuất trong lúc chờ Gemini trả về chủ đề của tin đăng. Trước sửa, API vẫn trả 200 kèm tin vì chủ tác vụ chưa thay đổi. Sau sửa, xác thực lại phiên ngay trước khi trả dữ liệu và kiểm tra lại phiên bản cùng tin đã chọn. Kết quả 401, không có tin trong phản hồi. Hai khách đăng ký đồng thời cùng tên nhận 200 và 409. Hai yêu cầu dùng cùng mã khôi phục nhận 200 và 400. Phiên cũ hết hiệu lực.
- **Tin cũ.** Trên màn hình 320 và 1440 px, sau 409 vẫn có thể bấm tra cứu giá từ bản cũ. Web ghi nhận lượt tìm đã mất hiệu lực theo tài khoản và tác vụ, chặn hỏi tiếp và tra cứu trực tiếp. Lỗi 503 vẫn cho xem dữ kiện sẵn có. Kiểm tra cả quay lại, đổi thứ tự, cùng URL khác mã tin và tin thiếu ghim. Hai ca trượt trước sửa, cùng qua sau sửa.
- **Chờ Gemini.** Một lượt mở đầu mất 4.644 và 4.539 ms trong hai lần chờ tiêu đề phản hồi, không nhận HTTP thành công. Chia đôi thời gian còn lại khiến một phản hồi tốt ở giây thứ năm cũng bị hủy. Thay đổi cách phân bổ phần thời gian dư cho lần đầu. Vẫn giữ trần thời gian cha, số quyết định, số lần gọi và khả năng thử lại khi thực sự treo. Kiểm thử riêng phản hồi chậm, treo hoàn toàn, hết ngân sách, đã nhận tiêu đề và chậm phần thân.
- **Giá, loại chi phí và thời điểm tìm.** Ca tổng chi phí có hai HTTP 200 nhưng không khởi chạy. Ca ngân sách chung bị gắn tổng chi phí sau khi đã kiểm tra thời điểm tìm. Đổi cấu trúc kiểm tra giá sang một loại chi phí và một trích dẫn. Khi cùng có tranh chấp về thời điểm tìm và giá, kiểm tra hai phần trong một lần gọi, giữ kiểm tra số tiền và bằng chứng riêng. Đã bao phủ trường hợp thiếu phạm vi, khẳng định sai, trích dẫn ngoài câu và giữ nguyên hồ sơ mặc định.
- **Câu trả lời ngắn.** Bài kiểm thử ban đầu chỉ xác nhận có bàn giao và đúng số tiền. Khi kiểm tra cả hồ sơ, đã bắt được lỗi gán tiền thuê riêng cho câu chỉ nêu số. Giờ kiểm tra độc lập loại chi phí nếu đề xuất ghi cả hai khi đang chờ giá. Trích dẫn cũ không có trong tin hiện tại không được dùng làm quyền ghi. Một bản sửa trung gian đã gọi thêm model cho cả trích dẫn cũ, làm trượt 12 ca kế thừa. Đã sửa điều kiện kiểm tra theo nguồn bằng chứng. Khi model giữ nguyên trạng thái dù có câu trả lời đúng trường, chỉ tiếp tục yêu cầu có sẵn nếu xác minh được câu hỏi, yêu cầu gốc, điều kiện, phiên bản và biên nhận. Hoãn tìm vẫn dừng.
- **Tin có nhiều ý.** Quan sát một lần Gemini bỏ điều kiện nhận chìa khóa giữa câu về máy giặt và lệnh tìm. Thêm kiểm tra câu chưa được giải thích trước bàn giao. Một lần khác Gemini ghi cả lời xác nhận vào mục trả lời thông tin, buộc kiểm tra lại thời điểm và vượt giới hạn hai lần gọi của bài thử khi cần phân loại điều kiện. Đã gộp kiểm tra thời điểm và điều kiện trong trường hợp phù hợp. Chỉ dùng lại quyết định cho đúng chỉ số và nội dung của đề xuất trong cùng lượt. Nếu cần kiểm tra quyền lưu riêng, vẫn phải kiểm tra. Không biến điều kiện chưa rõ thành tiêu chí đơn giản.

## Dữ liệu thật và phục hồi

- Dừng đột ngột API và worker của stack thử ở trạng thái READING sau khi đã trừ ngân sách. Cả hai luồng đều hoàn thành với 1 tác vụ, 2 lần nhận việc, cùng snapshot, phiên bản, hạn chót và giới hạn. Bộ đếm chi phí không giảm. Một lần dùng Gemini tạo yêu cầu có ưu tiên loại nhà, sau tải lại vẫn đúng thứ tự. Có 5 tin cần xác minh, 0 tin đủ bằng chứng khớp.
- Luồng khách đăng ký giữ hồ sơ và lịch sử. Trình duyệt khác bị từ chối trước khi đăng nhập đúng tài khoản. Sau restart có 5 tin khớp theo tiêu chí đã lưu. Đối chiếu độc lập cả 5 trang Trọ Hà Nội với dữ liệu có cấu trúc về giá thuê tháng, khu vực Đống Đa và Hà Nội. Giá từ 3,3 đến 4,8 triệu đồng. Không xác nhận phòng còn trống, không liên hệ chủ nhà.
- Ba bài chi phí ở Tây Hồ kết thúc với `UNRESOLVED_REGION` và danh sách trống trong lượt chạy lại đầu tiên. Chúng xác nhận hồ sơ và quyết định bàn giao. Bằng chứng có tin thật đến từ các luồng khác. Ca tìm thử một phương án trả 2 tin khớp trong 11 tin đã đánh giá và giữ trần gốc 1 triệu.
- Bộ nhớ Graphiti trên FalkorDB thử nghiệm đã ghi, truy hồi ở hội thoại khác, xóa vật lý và vẫn giữ lịch sử chat. Kiểm tra Stop, tải lại, phục hồi bản sửa, hai phạm vi lưu và cách ly tài khoản.
- Đo trên stack live đầu tiên ở cổng 13131, Gemini 3.1 Flash Lite, một worker trình duyệt, có lúc chạy song song kiểm thử offline. 20 lượt chat, 34 lần gọi HTTP, 1 lượt hủy theo bài thử, 1 lượt lỗi và fallback. Trong 31 phản hồi HTTP 200, p50 là 1.161 ms và p95 là 2.567 ms theo phân vị rời rạc. Đây là độ trễ từng HTTP thành công. Chưa đo p95 đầu cuối hoặc xác nhận SLO.

## Cách kiểm tra

- Docker Desktop, PostgreSQL 17 riêng với tên DB `homematch_test`, migration 0006. Image backend thử nghiệm gắn source hiện tại chỉ đọc. Web build lại bằng `docker build -t hm-nine-web ./web`. Cổng 13131 và 13133 dành cho live, 13132 dành cho fixture. Trình đọc cục bộ kiểm tra SHA-256 trước khi khởi động trên 17827. Không đổi dịch vụ 3030.
- Static dùng `git diff --check`, trong backend chạy `uv run --no-sync ruff check app tests migrations`, `uv run --no-sync ruff format --check app tests migrations`, `uv pip check`, trong web chạy `npm run typecheck`. Có cảnh báo LF/CRLF trên Windows.
- Backend chạy `python -m pytest -p no:cacheprovider -q --tb=short -rs tests ../tests/agent_evals -m "not live"`. Chạy riêng `tests/test_memory.py -m "not live"` với HOMEMATCH_TEST_FALKORDB. Chạy `-m live` lần lượt cho test_budget_live, test_gemini_agent, test_mixed_holdout, test_single_write_audit, test_verified_live, test_memory. Giữ các cờ opt-in, giới hạn và checksum của bộ đề, gồm cost_scope với trần 5. Ca đọc và lập kế hoạch của test_verified_live dùng Gemini thật với tài liệu tổng hợp. Không tính chúng là kiểm tra nguồn thật.
- Web chạy `npx --no-install playwright test --reporter=list,junit --workers=1 --trace off` với HOMEMATCH_TEST_URL trỏ stack riêng. Các cờ riêng gồm LIVE_CHAT_RESEARCH, LIVE_PENDING_SEARCH, LIVE_COST_SCOPE, LIVE_HOME_AUDIT, LIVE_DISCOVERY. Dùng HOMEMATCH_AUDIT_FALKORDB cho xóa vật lý và HOMEMATCH_REPLAY_RUN, HOMEMATCH_REPLAY_THREAD, HOMEMATCH_REPLAY_ACCOUNT cho kết quả xếp hạng. Chạy riêng nhóm nguồn với ISOLATED_F02_STACK, LIVE_MAP_PROVIDERS, LIVE_RENTAL_SOURCES và LIVE_DECISIONS.
- Đây là kiểm thử chức năng và quyền trên hồ sơ tổng hợp, gồm các nhánh lỗi và xung đột đồng thời. Chưa thử với người thuê thật. Chưa có chính sách dọn hồ sơ khách hết hạn và hạn mức công cộng theo khách. Chưa triển khai.
