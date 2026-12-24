# P01/P02 — Các giả định gắn cứng ảnh hưởng kết quả

Rà bản làm việc `codex/architecture-verification` tại `4eb7ed0` cùng các thay đổi local chưa commit. Các dòng dẫn dưới đây theo bản local. Chỉ ghi nhận và đề xuất, chưa thay đổi logic.

## Cách kiểm tra

Từ thư mục backend, chạy trong môi trường Python của dự án

```powershell
.\.venv\Scripts\python -m pytest -q --tb=short tests/test_research_supply.py tests/test_research_pilot.py tests/test_research_scheduler.py tests/test_semantic_intent.py -m "not live and not postgres"
```

124 test đạt. Các phép thử bổ sung dưới đây chạy riêng trong bộ nhớ, chưa là test trong CI. Dùng HTTP giả lập để chủ động trả tin sai vùng, truyền dữ liệu trực tiếp cho hàm chấm và mô phỏng phản hồi model cho hàm chuyển trạng thái. Không gọi Gemini, nguồn tin thật hay PostgreSQL. Các ca chứng minh đường lỗi có thể xảy ra, không đo tần suất thực tế hay quy nguyên nhân cho một job cụ thể trong lịch sử.

## 1. Thành phố của tin phụ thuộc cờ nguồn khác — ưu tiên cao nhất

