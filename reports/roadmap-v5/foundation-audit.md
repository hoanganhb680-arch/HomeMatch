# HomeMatch · Kiểm tra hồi quy trước khi mở nhóm 3

26/12/2026 · UTC+7 · Nhánh `codex/m1a-coordination`, nền `793f24a` và các thay đổi chưa commit. Kiểm tra chức năng theo hướng bất lợi và kiểm tra các cơ chế bảo vệ trên dữ liệu tổng hợp. Phạm vi gồm runtime F01, F02, giao thức MCP và A2A, bộ nhớ, web hiện có và bộ kiểm tra bản mẫu V5. Không kiểm thử xâm nhập hệ thống bên thứ ba. Dịch vụ bên ngoài chỉ nhận cuộc gọi nghiệp vụ thông thường.

## Lỗi đã tái hiện

Hai đợt kiểm tra tập trung trên mã trước khi sửa có 9/19 và 4/4 ca trượt. Đây là số ca, một nguyên nhân có thể làm hỏng nhiều ca. Sau sửa từng đợt đạt 19/19 và 4/4. Khi mở rộng sang ngân sách chưa rõ loại chi phí và trạng thái cũ, có thêm hai lần tái hiện lỗi. Sau cùng, 8 trong 18 trường hợp trích dẫn lại loại chi phí từ lượt cũ bị trượt trước sửa. Tập trung kiểm tra lại 45 ca trên bản cuối, cả 45 qua. Các tập có phần trùng nhau, không cộng vào tổng số ca backend.

| Tình huống | Hành vi đã kiểm tra sau sửa | Bằng chứng |
| --- | --- | --- |
| Trả lời giá khi phạm vi tiền thuê hoặc tổng chi phí đã lưu cho đợt này | Gắn cả hai phiên bản với câu hỏi đã hiển thị. Việc trả lời giá độc lập với việc xác định loại chi phí. Khi hai quyết định đồng ý tiếp tục, chỉ lưu số tiền và dùng lại yêu cầu tìm ban đầu. | [Gemini qua SDK mô phỏng](../../backend/tests/test_gemini_agent.py) |
| Câu trả lời có dấu phẩy sát mệnh đề đổi ý | Chặn tự tiếp tục nếu câu trả lời còn mệnh đề khác. Dấu phẩy trong số thập phân vẫn hợp lệ. | [Hợp đồng tìm](../../backend/tests/test_search_contract.py) |
| Model vừa hoãn vừa đề xuất câu hỏi | Khi chưa có lượt chờ, bước kiểm chứng được phép xác nhận chờ bổ sung. Không cho phép nó khởi động tìm ngay. Nếu không xác minh được thì giữ hoãn. | [Quyết định và ngân sách](../../backend/app/chat_model.py) |
| Gửi lại qua form hoặc A2A khi quá hạn, hủy khi đã trễ | Chốt trạng thái trong giao dịch trước khi trả biên nhận hoặc báo không thể hủy. Không bỏ mất trạng thái cuối do rollback. | [Dịch vụ](../../backend/app/chat_research.py) |
| Giao lại yêu cầu tạo từ trước migration, đổi mã gốc hoặc sửa nội dung snapshot | Khóa thông điệp mới vào job cũ và kiểm tra dấu vân tay nội dung cả khi ID không đổi. | [Điều phối](../../backend/app/coordinator.py) và [ca kiểm tra](../../backend/tests/test_coordinator.py) |
| Đổi giữa môi trường thật và mẫu khi còn lượt chờ, hoặc thiếu client thật | Dừng trước khi gọi model hay công cụ ghi. Không đưa câu thử cho model thật hoặc dùng câu trả lời mẫu để sửa hồ sơ thật. | [Chat](../../backend/app/chat.py) |
| PostgreSQL mất kết nối tạm thời | Vòng quét thử lại bằng phiên mới. Chỉ ghi loại lỗi, giữ quyền nhận việc và thời hạn trong DB. | [Ca phục hồi](../../backend/tests/test_chat.py) |

## Rà soát giá trị viết cố định

