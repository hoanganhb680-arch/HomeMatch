# Nhóm 3 · Độ ổn định khi hỏi tin và chọn vùng

Ngày 27/12/2026, giờ Việt Nam. HomeMatch trên nhánh `codex/m1a-coordination`, HEAD `793f24a` cùng thay đổi chưa commit. [Số liệu theo ca](group3-reliability.json) · [Vòng trước](group3-audit.md).

## Kết quả đo

| Phạm vi | Kết quả |
| --- | --- |
| Backend offline | 1762 qua, 3 ca cần FalkorDB, 14 ca live tách riêng |
| Bộ nhớ kèm FalkorDB | 22/22 qua, bao gồm 3 ca trên |
| Backend live | 13/14 ở vòng đầu, 12/14 khi chạy lại toàn bộ, 14/14 khi lấy kết quả mới nhất từng ca |
| Web mặc định | 78 qua, 22 tách chạy riêng, cùng kết quả ở hai lượt |
| Web có điều kiện | 20/22 ở lần đầu từng ca, 22/22 ở lần mới nhất từng ca. Gồm 9/9 ca nguồn thật |
| Kiểm tra tĩnh | Ruff, định dạng, phụ thuộc Python, TypeScript, build web và kiểm tra diff đều qua |

**Vẫn còn timeout và biến động ở đầu ra Gemini.** Số cộng theo từng ca sử dụng nhiều lượt chạy, có cả lần trước và sau khi điều chỉnh hướng dẫn. Chưa có một lượt backend live qua trọn 14 ca trên cùng bản cuối. Sau lần chỉnh cuối đã chạy lại hai ca backend bị trượt, toàn bộ backend offline và các luồng web bàn giao bị ảnh hưởng. Web mặc định dùng fixture và đã chạy lại trước thay đổi cuối chỉ liên quan hướng dẫn Gemini.

## Thay đổi và kiểm chứng

- **Hỏi về đúng tin.** Trước khi sửa, 4/8 ca trượt ở nhánh chờ phản hồi, thu hồi phiên, 429 và phản hồi muộn. Giữ tổng 7 giây cho câu hỏi chỉ đọc. Tính cửa sổ chờ từ thời gian còn lại khi bắt đầu đợi tiêu đề HTTP. Khi nhận tiêu đề, bỏ giới hạn con để đọc nội dung trong hạn chung. Chỉ cho phép thêm một lần gửi lại cùng câu hỏi nếu chưa có tiêu đề và còn đủ thời gian. So lại phiên và tin gốc trước khi gửi lại và trả kết quả. Tôn trọng Retry-After và RetryInfo, dùng thời gian nghỉ mặc định của Gemini khi 429 thiếu chỉ dẫn. Hai ca mô phỏng đồng hồ còn kiểm tra hủy đúng lúc và không gửi lại khi đã đọc nội dung.
- **Hội thoại.** Ghi mốc nhận tiêu đề, loại phản hồi sau hạn kể cả khi adapter nuốt tín hiệu hủy. Dùng danh mục gọn sẵn có cho bước kiểm tra điều kiện ngoài danh mục. Hai ca mới ban đầu cho thấy kiểm tra thời điểm tìm nhận cả câu hỏi do trợ lý tự đề xuất. Tách chúng ra khỏi yêu cầu mới. Khi đã có yêu cầu chờ, giữ ngữ cảnh của câu hỏi cũ. Chỉ nhận bằng chứng sửa hồ sơ từ tin hiện tại. Giữ giới hạn lượt chat 10 giây, số lần gọi và kiểm tra thẩm quyền ở backend.
- **Địa giới.** Dùng hai phiên bản danh mục có sẵn. Ưu tiên cách viết có dấu để phân biệt Thanh Xuân với Thạnh Xuân. Khi thiếu dấu, giữ các khả năng trùng. Đối chiếu tên tỉnh, thành và chữ viết tắt với địa phương, hỗ trợ thứ tự đảo có dấu phẩy, tiền tố quận, khoảng trắng và dấu gạch. HN đứng riêng còn mơ hồ. Không dùng kết quả nguồn hay tên đường để tự chọn tỉnh.
- **Chọn tỉnh, thành.** Tây Hồ có tên trong cả Hà Nội và Đà Nẵng. Khi chưa rõ, API chỉ công bố các lựa chọn cho kết quả hoàn tất còn hiệu lực. Bấm vào một lựa chọn mở mẫu cho chính lượt tìm đó. Chỉ tìm lại khi người dùng gửi mẫu. Hai ca web mới xác nhận có thể chọn Đà Nẵng, không tự tạo việc và chặn dùng lại lượt tìm đã cũ. Kiểm thử live so sánh hồ sơ, phiên bản, số job, trần tiền thuê và số tin đọc sau khi chọn Hà Nội.

