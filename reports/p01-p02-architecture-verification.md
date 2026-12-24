# Đối chiếu kiến trúc P01 và P02

Baseline rà soát là `4eb7ed0`. Kiểm tra trên nhánh `codex/architecture-verification`, PostgreSQL thử riêng và trình duyệt Chromium. P01 và P02 là F01 và F02 trong mã.

| Nhận xét | Kết luận và thay đổi |
| --- | --- |
| A2A, agent nghiên cứu, harness chung | F01 dùng một PreferenceAgent. P01 và P02 dùng chung một biên nhận SendMessage có kiểu, với Agent Card công khai và JSON-RPC qua cổng web. Trong monolith, P01 gọi biên này trong transaction hoàn tất chat. P02 trả task có cùng ID với ResearchJob. Các adapter nguồn thực hiện việc đọc. Một worker xử lý được nhiều job có giới hạn. Đánh giá bộ lập kế hoạch hoặc extractor mới cần đối chứng trên dữ liệu người thuê. |
| Chọn bộ nhớ ngầm | Cấu hình đang chạy trên 3030 là Gemini live và Graphiti local. API và worker nay chọn được một provider rõ ràng. Consent và remote ID được ràng buộc với provider. Queued text cũ chưa xác định đích bị hủy khi migrate. Dispatch chưa rõ kết quả được giữ lại để đối soát. PostgreSQL vẫn là nguồn dữ liệu hồ sơ. |
| Zep, context block, 800 ms | SDK Zep Cloud 4.2.0 hỗ trợ tra graph edges theo truy vấn. Context Block là một phương án retrieval khác. Giữ giới hạn 800 ms hiện tại. Kết quả hai thread trên Graphiti trước đây có trong HANDOFF. Trên FalkorDB thử riêng, truy vấn có từ chung trả sự kiện đã gieo và dữ kiện hiện hành. Với một truy vấn diễn đạt lại không có từ chung, full-text bỏ sót dữ kiện. Dữ kiện đã hết hiệu lực nay có mốc thời gian và xếp sau dữ kiện còn hiệu lực trong tập lấy về. Chưa đo p95 theo kích thước graph hoặc Zep Cloud. |
| Hai đường ghi Gemini, nhiều scope | Hai đường cùng chuẩn hóa các mục đã chốt thành mutation theo scope. Phần giả định bị lọc trước khi gọi MCP. Mỗi scope có receipt riêng. Form sửa giữa hai lần ghi gây conflict ở lần kế tiếp. Receipt lần đầu vẫn được trả. Hai version được kiểm tra ở mỗi lần ghi. Phép cập nhật có căn cứ, quyền và ngân sách tool vẫn do backend kiểm. |
| HARD/SOFT, catalog và câu hỏi optional | Sửa prompt từng mặc định gắn HARD cho trần. Model có metadata mức ưu tiên, tác động và ngữ cảnh kích hoạt để chọn câu hỏi. Không có kiểm tra từ khóa tiếng Việt để xác định ý định. Số câu, lượt hỏi và các lý do dừng do runtime kiểm tra. Một thuật toán mới cho giá trị thông tin của câu hỏi cần nhãn để so sánh. |
| Lỗi envelope làm hội thoại ngừng hỏi | §5.6 yêu cầu recap và tạm dừng khi câu trả lời sai cấu trúc. Nay tạm dừng do lỗi chỉ tác động lượt đó. Khi đã dừng theo ý người dùng hoặc hết budget, lần sau vẫn phải tôn trọng lý do dừng. Lỗi adapter có bước xử lý và loại lỗi, không đưa câu nói hoặc credential vào chẩn đoán. |
| Schema OpenAI và Gemini, nhãn STATED và các enum | Wire schema phụ thuộc khả năng SDK. Các chiến lược provider được giữ độc lập, nhưng đều đi qua MCP và PreferenceService. Lược bỏ một số constraint ở wire vẫn cần validation Pydantic và chứng cứ ở backend. Kiểm thử SDK mô phỏng chứng minh đường ghi và biên transaction. Nhãn ngữ nghĩa của model cần chấm riêng. |
| Form, chat, hủy, retry và phục hồi | Cùng dùng ResearchJob bền vững. Form có history, cancel, refresh và request ID. Chat gắn job với assistant message. Worker kiểm version trước và sau khi đọc, kiểm lease trước khi công bố. Hai reader dùng chung giới hạn admission trong PostgreSQL. Kết quả nguồn chỉ có giá trị 24 giờ tính từ lúc đọc, sau đó worker dọn payload. Mốc này là chính sách cache của ứng dụng. |
| Mâu thuẫn giữa form và hồ sơ | Form hiện tại chỉ ghi đè khu vực hoặc trần tiền thuê khi người dùng sửa trường đó. Bỏ trống khi chủ động sửa sẽ gỡ giới hạn cho lần tìm. Refresh lấy hồ sơ mới và giữ các override đã nhập. Endpoint đồng bộ cũ duy trì trần HARD như hợp đồng cũ và sử dụng cùng worker. Route PTIT được đánh dấu deprecated. |
| Địa bàn, HARD và SOFT | So địa bàn theo địa chỉ có cấu trúc của nguồn và cấp địa lý. Kết quả xung đột rõ với HARD bị loại khỏi cả hai danh sách. Địa chỉ chưa đủ bằng chứng vẫn có thể xuất hiện với tiêu chí cần kiểm tra. Dùng thứ tự ưu tiên hoặc trọng số SOFT đã lưu, với các bằng chứng về giá, diện tích và tiện nghi mà adapter đọc được. Tên nguồn, trích giá và thời điểm đọc đi cùng kết quả. |
| Giá có điều kiện, chuẩn hóa, provenance | Giữ parser đơn vị và reader cấu trúc cho schema nguồn. Giá tháng kèm khoản bổ sung chưa phân loại chuyển sang cần kiểm tra. Một số tiện nghi có nhãn, giá trị và cực tính do chính nguồn cung cấp. Chưa có provenance đầy đủ cho mọi fact hoặc ước tính đáng tin của tổng chi phí và thời gian đi lại. |
| Nguồn thật, khả năng còn phòng, bản đồ, trùng tin | Hai adapter và hạn mức đọc chi tiết vẫn hạn chế độ phủ. Hệ thống chưa xác minh tình trạng còn phòng độc lập, eno.vn nay hợp nhất các URL cùng ID tin gốc trước khi phân bổ lượt đọc chi tiết. Việc nhận diện cùng phòng giữa hai nhà xuất bản vẫn còn mở. Bản đồ vẫn có nhãn mô phỏng. Không đủ bằng chứng để gắn tọa độ thật cho tất cả tin hoặc tuyên bố vượt ChatGPT/Gemini. |
| CI và benchmark | CI offline có thể kiểm tra transaction, giao diện, replay và hợp đồng adapter. Chế độ chat được ghi rõ ngay trên UI. Live Gemini, memory, độ phủ nguồn, độ chính xác top 5 và tỷ lệ còn phòng là các phép đo khác nhau. |