- [fixture_agent.py](../../backend/app/fixture_agent.py) chứa câu mẫu và mức tiền cố định dùng để chạy ngoại tuyến. [Dashboard](../../web/app/dashboard.tsx) giới hạn bản xem trước vào chế độ fixture. Đã kiểm đường chọn chế độ khi phục hồi. Không xóa dữ liệu chuẩn của test.
- Danh mục trong [domain.py](../../backend/app/domain.py) có ví dụ tiếng Việt cho model. Không dùng tên quận, mức giá hoặc một câu nguyên văn của ca live để quyết định lưu hay tìm trong phần sửa. Phân tách mệnh đề là kiểm tra cú pháp bảo thủ, chưa chứng minh hiểu mọi cách diễn đạt.
- Giữ giới hạn số bước, ngân sách đọc nguồn, thời hạn và kiểm tra phiên bản. Giữ các bài thử với xác nhận thật trên trạng thái và receipt. Không đổi kết quả mong đợi để làm xanh bộ kiểm tra.
- Đồ thị cấu trúc cũ chưa phản ánh đầy đủ tệp mới. Đã kiểm tra trực tiếp mã và các lệnh gọi ở các đường sửa. Kết quả rà soát này không chứng minh mọi nhánh trong repository đều sạch lỗi.

## Bằng chứng tích hợp

- PostgreSQL 17 thử trên Docker. Dừng DB fixture trong khi API vẫn chạy, quan sát `chat_recovery_deferred`, bật lại DB, thêm lượt đã nhận đang ở F01. API giữ cùng thời điểm khởi động, tự xử lý thành COMPLETED và CLOSED, đúng một biên nhận.
- Playwright lặp hai vòng `pending-search.spec.ts --repeat-each=2` đạt 4/4. Mỗi lần trả lời giá có 2 tin khớp, mỗi lần hoãn có 0 job. Có một lần HTTP 503 và tự phục hồi trong giới hạn. Các ca này chạy trước thay đổi cuối về vòng quét và cách ly chế độ.
- Ở lượt kiểm tra phục hồi trước thay đổi cuối về loại chi phí, yêu cầu đầu ở Cầu Giấy không tạo job do bước xác minh không sẵn sàng. Kịch bản dừng trước khi ngắt API. Thử lại bằng yêu cầu mới trên cùng mã, sau khi đã trừ lượt đọc mới ngắt API và worker. [Biên nhận đã lược dữ liệu](foundation-restart.json) ghi 1 job, 2 lần nhận việc, phiên bản và deadline giữ nguyên, đổi nội dung với cùng khóa trả 409. Báo cáo một phần, 0 tin khớp. Không dùng thử nghiệm này để kết luận chất lượng tin.

## Lỗi tìm thấy khi lặp lại trên tài khoản đã có mặc định

Lượt web mở rộng đầu đạt 8/8. Khi lặp lại trên tài khoản thử đã lưu giá mặc định 4,1 triệu, ca trả lời 4 triệu trượt tại kiểm tra loại chi phí. Kiểm tra checkpoint của riêng hội thoại tổng hợp cho thấy Gemini trích đúng khoản tiền thuê khi hỏi, sau đó chép lại cụm từ của tin cũ trong câu trả lời. Mã cũ loại trích dẫn đó khi ghi nhưng đã coi nó là căn cứ trước bước đối chiếu với câu hỏi. Snapshot khi tìm vì thế thiếu `budget.cost_scope`.

Đã sửa bước ghép câu trả lời với đề xuất. Trích dẫn cũ không được tính như một quyết định mới và không thể che dữ liệu hợp lệ đã gắn với câu hỏi. Chỉ dùng căn cứ gắn với đúng phiên bản. Nếu chưa có căn cứ, hệ thống giữ giá trị chưa rõ. Kiểm thử chéo cả hai hướng chép sai loại chi phí, trả lời ngắn, hoãn, câu hỗn hợp, ngắt lượt, đổi trường, sửa form, câu hỏi bị ẩn và luồng lưu từ phiên bản cũ. Không thêm bảng ánh xạ theo câu văn của người thuê.

## Hợp đồng gửi Gemini