## Những lần không đạt

- Vòng web đầu, Gemini đã ghi đúng vùng và giá nhưng coi câu hỏi về loại nhà là điều kiện phải chờ. Lần kế tiếp, bộ kiểm thử tìm nút ở bên trong danh sách tin trong khi nhóm nút nằm cạnh danh sách. Đã sửa phạm vi bộ định vị, giữ kiểm tra cả hai lựa chọn và dữ liệu gửi đi.
- Vòng chạy chồng với backend live, một lượt hết thời gian xác minh sau phản hồi đầu 4.790 ms, một lượt khác hết hạn sau hai lần chờ tiêu đề. Một lần lặp sau đó cũng hết hạn ở cả hai lần chờ tiêu đề. Các lần trượt này không chứng minh nguyên nhân tại máy chủ Google hay do chạy đồng thời.
- Ca kiểm tra ghi một lần ban đầu có ba lần chờ tiêu đề 9.374–9.470 ms. Lần sau có câu trả lời ngắn bị gộp tiêu chí từ tin trước và phát sinh yêu cầu xác minh vượt hạn mức của bài thử. Cập nhật hướng dẫn xác định bằng chứng theo tin, giữ nguyên bộ dữ liệu và trần 5 lần gửi cho 5 lượt. Một lượt sau khi sửa qua cả 5 tình huống. Khi chạy lại toàn bộ, Gemini đưa lời xác nhận vào mục trả lời thông tin ở bước chờ, khiến bước kiểm tra bổ sung chạm trần.
- Bài web hai phạm vi từng nhận lỗi xác thực cấu trúc khi kiểm tra phạm vi, không ghi hồ sơ. Chạy lại qua, chưa chứng minh Gemini luôn tuân thủ cấu trúc.

- Trong lần chạy lại đầy đủ, ca F01-REP-B có trích dẫn phạm vi không trùng nguyên văn lời cho phép lưu lâu dài. Backend chỉ ghi điều kiện được xác thực cho đợt hiện tại và không giao việc tìm. Khi thử lại, Gemini còn viết hoa chữ đầu đoạn trích giữa câu và đề xuất hoãn dù người thuê muốn đợi câu trả lời rồi tìm. Làm rõ cách chép nguyên văn, phân biệt hai thời điểm tìm, giữ nguyên bộ kiểm tra bằng chứng. Hai bài trượt đã qua khi chạy riêng sau lần điều chỉnh này. Một lượt khác, trên hồ sơ đã có giá mặc định, nhận quyết định đầu trong 1.973 ms rồi hết hạn khi chờ bước kiểm tra tiếp theo (3.607 ms và 3.592 ms).

## Dữ liệu thật và phục hồi

- Đo trên stack web live với Gemini 3.1 Flash Lite, một worker Playwright, qua nhiều lần kiểm tra và nhiều phiên bản. Có lúc chạy đồng thời pytest. Ghi nhận 33 lượt chat gồm 28 hoàn tất, 3 lỗi và 2 chủ động hủy. Có 4 lượt dùng phản hồi dự phòng. Đã ghi 54 lần gọi HTTP gồm 3 lần thử lại. Với 45 lần HTTP 200, trung vị 1254 ms, p95 2411 ms theo hạng gần nhất. Đây là thời gian HTTP thành công, chưa phải độ trễ đầu cuối hay cam kết SLO.
- Hỏi Gemini từ tin thật bằng tài khoản khách qua hai lượt, 1.011 và 731 ms, mỗi lượt gửi một lần. Ở cả hai lần, kiểm tra lại tin trước khi trả dữ liệu. Không phát sinh thử lại tự nhiên trong hai lần đo.
- Riêng kịch bản hỏi tìm Tây Hồ sau khi sửa bộ định vị có 5/8 lần qua trọn luồng. Có ba lần chọn Hà Nội với trần tiền thuê 4 triệu, mỗi lần xét 8 tin, 2 tin khớp, không có xác nhận còn trống. Hai lượt sau khi thêm điều kiện nhà vệ sinh riêng đều không có tin khớp. Mỗi lượt có 7/8 tin thiếu thông tin về tiêu chí này. Đọc từ eno.vn và Trọ Hà Nội. Đã hết ngân sách đọc, không suy rộng ra toàn thị trường.

