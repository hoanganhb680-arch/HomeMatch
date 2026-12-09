# F01 và F02 · Rà soát logic ngày 09/12/2026

**F01 có nền tảng giao dịch phù hợp để tiếp tục thử nghiệm. F02 hiện tìm được đầu mối có bằng chứng về giá thuê. Chất lượng chọn phòng cho một người thuê cụ thể còn thiếu bằng chứng.** Hai kết luận này dùng những phép đo khác nhau. Một job hoàn tất chứng minh đường chạy và việc đọc nguồn. Để chứng minh một phòng phù hợp còn cần xét ràng buộc, địa điểm và thời điểm còn phòng.

## Phạm vi và phương pháp

Rà worktree `codex/f02-hanoi`. Đọc catalog, đường ghi REST/MCP, schema Gemini, ghi nhận receipt, điều khiển hội thoại, tạo snapshot, claim và hoàn tất job, hai adapter nguồn, chấm tin nhập tay, hiển thị sau reconnect, bộ chấm F01/F02 và các ca PostgreSQL. Đối chiếu chính sách memory qua source và suite offline. Phạm vi kiểm chứng live trong lượt này là Gemini qua API HomeMatch và worker nguồn. OpenAI, provider memory và so sánh trên sản phẩm Deep Research thương mại chưa chạy lại.