Trên bản sửa loại chi phí, hai lượt trả lời giá đều đạt nhưng một lượt mở đầu trước ca hoãn bị fallback. Kiểm tra checkpoint của lượt thử thấy `STOP_QUESTIONS` không có trích dẫn hoặc chỉ mục hợp lệ. Hợp đồng sinh trước đây cho phép gửi enum đứng riêng. Nay `directive` là một object tùy chọn chứa cả loại lệnh và bằng chứng theo [QuestionDirective](../../backend/app/elicitation.py). [Adapter](../../backend/app/gemini_wire.py) tiếp tục đọc checkpoint cũ, từ chối trộn hai dạng bằng chứng và giữ kiểm tra trích dẫn trên câu của người thuê. Bốn ca SDK trước sửa tái hiện hợp đồng cho phép lệnh thiếu bằng chứng. Sau sửa 5/5 ca đạt gồm kiểm tra chỉ mục ngoài phạm vi.

## Hai lỗi mới do giá mặc định

- Trong đợt mở rộng, 11/13 ca qua. Một ca thuật lại lời người khác trượt do MODEL_DEADLINE, không có bàn giao. Một ca ngân sách không nói rõ loại chi phí bị loại khoản giá đã trích đúng. Gemini đề nghị PERSISTENT nhưng không kèm bằng chứng đồng ý. Do vẫn có khu vực hợp lệ, backend đã giao tìm với mức thừa kế 4,1 triệu thay cho 4,5 triệu.
- Đã tách kiểm tra căn cứ của giá trị khỏi căn cứ của phạm vi đối với đề xuất SET có trích dẫn hiện tại nhưng thiếu bằng chứng cấp quyền. Chỉ nhận kết quả xác minh cho đợt hiện tại. Không tự hạ phạm vi của lệnh xóa hoặc nâng quyền lưu dài hạn. Kết quả thiếu hoặc cố nâng quyền làm dừng lượt trước khi ghi và bàn giao. Tái hiện 6 ca thất bại, sau sửa và thêm 3 ca chống nâng quyền đạt 17/17 tính cả các ca cũ. Chạy lại có điều kiện đầu tiên sau sửa qua 5, bỏ qua 2 do chưa đặt cờ LIVE_PENDING_SEARCH, trượt 1. Ca thuật lại lời và cả ba loại chi phí qua. Ca trượt làm lộ lỗi kế tiếp.
- Khi người thuê nói rõ 3,7 triệu cho đợt này, model trích nguyên câu nhưng đề xuất số 4,1 triệu bằng mặc định. Biên nhận xác nhận đã ghi sai số dù phạm vi đúng. Thêm 9 ca đồng thời kiểm tra giá trị thực, phiên bản, bản chụp và không bàn giao khi xác minh thất bại. Trước sửa cả 9 trượt, sau sửa 9/9 qua.
- [Đường kiểm tra](../../backend/app/chat_model.py) dùng lại [bộ đọc ký hiệu tiền](../../backend/app/rent_evidence.py) cho một số tiền tuyệt đối nhận dạng được trong trích dẫn. Nếu khác, cần một lần trích xuất độc lập cùng trường, phạm vi và số đã đối chiếu trước khi sửa số. Giữ bằng chứng, độ ràng buộc và giới hạn model ban đầu. Nếu không xác minh được hoặc hết hạn mức thì không ghi sai và không tìm tiếp. Không dùng phép đối chiếu này để suy ra ý định từ câu chữ, tính thay đổi tương đối hay chọn một đầu của khoảng giá. Số viết bằng chữ và câu có nhiều khoản chi vẫn cần đánh giá ngữ nghĩa.
- Các ca Tây Hồ kiểm tra giá, phiên bản và giao việc. Nguồn có lần trả UNRESOLVED_REGION và 0 tin do tên địa bàn chưa định danh duy nhất. Không mặc định mọi địa danh trùng tên thuộc Hà Nội. Đã kiểm riêng bản đồ thật có tuyến đường và danh sách có tin.

### Khi cần kiểm tra cả giá và phạm vi