- Dừng cưỡng bức API và worker của stack thử giữa lúc READING sau khi đã tiêu ngân sách. Với yêu cầu ưu tiên phòng trước căn hộ, hai lần nhận việc trên cùng một job trả 4 tin khớp, giữ nguyên snapshot, hạn đọc, deadline, phiên bản và giới hạn. Luồng khách đăng ký cũng tiếp tục đúng một job, trả 5 tin khớp. Trình duyệt thứ hai nhận 403 trước khi đăng nhập đúng. Không đặt lại số lượt đã tiêu.
- Web dùng nguồn thật còn kiểm tra tuyến đường, tìm ngoài Hà Nội, đóng và mở lại tin, đánh giá lại sau đổi hồ sơ, hủy, khôi phục bản nháp và thử mức giá khác. Ca thử giá giữ nguyên mức gốc 1 triệu, mức thử 3,8 triệu có 2 tin khớp trên 11 tin đã xét.
- Graphiti dùng FalkorDB riêng. Kiểm tra ghi, nhớ ở hội thoại khác và xóa vật lý. Chưa thử với người thuê thật, chưa triển khai lên môi trường chính.

## Lệnh và môi trường

- Docker Desktop, PostgreSQL 17, DB thử `homematch_test`, web build từ mã hiện tại. Stack live cổng 13131, stack fixture cổng 13132. Bộ đọc cục bộ chạy riêng. Chỉ ghi thống kê thời gian, nguồn, số lượng và trạng thái đã chọn vào báo cáo.
- Trong backend dùng `uv run --no-sync ruff check app tests migrations`, `uv run --no-sync ruff format --check app tests migrations`, `uv pip check`. Trong web dùng `npm run typecheck`. Kiểm tra `git diff --check`.
- Docker backend gắn mã và tests chỉ đọc. Dùng `python -m pytest -p no:cacheprovider -q --tb=short -rs tests ../tests/agent_evals -m "not live"`. Riêng bộ nhớ dùng `HOMEMATCH_TEST_FALKORDB=1` và `tests/test_memory.py -m "not live"`.
- Live dùng cùng pytest với `-m live -s` trên test_budget_live, test_gemini_agent, test_mixed_holdout (tách mixed_scope hoặc mixed_informational, representation, residual_review), test_single_write_audit, test_verified_live và test_memory. Các cờ lần lượt gồm F01_LIVE_COST, LIVE_PENDING_ANSWER, LIVE_MIXED_HOLDOUT, LIVE_MIXED_FOLLOWUP, LIVE_REPRESENTATION_HOLDOUT, LIVE_RESIDUAL_REVIEW, LIVE_SINGLE_WRITE (cost_scope, trần 5, checksum bộ gốc của hợp đồng đó), F02_SYNTHETIC_LIVE, HOMEMATCH_TEST_FALKORDB và HOMEMATCH_TEST_GRAPHITI. Bộ verified dùng Gemini thật trên mẫu tổng hợp. Nguồn trọ thật được đọc qua các luồng web.
- Web dùng `npx --no-install playwright test --reporter=list,junit --trace off`. Ca có điều kiện dùng `--workers=1` và các cờ LIVE_CHAT_RESEARCH, LIVE_COST_SCOPE, LIVE_DISCOVERY, LIVE_HOME_AUDIT, HOMEMATCH_REPLAY_RUN/THREAD, ISOLATED_F02_STACK, LIVE_MAP_PROVIDERS, LIVE_RENTAL_SOURCES, LIVE_DECISIONS theo bộ tương ứng. Tách ca mặc định và đối chiếu tên 22 ca bỏ qua với kết quả chạy riêng.