Tách kết quả quan sát trong DB khỏi văn bản mà agent sinh ra. Dùng dev để chẩn đoán, giữ riêng câu holdout, kiểm tra cả tác dụng phụ ngoài yêu cầu. Đây là cách tiếp cận của τ-bench và hướng dẫn eval agent. Nghiên cứu trên SGD-X cho thấy cách diễn đạt schema có thể ảnh hưởng mạnh đến dialogue state tracking. Điểm trên vài câu tiếng Việt cùng một họ chỉ có giá trị như một phép thử có phạm vi hẹp. [τ-bench](https://arxiv.org/abs/2406.12045) · [Anthropic về đánh giá kết quả trong môi trường](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) · [EACL về độ nhạy của schema hội thoại](https://aclanthology.org/2023.findings-eacl.106/)

## F01 · Từ lời người thuê đến một thay đổi đã commit

| Điểm kiểm tra | Bằng chứng và đánh giá |
| --- | --- |
| Phân định trách nhiệm | Gemini diễn giải lời người dùng. Service kiểm quyền, hai version, operation ID, chứng cứ thuộc tin hiện tại và receipt. REST và MCP dùng chung đường ghi. Đây là phần đáng giữ khi đổi model. |
| Trích xuất và scope | Từng mục có căn cứ riêng. Câu giả định, lời người khác và yêu cầu lưu mặc định vẫn phụ thuộc vào cách model hiểu. Một trích dẫn chính xác có thể bị diễn giải sai. Schema công bố và kiểm tra bằng Pydantic bảo vệ hình dạng và ràng buộc dữ liệu. [Tài liệu structured output của Google](https://ai.google.dev/gemini-api/docs/structured-output) |
| Mở tìm ngoài ý muốn | Trước đây một segment duy nhất có thể làm bằng chứng cho cả quyết định mở tìm. Bộ chấm còn cho qua một ca chỉ đặt trần mà hệ thống đã mở yêu cầu chờ. Schema sinh mới đòi model cung cấp câu nhờ tìm hoặc null. Backend kiểm câu trích trong segment, tách hành động tìm khỏi ghi hồ sơ. Các họ câu có nhãn nay kiểm cả pending, job và handoff. |
| Hai chỉ thị trong cùng lượt | Nhánh xử lý tìm của Gemini từng trả sớm và bỏ chỉ thị dừng hỏi. Đã tái hiện cho cả mở yêu cầu và hoãn. Runtime áp quyền hỏi trước khi xét có được hỏi bổ sung tiêu chí hay không. |
| Hội thoại, khôi phục và quyền | Suite có kiểm thử concurrent write, replay, restore, Stop, hai tài khoản và consent/epoch. Lượt này không đo lại khả năng xóa trên Zep thật. Chi phí và p95 của prompt mới ở tải 5/10 cũng còn chưa đo. Báo cáo latency cũ đo fixture, trong đó p95 accepted và Profile API từng vượt mục tiêu. [Số đo gốc](f01-latency.md) |

**Ranh giới hardcode.** Đường live không có bảng tra câu tiếng Việt để suy ra HARD, PERSISTENT, hoãn hoặc bắt đầu tìm trong các module đã rà. `fixture_agent.py` có ánh xạ nguyên câu, và `MODEL_MODE` mặc định là fixture khi chưa cấu hình. Cần biết mode đang chạy trước khi kết luận về khả năng hiểu ngôn ngữ. Catalog có ví dụ cùng phản ví dụ. Câu hỏi do backend dựng từ một trường đã xác định là văn bản sản phẩm. Bộ chấm còn dùng regex cho một số câu xác nhận lưu sai, nên có thể bỏ sót cách nói đồng nghĩa. Kiểm receipt, revision và state độc lập giúp phát hiện phần sai dữ liệu.

## F02 · Từ một yêu cầu tìm đến một phòng đáng xem

| Điểm kiểm tra | Bằng chứng và đánh giá |
| --- | --- |
| Hồ sơ cũ | Worker đã kiểm hai version trước và sau khi đọc nguồn. Trường hợp sửa sau khi job xong từng trả kết quả cũ dưới trạng thái COMPLETED khi mở lại chat. Lịch sử, tra run và reconnect nay chiếu kết quả theo phiên bản hồ sơ tại lần đọc. Snapshot và receipt lịch sử vẫn phục vụ đối chiếu. |
| Mức giá linh hoạt | Chat từng đẩy cả `budget.max` có strength SOFT xuống bộ lọc cứng của nguồn. Form cũng tự điền nó làm trần. Đã tách việc người dùng đã trả lời ngân sách khỏi quyền loại tin theo giá. Giá SOFT chỉ cho phép qua bước hỏi ngân sách. Khả năng dùng nó để sắp thứ tự còn là khoảng trống. |
| Bằng chứng giá | Cận trên, giá xấp xỉ và một số offer có khoảng giá hoặc kỳ tính khác từng bị coi như giá cố định mỗi tháng. Đã kiểm ký hiệu, hai đầu khoảng và đơn vị/số lượng trong offer. Tách phần chấm giá, thứ tự và ngày đăng dùng chung khỏi adapter eno.vn. Câu chứa giá tháng vẫn có thể mô tả khuyến mãi hay nhiều phòng trong cùng bài. [Schema.org về giá theo đơn vị](https://schema.org/UnitPriceSpecification) · [AggregateOffer](https://schema.org/AggregateOffer) |
| Tìm và xếp hạng | Nguồn hiện nhận địa bàn và trần giá. Các đường đọc có hạn mức, gộp theo URL, ưu tiên bằng chứng giá tháng, ngày đăng, giá rồi URL. Tìm toàn thành phố có phân bổ theo quận. Hai URL có thể cùng chỉ một phòng. Bán kính, thời gian đi làm, tổng chi phí, ràng buộc vật nuôi và trọng số cá nhân chưa cùng đi vào hàm xếp hạng. |
| Hardcode trong đường nguồn | Có route pilot riêng PTIT, hai nguồn cố định, selector HTML, đơn vị tiền/kỳ tính và ngân sách số trang. Chat Hà Nội truyền địa bàn từ snapshot, không tự gán PTIT. Selector và cách nhận dạng đơn vị là phụ thuộc định dạng nguồn, cần fixture khi nhà xuất bản đổi định dạng. Các giới hạn đọc và top 5 là chính sách chi phí có thể đo lại. |
| Nguồn và quyền | Trọ Hà Nội công bố hướng dẫn đọc và trích dẫn có ghi nguồn. eno.vn công bố hai thao tác đọc. Ứng dụng chỉ nhận xuất xứ Facebook nếu trang nguồn ghi, hoặc mở liên kết tìm để người thuê tự xem. Tài liệu cho AI và robots.txt chưa đủ để kết luận về lưu kho dài hạn hay thu thập trực tiếp từ nhóm. Worker hiện lưu các trường của shortlist và đoạn giá vào kết quả run. Cần đối chiếu retention thực tế trước khi mở rộng lưu dữ liệu. [Trọ Hà Nội](https://trohanoi.com/llms-full.txt) · [eno.vn](https://eno.vn/developers/mcp) · [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html) |
| Trải nghiệm research | Chat thật có kết quả kèm link và số thẻ nguồn đã đọc. Bản đồ sự kiện từng bước nằm trong preview mô phỏng. Người dùng chưa theo dõi được pin thật và tiến độ theo từng tin. ChatGPT Deep Research có tiến độ, khả năng điều chỉnh khi đang chạy và báo cáo có nguồn. Đây là mốc đối chiếu về hành vi có thể quan sát. [OpenAI Help](https://help.openai.com/en/articles/10500283-deep-research-in-chatgpt) |

**Phép so sánh độc lập.** Chạy lại `tools/f02_compare.py` trên hai kịch bản PTIT có sẵn cho kết quả **0 cặp** có đầu ra của cả ba hệ thống. Các hàng HomeMatch đã chấm đều ở mức UNVERIFIED. Bộ chấm nay báo thêm nghịch đảo thứ hạng của phòng đầu tiên được xác minh. Điểm bằng 0 khi không có phòng đã xác minh và bằng 0,5 nếu phòng đầu tiên ở vị trí thứ hai. Chỉ số này bổ sung cho số phòng khác nhau và số lần vi phạm HARD. Đổi sang vector search, RRF hoặc một agent nữa cần được chứng minh trên tập truy vấn thuê trọ đại diện. BEIR và API rank evaluation cung cấp phương pháp so sánh theo truy vấn, không cung cấp kết quả cho Hà Nội. [BEIR](https://arxiv.org/abs/2104.08663) · [Elastic ranking evaluation](https://www.elastic.co/docs/api/elasticsearch/operation/operation-rank-eval)

## Kết quả thử Gemini

Sáu HTTP request cho Gemini Flash-Lite. Dev dùng hai lượt ban đầu và thử lại một lượt sau khi buộc khai báo câu trích hoặc null trong schema sinh. Ở lượt dev lỗi, model trả đúng enum mở tìm nhưng bỏ chứng cứ, backend giữ 0 job. Ba lượt holdout đều dùng một request mỗi lượt và không fallback. Hai ca đầu đo bản đổi hợp đồng mở tìm. Ca thứ ba đo thêm thay đổi về quyền hỏi.

| Holdout | Quan sát |
| --- | --- |
| F01-VI-012, chỉ nêu trần 2.950.000 đồng | 1 receipt đúng mức HARD, 0 yêu cầu chờ, 0 job. |
| F01-VI-075, muốn xem phòng ngay dù sẽ chốt tiêu chí sau | 0 receipt, 1 job COMPLETED, 5 đầu mối có trích giá, 0 yêu cầu chờ. Chưa có nhãn độc lập xác nhận phù hợp cho năm đầu mối này. |
| F01-AUDIT-DEFER-AND-PAUSE, hẹn khi khác và dừng hỏi | 0 job, 0 receipt, mode PAUSED, lý do USER_REQUESTED_STOP, 0 câu hỏi đang chờ. |

**Ưu tiên kế tiếp:** chấm mù tập truy vấn Hà Nội theo nhiều địa bàn và ngân sách, trên snapshot tin cùng thời điểm. Ghi mỗi HARD là đạt, sai hoặc thiếu chứng cứ, kể cả phí, địa điểm và tình trạng phòng. Đối chiếu ít nhất một baseline đơn giản với cách xếp hiện tại, báo thứ hạng phòng đầu tiên đạt, số vi phạm HARD và số ca không có phòng xác minh. Đây là dữ liệu để quyết định nên đầu tư vào thu nhận nguồn, hiểu tin hay ranking.