Lần đầu dùng đối chiếu số độc lập đạt 7/8 ca web. Một lượt có hai phạm vi đã dùng hết 3 quyết định sau khi câu trả lời đầu bị cắt và model tiếp tục sao chép số mặc định. Biên nhận rỗng, không gọi công cụ ghi. Đã gộp kiểm tra phạm vi và trích lại số thành cùng một lời gọi có hai phần kết quả. Vẫn xác minh từng phần độc lập trong backend, không cấp thêm ngân sách. Kiểm thử với transport SDK kiểm soát đầu ra đã tái hiện 9/18 ca trượt và đạt 18/18 sau sửa bằng `uv run --no-sync pytest -q tests/test_gemini_agent.py -k quoted_budget_cannot_copy`. Vòng web sau cùng Exit 0, 8/8 trong 1,7 phút, có 1 tin khớp ở lượt trả lời giá và không tạo job khi hoãn. Lượt hai phạm vi thật này đề xuất đúng 3,7 triệu ngay từ đầu, không phải bằng chứng model đã tái tạo và tự sửa lỗi số ở lần đó. Đường gộp hai kiểm tra có bằng chứng bắt buộc từ test SDK.

## Bộ nhớ và mở lại kết quả

- Vòng Graphiti trực tiếp với FalkorDB và Gemini đạt 1/1 trong 7,83 giây, gồm cách ly chủ sở hữu, tìm lại và xóa. Trong lần thử bằng trình duyệt đầu tiên, lệnh Docker đọc đồ thị hết giờ. Lần thứ hai bước hỏi lại nhận bộ nhớ rỗng. Có dữ liệu giống hệt từ lần trước và test chỉ chờ chuỗi văn bản. Truy vấn sau khi hàng đợi xử lý xong đã có thông tin đúng. Không kết luận nguyên nhân duy nhất là tranh chấp thời gian. [Test](../../web/tests/live-audit.spec.ts) nay phải thấy cả tên episode bằng ID tin nhắn của hội thoại đang thử và nội dung đúng trước khi hỏi ở hội thoại khác. Web Graphiti qua 1/1 sau sửa trong 34,3 giây, gồm nhớ lại ở hội thoại khác và kiểm tra xóa vật lý.
- Tạo hội thoại Gemini với thứ tự phòng trọ rồi căn hộ tại Đống Đa, Hà Nội trên tài khoản thử. Job trả 5 tin. Dùng kết quả thật cho bài mở lại có HOMEMATCH_REPLAY_THREAD, HOMEMATCH_REPLAY_RUN và HOMEMATCH_REPLAY_ACCOUNT. Kiểm thứ tự trong biên nhận, liên kết với snapshot, thẻ tin và lịch sử sau tải lại đạt 1/1.

## Đối chiếu sau lần thay đổi cuối

Gửi yêu cầu Gemini cho Đống Đa, Hà Nội. Khi PostgreSQL đã ghi READING cùng 1 lượt đọc danh mục, chạy `docker restart -t 0 hm-g2-live-api-1 hm-g2-live-worker-1` trên stack dùng một lần. Dùng Playwright đối chiếu phiên bản và biên nhận, đọc lại trạng thái qua API và PostgreSQL. Exit 0, một tác vụ nhận hai lần, ghi nhận một lần gián đoạn. ID và dấu vân tay snapshot, các mốc hạn, hạn mức và phiên bản đều giữ nguyên. Đối chiếu 20 tin, có 3 tin trong báo cáo, 0 tin khớp, BUDGET_EXHAUSTED. Xem `final_api_and_worker` trong [bằng chứng](foundation-restart.json). Không coi trạng thái COMPLETED là đã tìm đủ tin.

## Gemini trực tiếp còn trượt

Mỗi đợt có một ca hoãn với diện tích đã chốt và giá giả định, một ca trả lời giá ngắn và một ca hoãn sau câu hỏi. Hai ca sau dùng lượt mở đầu tổng hợp theo fixture của chính test rồi gọi Gemini thật cho câu trả lời. Các đợt chẩn đoán chỉ ghi lại trạng thái và số đếm sau khi chạy hàm hoàn tất gốc, không thay đầu ra.

