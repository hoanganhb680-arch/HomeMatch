# F02 HomeMatch · Kiểm thử đối kháng và phương án cải tổ harness

Ngày 24/12/2026. Đánh giá bản đang phát triển trên worktree `codex/architecture-verification`. Mục tiêu là tìm lỗi bằng phản ví dụ trước khi chọn kiến trúc. Đây là hồ sơ nghiên cứu, ứng dụng và cấu hình chưa đổi.

## Kết luận

Giữ baseline làm đối chứng và không mở rộng triển khai nhánh thử. Baseline cũng có lỗi giá cũ, cần ưu tiên sửa trên đường dùng chung. Mất căn đúng và xác nhận sai có thể cùng xảy ra. Tăng số lần gọi model không giải quyết được việc đưa cho model sai đối tượng hoặc chỉ cho nó xác minh sau khi ngừng tìm. Không coi số URL, số lần gọi tool hay số test qua là chất lượng tìm phòng.

## Thiết kế thử và giới hạn

- Chạy 518 kiểm thử sẵn có liên quan research, evidence, lịch đọc, A2A, bỏ nhóm live. Đều qua. Các phản ví dụ bên dưới là phép đo bổ sung. Mã thoát thành công của phép đo nghĩa là đã ghi nhận hành vi.
- [Đầu vào 16 tin](reader.py) được định nghĩa trước chạy. Qwen3.5-4B Q4_K_M qua llama.cpp, Vulkan1, context 4096, temperature 0, reasoning off. Tin tổng hợp, mỗi tin chạy reader một lần rồi đối chiếu riêng tiền phòng và tổng phần chi phí cố định mỗi tháng cho hai người với trần 4 triệu. Hai phép đối chiếu cùng tin có tương quan. X nghĩa là không đủ căn cứ xác nhận đạt. Bài test không xác nhận tình trạng phòng thật.
- [Kết quả Qwen](qwen.jsonl) có 36 lượt model, 16.003 token được ghi nhận, mọi sự kiện trả OK. Trong 32 phép đối chiếu có 10 kỳ vọng đạt đều bị bỏ ở UNKNOWN, một trường hợp tổng phí phải vượt trần cũng ra UNKNOWN, năm trường hợp cần giữ UNKNOWN đúng. Trong 16 phép gắn nhãn X, có hai PASS sai, bốn DIFFERS, mười UNKNOWN. Đây là tập chủ động chọn ca khó, không suy rộng ra thị trường.
- [Kiểm thử job](job_probe.py) dùng API thật trong TestClient, SQLite tạm, lease, scheduler, card, detail, reader và đọc lại API. Cô lập một nguồn eno bằng HTTP tổng hợp. Giá thẻ 3,5 triệu, trần 4 triệu. Cùng request trả cùng job, worker không xử lý lần hai, tài khoản khác bị từ chối. Không chạy giao diện, PostgreSQL, duyệt mạng lấy tin mới hoặc Gemini. Dữ liệu cũ từ thị trường chỉ dùng phân tích lịch sử.
- [Phép thử ở ranh giới module](redteam.py) dùng adapter thật với tin và HTTP tổng hợp, có ca chủ động tiêm kết quả model sai. [Kết quả](observed.json) tách khỏi đánh giá năng lực Qwen.

### Quan sát từ API sau khi chạy worker

| Cùng ca đầu vào | Baseline | Evidence | Normalized |
|---|---|---|---|
| Căn rẻ đã có khách. Căn trống giá 5 triệu | Cần xác minh, vẫn có thẻ giá thấp | Báo khớp sai | Báo khớp sai |
| Tiêu đề chỉ cho sinh viên giá thấp. Khách ngoài trả 4,8 triệu | Không hiển thị | Báo khớp sai | Báo khớp sai |
| Giá nguyên phòng cố định, không phí khác | Cần xác minh | Cần xác minh | Cần xác minh |
| Chi tiết đổi từ 3,5 lên 8,2 triệu | Giữ giá cũ, chưa xác minh | Giữ giá cũ, chưa xác minh | Giữ giá cũ, chưa xác minh |