[Chọn nguồn](../backend/app/research_pilot.py#L611) · [Bật kiểm tra thành phố](../backend/app/research_pilot.py#L664) · [So khớp địa danh](../backend/app/publisher_locality.py#L48) · [Nhánh địa điểm](../backend/app/research_pilot.py#L690)

Cho eno.vn trả cùng một tin thuê đang hiển thị ở Tây Hồ, Hà Nội, giá 3 triệu/tháng cả trên thẻ và trang chi tiết. Các nguồn khác rỗng. Gọi discover với khu vực HARD hoặc điểm đến HARD. Cờ dưới đây là F02_CANTHOLAND_LOCAL_REFERENCES.

| Đầu vào | Cờ | Kết quả quan sát |
|---|---|---|
| Đà Nẵng | tắt | Tin Hà Nội bị loại |
| TP. Đà Nẵng | tắt | Lọt Top, địa lý UNKNOWN, không gọi HelpRent |
| Hải Phòng | tắt | Lọt Top, địa lý UNKNOWN |
| Cần Thơ | tắt / bật | Lọt Top khi tắt, bị loại khi bật |
| Đại học Cần Thơ | bật | Lọt Top, không gọi tra cứu địa điểm hay Cần Thơ Land |

P02 gán scoped_city khi bật một trong hai nguồn địa phương. Hàm so địa danh có kiến thức riêng về quận Hà Nội nhưng thiếu quan hệ hành chính chung. Một dòng thô cũng đủ ngăn nhánh tra cứu điểm đến. [Đầu vào](../backend/app/chat_research.py#L57) còn gộp khu vực và điểm đến vào một chuỗi khi lập truy vấn.

**Đề xuất.** Giữ riêng khu vực và điểm đến trong snapshot truy vấn. Dùng định danh hành chính có nguồn gốc và độ tin cậy để so tin, độc lập với adapter đang bật. Địa danh trùng tên hoặc nhiều cơ sở trường cần giữ độ bất định. Khi đã chắc chắn khác khu vực HARD thì loại. Với điểm đến, xác minh cơ sở và phạm vi trước khi kết luận, kể cả trường hợp giáp ranh. Chỉ có cùng thành phố chưa chứng minh gần trường. Thiếu tọa độ vẫn có thể được đề xuất kèm điểm chưa rõ. Quyết định mở rộng dựa trên ứng viên hữu ích sau kiểm chứng và ngân sách còn lại.

**Kiểm thử cần khóa.** Biến đổi cách viết cùng địa danh, bật/tắt nguồn không liên quan, tráo thứ tự tin, trả về trang toàn tin sai vùng. Phán quyết cho cùng cặp địa điểm đã xác định phải bất biến. Thêm địa danh chưa từng dùng để phát triển, hai phường trùng tên và trường có nhiều cơ sở.

## 2. Nhắc đến giá theo tháng bị coi như giá thuê cả phòng

[Đọc tiền](../backend/app/rent_evidence.py#L64) · [Tạo bằng chứng](../backend/app/listing_evidence.py#L172) · [Chấm ngân sách](../backend/app/research_pilot.py#L505) · [Chấm thủ công](../backend/app/research_assessment.py#L130)

Thẻ giá 3 triệu, trần HARD 4 triệu và RENT_ONLY. Gọi price_observation, assess_leads rồi shortlists.

| Nội dung | Kết quả quan sát |
|---|---|
| 3 triệu/tháng/người | Chưa chắc chắn |
| Mỗi người đóng 3 triệu/tháng | PASS cả trần lẫn phạm vi chi phí |
| 3 triệu/tháng cho mỗi người | PASS cả hai |
| 3 triệu/tháng chỉ áp dụng tháng đầu | PASS cả hai |
| Tiền thuê 3 triệu/tháng. Cọc 6 triệu. | Chưa chắc chắn |

Ở [HelpRent](../backend/app/research_helprent.py#L117), thẻ và chi tiết cùng giá nhưng mô tả có tiền cọc hoặc phí khác cũng có thể tạo xung đột ngân sách.

**Đề xuất.** Dùng chung cách biểu diễn giá giữa hai đường chấm. Phân biệt tiền thuê, cọc, phí, đơn vị người/căn, kỳ, thời gian áp dụng, giá cố định hoặc khoảng và trường trích nguồn. Chỉ so hai giá cùng đối tượng và kỳ. Bộ đọc số chỉ chuẩn hóa số và đơn vị. Dùng dữ liệu có cấu trúc của nguồn khi có căn cứ. Chỉ dùng model xử lý nghĩa mơ hồ nếu quyền nguồn cho phép. Không đủ bằng chứng thì ghi rõ phần thiếu. Không thêm danh sách cụm từ ngoại lệ.

**Kiểm thử cần khóa.** Đổi trật tự và cách diễn đạt giữ nguyên nghĩa. Thêm phí hoặc tiền cọc riêng không được biến tiền thuê đã rõ thành mâu thuẫn. Giá chỉ theo người hoặc ưu đãi ngắn hạn không được tự đạt trần cả phòng. Kiểm cả Top 5 và lý do từng tiêu chí.

## 3. P01 có thể chờ một câu hỏi đã bị loại

[Trước khi lọc câu hỏi](../backend/app/chat.py#L554) · [Quyết định chờ](../backend/app/chat_research.py#L91)

Giữ cùng pending_search, ngân sách 4 triệu đã có trong hồ sơ và GeminiReply CONTINUE. Không có đề xuất câu hỏi thì hàm trả lệnh tìm với ID ban đầu. Khi có đề xuất hỏi lại budget.max đã giải quyết, dù không còn câu hỏi hiển thị, question_proposed vẫn đúng. Hàm trả trạng thái chờ không có waiting_for và không tạo lệnh tìm. Đây là kiểm tra hàm, chưa đo số job qua DB.

**Đề xuất.** Tách quyết định tìm, chờ làm rõ và hoãn khỏi việc model có sinh câu hỏi. Kiểm tra sau khi ghi và xác thực phản hồi. Chờ làm rõ phải có thông tin cần làm rõ hiển thị cho người dùng. Nếu quyết định mâu thuẫn, báo trạng thái rõ ràng, không tự suy ra đồng ý tìm từ câu hỏi bị loại. Test tích hợp cần xác minh receipt, version snapshot, retry cùng ID, hoãn 0 job và cho tìm đúng 1 job.

## 4. Ưu tiên mềm làm hẹp nguồn từ đầu

[Đọc loại nhà](../backend/app/listing_evidence.py#L201) · [eno.vn](../backend/app/research_eno.py#L126) · [HelpRent](../backend/app/research_helprent.py#L159) · [Cần Thơ Land](../backend/app/research_cantho_land.py#L38)

Ghi lại đối số HTTP của eno.vn khi chỉ đổi strength của APARTMENT. HARD và SOFT đều gửi subcategory=apartment-rental. HelpRent cũng lọc căn hộ và quyết định nới giá mục tiêu theo số thẻ trước khi đọc chi tiết. Với chỉ mục có cả phòng và căn hộ, Cần Thơ Land chọn được trang khi chỉ yêu cầu ROOM nhưng không chọn được khi bỏ trống hoặc chấp nhận cả hai loại.

**Đề xuất.** Truyền cả mức ràng buộc vào kế hoạch. Chỉ lọc cứng khi nguồn ánh xạ chính xác điều kiện bắt buộc. Ưu tiên mềm có thể dẫn hướng lượt đọc đầu nhưng phải giữ nhánh rộng trong ngân sách. Mỗi nguồn công bố phạm vi, danh mục hỗ trợ và quyền sử dụng. Thử nguồn có năm thẻ rỗng sau xác minh, nhiều loại và không nêu loại.

## 5. Hai cách điều phối đang dùng hai bộ quy tắc

[Baseline](../backend/app/research_pilot.py#L602) · [Nguồn thử nghiệm](../backend/app/research_scheduler.py#L224) · [Bổ sung Top](../backend/app/research_scheduler.py#L158)

Cùng một tin ở Huế có thời điểm quan sát, đúng khu vực, giá chưa chắc chắn. Baseline cho 0 tin vào danh sách chính, luân phiên và thích ứng cho 1. Hai nguồn địa phương mới chỉ nằm ở baseline. Chênh lệch số thẻ không chứng minh điều phối nào tốt hơn.

**Đề xuất.** Dùng chung tập nguồn, quyền đọc, ngân sách, khử trùng, kiểm chứng và chính sách Top 5 cho đối chứng thuật toán. Khi cùng tập quan sát, kết quả phải giống nhau. Chỉ thay thứ tự hành động. Tách đánh giá sản phẩm cũ và mới khỏi phép đo riêng thuật toán.

## Những giới hạn cần giữ

Trong các đường chat đã xem chưa thấy so từ khóa tiếng Việt trực tiếp để quyết định dừng hỏi, lưu mặc định hay gán HARD. Vẫn cần kiểm thử ngữ nghĩa model riêng. Giữ kiểm chứng quyền, bằng chứng, version, chống trùng, giới hạn lượt đọc và danh sách miền được phép. Tên trường và tuyến URL riêng của nguồn thuộc adapter. Lớp bản đồ offline chỉ phủ trung tâm Hà Nội, dữ liệu xem trước không phải bằng chứng trộn tin vào chat thật.
