# Nhóm 2 · Điều phối và phục hồi M1a

26/12/2026 · Nhánh `codex/m1a-coordination`, cây làm việc từ `793f24a`. Kiểm tra cục bộ bằng tài khoản thử. Dùng Compose tách biệt trên 13131 và 13132, PostgreSQL 17 và FalkorDB tạm. Không nâng cấp dữ liệu ở cổng 3030.

## Điều phối

- [HomeMatchCoordinator](../../backend/app/coordinator.py) kiểm tra thứ tự bước, quyền, hai phiên bản, nội dung bản chụp và hạn mức. F01 dùng hai công cụ MCP. Chat, form, thử phương án và làm mới cùng nhận việc qua `ResearchA2A.accept`. Mỗi yêu cầu mới có khóa riêng. Thử phương án gắn với mã báo cáo và chỉ mục do máy chủ cung cấp.
- Mã gốc của lượt tìm được giữ qua câu hỏi bổ sung. Mã của câu trả lời và mã giao A2A cùng trỏ tới công việc đã nhận. A2A có thể đổi `messageId` nếu giữ `operation_id` và bản chụp được phép. Client không cung cấp khóa gốc và đổi cả mã thông điệp sẽ tạo lệnh mới. Một mã dùng cho nội dung hoặc đợt tìm khác bị từ chối.
- [Migration 0005](../../backend/migrations/versions/0005_research_execution.py) thêm nhật ký cho lượt chat và việc tìm, cùng bảng liên kết. Với dữ liệu cũ, chỉ liên kết mã khách khi xác định duy nhất được job cùng chủ thể và khóa chưa bị chiếm. Đã thử nâng từ 0003 qua 0004 trên SQLite, chạy migration tới head trên PostgreSQL thử.
- Chỉ nhận quyền thực thi F01 sau khi có chỗ chạy. Công việc chưa gửi được nhặt lại. Lượt đã gọi model không tự phát lại khi không rõ kết quả. Khi quá hạn, hệ thống đối chiếu biên nhận ghi rồi đóng lượt. Worker phải giữ lease để công bố. Ngân sách được trừ trước I/O. Kết quả trễ, lặp, sai phiên bản hoặc sai lease không thể ghi đè kết quả đã chốt.
- [Web](../../web/app/hanoi-search.tsx) tra mã yêu cầu theo tài khoản và đợt tìm khi mất phản hồi. [Playwright](../../web/tests/research-boundaries.spec.ts) cắt phản hồi sau commit và kiểm tra chỉ gửi một POST. [Kiểm thử A2A](../../backend/tests/test_review_a2a.py) cắt kết nối thật trước header và gửi lại.
- [Các ca điều phối](../../backend/tests/test_coordinator.py) kiểm cả hai thứ tự chat và form, hủy trước khi chat gửi lại, sai chủ sở hữu, đổi nội dung, hàng đợi đầy, chu trình không hợp lệ, lease cũ và đọc nguồn dùng chung. Khi một nhánh hủy, nhánh còn lại vẫn nhận kết quả. Nhánh cuối rời thì dừng HTTP.
- Với Gemini, chỉ cho sửa một lần ở quyết định đầu khi bị cắt trước mọi tool hoặc khi sai tham chiếu lượt nói. Dùng thời hạn ban đầu và tính cả lượt bị từ chối. Không suy ra ý định tìm từ một câu trả lời sai cấu trúc. [Ca mô phỏng SDK](../../backend/tests/test_gemini_agent.py) kiểm hai lần gọi, token, không ghi hay tìm ngoài ý muốn và fallback khi lỗi lặp.

## Kết quả live

[Đối chiếu PostgreSQL trước và sau restart](group2-live.json). Gửi chat qua SSE, đợi `READING` và đã trừ một lượt đọc, chạy `docker restart -t 0 hm-g2-live-api-1 hm-g2-live-worker-1`. Sau đó gửi lại cùng mã qua chat và form, tra `GET /v1/research/jobs/by-request/{request_id}?search_id=…` và đổi khu vực để thử xung đột. Kiểm tra cùng run, cùng biên nhận, không gọi thêm Gemini, một job, hai lần nhận việc, giữ bản chụp, phiên bản, thời hạn, chi phí và trả 409 khi đổi nội dung. Không suy rộng sang restart cả máy hoặc mất ổ đĩa.

- Lượt đầu Qwen chưa chạy. Lượt hai hết thời gian sau khi đọc nguồn. Lượt ba ở Đống Đa và lượt bốn ở Cầu Giấy đọc qua Qwen, mỗi lượt có 5 tin cần kiểm chứng thêm. Cả bốn đều 0 tin đủ bằng chứng khớp. Hoàn tất tác vụ vẫn có thể đi kèm báo cáo một phần.
- Playwright với nguồn thật đạt 4/4 trong 1,5 phút. Đã hủy, đổi lịch sử, phục hồi nháp, mở lại sau tải trang, kiểm nguồn, bản đồ và thử phương án một lần. Ca thử có trần gốc 1 triệu, phương án 3,8 triệu có 1 tin khớp, không sửa trần gốc. Không xác nhận phòng còn trống.
- Gemini thật đã có lượt trả lời giá 4 triệu nhận 2 tin khớp từ luồng Đống Đa. Khi lặp ca chờ giá và hoãn, đã gặp MAX_TOKENS, sai tham chiếu, đề xuất hồ sơ không hợp lệ, quá hạn và model phân loại sai ý định chờ. Không hạ kiểm tra bằng chứng hoặc tăng deadline để lấy kết quả xanh.