| Ca trên bản cuối | Đợt 1 | Đợt 2 | Đợt 3 | Đợt 4 |
| --- | --- | --- | --- | --- |
| Chốt diện tích, hỏi giả định rồi hoãn | Qua | MODEL_DEADLINE | MODEL_DEADLINE | MODEL_DEADLINE |
| Trả lời ngắn khi chờ giá | Trượt | Qua | Qua | Ghi giá nhưng vẫn chờ |
| Hoãn sau câu hỏi | Qua | Qua | Qua | Qua |

Đợt 1 dùng `--tb=no`, xác nhận ca giá trượt dù lượt hoàn tất, chưa đủ dữ liệu xác định assertion nào. Đợt 2–4 dùng `--tb=short`. Ba lần hết hạn đều có quyết định đầu POSTPONE với bằng chứng. Lần gọi đầu trả HTTP 200 trong 3.725, 4.538 và 1.930 ms. Không có mã trả về cho lần thứ hai trước khi hết hạn. Không có ghi hay giao tìm. Ở ca giá trượt đợt cuối, bước đầu là WAIT_FOR_CLARIFICATION với 1 đề xuất hỏi, đã ghi 1 biên nhận, chưa giao tìm và không hiện thêm câu hỏi. Cần đánh giá riêng đường này để tránh bị kẹt trong trạng thái chờ. Chưa có căn cứ để bỏ bước kiểm tra câu hỗn hợp hoặc tự cấp quyền tìm khi model chưa xác minh việc tiếp tục. Kết quả 7/12 là số lượt quan sát, không phải tỷ lệ thành công tổng quát.

## Chạy lại

Dùng Python và Node với dependency theo lockfile, PostgreSQL 17 riêng, Docker Compose thử ở 13131 (Gemini) và 13132 (fixture). Mỗi lượt đặt `HOMEMATCH_TEST_URL` tương ứng, tắt trace trình duyệt và dùng thư mục tạm riêng. Không chạy trên dữ liệu sử dụng hằng ngày. Trong lần kiểm tra cuối, đối chiếu hash sáu module backend cùng bốn file test trên hai API và container chạy pytest. Thư mục làm việc có thay đổi chưa commit từ các phiên trước.

