# HomeMatch · Ổn định luồng tìm trọ trước nhóm 3

26/12/2026 · Nhánh `codex/m1a-coordination` trên nền `793f24a`, gồm cả thay đổi chưa commit từ các vòng trước. [Đề xuất ban đầu](foundation-solutions.md) · [Kết quả đã lược dữ liệu](stabilization.json)

**Cập nhật mới nhất** · [Lượt kiểm tra bổ sung với Gemini](#kiểm-tra-lại-với-cấu-hình-gemini-mới) đã chạy 14 bài backend live, qua 8/14. Các mục trước phần bổ sung ghi nhận kết quả ở thời điểm hết hạn mức.

**Chưa chuyển nhóm 3.** Có bằng chứng trực tiếp một lần ghi giá giả định ở lượt quyết định thứ hai. Đã tái hiện và sửa ngoại tuyến. Hạn mức Gemini theo ngày đã hết trước khi xác minh lại bản sửa bằng model thật. Không dùng số ca qua ở các lượt khác nhau để công bố một lần nghiệm thu đạt.

## Quyền tìm sau câu trả lời giá

- [Bộ xác minh](../../backend/app/chat_model.py) nhận diện mâu thuẫn giữa đề xuất tiếp tục hỏi và câu trả lời giá cho đúng trường đang chờ. Kiểm tra câu hỏi đã hiện, hai phiên bản, quyền chưa bị ngắt, phạm vi hiện tại và bằng chứng số tiền trước khi yêu cầu quyết định độc lập. Model phải trích lại yêu cầu gốc và xác nhận các điều kiện đã đủ. Không lấy việc hồ sơ sẵn có giá làm quyền tự tìm.
- [Ngữ cảnh](../../backend/app/chat_middleware.py) chỉ lấy cặp tin gắn với yêu cầu và câu hỏi trong cùng hội thoại. Đã bỏ cắt ở ký tự 1.200 vì có thể bỏ mất điều kiện ở cuối. [Khi hoàn tất](../../backend/app/chat_completion.py), đối chiếu lại giá, phạm vi, biên nhận SUCCESS hoặc NO_CHANGE và cả hai phiên bản trước khi tiếp tục theo ID gốc. Ghi mã trường, trạng thái ngắt, lý do ẩn và kết quả chuyển trạng thái. Không ghi nội dung hoặc giá vào các chỉ số này.
- [Web](../../web/app/conversation-pane.tsx) cho phép ra lệnh tìm lại khi quyền đã ngắt. Giữ nguyên bản nháp. Các bước xác minh khác vẫn có thể ngăn giao việc nếu không đủ bằng chứng.
- Kiểm thử qua SDK giả lập ban đầu trượt 15/18. Ba ca yêu cầu dài từng trượt cả ba. Sau sửa, 13/13 ca kiểm tra yêu cầu dài, giá, phạm vi và phiên bản qua. Web tập trung qua 5/5 sau khi hai ca mới từng trượt.

## Ghi tiêu chí khi người thuê hoãn tìm

Trong lần B3, model trả về hai quyết định. Biên nhận chứa cả trường diện tích và trường giá, dù trong câu kiểm thử chỉ diện tích được chốt và giá là giả định. Không có job phát sinh. Lỗi trong mã là chỉ kiểm tra mệnh đề chưa xác minh khi bộ đếm quyết định bằng 1. Không suy diễn lý do nội bộ khiến model đưa ra câu trả lời đó. Mọi quyết định POSTPONE nay đi qua cùng chính sách kiểm tra, kể cả sau thử lại. Nếu ngân sách không đủ thì dừng ghi. Bốn ca mô phỏng đã tiêu một quyết định trượt trước sửa và qua sau sửa.

Kiểm tra rút gọn yêu cầu đủ chỉ số mệnh đề, đúng một ý đã chốt, một ý hoãn, các ý còn lại chỉ là giả định, bằng chứng nguyên câu, trường, giá trị và phạm vi khớp. Sai bất kỳ điều kiện nào thì kiểm tra đầy đủ trong ngân sách hiện có. Bảy ca kiểm tra rút gọn đã qua. Bộ kiểm tra thêm 12 ca qua với hai đường xử lý, ba thứ tự câu và hai trạng thái hồ sơ. Đây là mô phỏng SDK với biên nhận và trạng thái thật trên DB thử.

### Đối chứng Gemini trước sửa lượt thử lại

Cùng câu tiếng Việt, cùng `gemini-3.1-flash-lite`, hồ sơ mới, chạy A1, B1, B2, A2, A3, B3. A dùng kiểm tra đầy đủ. B thử kiểm tra rút gọn nếu có đề xuất phù hợp. Không thêm lượt để thay các lần hỏng. Đo tổng thời gian HTTP có phản hồi trong mỗi ca, gồm cả HTTP 429. Phân vị theo thứ hạng làm tròn lên. Đây không phải độ trễ đầu cuối.

| Nhánh | Đúng | Số request mỗi ca | Thời gian HTTP từng ca (ms) | p50 / p95 (ms) | Timeout |
| --- | --- | --- | --- | --- | --- |
| A | 2/3 | 1, 2, 2 | 236 (429), 3.223, 2.998 | 2.998 / 3.223 | 0/3 |
| B | 2/3 | 3, 3, 2 | 4.074, 6.734, 7.366 | 6.734 / 7.366 | 0/3 |

Hai lần B đầu gửi 2.362 byte ở bước rút gọn nhưng vẫn cần kiểm tra đầy đủ 20.860 byte. B3 bỏ qua bước xét lại, dẫn đến lỗi nêu trên. Một lần chẩn đoán riêng bị MODEL_DEADLINE, không ghi. Cỡ mẫu quá nhỏ để kết luận về hiệu năng. **Mặc định giữ kiểm tra đầy đủ**. Đặt `F01_NARROW_DEFERRED_REVIEW=1` trong tiến trình kiểm thử để đo B. Không đổi deadline, trần request hoặc tiêu chí đạt. Chưa có đối chứng live trên bộ đảo câu và hồ sơ mặc định sau sửa.

## Tìm nguồn và phục hồi

- [Tra cứu địa bàn](../../backend/app/publisher_locality.py) tại `POST /v1/localities/regions` dùng danh mục địa phương sẵn có, yêu cầu đăng nhập và không tạo job. [Màn tìm kiếm](../../web/app/hanoi-search.tsx) cho chọn tỉnh/thành khi tên trùng. Không gán tỉnh mặc định. [Lịch đọc](../../backend/app/research_scheduler.py) hạ ưu tiên khi bằng chứng HARD đã mâu thuẫn. Trên bộ đóng băng một lượt đọc, lịch thường chọn thẻ có thể bổ sung bằng chứng, tắt xếp lịch chọn thẻ xung đột. So sánh khác dùng hai tin cố định, ngắt sau lần đọc đầu rồi khởi tạo lại bộ lập lịch. Chỉ đọc mỗi tin một lần và thu được cùng báo cáo, danh sách và lý do dừng.
- Lần đầu kiểm tra hai phạm vi với trần 6,1 triệu có 108 thẻ, 20 tin được đánh giá nhưng cả 20 đều thiếu bằng chứng về giá và địa bàn. Không có tin hiển thị, ca trượt. Sau khi bổ sung bộ đếm cho nguồn không có quan sát, ca chạy lại qua 1/1. Dữ liệu thật thay đổi, chưa chứng minh tăng độ phủ. Không giảm yêu cầu bằng chứng để lấy tin.
- Thử gián đoạn thực trên stack riêng với hội thoại fixture, thao tác lưu qua biểu mẫu, nguồn thật và bộ đọc cục bộ. Khi đã dùng một lượt khám phá, ngắt cả API và worker. PostgreSQL giữ đúng một job được nhận hai lần, cùng ID và digest snapshot, hai phiên bản, deadline tổng, hạn đọc và hạn mức. Tổng chi 8 lượt khám phá, 20 lượt chi tiết, 3 lượt model của F02. Có 86 thẻ, 21 quan sát, 20 tin đánh giá, 3 loại, 14 ngoài danh sách và 3 tin khớp. Tất cả 20 tin được đánh giá thuộc Trọ Hà Nội. 38 thẻ eno.vn không tạo quan sát trong đợt này. Báo cáo một phần do BUDGET_EXHAUSTED. Không xác nhận được số phòng vật lý độc lập.
- Thử dừng rồi bật lại riêng PostgreSQL quan sát một lỗi tạm thời, API không khởi động lại, run COMPLETED, một biên nhận, bước CLOSED. Chưa chạy lại chuỗi Gemini cùng restart trên bản cuối.

## Kiểm kê 14 bài live backend

Kiểm kê bằng `uv run --no-sync pytest --collect-only -q tests ../tests/agent_evals -m live`, exit 0 với 14/1.638 ca trên bản cuối. Cấu hình ban đầu bị HTTP 429, bộ 10 bài trượt toàn bộ. Ở môi trường nghiệm thu riêng, chạy một lượt 10 bài rồi chia hai đợt để kiểm tra lại 5 và 4 bài. Dừng các lượt còn lại khi Gemini xác nhận hết hạn mức 500 yêu cầu/ngày cho model và dự án. Không tự chuyển model hoặc tăng ngân sách. Bảng giữ từng lần thất bại.

| Bộ | Lần đầu trên môi trường riêng | Kiểm tra lại hoặc ghi chú |
| --- | --- | --- |
| Đọc tin và lập kế hoạch tổng hợp | 2/2 | 1/2, planner UNAVAILABLE. Kiểm tra trạng thái reader trước khi đọc trích dẫn |
| Bàn giao phạm vi giá | 0/1 | 0/1, hai lần MODEL_DEADLINE, HTTP đầu 200, lần sau chưa có phản hồi |
| Hai phạm vi và hỏi thông tin tiếp | 1/2 | 2/2. Lần đầu yêu cầu thêm lượt ở ca giới hạn 1 |
| Biểu diễn tiêu chí | 0/2 | 1/2. Lần đầu tập chính chạm trần và tập dự phòng gặp 429. Tập dự phòng tiếp tục gặp 429 |
| Kiểm tra điều kiện phát lại | 1/2 | 0/2 do 429 |
| Ghi một lần | 0/1 | Lượt đầu lưu Đống Đa và RENT_ONLY. Bộ original chỉ chờ địa bàn. Sau đó gặp 429. Chưa chạy được hai hợp đồng cost_scope và housing trên Gemini lần này |
| Gemini agent | 3 bài, mỗi bài chạy 3 lần ở nhánh B | Giá 3/3, hoãn 3/3, câu hỗn hợp 2/3. Có thêm ba lượt đối chứng A cho câu hỗn hợp |
| Graphiti trực tiếp | Chưa chạy | Cần Gemini cho provider. Không gộp kết quả FalkorDB ngoại tuyến |

Tổng cộng đã gọi 13 trong 14 bài live backend trong phiên, nhiều bài có dữ liệu tổng hợp. Chưa nghiệm thu bản cuối. Các lần đo trước khi sửa lỗi thử lại không thay thế cho kiểm tra sau sửa.

## Lệnh và phạm vi

Chạy từ backend trong container Linux riêng, PostgreSQL thử, thư mục mã và bài kiểm thử gắn chỉ đọc. Các job F02 dùng stack tạm, không đổi cấu hình dịch vụ 3030. Chạy web từ thư mục web trên Windows.

- `python -m pytest -p no:cacheprovider -q --tb=short -rs tests ../tests/agent_evals -m "not live"` với `MODEL_MODE=fixture`, `F02_DECISION_SUPPORT=1` và `TEST_DATABASE_URL` riêng. Lần đầu 1.590 qua trong 344,70 giây. Lần kế tiếp 1.609 qua trong 411,12 giây. Cả hai exit 0, 3 bỏ qua, 14 không chọn. Kết quả cuối ghi bên dưới.
- `HOMEMATCH_TEST_FALKORDB=1 python -m pytest -p no:cacheprovider -q --tb=short tests/test_memory.py -m "not live"` với FalkorDB riêng. 22/22 cả hai lượt, lượt cuối 18,93 giây, exit 0, có cảnh báo Pydantic từ Graphiti. Chỉ 3 ca bổ sung so với bộ chính.
- `python -m pytest -p no:cacheprovider -m live -v --tb=short tests/test_verified_live.py tests/test_budget_live.py tests/test_mixed_holdout.py tests/test_single_write_audit.py` với cờ live riêng của từng bộ và SHA-256 nội dung UTF-8 xuống dòng LF. Trần original 5, mỗi lượt tối đa 1. Exit 1. Hai đợt kiểm tra lại dùng `-k "not representation and not residual"` trên ba file đầu và `-k "representation or residual"` trên test_mixed_holdout.py. Cả hai exit 1.
- `LIVE_PENDING_ANSWER=1 python -m pytest -p no:cacheprovider -q -s --tb=short tests/test_gemini_agent.py -m live` với bộ quan sát chỉ ghi trạng thái trong tiến trình kiểm thử. Ba lượt B exit 0, 0, 1. Lượt A giới hạn `-k defer_with_confirmed_area` và bỏ tham số deferred_patch ở ranh giới kiểm thử trước khi có cờ cấu hình. Các giá trị và nội dung tin nhắn không được đưa vào tệp kết quả.
- Build ảnh web thành công. `npm run typecheck` và `npx --no-install playwright test --trace off` exit 0. Hai lượt web qua 73, bỏ qua có điều kiện 21, mỗi lượt 2,4 phút. Kiểm thử có điều kiện dùng `HOMEMATCH_TEST_URL` trên stack riêng, bật các cờ tương ứng và dùng một worker cho nhóm đọc nguồn.
- Nhóm 10 ca Playwright đọc nguồn, bản đồ, thay đổi hồ sơ, hủy, khôi phục và thử phương án khác qua 10/10 trong 3,4 phút. `ISOLATED_F02_STACK=1` với `evidence-stack.spec.ts` trượt rồi qua 1/1 trong 31,6 giây. Nhóm 8 ca web có Gemini qua 3/8, sau đó model không khả dụng. Chưa chạy lại ca web Graphiti và ca phát lại lựa chọn xếp thứ tự vì không có run tương thích trên stack mới.
- `uv run --no-sync ruff check app tests migrations`, `uv run --no-sync ruff format --check app tests migrations`, `uv pip check` và `git diff --check` exit 0.

## Kết quả cuối

Backend chính exit 0, 1.621 qua, 3 bỏ qua, 14 không chọn trong 416,43 giây. Tính thêm ba ca FalkorDB chỉ chạy riêng, 1.624/1.624 ca ngoài nhóm live đã qua. Còn một cảnh báo Graphiti dùng cấu hình Pydantic cũ. Đây là kết quả tổng hợp hai môi trường. Cơ chế duyệt tự động từng từ chối cách khởi động bộ đọc cục bộ bằng Start-Process. Đã chạy trực tiếp bộ đọc đã kiểm tra trong terminal trên loopback và dừng sau thử nghiệm.

**Ưu tiên tiếp theo** là kiểm lại ca hoãn có giá giả định trên bản cuối bằng Gemini sau khi có hạn mức. Kiểm tra cả lượt quyết định thứ hai, số biên nhận, phiên bản mặc định và số job trước khi xét chuyển nhóm 3.

## Kiểm tra lại với cấu hình Gemini mới

Các số liệu trên là lịch sử trước khi có lại quyền gọi model. Trong lượt bổ sung, API local giữ nguyên image và cấu hình bộ đọc. Sau khi tạo lại riêng API bằng `docker compose -f compose.yaml -f compose.graphiti.yaml up -d --no-deps --no-build --pull never --wait --wait-timeout 60 api`, healthz trả 200. Dùng mã workspace hiện tại để chạy kiểm thử biệt lập. Không triển khai mã mới lên dịch vụ đang dùng.

- `LIVE_PENDING_ANSWER=1` với `tests/test_gemini_agent.py -m live`. Ca `-k defer_with_confirmed_area` qua 1/1, hai request HTTP 200, chỉ ghi diện tích, không tạo job. Ca `-k short_answer_from_seeded_pending_turn` qua 1/2. Hoãn tìm đúng, câu trả lời giá ngắn hoàn tất nhưng không giao tìm như mong đợi.
- Kiểm thêm ngoài 14 bài bằng bộ chạy tạm dựa trên `test_deferred_clause_order_and_inherited_price`. Dùng Gemini thật thay cho transport mô phỏng, giữ kiểm tra đầy đủ, ba thứ tự câu nhân hai trạng thái mặc định. Cấp `parent_usage` đã dùng một quyết định, một HTTP và phần thử lại để đi thẳng vào tình huống sau lượt đầu. Kiểm tra kết quả ghi, phiên bản và số job. Không có lượt ghi giá giả định hoặc tạo job trong sáu lượt. Chỉ 2/6 lưu được diện tích. Hai lần MODEL_DEADLINE và hai lần không có structured response hợp lệ ở bước final. Chưa đủ căn cứ để kết luận model ổn định sau sửa.
- `HOMEMATCH_TEST_GRAPHITI=1 python -m pytest -p no:cacheprovider -q -s --tb=short tests/test_memory.py -m live` trên FalkorDB cô lập qua 1/1, exit 0. Thử ghi, cách ly, truy hồi và xóa dữ liệu tổng hợp bằng Gemini, 3 lượt generate và 10 lượt embed. Cấu hình Graphiti trên dịch vụ chính được giữ nguyên.
- Bộ 10 bài chia ba tiến trình với cùng cờ và giới hạn như phần trên. Nhóm reader, planner, chi phí, hai phạm vi và câu hỏi thông tin qua 3/5, exit 1. Chi phí qua, một ca thiếu thay đổi mặc định và một ca cần thêm lượt khi trần là 1.
- `tests/test_single_write_audit.py -m live` với original trượt 0/1, exit 1, cả 5 lần HTTP 200. Đối chiếu ngoại tuyến chính dữ liệu đã nhận với hợp đồng cost_scope cho thấy bốn lượt đầu khớp giá trị hồ sơ và thay đổi đã ghi. Lượt cuối lưu máy giặt cho đợt hiện tại nhưng thiếu nhà vệ sinh riêng ở mặc định. Không đổi kỳ vọng để tính là đạt.
- Nhóm `tests/test_mixed_holdout.py -k "representation or residual" -m live` qua 2/4, exit 1. Một bộ chạm trần và một ca đối chiếu điều kiện hết thời gian chờ.
- **Tổng cộng 8/14 bài live backend qua** trên cùng mã, không cộng thêm 6 ca đảo câu. Chưa chạy lại web hay restart ở lượt đổi cấu hình. Ưu tiên xử lý mất thay đổi mặc định trong yêu cầu nhiều phạm vi và tiếp tục giữ nhóm 3 ở trạng thái chờ.