- Trên mã cuối, hai lượt chạy đầu của `pending-search.spec.ts` trượt cả hai ca. Các dấu hiệu lần lượt gồm thiếu bằng chứng tiếp tục, phân loại nhầm thành hoãn, `preference_patch.value_error` và `MODEL_DEADLINE`. Lần thứ ba trên cùng mã đạt 2/2 trong 41,2 giây. Cả bốn tin nhắn đều dùng một HTTP request, không fallback. Sau khi trả lời giá có một job và hai tin `MATCHES_LISTING`. Khi hoãn có 0 job. Lần đạt này không chứng minh độ ổn định. Hai nhánh sửa lỗi phản hồi được kiểm chứng bằng mô phỏng SDK, không ép được nhà cung cấp trả cùng lỗi theo yêu cầu.

## Kiểm tra và cách chạy lại

Chạy riêng môi trường fixture và live. Đặt `TEST_DATABASE_URL` tới PostgreSQL thử tên `homematch_test`. Không dùng DB chứa dữ liệu thật. Live cần Gemini và reader từ cấu hình local. Các stack thử có `F02_DECISION_SUPPORT=1`, `MEMORY_PROVIDER=none`. Bộ nhớ được kiểm tra riêng. Lệnh pytest chạy trong image backend, mount `tests/agent_evals`, `reports`, `tools` chỉ đọc. Với lần cuối, đối chiếu hash hai file adapter và test gắn từ thư mục làm việc.

| Phạm vi | Lệnh | Kết quả |
| --- | --- | --- |
| Backend và agent eval | `python -m pytest -p no:cacheprovider -o faulthandler_timeout=55 -q --tb=short -rs tests ../tests/agent_evals -m "not live"` | Exit 0, 1.495 ca qua trong 300,40 giây, 3 ca FalkorDB chạy riêng, 14 ca live tách riêng, 1 cảnh báo Graphiti |
| FalkorDB | `HOMEMATCH_TEST_FALKORDB=1 GRAPHITI_HOST=127.0.0.1 python -m pytest -p no:cacheprovider -q --tb=short tests/test_memory.py -m "not live"` | Exit 0, 22 qua, 1 live tách riêng |
| Kiểm tra tĩnh từ backend | `uv run --no-sync ruff check app tests migrations`, `uv run --no-sync ruff format --check app tests migrations`, `uv pip check` | Exit 0, 130 file và 103 gói |
| Web từ web/ | `npm run typecheck`, `npx --no-install playwright test --trace off` | Exit 0, 71 qua, 21 bỏ qua theo cấu hình, 2,4 phút |
| Gemini trên web | `LIVE_PENDING_SEARCH=1 npx --no-install playwright test --trace off pending-search.spec.ts` | Exit 1 rồi 0, chi tiết phía trên |
| Nguồn thật | `LIVE_RENTAL_SOURCES=1 LIVE_DECISIONS=1 npx --no-install playwright test --trace off research-adversarial.spec.ts research.spec.ts tradeoff-live.spec.ts -g "cancel, switch\|cancel a source\|reads attributed\|real evidence supports"` | Exit 0, 4 qua |

Dùng `HOMEMATCH_TEST_URL` tương ứng và thư mục output tạm cho từng lệnh web. Web được build bằng `docker compose up --build -d --wait` trên từng project thử. Backend ban đầu có ba lỗi do kiểm thử mô phỏng job thiếu trường execution. Đã cập nhật fixture và kiểm tra số lần trừ ngân sách. Hai lần đang chạy trên mã cũ được dừng để đổi phiên bản. Sau sửa MAX_TOKENS, 1.493 ca backend qua. Lượt cuối bổ sung hai ca sửa tham chiếu. Cảnh báo Pydantic từ Graphiti vẫn còn.

Đo `test_concurrent_wire_replay_and_cancel` với PostgreSQL, 10 lần gửi lại qua 5 luồng, 5 client chờ và 5 lệnh đọc hoặc hủy. Mốc so sánh là 91 câu SQL, 25 câu có FOR UPDATE. Lượt sau thay đổi trên máy phát triển có 88 câu SQL, 15 câu có FOR UPDATE, p95 câu có khóa 24,15 ms và p95 gửi lại 91 ms. Một lượt khác bằng Docker có 96 câu SQL, 15 câu có khóa. Thời gian câu SQL gồm cả thực thi và chờ. Mẫu nhỏ, không kết luận cải thiện độ trễ.

Giao thức giới hạn ở các phương thức A2A đã công bố. Không chạy toàn bộ 14 test gắn nhãn live của backend hoặc mọi cấu hình của 21 ca web bị bỏ qua. Chưa thử mất ổ đĩa, hai worker thật chạy chồng lease hoặc toàn bộ bộ kiểm tra tương thích A2A.
