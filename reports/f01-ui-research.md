# F01 · Chat tự do và hồ sơ người thuê có thể sửa ngay

Ngày đối chiếu 08/12/2026. Phạm vi gồm hội thoại tiếng Việt, hồ sơ của đợt tìm, chỉnh thủ công và lịch sử trên bản Aqua Calm.

## Điều đáng áp dụng

Người thuê có thể nói nhiều điều trong một tin. F01 cần nhận ngay tin đó, cho thấy giá trị nào thực sự đã được lưu và để người thuê sửa đúng chỗ. Ba bước này quan trọng hơn việc thêm một màn chọn tiêu chí. Mẫu rõ nhất trong phiên kiểm thử là câu “Gò Vấp, tối đa 5 triệu”, vốn chứa đủ dữ liệu để cập nhật hai mục trong một lần.

| Bằng chứng | Quyết định cho F01 |
| --- | --- |
| Zillow cho người mua và người thuê đặt câu hỏi bằng ngôn ngữ tự nhiên. Redfin hỗ trợ trao đổi nhiều lượt trên iPhone. Ở Việt Nam, Chuvio mô tả việc nhập nhu cầu bằng lời để điền bộ lọc. [Zillow AI mode](https://www.zillow.com/news/how-zillows-new-ai-mode-works-throughout-the-real-estate-journey/) · [Redfin iOS](https://www.redfin.com/news/conversational-search-is-now-available-on-the-redfin-iphone-app/) · [Chuvio](https://bandonhao.com/gioi-thieu) | Composer là điểm bắt đầu. Một tin có thể chứa nhiều tiêu chí. Lần tìm trống cũng cho phép nhập trực tiếp. |
| Zillow quan sát khoảng 65% truy vấn trong sản phẩm AI cho thuê thử nghiệm đã có địa điểm cụ thể. Người dùng cũng hỏi về chi phí hằng tháng. Airbnb cung cấp bộ lọc theo nhu cầu để thu hẹp lựa chọn. [Zillow Rentals](https://www.zillow.com/news/renters-are-talking-the-data-is-hard-to-ignore/) · [Airbnb](https://www.airbnb.com/help/article/479) | Cho người thuê nêu thông tin theo thứ tự riêng. Khi chủ động bấm “Thêm tiêu chí”, họ chọn trường muốn thêm. Tránh tự mở sẵn ngân sách khi họ định sửa khu vực. |
| Baymard quan sát người dùng dễ mất dấu lựa chọn khi không thấy bộ lọc đang áp dụng. GOV.UK hiển thị câu trả lời theo từng dòng với hành động sửa có ngữ cảnh. Microsoft HAX hướng dẫn giảm công sức khi sửa một diễn giải sai của AI. [Baymard](https://baymard.com/research-articles/how-to-design-applied-filters) · [GOV.UK Summary list](https://design-system.service.gov.uk/components/summary-list/) · [GOV.UK Check answers](https://design-system.service.gov.uk/patterns/check-answers/) · [Microsoft HAX](https://www.microsoft.com/en-us/haxtoolkit/guideline/support-efficient-correction/) | Từng dòng cho thấy tên trường, giá trị, phạm vi và nút “Sửa”. Sau lượt chat có lưu, “Xem nhu cầu” mở hồ sơ hiện hành. |
| Trong báo cáo Mỹ mà Zillow dẫn, 81% người thuê có dùng web di động và 73% có dùng app. W3C hướng dẫn quản lý focus của modal và công bố trạng thái cập nhật. [Zillow về tìm nhà trên di động](https://www.zillow.com/news/rental-search-has-evolved/) · [W3C modal dialog](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/) · [WCAG status messages](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html) | Mobile có bảng nhu cầu mở theo yêu cầu, lề đọc 12–16 px và hàng chỉnh sửa chạm được. Thông báo lưu tức thời đi cùng nhãn bền vững trong lịch sử chat. Đóng bảng trả focus về nút mở. |

Đây là đối chiếu mẫu sản phẩm và hướng dẫn thiết kế. Chuvio là mô tả của nhà cung cấp. Dữ liệu Zillow phản ánh mẫu tại Mỹ. Nghiên cứu Baymard thuộc thương mại điện tử. Các nguồn giúp chọn phương án để thử với F01. Hiệu quả với người thuê Việt Nam cần đo qua phiên dùng thử thực tế.

## Kiểm thử trước và sau trên UI

Dùng Chromium qua Playwright, phiên fixture Bình, dữ liệu thử tại localhost:13032, PostgreSQL thực, Gemini 3.1 Flash-Lite. Hai lần gửi câu cùng nội dung dùng hai đợt tìm mới để tránh ảnh hưởng kế thừa. Kiểm tra tin hội thoại, chi tiết run và hồ sơ từ cùng phiên đăng nhập.

| Tình huống | Trước hoặc lỗi phát hiện | Sau |
| --- | --- | --- |
| Gửi “Lần này mình cần thuê ở quận Gò Vấp, ngân sách tối đa 5 triệu mỗi tháng.” | Model nói đã ghi nhận, 1 request model, 0 tool, version đợt tìm vẫn bằng 0. | 2 request model, 1 lần gọi cập nhật, 1 receipt cho `location.area` và `budget.max`, không fallback. Có thể mở lại hồ sơ từ tin trả lời. |
| Sửa ngân sách rồi hỏi lại mức đang lưu | Câu hỏi chỉ để đọc lại hồ sơ được trả lời đúng nhưng model hỏi lại cả loại nhà lẫn thời điểm chuyển vào. | Sau khi sửa hướng dẫn phân biệt tra cứu với khai thác nhu cầu, cùng câu hỏi được trả lời “5,5 triệu mỗi tháng”, kết thúc ngay. Mỗi lượt tra cứu dùng 1 request model, 0 tool. Hai version giữ nguyên 0 và 2, nhãn chưa thay đổi vẫn đúng sau reload. |
| Sửa thủ công | Nút sửa chung chọn sẵn một trường nếu đã có dữ liệu. Người thuê phải đoán cách sửa mục khác. | Mở đúng dòng ngân sách, sửa từ 5 lên 5,5 triệu, tải lại vẫn đúng. “Thêm tiêu chí” mở danh sách chọn và có thể hủy. Lịch sử mở được bản xem trước khôi phục. |
| Màn hình hẹp | Ở 390 px, tiêu đề có lề nhưng nội dung hồ sơ và nút thêm sát mép. | Căn lại lề. Kiểm tra ở 320, 390, 768 px đều có độ tràn ngang 0 px ở cả trang và hộp thoại. Mở sửa bên trong cùng bảng, đóng bằng Escape trả focus về “Nhu cầu”. Desktop kiểm tra ở 1440 px. |

Tổng cộng 5 HTTP request tới Gemini cho 4 lượt kiểm thử, tính cả lần tái hiện lỗi. Các lượt check UI và hồi quy còn lại dùng thao tác form hoặc model fixture. Khi tự động hóa ca lưu lại cùng giá trị, phép thử phải đợi phản hồi form trước khi reload. Nếu reload trong lúc đang gửi, UI đưa người dùng vào luồng đối soát thao tác đang chờ.

## Bằng chứng tái kiểm tra

- Frontend production build bằng Docker, gồm TypeScript check. Dùng `HOMEMATCH_TEST_URL=http://localhost:13033` và `npm run test:e2e` trên bản fixture riêng. 14 ca đạt, gồm gửi tin tự do đầu tiên, đổi hội thoại, receipt sau mất SSE, Stop, sửa khi conflict, lịch sử và khôi phục, ownership, cài đặt memory và focus trên mobile.
- Backend chạy `python -m pytest -q -m "not live"` trong image với PostgreSQL thử riêng và FalkorDB local. 105 ca đạt, 1 ca live tách khỏi lệnh. Đây là hồi quy tự động riêng với các lượt Gemini ở bảng trên.
- Nhãn lưu trong chat lấy từ receipt cùng tài khoản và run. Nội dung model tự sinh vẫn có thể diễn giải sai ở các cách nói khác. Số lượt live ở đây chỉ kiểm tra hai tình huống, chưa đo độ chính xác hội thoại chung.
- Các kích thước mobile mô phỏng bằng Chromium. Bàn phím ảo iOS/Android, VoiceOver và TalkBack trên thiết bị thật còn cần xác minh.
