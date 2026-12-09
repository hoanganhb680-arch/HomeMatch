# F02 · Chat, bản đồ và tiến độ tìm nhà

Ngày 08/12/2026. Thiết kế phản hồi cho quá trình tìm nhà ở Hà Nội, bổ sung [kế hoạch F02](f02-plan.md) và [gate nguồn](../reports/f02-source-poc.md).

## Nghiên cứu giao diện

| Sản phẩm | Mẫu tương tác áp dụng vào HomeMatch |
| --- | --- |
| ChatGPT Deep Research | Người dùng theo dõi tiến độ, có quyền ngắt, và nhận báo cáo có nguồn. Chat giữ trạng thái tóm tắt, còn các mốc thao tác nằm trong panel. [Hướng dẫn](https://help.openai.com/en/articles/10500283-deep-research-in-chatgpt) |
| Gemini Deep Research | Phạm vi tìm rõ trước khi làm và kết quả trở thành báo cáo. HomeMatch hiển thị khu vực và điều kiện của lát cắt thử, sau này lấy từ đúng snapshot hồ sơ của job. [Hướng dẫn](https://support.google.com/gemini/answer/15719111) |
| Google Maps Ask Maps | Chat chỉ dẫn tới địa điểm trên bản đồ, cho phép tiếp tục khám phá theo ngữ cảnh. HomeMatch liên kết hai chiều bằng ID của tin. Chọn thẻ để định vị hoặc chọn ghim để xem thẻ tương ứng. [Ask Maps](https://blog.google/products-and-platforms/products/maps/ask-maps-immersive-navigation/) |
| Perplexity, Claude và Copilot Researcher | Các bước tìm/đọc được tổng hợp thành kết quả có căn cứ. HomeMatch mở lý do khớp hoặc phần cần xác minh theo từng tin. Khi có job thật, nguồn và thời điểm quan sát đi cùng sự kiện. [Perplexity](https://www.perplexity.ai/en-GB/hub/blog/introducing-perplexity-deep-research) · [Claude](https://support.claude.com/en/articles/11095361-when-should-i-use-web-search-extended-thinking-and-research) · [Copilot](https://support.microsoft.com/en-gb/microsoft-365-copilot/get-started-with-researcher-in-microsoft-365-copilot) |
| Zillow | Map và danh sách là hai cách nhìn cùng kết quả. Mobile dùng bảng trượt bản đồ thay vì nén hai cột. [Map search](https://www.zillow.com/news/new-draw-your-own-search-on-zillow-com/) |

## Lát cắt giao diện

1. Trong môi trường fixture, người dùng chọn **Xem thử tìm nhà** từ chat, thấy nhãn **Dữ liệu mô phỏng** ở chat và panel. Một dòng sự kiện mẫu phát từng mốc tìm, đọc và đối chiếu. Người dùng có thể dừng. Kết quả mẫu không ghi vào lịch sử hoặc hồ sơ.
2. Panel trên desktop gồm bản đồ tương tác, số điểm theo trạng thái, chi tiết điểm đang chọn và tiến độ gọn. Mở rộng bằng panel hiện có. Ghim đang đọc, khớp, cần xác minh có nhãn riêng. Điểm chỉ biết đến khu vực có vòng xấp xỉ. Tin không có vị trí vẫn có thể hiện trong phần cần xác minh. Tin đã loại không nằm trên bản đồ mặc định. Pan/zoom do người dùng giữ quyền điều khiển. Nút **Toàn cảnh** đặt lại khung, không kéo camera ở mỗi sự kiện.
3. Chat giữ mốc hiện tại và thẻ kết quả. Chỉ nhóm đã đối chiếu khớp vào phần ưu tiên. Giữ riêng tin cần xác minh và lý do. Khi bấm **Xem trong chat** từ map, chuyển tới thẻ tương ứng; mobile đóng bảng trước. Nếu nền bản đồ lỗi vẫn giữ ghim và kết quả.
4. Dùng Leaflet với nền địa lý OpenStreetMap cho preview local, tải khi người dùng mở bản đồ. Tuân thủ attribution, chỉ tải tile theo viewport, dùng cache mặc định trình duyệt. Trước khi triển khai thật cần cấu hình tile provider phù hợp tải và chính sách dữ liệu. [Leaflet](https://leafletjs.com/reference-versions.html) · [Tile Usage Policy](https://operations.osmfoundation.org/policies/tiles/)

## Nối job khi nguồn qua gate

- Server trả receipt và `job_id`, giữ snapshot và hai version. Màn hình chuyển sang trạng thái đang tìm từ receipt. Trạng thái mở lại được đọc bằng `job_id`, tiếp lại từ sequence đã biết và bỏ qua sự kiện trùng.
- Cùng một event cập nhật timeline, điểm và thẻ. Backend sở hữu trạng thái, độ chính xác vị trí, kết quả đối chiếu, thứ tự shortlist và căn cứ. Frontend không xếp hạng từ các ghim, lấy dữ liệu từ câu chat hoặc suy ra mức độ hoàn thành từ timer.
- Sự kiện lỗi từng nguồn giữ kết quả từ nguồn còn lại. Trạng thái kết thúc phân biệt hoàn tất, dừng, lỗi, không có tin khớp và hồ sơ đã đổi. Độ phủ gồm khu vực/nguồn thực sự đã thử. Vị trí gần đúng không được dùng để kết luận thời gian di chuyển.

## Kiểm chứng

- Kiểm thử trình duyệt cho ghim xuất hiện trước khi hoàn tất, thẻ chỉ xuất hiện sau đối chiếu, lựa chọn hai chiều, stop, cô lập chat, mobile và nền bản đồ lỗi.
- Giữ test F01 và màn đối chiếu tin cũ. Kiểm tra nhãn mô phỏng, mạng riêng hai preview và hiện trạng cổng 3030.