| Phạm vi | Lệnh và điều kiện | Kết quả |
| --- | --- | --- |
| Kiểm tra tĩnh | Từ backend chạy `uv run --no-sync ruff check app tests migrations`, `uv run --no-sync ruff format --check app tests migrations` và `uv pip check`. Web chạy `npm run typecheck` | Exit 0, 130 file và 103 gói |
| 45 ca trọng tâm | `uv run --no-sync pytest -q tests/test_gemini_agent.py tests/test_search_contract.py -k "pending_cost_with_inherited_amount or pending_amount_review or pending_amount_corroboration"` | Exit 0, 45 qua |
| Backend và agent eval | Trong image backend chạy `python -m pytest -p no:cacheprovider -o faulthandler_timeout=55 -q --tb=short -rs tests ../tests/agent_evals -m "not live"` với TEST_DATABASE_URL trỏ DB tạm | Exit 0, 1.565 qua trong 376,06 giây, 3 ca FalkorDB chạy riêng, 14 ca live tách riêng, 1 cảnh báo |
| Bộ nhớ | `HOMEMATCH_TEST_FALKORDB=1 GRAPHITI_HOST=127.0.0.1 python -m pytest -p no:cacheprovider -q --tb=short tests/test_memory.py -m "not live"` | Exit 0, 22 qua, 1 live tách riêng |
| Bản mẫu V5 | `backend/.venv/Scripts/python.exe -m pytest -q prototype/checks -o asyncio_default_fixture_loop_scope=function` và `node prototype/checks/restart.cjs` | Exit 0, 55 qua. Khôi phục phòng đúng ngữ cảnh trình duyệt |
| Web fixture | `npx --no-install playwright test --trace off` | Exit 0, 71 qua trong 2,4 phút, 21 ca cần cấu hình riêng |
| Web mở rộng | Chọn 8 ca với LIVE_HOME_AUDIT, LIVE_RENTAL_SOURCES, LIVE_DECISIONS và LIVE_PENDING_SEARCH bật. Kiểm tra hồ sơ, đổi tài khoản, dừng, giá, hoãn, hủy, nguồn, bản đồ và thử phương án | Trước bản sửa cuối đạt 8/8 rồi 7/8. Lần thứ hai chỉ trượt loại chi phí |
| Web lặp sau sửa | `LIVE_PENDING_SEARCH=1 npx --no-install playwright test --trace off pending-search.spec.ts --repeat-each=2` | Exit 0, 4/4 trong 1,5 phút trước hai sửa về mặc định, một lượt có 2 tin khớp, một lượt có 0 tin khớp và 5 liên kết cần kiểm tra |
| Web bổ sung | LIVE_CHAT_RESEARCH, LIVE_COST_SCOPE, LIVE_HOME_AUDIT, LIVE_MAP_PROVIDERS, LIVE_RENTAL_SOURCES, dùng chat-research, cost-scope-live, journey-live, listing-evidence-live và ca hai phạm vi của live-audit | Trước hai sửa cuối, 11 qua và 2 trượt như đã ghi. Tách riêng evidence-stack với ISOLATED_F02_STACK=1 trên fixture, 1/1 qua |
| Web sau sửa số tiền | LIVE_CHAT_RESEARCH, LIVE_COST_SCOPE, LIVE_HOME_AUDIT và LIVE_PENDING_SEARCH. Chọn 2 ca hội thoại, 3 ca chi phí, 1 ca hai phạm vi và 2 ca chờ | Exit 0, 8/8 trong 1,7 phút, có 1 tin khớp ở lượt trả lời giá và không tạo job khi hoãn |
| Graphiti | HOMEMATCH_TEST_GRAPHITI=1, pytest tests/test_memory.py -m live. Web ở 13133 với LIVE_HOME_AUDIT=1 và HOMEMATCH_AUDIT_FALKORDB trên stack tạm, chạy live-audit.spec.ts -g "Graphiti ingestion" | Backend exit 0. Web Graphiti qua 1/1 sau sửa trong 34,3 giây, gồm nhớ lại ở hội thoại khác và kiểm tra xóa vật lý |
| Gemini backend | `LIVE_PENDING_ANSWER=1 python -m pytest -p no:cacheprovider -q tests/test_gemini_agent.py -m live` trên API thử | 4 đợt trên bản cuối đạt 2/3, 2/3, 2/3 và 1/3, cả bốn exit 1 |

Các ca web có cờ được chạy trên các dịch vụ và thời điểm riêng, một số trước thay đổi cuối. Đã chạy riêng đủ 21 ca bị bỏ qua trong bộ web fixture qua nhiều đợt. Trong đó 8 ca web sau sửa giá, 4 ca hủy, tìm và thử phương án, 2 ca hồ sơ và dừng chat, 3 ca bằng chứng tin, 1 ca hành trình, 1 ca hai tài khoản trên fixture với nguồn thật, 1 ca mở lại danh sách và 1 ca bộ nhớ. Mỗi ca đã có ít nhất một lượt qua. Trong 14 ca backend live đã chạy trực tiếp 3 ca test_gemini_agent và 1 ca test_memory. Không tính các đợt đánh giá model quy mô lớn chưa chạy vào số qua.

Các lượt backend đang chạy trên mã cũ được dừng khi thay đổi phiên bản, exit 137, không tính vào kết quả. Các lần chạy trên cùng phiên bản hoặc trên các phiên bản khác nhau được ghi tách biệt. Không cộng các lần chạy lại vào tổng. Bộ live Gemini trực tiếp trong quá trình sửa từng có 1/3, rồi 1/3, sau đó 3/3. Trước sửa hợp đồng lệnh hỏi cũng có một lượt đạt 3/3. Một lần ghi nhận MODEL_DEADLINE và một lần thiếu yêu cầu bàn giao sau khi trả lời ngắn. Không ép model luôn giao tìm. Còn phụ thuộc thời gian phản hồi, tính nhất quán của model và độ phủ nguồn. Cảnh báo Pydantic từ Graphiti vẫn còn.