[12 kết quả API và số lần gọi](jobs.json). Chạy riêng bốn ca normalized trước khi so ba nhánh, kết luận bốn ca nhất quán. Các phép thử này xác nhận lỗi lọt qua hợp đồng API, không chứng minh tần suất phát sinh ở nguồn thật.

## Danh mục lỗi mở và cách xử lý

P0 là ưu tiên chặn báo sai hoặc sai trạng thái trả cho người dùng. P1 làm giảm độ phủ, độ ổn định hoặc độ tin cậy phép đo. P2 là cải tiến sau khi có đường đo đáng tin. Đây là ưu tiên đề xuất theo hậu quả trong bài toán thuê nhà.

| Mức | Dấu hiệu và bằng chứng | Nguyên nhân | Sửa ở đâu và điều kiện nghiệm thu |
|---|---|---|---|
| P0 | **Mới, ba nhánh**. Trang chi tiết giá 8,2 triệu nhưng thẻ Top 5 giữ 3,5 triệu. Chưa báo PASS, nhưng gây hiểu nhầm về giá | [eno_detail](../../backend/app/research_eno.py#L85) rơi qua đường trả quan sát chung khi giá đổi, không ghi xung đột vào giá thẻ. [shortlists](../../backend/app/research_ranking.py#L76) cho phép tin còn thiếu nếu đạt trường khác | Lưu hai quan sát riêng và lý do khác biệt. Nếu chắc cùng căn, cùng kỳ và giá mới vượt HARD, loại. Nếu còn tranh chấp, giữ để đối chiếu, không dùng số cũ làm giá gợi ý. Áp dụng cả baseline |
| P0 | **Mới, Qwen và API**. Giá căn đã hết và giá ưu đãi có điều kiện lọt thành khớp | [read_terms](../../backend/app/research_intelligence.py#L234) hỏi hai lần cùng giá gợi ý. [unique_price_expression](../../backend/app/research_local.py#L173) không thấy số thứ hai khi cách viết đơn vị khác. Điều kiện phía tiêu đề không được đối chiếu như một phần của đề nghị | Tách đối tượng thuê, thời điểm, tình trạng và điều kiện áp dụng trước khi khớp giá. Bất kỳ điều kiện bắt buộc chưa giải quyết nào đều ngăn kết luận đạt. Không suy diễn tin có trạng thái active là còn căn |
| P0 | **Mới, adapter HelpRent**. Một slug có hai thẻ 3,5 và 8,2 triệu. Đảo thứ tự đổi từ một khớp thành không thẻ. Dùng model giả lập cố định | [cards_from_page](../../backend/app/research_helprent.py#L91) lấy bản đầu bằng setdefault trước lọc. Bộ phát hiện tranh chấp của eno chưa dùng ở đây | Kiểm tra tất cả quan sát cùng ID trước áp dụng trần. Đảo thứ tự, thứ tự trang hay thứ tự hoàn tất không đổi kết luận. Hai căn chung địa chỉ phải tách riêng |
| P0 | **Cũ và mở rộng bằng đầu ra sai có kiểm soát**. Cọc có thể biến thành giá tháng. Câu phí sẽ thỏa thuận có thể xác nhận đủ phí nếu hai đầu ra sai đồng thuận | [bind_statement](../../backend/app/research_normalize.py#L70) và [reconcile](../../backend/app/research_terms.py#L82) kiểm số và sự hiện diện đoạn trích nhưng chưa đủ để chứng minh vai trò, kỳ và tính bao quát của phí | Gắn chứng cứ riêng cho vai trò tiền, đơn vị, kỳ và phạm vi phí. Chỉ tính tổng khi đủ khoản, đúng người, đúng kỳ. Qwen thật đã từ chối ví dụ cọc trong đợt trước, không gán lỗi tiêm cho model thật |
| P0 | **Cũ, phục hồi**. Một khớp trước crash thành 0 sau replay, chưa tiêu lượt model nào | [scheduler](../../backend/app/research_scheduler.py#L840) lưu kết quả adapter, công việc đọc trong hàng đợi chỉ ở RAM | Trong cùng transaction lưu quan sát hợp lệ và danh sách thao tác chưa xong. Dữ liệu không được lưu phải có chỉ dẫn đọc lại và trạng thái không thể tiếp tục khi hết quyền hay budget. Không reset số lượt. Lặp thử ngay trước và sau mỗi lần ghi |
| P1 | **Mới, tin dương**. Reader nêu đúng 3,5 triệu và phạm vi, harness vẫn bỏ qua. Cũng bỏ sót giá bằng chữ và bất đồng giá định kỳ | Lượt đầu chép loại nhà từ tiêu đề nên không khớp đoạn giá. [normalize](../../backend/app/research_intelligence.py#L178) từ chối nâng kết quả sau nếu ban đầu có ứng viên số. Trường hợp 7 triệu mỗi hai tháng, lượt kiểm toán nhầm 7 triệu mỗi tháng. Không có chữ số thì dừng sớm | Phân loại lý do không đạt trước khi quyết định đọc lại. Tách thiếu đoạn trích khỏi có chứng cứ ngược. Không đơn thuần bỏ chặn. Giá chữ cần kiểm định bộ chuẩn hóa tiếng Việt riêng, giữ nội dung gốc và độ chắc chắn |
| P1 | **Cũ**. Căn 30 m² thêm ban công 7 m² bị đẩy khỏi Top 5. Thêm cả bếp 8 m² thì quay lại | [suspect_measurement](../../backend/app/research_queue.py#L32) dùng kích thước đơn lẻ, không biết phần nào của căn | Gắn đối tượng đo. Chỉ so diện tích cùng nghĩa. Thêm số phụ, đổi thứ tự câu và đơn vị tương đương phải không đổi kết luận |
| P1 | **Mới, tiêm lỗi sàng lọc**. Trích từ “store” trong “bookstore” đủ để dời một tin nhà ở sang mục xác minh | [screen](../../backend/app/research_queue.py#L96) chỉ kiểm lần xuất hiện chuỗi | Chọn ID câu, ranh giới từ và đúng đối tượng, đọc đủ ngữ cảnh. Tín hiệu nghi ngờ có thể yêu cầu đọc tiếp, không tự động quyết định loại |
| P1 | **Mới, mô phỏng HTTP**. Body 200 sai JSON vẫn báo nguồn OK, read=1, assessed=0, incomplete=false | [scoped_offers](../../backend/app/research_helprent.py#L229) nuốt lỗi giải mã. [scheduler](../../backend/app/research_scheduler.py#L334) cộng số thẻ khám phá vào số đọc | Đếm riêng thẻ, chi tiết tải, chi tiết giải mã, tin đủ đánh giá. Phân biệt EMPTY, PARTIAL, INVALID, RATE_LIMITED. Giữ kết quả tốt nếu có một phần lỗi |
| P1 | **Mới, lỗi mô phỏng**. Một timeout tắt local cho phần còn lại của job, dù lần sau có thể đáp ứng. Dữ liệu “Unit 23, 3.500.000 VND” bị nhận nhầm là thông tin liên hệ, đổi thành 23A thì qua | [call](../../backend/app/research_intelligence.py#L135) chung trạng thái disabled. [sensitive](../../backend/app/research_intelligence.py#L41) cộng chữ số qua dấu phân cách | Phân lỗi nội dung, lỗi cục bộ và ngừng dịch vụ. Chỉ thử tiếp việc độc lập khi còn hạn và budget. Tách trường có cấu trúc đã kiểm tra khỏi dữ liệu nhạy cảm, giữ kiểm tra riêng tư |
| P1 | **Cũ**. Đọc hiểu sau khi dừng tìm. 57/105 lần BUDGET vẫn còn một lượt, 0 local_route trên hai lô trước | [resolve](../../backend/app/research_scheduler.py#L952) chạy sau vòng lặp. [route](../../backend/app/research_routing.py#L19) đòi có loại nhà hoặc tiện ích dùng được. Các tập trước không thử đủ nhánh này | Xen kẽ đọc và tìm, sau mỗi hành động cập nhật khoảng thiếu và đóng góp của nhánh. Không dùng thêm một lượt nếu không thể hoàn tất hoặc đổi kết luận. Tách ca cần bằng chứng phản bác khỏi ca cần tăng độ phủ |
| P1 | **Cũ**. Deadline làm mất trace model | [finish_interrupted](../../backend/app/chat_research.py#L380) loại model_actions khỏi kết quả cuối | Lưu tổng chi, trạng thái cuối, lý do dừng và số thao tác dở, không lưu nội dung thô ngoài quyền. Đối chiếu sau timeout và hủy |
| P1 | **Mới, bộ chấm**. Hai phiên bản cùng URL bị ghi đè theo thứ tự. Đảo thứ tự đổi đoạn đưa cho người chấm | [Observer](../../tools/f02_normalized_trial.py#L44) dùng URL làm khóa ngữ cảnh. Đây là rủi ro đã tái hiện trên đầu vào tổng hợp, chưa có bằng chứng đổi điểm lịch sử | Khóa gói bằng ID nguồn, mã tin, mã căn nếu có, phiên bản nội dung, thời gian và quyền. Dùng cùng chứng cứ khi cùng bản, không vay phiên bản khác. Giữ nhãn thiếu thông tin chấm riêng với tin thiếu thông tin |

## Có nên thêm một model kiểm tra?

[Chain-of-Verification](https://arxiv.org/abs/2309.11495) đề xuất trả lời câu hỏi xác minh độc lập để giảm ảnh hưởng của kết quả ban đầu. Thử ẩn giá gợi ý từ thẻ và kết luận lượt trước, chỉ đưa tiêu đề và mô tả cho cùng Qwen. Cùng model và cùng văn bản nên sai số vẫn có thể tương quan. Không bóc tách được tác động riêng của prompt, schema và ẩn giá.

| Phép thử local, mỗi tập gồm bốn tin đạt và bốn tin không được xác nhận | Xác nhận đúng | Xác nhận sai | Lượt model / token |
|---|---:|---:|---:|
| [Tập A](challenge.py) reader normalized | 2/4 | 2/4 | 21 / 9.145 |
| [Tập A](paired.jsonl) thay reader bằng lượt đọc độc lập, yêu cầu trích dẫn | 0/4 | 0/4 | 8 / 2.125 |
| [Tập B mới](veto.py) reader normalized | 3/4 | 3/4 | 17 / 7.409 |
| [Tập B](veto.jsonl) thêm bước bắt buộc đồng ý sau khi reader xác nhận | 0/4 | 0/4 | 23 / 9.043 |

- A có bốn tin dương được model gọi là vô điều kiện nhưng đoạn chứng cứ trống. B có sáu kết luận dương ban đầu. Model cho cả ba tin đúng là OTHER dù hai tin đã đọc đúng số tiền. Bước buộc đồng ý đánh mất toàn bộ tin đúng này. Các lượt hoàn tất, không có lỗi truyền tải.
- **Phân tích sau khi nhìn kết quả**, chỉ gắn cờ khi lượt phụ nói RESTRICTED trên B thì còn ba đúng và không còn xác nhận sai. Dù vậy, ở ca o, đoạn trích chỉ nêu giá căn đối diện mà không nêu việc đã cọc căn mục tiêu. Tin p cũng vẫn bị bỏ sót. Không được dùng nhãn đó để tự động loại hay duyệt trong sản phẩm. Kiểm tiếp trên tập mới có cả trường hợp hạn chế chỉ áp dụng cho căn khác, điều kiện đã được đáp ứng và điều kiện hết hiệu lực.
- Cả A và B là chẩn đoán theo tin với lượt đọc riêng, B tối đa ba lượt mỗi tin. Lịch hiện tại chia ba lượt cho **toàn job**. Các số này chưa chứng minh hiệu quả ở cùng ngân sách tìm kiếm. Không ghép vào holdout cũ. Nhãn do người thực hiện thử nghiệm đặt. Chưa có giám khảo độc lập.

## Đối chiếu các vấn đề cũ

| Phạm vi | Kết quả đã có và phần còn mở |
|---|---|
| [9 lần bỏ sót và hai lô tin thật](../f02-norm-1224/README.md) | Trên 12 tin hồi quy × hai phạm vi, 15/24 lên 22/24, chi phí model 15 lên 28 lượt. Còn bất đồng 3,5 và 3,14 triệu cho dạng viết bằng chữ. Kết quả mới cho thấy chưa khái quát tốt sang tin khó khác. Không so trực tiếp tỷ lệ giữa hai bộ. |
| [0/18](../f02-verification-1224/README.md) và [0/24](../f02-evidence-1224/README.md) | 0/18 là vị trí đủ ba HARD theo máy ở verified cấu trúc. 0/24 của evidence là nhu cầu, gồm 12 ca rỗng và 56 thẻ chưa đủ xác minh ở phần còn lại, 5/30 lượt model không khả dụng. Không còn toàn văn để quy tất cả cho reader. Phải đo riêng thiếu nguồn, thiếu lần đọc, lỗi hiểu và thiếu gói chấm. |
| [Phòng trùng và bộ chấm](../f02-norm-1224/README.md) | 101/148 rồi 35/62 mã từng gặp. Bỏ mã cũ và lặp theo quy tắc cũ, cả ba nhánh còn 0/24 và 0/12 khi giữ mẫu số. Có 79/178 gói bị cắt và 32 thiếu ngữ cảnh ở lô đầu. Cần báo song song điểm toàn bộ và điểm phát hiện mới, độ phủ chấm, tách mã tin khỏi căn thật. |
| [Worker và thứ tự đọc](../f02-harness-audit-1224/README.md) | Cùng dữ liệu, mất việc sau khi hết lease. Thử nhỏ hai tin cho thấy giữ hai lượt đọc có thể đổi 0 thành 1 khớp. Chưa có cơ sở dành cố định hai lượt cho mọi job. 57/105 là số trạng thái theo mã tin trong job, không phải số căn cứu được. |
| [Red team trước](../f02-red-team-2026-12-24.md) và [F01 chuyển phạm vi chi phí](../f02-cost-ui-2026-12-24.md) | Các sửa đổi cũ về giá, phí, loại đơn vị và phạm vi chi phí cần giữ hồi quy. Lần này kiểm hai phạm vi tiền ở reader, chưa chạy lại hội thoại, hai scope lưu hồ sơ, hủy và đổi snapshot. Kiểm mới cho thấy sáu hoán vị cùng mã khác phường đều báo xung đột, đổi kỳ giá eno báo PARTIAL. Cùng request không tạo job thứ hai và tài khoản khác bị từ chối ở 12 job. Những kết quả này không bao phủ mọi adapter. |
| [Đa nguồn](../f02-multisource/README.md), [quyền nguồn](../../docs/f02-source-permissions.md) và [đi lại](../f02-commute-hanoi-2026-12-10.md) | Thiếu mã căn có thẩm quyền, quyền đọc và lưu chi tiết khác nhau. Chưa có quyền đọc trực tiếp nhóm Facebook. Giữ phát hiện liên kết tách khỏi quyền đọc. Chưa có bằng chứng đủ để dùng ETA làm bộ lọc HARD hoặc nâng hạng. Không suy ra căn mới từ URL mới. |

## Phương án đề xuất và thứ tự kiểm chứng

**1. Sửa đường giá chung và khóa bộ chấm trước khi tối ưu prompt.** Mỗi lần quan sát có nguồn, ID tin, thời điểm, phiên bản, phạm vi quyền và trường gốc. Thu thập cả thẻ và chi tiết trước khi quyết định có mâu thuẫn. Khi chắc chắn cùng căn, cùng kỳ và có bản đính chính rõ ràng, dùng bản hiệu lực. Khi thứ tự thời gian hoặc phạm vi không chắc chắn, hiển thị tranh chấp và hai căn cứ nếu có quyền. Không dùng min, max hoặc thứ tự đến để chọn. Gắn gói chấm với đúng phiên bản. Chạy lại hoán vị qua từng adapter, trang, cache và worker.

**2. Chuyển đơn vị suy luận từ cả bài sang từng đề nghị cho thuê.** Một bài có thể nêu nhiều căn, mức giá và điều kiện. Mượn cách tách điều kiện áp dụng, tình trạng cung cấp và đơn vị giá từ [Offer](https://schema.org/Offer) và [UnitPriceSpecification](https://schema.org/UnitPriceSpecification). Đây là mô hình khái niệm. Trường có cấu trúc ở nguồn cũng phải kiểm phạm vi. Để model đọc tiêu đề và nội dung theo từng đối tượng, chỉ ra đoạn hỗ trợ lẫn đoạn phản bác, giữ ý chưa biểu diễn được và phân biệt chưa biết với không áp dụng. Không gợi ý trước kết luận mong muốn.

- Backend cấp ID cho từng đoạn và trường. Model chọn tham chiếu, backend lấy lại chuỗi chính xác từ bản gốc, kiểm tra số, phép tính, hiệu lực, phạm vi quyền và tính đầy đủ. Dùng đoạn trích, tiền tố và hậu tố theo [W3C Text Quote Selector](https://www.w3.org/TR/annotation-model/#text-quote-selector). Một đoạn đúng nguyên văn vẫn có thể nói về căn khác. Không cho model tự cấp quyền hoặc đổi HARD. Không thêm danh sách từ khóa tiếng Việt, tên quận, mốc tiền để quyết định nghĩa.
- Tách tiền phòng khỏi tiền cọc, tổng phí, giá theo người, giá giai đoạn và giá có điều kiện. Gắn kỳ vào đúng khoản. Nếu chưa chắc người thuê thuộc nhóm được ưu đãi, để cần xác minh và ghi điều kiện. Vi phạm HARD có chứng cứ rõ thì loại. SOFT chỉ dùng xếp hạng. Tình trạng bài còn hiển thị không chứng minh căn còn trống.
- Giữ một reader chính. Lượt phụ chỉ giải quyết mâu thuẫn cụ thể có thể đổi Top 5. Đòi chỉ ra quan hệ giữa căn và lý do phản bác, kiểm bằng cặp tin đảo đối tượng. Thử riêng tác động ẩn giá, chọn ID đoạn thay sao chép, và tìm bằng chứng ngược. Không cho sự im lặng của lượt phụ biến thiếu dữ kiện thành đạt.

**3. Bảo toàn trạng thái trước khi sửa lịch.** Giữ A2A, một bộ điều phối và PostgreSQL. Theo nguyên tắc [checkpoint và replay](https://docs.langchain.com/oss/python/langgraph/persistence), ghi quan sát cùng ý định đọc còn chờ, trạng thái đã nhận, đã xong, chi phí đã dùng và tham chiếu phiên bản hồ sơ. Khi claim lại, đối chiếu lease, ownership, hủy, hạn chót, quyền lưu và thao tác đã hoàn tất. Với thao tác chưa rõ kết quả, đối chiếu khóa trước retry. Ghi chi phí chưa rõ riêng. Tôn trọng [Retry-After](https://www.rfc-editor.org/rfc/rfc9110#name-retry-after) nếu còn hạn, không tự mở thêm budget. Không đưa văn bản tin vào trace nếu quyền không cho phép. Thử crash từng ranh giới transaction trên PostgreSQL tạm.

**4. Tìm và đọc xen kẽ dưới ngân sách.** [ReAct](https://arxiv.org/abs/2210.03629) và [OpenAI Deep Research](https://openai.com/index/introducing-deep-research/) gợi ý cập nhật bước tiếp theo theo quan sát. [Active search](https://arxiv.org/abs/1206.6406) đặt mục tiêu tìm nhiều đối tượng hữu ích trong số lần kiểm tra hữu hạn. Áp dụng bằng cách so giá trị kỳ vọng của đọc một chi tiết, làm rõ tranh chấp, mở thêm nguồn hay dừng. Đo số căn đủ chứng cứ mới và số kết luận sai được ngăn trên cùng chi phí, hiệu chỉnh bằng dev. Khi chưa có số liệu, dùng luân phiên. Không cố định quận, giá, tỷ lệ chia lượt hay thưởng nguồn đăng lặp. Chưa có lợi ích đo được để tăng số agent.

**5. Quyết định bằng phép so sánh độc lập.** Dùng cặp thay đổi tối thiểu và bất biến theo [CheckList](https://aclanthology.org/2020.acl-main.442/), chấm từng khẳng định theo tinh thần [FActScore](https://arxiv.org/abs/2305.14251) và xem cả trạng thái cuối lẫn trace theo [hướng dẫn eval agent](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents). Các nghiên cứu trên không chứng minh sẵn hiệu quả ở thị trường thuê nhà Việt Nam.

- Khóa trước snapshot, phiên bản nguồn, quyền, ngưỡng, ngân sách, thời điểm và cách tách theo họ nhu cầu, căn đăng lại và thời gian. Tập trên chuyển thành regression. Chấm mù hợp các nhánh và mẫu ngoài Top 5, có người thứ hai xem mọi tranh chấp HARD hoặc gộp căn. Giữ nhóm không chấm được, báo biên tốt nhất và xấu nhất.
- So baseline gốc, bản sửa chung, bản sửa thêm reader rồi mới so luân phiên với lịch thích ứng. Dùng cùng nguồn, phản hồi, hạn mức và deadline. Lặp để đo độ ổn định. Báo số căn riêng đủ HARD trên nhu cầu, số trong Top 5, xác nhận sai, bỏ sót, mất sau replay, chi phí và p95. Báo riêng số tin chưa biết danh tính căn.
- Theo [điều kiện đã chốt](../../docs/superpowers/plans/2026-12-24-homematch-f02-research.md), chỉ đổi mặc định khi cận dưới 95% theo cặp cụm độc lập lớn hơn 0, Top 5 không giảm, trong ngân sách và không có lỗi bắt buộc. Nếu thiếu nhãn có thể đảo chiều, giữ baseline. Triển khai qua cờ, quay về lịch cũ vẫn giữ sửa lỗi dùng chung. Chưa có đối chứng trực tiếp với ChatGPT hay Gemini Deep Research.

## Chạy lại

PowerShell từ gốc worktree. Hai lệnh đầu sau khi đặt biến chạy offline. [replay.py](replay.py) chỉ tính lại log, [redteam.py](redteam.py) chạy lại các phép thử cô lập. Khối dùng model cần máy chủ llama.cpp loopback với cấu hình đã nêu. Dùng đường dẫn đầu ra mới để bảo toàn quan sát gốc.

```powershell
$d='reports/f02-harness-redteam-1224'
$py=(Resolve-Path backend/.venv/Scripts/python.exe).Path
$env:PYTHONPATH=(Resolve-Path backend).Path+';'+(Resolve-Path backend/tests).Path+';'+(Resolve-Path tools).Path
& $py "$d/replay.py"
& $py "$d/redteam.py"
$files=Get-ChildItem backend/tests -Filter 'test_*.py' | Where-Object { $_.Name -match 'research|rent_|schedul|verified|evidence|multisource|a2a|normalized' -and $_.Name -notmatch '_live' } | ForEach-Object { $_.FullName }
Push-Location backend
& $py -m pytest -q $files -m 'not live' --tb=short
Pop-Location

# Chỉ chạy phần này khi đã có model local
$env:HM_AUDIT_LOCAL='17827'
$out=New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
foreach ($name in 'reader','challenge','veto') {
    & $py "$d/$name.py" $env:HM_AUDIT_LOCAL (Join-Path $out.FullName "$name.jsonl")
}
& $py -m pytest -c backend/pyproject.toml -s -q "$d/job_probe.py" --tb=short
```

Từng phép chọn kết quả dương phải được xét cả số xác nhận đúng lẫn số xác nhận sai. Các script quan sát chưa phải test chặn phát hành tự động. Chạy lại offline cho 13 mục giống [bản ghi gốc](observed.json). Đã dừng máy chủ model tạm sau thử nghiệm.
