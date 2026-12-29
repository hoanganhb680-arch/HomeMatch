# F02 · Chat, bản đồ và tiến độ tìm nhà

Ngày 08/12/2026. Thiết kế phản hồi cho quá trình tìm nhà ở Hà Nội, bổ sung [kế hoạch F02](f02-plan.md) và [danh mục quyền nguồn](f02-source-permissions.md).

## Tìm tin thật từ chat và form

Chat và form tìm tin dùng cùng bảng `research_jobs`. Mỗi job có chủ sở hữu, snapshot hồ sơ, hai version, trạng thái và thời hạn. Form gửi `POST /v1/research/jobs?search_id=…` với `request_id`, `expected_versions` và các trường muốn ghi đè riêng cho lần tìm. Cùng request ID và payload trả lại job đã tạo. `GET /v1/research/jobs` theo đợt tìm có phân trang. Đọc chi tiết bằng `GET /v1/research/jobs/{id}`; thao tác `POST` tại `/cancel` và `/refresh` dành cho chủ sở hữu.

Từ bản local 24/12/2026, panel có thể đối chiếu lại từng tin khi hồ sơ thay đổi. Chi tiết job STALE vẫn ẩn báo cáo và chỉ thêm `can_reassess` khi có dữ liệu đủ phiên bản để thử. `POST /v1/research/jobs/{job_id}/reassess` nhận `expected_versions` gồm persistent và current_search. Máy chủ lấy ngữ cảnh và chủ sở hữu từ phiên và job, kiểm tra snapshot, truy vấn cũ, chính sách bằng chứng, thời gian quan sát và tính duy nhất trong lần công bố. Bước này chỉ dùng các quan sát đủ điều kiện từ hai nguồn công khai được hỗ trợ. Bản cũ thiếu metadata, tin ngoài quyền, nhóm gộp mơ hồ và tin hết hạn cần đọc lại.

Kết quả 200 gồm source_job_id, source_versions, versions, expires_at, same_inputs, skipped, conditions và assessments. Mỗi tin được tính lại theo hồ sơ đang lưu, bỏ ghi đè của form cũ. Danh sách có thể nêu cả tin đã bị loại. Không tạo job, không kéo dài TTL, không gọi model, không xếp thành Top 5 mới. 403 khi khác chủ, 409 khi lệch hồ sơ hoặc cần cập nhật nguồn. UI giữ đường tìm lại và chỉ trình bày kết quả theo đúng tài khoản, job, hai version và thời hạn.

Khi adapter đọc xong một nguồn, UI nhận tên nguồn, số thẻ đã xét hoặc trạng thái lỗi. Hủy trong lúc đọc chặn công bố, hủy coroutine đọc và giữ lịch sử dừng. Khi hồ sơ thay đổi, giao diện ẩn báo cáo cũ. Hết thời hạn cache 24 giờ, người thuê có thể tìm lại từ hồ sơ hiện hành. Tìm lại giữ các trường form đã chủ động sửa ở lần trước.

Bản đồ mẫu hiển thị các ghim tổng hợp. Nút **Bản đồ và đường đi** ở mỗi tin trong chat và màn Đối chiếu mở danh sách thật của lượt tìm. Reader đọc `about.geo` kiểu `GeoCoordinates` trên chính căn cho thuê trong JSON-LD. Ghim của bên đăng luôn có nhãn gần đúng. Tin cũ và nguồn thiếu tọa độ vẫn có thể tra địa chỉ hoặc đặt ghim thủ công. Người thuê có thể xem toàn bộ ghim, đổi phòng và giữ cùng điểm đến, phương tiện.

### Bản đồ và quãng đường tại Hà Nội

- Leaflet hiển thị lớp tổng quan đóng gói sẵn trong lúc tải. Lớp vector OpenFreeMap Liberty hiển thị đường nhỏ, công trình và số nhà ở nơi OpenStreetMap có dữ liệu. Khi trình duyệt thiếu WebGL hoặc tải vector thất bại, web thử tile OSM theo khung nhìn. Nếu cả hai nguồn đều lỗi, màn hình báo giới hạn vùng phủ của bản tổng quan. [OpenFreeMap](https://openfreemap.org/quick_start/) · [Chính sách tile](https://operations.osmfoundation.org/policies/tiles/)
- Hai API có đăng nhập, `POST /v1/research/map/places` và `POST /v1/research/map/route`, chỉ phục vụ thao tác trên bản đồ. Photon trả các ứng viên trong khung tìm Hà Nội. Người dùng chọn kết quả hoặc tự đặt ghim. Tuyến Valhalla dùng hai tọa độ theo đúng thứ tự và costing theo phương tiện. API trả hình tuyến, độ dài, thời gian và khoảng cách từ từng ghim tới đầu hoặc cuối hình tuyến. Khi đổi đầu vào, UI chỉ vẽ kết quả của truy vấn mới. [Photon](https://github.com/komoot/photon) · [Valhalla](https://valhalla.github.io/valhalla/api/route/api-reference/)
- Bản local dùng dịch vụ công cộng giới hạn tần suất, không gọi Gemini để tra bản đồ. Có thể cấu hình `F02_PHOTON_URL` và `F02_VALHALLA_URL` trỏ tới dịch vụ riêng. Thời gian là ước tính theo mạng đường. P02 giữ thứ hạng gốc, vì người dùng có thể đang so hai ghim tự chọn. Chưa đo sai số so với hành trình thực địa hoặc dữ liệu giao thông giờ cao điểm. [Điều kiện sử dụng máy chủ thử Valhalla](https://valhalla.github.io/valhalla/start/introduction/)

Kiểm thử trên stack local bằng `LIVE_MAP_PROVIDERS=1`, `HOMEMATCH_TEST_URL`, `DEMO_PASSWORD` và `npx playwright test tests/journey-live.spec.ts` trong thư mục `web`. Ca live tạo một chat và một lượt tìm form, sau đó tra địa danh công cộng và đổi tuyến trong UI. Bộ kiểm tra hợp đồng offline ở `backend/tests/test_research_geo.py`.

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