## Bằng chứng

- Phần runtime, lệnh chạy và kết quả integration cuối cùng được ghi ở đầu [HANDOFF](../HANDOFF.md).
- [Bộ chấm mù F02](f02-blind-hanoi/README.md) có 80 quan sát trên sáu kịch bản. Phát lại thứ hạng gốc khớp cả sáu. Bài kiểm địa lý mới chỉ dùng cột locality đã lưu và điều kiện đã xác minh vùng Hà Nội, không phải đợt chấm mù mới.
- Hợp đồng bàn giao dùng JSON-RPC với wire version 1.0. [Đặc tả A2A 1.0.1](https://a2a-protocol.org/v1.0.1/specification/). Bộ nhớ cloud có lựa chọn truy xuất riêng. [Zep v4](https://help.getzep.com/v4/retrieving-context).

## Gemini và receipt ngày 09/12/2026

Hai run cũ đều nhận HTTP 200. Một run có receipt rồi mới fallback. Run còn lại kết thúc với hai version bằng 0, hồ sơ trống và không có receipt. Trace cũ thiếu lỗi validation chi tiết nên không xác định được chính xác payload nào làm run thứ hai dừng.

Ở lượt dev, Gemini đề xuất câu hỏi CORE nhưng bỏ field. Hai scope đã commit thành công trước khi finalizer bác câu hỏi. Replay qua SDK và MCP cũng tái hiện được lỗi trước ghi khi loại câu hỏi không thuộc schema. Adapter nay khai báo field bắt buộc cho câu hỏi có tiêu chí, bỏ kênh đề xuất câu hỏi hỏng khi quyết định hồ sơ còn hợp lệ và ghi lại giai đoạn lỗi. Batch sai căn cứ, quyền hoặc version vẫn bị từ chối. Không dùng từ khóa để phân loại câu tiếng Việt.

| Ca live | PostgreSQL và receipt | Hội thoại |
| --- | --- | --- |
| A | Hiện tại cần đủ nội thất, mặc định diện tích tối thiểu 32 m². Không ghi tiêu chí nuôi mèo. | Trả lời câu hỏi giả định về tiền cọc. |
| B | Hiện tại đi làm tối đa 22 phút, mặc định không chung chủ. Không ghi chỗ đỗ xe hay phương tiện. | Checkpoint cho thấy Gemini chỉ viết câu trả lời phí đỗ xe vào `reply_text`. Khi ghi hồ sơ, runtime thay kênh này bằng receipt, khiến câu trả lời biến mất. |
| C, câu mới sau khi sửa hợp đồng | Ban công được lưu đúng ở đợt hiện tại. Mặc định có thang máy thành một ghi chú. Trường `amenities.elevator` còn trống. Không ghi số người trong câu giả định. | Gemini điền riêng câu trả lời tiền nước, trích đúng câu hiện tại và runtime hiển thị được. Nội dung con số model nêu chưa được kiểm chứng bằng nguồn. |

A và B dùng nhãn đã khóa trước khi sửa lỗi fallback. Mỗi ca có đúng hai receipt SUCCESS, hai revision và hai version 1/1. Sau khi phát hiện lỗi hiển thị ở B, schema gửi Gemini yêu cầu điền `information_answer` hoặc `null` trước phần văn bản tự do. C là phép thử mới đã khóa trước thay đổi này. C qua kiểm tra hiển thị và chống ghi giả định nhưng **trượt** kiểm tra nội dung receipt và hồ sơ mặc định. Hai receipt không đủ để kết luận hai tiêu chí đã được ghi đúng. Khi receipt chứa cả field và ghi chú, recap hiện báo cả hai. Tổng cộng hai request dev, hai request A/B và một request C, cả ba lượt đánh giá đều không fallback. [Kết quả A/B](f01-mixed-holdout.json) · [Kết quả C](f01-mixed-followup.json).

P02 đã kiểm thử qua JSON-RPC, qua cổng web và đường gọi đồng tiến trình từ chat. Phạm vi wire đã kiểm gồm gửi, tra và hủy task. Hai URL eno.vn có cùng ID nguồn chỉ dùng một vị trí trong hạn mức đọc chi tiết. Hai ID khác nhau vẫn là hai tin ngay cả khi thông tin thẻ tương tự.

## Kiểm chứng phân biệt field và điều kiện chưa biểu diễn được

Lỗi ở ca C trước đây xuất hiện ngay trong quyết định Gemini. Hợp đồng mới yêu cầu chọn biểu diễn cho mỗi mục trước khi gửi đến MCP. Cả hai scope dùng toàn bộ catalog. Ghi chú lấy nguyên văn điều kiện từ tin hiện tại. Hệ thống không diễn giải lại các ghi chú lịch sử thành bộ lọc.

Hai ca dự phòng F01-REP-C và F01-REP-D đã khóa nhãn sau lượt chẩn đoán và trước bản sửa cuối. Gemini Flash-Lite dùng một request cho mỗi ca. Receipt, revision và hai hồ sơ PostgreSQL đều khớp nhãn. Đầu vào thực tế của worker P02 giữ field và ghi chú đúng scope, cùng tham chiếu tới tin người thuê. Điều kiện ban công không tạo filter ban công độc lập. Một timeout ở lượt dev và hai lượt bị validator từ chối trên bản trung gian được ghi tại [HANDOFF](../HANDOFF.md). [Nhãn dự phòng](../tests/agent_evals/f01_representation_reserve.json) · [Quyết định model, receipt, dữ liệu và snapshot P02](f01-representation-holdout.json).
