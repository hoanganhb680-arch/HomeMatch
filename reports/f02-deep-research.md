# F02 · Đo chất lượng tìm trọ quanh PTIT Hà Đông

## Kết quả ngày 08/12/2026

Hai trần tiền thuê được chạy trên cùng dữ liệu của Trọ Hà Nội. Một bộ nhớ tạm trong tiến trình giữ phản hồi HTTP để chạy lại cách chọn cũ và mới. Tổng cộng 14 URL khác nhau, gồm trang trường và 13 trang chi tiết. Đọc theo yêu cầu, chỉ giữ kết quả chấm và liên kết công khai. API tìm kiếm công khai của eno.vn cũng được kiểm tra qua giao diện. [Trang PTIT](https://trohanoi.com/gan-ptit-ha-dong) · [Hướng dẫn cho AI của Trọ Hà Nội](https://trohanoi.com/llms-full.txt) · [MCP eno.vn](https://eno.vn/developers/mcp)

| Trần thuê/tháng | Thẻ trên trang trường | Thẻ qua kiểm tra giá | Có giá tháng đối chiếu được trước → sau | Có trích giá từ mô tả, ngày đăng và địa chỉ trong phản hồi trước → sau | Phòng xác minh đủ |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 triệu | 17 | 3 | 1 → 1 | 0 → 1 | 0 |
| 5 triệu | 17 | 13 | 3 → 3 | 0 → 3 | 0 |

Ở 4 triệu, đầu mối tốt nhất là ngõ 68 Triều Khúc, 3,8 triệu/tháng, đăng 29/11. Ở 5 triệu, nguồn còn đưa hai tin Miếu Đầm vào trang trường. Chưa có căn cứ để kết luận chúng là hai phòng độc lập, nằm trong bán kính 3 km hay còn trống. Một ngày đăng mới hơn giúp chọn thứ tự đọc nhưng không chứng minh tin vừa được chủ nhà xác nhận. [Tin Triều Khúc](https://trohanoi.com/ha-noi/thanh-xuan/cho-thue-can-1n1k-tai-ngo-68-trieu-khuc-gia-3-8-trieu.bae675079ef0) · [Tin 116 Miếu Đầm](https://trohanoi.com/ha-noi/nam-tu-liem/cho-thue-chung-cu-mini-bep-rieng-tai-116-mieu-dam-gia-4-3-trieu.2b9e55fb19ef)

Trọ Hà Nội mô tả bản đồ là gần đúng. Điểm do nguồn cung cấp cho tin ở ngõ 68 Triều Khúc và tin ở 460 Khương Đình chỉ cách nhau khoảng 18 m. Giao diện hiện trích dẫn giá, địa chỉ theo tin và liên kết xem tuyến đến đúng cơ sở trường. Khoảng cách thực tế, tổng phí và tình trạng phòng vẫn đang chờ xác minh. [Google Maps URLs](https://developers.google.com/maps/documentation/urls/get-started)

## Quyết định cho bộ tìm kiếm

- Kiểm tra đồng thời các tin trong ngân sách đọc. Với cùng mức bằng chứng, ưu tiên ngày đăng gần nhất rồi mới tới giá. Đọc tối đa 15 trang chi tiết của trang trường và 5 ID từ eno.vn mỗi lượt, chỉ đọc một lần cho mỗi ứng viên trong một nguồn. Tin có giá trên thẻ nhưng thiếu đối chiếu trong mô tả vào nhóm cần kiểm tra.
- Giá trên thẻ, giá trong dữ liệu Offer và số tiền trích từ mô tả phải nhất quán khi nguồn có các trường tương ứng. Tin đã bị gỡ hoặc nguồn báo ngừng chào thuê bị loại. Lỗi mạng tạm thời chỉ để lại bằng chứng ở mức thẻ. Với eno.vn, kiểm tra giá, loại tin, ID, URL và trạng thái từ API chi tiết trước khi nâng hạng. Tín hiệu Facebook do nhà xuất bản ghi là xuất xứ của tin.
- Bước có giá trị nhất cho độ phủ là mở một nguồn tại chỗ đã đồng ý chia sẻ ở khu PTIT. Dữ liệu tối thiểu gồm mã phòng ổn định do nguồn cấp, giá cả phòng, phí bắt buộc, vị trí có độ chính xác khai báo, ngày vào ở, lần xác nhận còn phòng và thời điểm rút tin. Có thể tiếp nhận từ người đăng qua nhóm Facebook có quyền chia sẻ. Đo số **phòng độc lập còn thuê được** nguồn này bổ sung so với tìm web công khai. Hiện chưa có nguồn đối tác đã cấp dữ liệu như vậy. [Chính sách thu thập của Meta](https://about.fb.com/news/2021/04/how-we-combat-scraping/)

## Đối chứng với hai chế độ Deep Research

ChatGPT cho chọn nguồn và trả báo cáo có trích dẫn. Gemini lập kế hoạch, tìm nhiều vòng và tổng hợp kết quả. Lợi thế HomeMatch cần chứng minh là giải đúng các ràng buộc của từng người thuê trên từng phòng còn khả dụng. Số trang đọc và độ dài báo cáo không đo trực tiếp kết quả thuê. [OpenAI](https://help.openai.com/en/articles/10500283-deep-research-in-chatgpt) · [Google](https://gemini.google/overview/deep-research/)

1. Chạy cùng đề, cùng buổi, cùng tập quyền truy cập công khai trên ba sản phẩm. Dùng đúng chế độ Deep Research của hai ứng dụng. Lưu cả báo cáo gốc, thời điểm, thời gian chạy, chi phí và kết quả rỗng. Với nguồn đối tác, chạy thêm một nhánh riêng để biết mức tăng đến từ dữ liệu hay cách chọn phòng.
2. Chuẩn bị trước các tình huống độc lập theo khu và ngày tìm, ví dụ giá thuê so với tổng chi, số người, ngày vào và tuyến đến đúng cổng trường. Hai trần tiền trong lần thử này dùng chung một trang trường nên chỉ là khảo sát độ nhạy, chưa phải hai mẫu độc lập để suy rộng.
3. Trộn kết quả, ẩn tên hệ thống, chấm bằng cùng tiêu chí và lưu nguồn cho từng nhận định. Chỉ gán VERIFIED khi đối chiếu được tất cả ràng buộc bắt buộc và tình trạng còn phòng tại thời điểm chấm. Cùng một phòng qua nhiều đường dẫn chỉ tính một lần. Chỉ cấp cùng mã phòng khi có căn cứ nhận dạng. Thông tin còn thiếu nhận UNVERIFIED. Tin trái điều kiện bắt buộc nhận VIOLATES_HARD. Người chấm đánh giá riêng từng kết quả trong tối đa năm dòng được đề xuất. [TREC RAG về đánh giá bằng chứng và trích dẫn](https://trec.nist.gov/data/rag2024.html)
4. So số phòng VERIFIED khác nhau trên mỗi đề, số tin vi phạm điều kiện bắt buộc, số chưa xác minh và số vị trí đã dùng. Công cụ tính chênh lệch từng cặp trên các đề đủ cả ba báo cáo. Bootstrap theo đề độc lập. Chỉ kết luận hơn một đối thủ khi khoảng tin cậy 95% của chênh lệch số phòng xác minh nằm trên 0 và các ca vi phạm HARD không tăng. Báo cả tỷ lệ lượt thiếu kết quả và độ phủ trên hợp các phòng mà người chấm xác minh, để tránh thắng nhờ bỏ qua các đề khó.

Chạy tại thư mục gốc:

```powershell
python tools/f02_compare.py reports/f02-ptit-judgments.jsonl --systems HomeMatch ChatGPT-Deep-Research Gemini-Deep-Research
```

Mỗi dòng JSONL có `case_id`, `system`, `status` và danh sách `rows` theo thứ tự gốc. Mỗi phòng VERIFIED cần `unit_id` do người chấm thống nhất và `source_url`. Lượt chưa chạy có thể để thiếu, hoặc ghi UNAVAILABLE khi lỗi truy cập. Lượt thực sự trả rỗng ghi OK với danh sách rỗng. Hai lượt pilot hiện có 0 đề đủ cả ba báo cáo.

Kiểm tra quyền truy cập trực tiếp trong phiên này: công cụ trình duyệt báo “Local browser access is unavailable for this chat”. Ứng dụng Gemini trên Windows mở được nhưng menu công cụ trong phiên khách hiển thị “Sign in to try tools”. Chưa có báo cáo từ giao diện Deep Research của sản phẩm nào. Lượt tìm HomeMatch dùng HTTP và MCP công khai, không gọi Gemini.
