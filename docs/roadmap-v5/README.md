# HomeMatch v5 · Hồ sơ duyệt M0, M0.2 và M0.5

Bản mẫu mở ở [127.0.0.1:13055](http://127.0.0.1:13055/). Ứng dụng mặc định ở cổng 3030 vẫn là Decision-7. Mục đích là duyệt thao tác và biên giao việc trước khi nối tài khoản và lưu bền. Mã thử nằm ngoài hai ứng dụng phát hành.

[Báo cáo và số đo](../../reports/roadmap-v5/README.md) · [Ma trận 42 ca](matrix.md) · [Mốc đối chứng](../../reports/roadmap-v5/baseline.json)

## M0 · Tách dữ kiện đã biết khỏi phần phải kiểm lại

Điểm xuất phát là commit 793f24ad94bfb41cdaa0067426617bb92e516ef0, xem [báo cáo gốc](../../reports/f02-tradeoffs/regression-20261226.md). Chốt cả commit, hai lockfile, cấu hình công khai, quyền nguồn và giới hạn đọc. Không lưu .env, token, hồ sơ hoặc lịch sử thật. Khi đổi nhánh, xác minh cùng Git object trước khi đối chiếu. Nếu thiếu lịch sử Git thì khôi phục commit chuẩn, không tự tạo mốc mới.

### Quyền dữ liệu cho vòng duyệt

| Đầu vào | Trong bản mẫu | Điều kiện cho tích hợp thực |
|---|---|---|
| Năm phòng tổng hợp | Duyệt, chọn, tính phí và so sánh. Tọa độ mẫu, một phòng thiếu ghim, một phòng trọn gói. | Không xuất bản thành tin thật, không đánh giá độ phủ thị trường từ đây. |
| Ảnh minh họa | Tệp trong static/photos, tên tệp là ID ảnh từ images.unsplash.com/photo-{ID}. [Giấy phép](https://unsplash.com/license). | Không tái sử dụng để thay ảnh thiếu ở tin ngoài. |
| Bản đồ | Dùng lại bản tổng quan OSM và Leaflet có sẵn, ghi nguồn trên bản đồ. | Kiểm độ chính xác ghim, điều khoản nhà cung cấp và chi phí trước khi dùng để đi xem. |
| Trọ Hà Nội, eno, HelpRent, Cần Thơ Land, Hausto | Không gọi bằng prototype. Kế thừa phạm vi và hạn trong [sổ nguồn](../f02-source-permissions.md). | Kiểm riêng quyền khám phá, đọc, lưu, hiển thị, ảnh và tần suất cho từng nguồn. Không tự cấp quyền đọc định kỳ. |
| Mwmbl, SearXNG, Facebook, GiayToNha | Không cấp thêm quyền. Link chưa đủ căn cứ để đọc nội dung. | Workspace và quyền theo căn khi có đối tác. Không tự động lấy bài nhóm. |
| Người duyệt tự nhập | Tin tự thêm và lịch chỉ ở localStorage theo origin. Không chuyển vào Qwen. Câu hỏi và thay đổi phí của phòng mẫu đi đến Qwen trên máy. | Không nhập thông tin riêng tư. Chưa có tài khoản trên bản mẫu. Không dùng chung trình duyệt cho dữ liệu nhạy cảm. |

Phân loại sai số ở lần thu mới theo từng căn và phương án giá. Lưu mã lý do, phạm vi và thời điểm quan sát trong TTL. Nếu nguồn thiếu phí, giữ cận dưới và đề xuất câu hỏi. Nếu nguồn có nhưng reader bỏ sót, so đoạn bằng chứng với kết quả đọc. Nếu sai đơn vị hay nhầm căn, cách ly kết luận trước khi xếp hạng. Nếu nguyên nhân là bộ chấm, chấm lại độc lập theo cùng bằng chứng. Thiếu địa chỉ thì để ở danh sách. Không định vị cửa nhà từ tâm khu. Chưa có bằng chứng tách được bao nhiêu trường hợp thuộc từng nguyên nhân trong 25 vị trí lịch sử.

### Giao thức đo

- Tập đã dùng trong repo chỉ là hồi quy. 12 dev và 36 holdout cũ của F02 dùng [pool.py](../../reports/f02-decision/pool.py), [grade.py](../../reports/f02-decision/grade.py) theo đúng commit. Không dùng holdout cũ làm bằng chứng phát hành v5.
- Tách trước theo họ nhu cầu, cùng căn, tin đăng lại và nguồn liên quan. Mẫu mới F04 cần 12 dev và tối thiểu 24 họ giữ riêng. Bộ điều phối cần 24 họ hội thoại riêng gồm đơn mục tiêu, đa mục tiêu và phục hồi. Người giữ đáp án độc lập chốt mã băm, quyền nguồn, điều kiện đủ và cờ không rõ trước khi mở thử. Chưa nhận được tập kín hay người chấm. Không dùng năm phòng minh họa làm tập kín.
- Đo F02 bằng số căn phân biệt có bằng chứng bắt buộc, số vi phạm, tin thiếu và chi phí cùng hạn mức. F04 đo khả năng giữ ít nhất một căn hợp lệ trong hai vị trí ưu tiên với cùng số câu hỏi. Đo điều phối bằng tỷ lệ hoàn tất mọi mục tiêu được phép, sai đích, số lượt vô ích, thời gian và chi phí. Không suy rộng p95 của mẫu nhỏ.
- Không chuyển mặc định nếu còn lỗi quyền, lặp ghi, lộ kết quả cũ, false HARD hoặc suy giảm nhóm bảo vệ. Biến thể phức tạp hơn cần cận dưới 95% của chênh lệch ghép cặp theo họ lớn hơn 0 và không tăng ngân sách.

## M0.2 · Quyền của Agent và bộ thực thi

```mermaid
flowchart LR
  Chat[Yêu cầu bằng lời] --> Agent[HomeMatch Agent]
  Agent --> |Đề xuất mục tiêu và đối tượng| C[Coordinator]
  UI[Thao tác rõ trên web] --> |Không cần gọi model| Service[Dịch vụ nghiệp vụ]
  C --> |Phạm vi và hạn mức| H[Harness theo yêu cầu]
  H --> F01[F01 · MCP]
  H --> F02[F02 · A2A]
  H --> Service
  F01 --> Receipts[Kiểm phiên bản, biên nhận và bằng chứng]
  F02 --> Receipts
  Service --> Receipts
  Receipts --> View[Chat và UI]
```

Sơ đồ là đích tích hợp. Vòng duyệt dùng Qwen thật cho quyết định đọc, kho giả lập cho phòng và máy trạng thái trong một tiến trình. F01 và F02 được kiểm qua đường hiện hữu riêng. Không có quyền ghi hồ sơ, nhắn chủ trọ, đặt lịch hai chiều hay nạp lịch sử thật vào Agent mẫu. Nút bấm rõ nghĩa cập nhật trực tiếp trạng thái cục bộ. Lệnh AI thuần đọc đi qua POST /plan.

| Ranh giới | Bất biến kiểm được |
|---|---|
| Gốc | Cùng phiên, mã yêu cầu và payload dùng chung lượt xử lý trong cửa sổ đối soát. Đổi nội dung với cùng khóa trả 409. Ý định mới có khóa mới. Cookie thử chỉ cô lập lượt đọc, không thay cơ chế xác thực thật. |
| Cấp việc | Backend xác định phạm vi, đối tượng hợp lệ, quyền đọc, mã thao tác, ngân sách và hạn. Đồ thị từ chối thiếu phụ thuộc, tên trùng, chu trình và mục tiêu lặp trên cùng đường. Không gửi URL do model chỉ định. |
| Trước và sau bước | Chủ thể, ngữ cảnh, snapshot, hai version và epoch còn đúng. Bằng chứng cùng tài nguyên và đúng tập đối tượng. Kết quả đã nhận chỉ làm tiếp một lần. |
| Chống lặp | Một lần cấp cho mỗi khóa hiệu ứng và nội dung. Dùng lại kết quả đọc cùng phạm vi. Hủy một người chờ vẫn giữ lượt đọc cho người khác. Mỗi bước dùng ngân sách kể cả lấy lại kết quả. |
| Hạn | Vòng đọc mẫu dành một lượt lập kế hoạch và tối đa ba bước nghiệp vụ trong 10 giây. Không retry ngầm. Giữ nguyên giới hạn Decision-7 cho công việc cũ. Không dùng giới hạn này để quyết định ý định. |
| Trình bày | Mọi căn đã chọn phải có mặt trong kết quả. Phân tích nhiều căn mở bảng, một căn mở chi tiết. Không chọn căn đầu rồi bỏ phần còn lại. Phí chưa rõ khác với phí bằng 0. |

| Trạng thái | Sự kiện và kết quả |
|---|---|
| Đề xuất | Sai quyền hoặc tham chiếu thì từ chối. Thiếu thông tin thì hỏi. Hoãn thì không cấp việc. |
| Đang chạy | Đặt trước hạn mức. Ghi nhận token xử lý. Việc phụ thuộc chờ đủ bằng chứng. |
| Đã nhận | Chủ thể, lease, phạm vi và biên nhận khớp thì công bố một lần. Nếu kết quả thiếu, chặn việc cần phần thiếu và giữ phần đã có. |
| Hủy hoặc không rõ | Dừng trước cấp việc. Hiệu ứng đã commit không bị xóa. Chưa rõ thì đối soát, không phát lại mù. Bản mẫu chỉ mô phỏng hiệu ứng trong kiểm thử. |
| Đóng | Không hồi sinh do polling, mất mạng hay kết quả muộn. Lượt mới do người dùng tạo có quyền chạy. |

### Hợp đồng để nối sau duyệt

Giữ A2A JSON-RPC 2.0 phiên bản truyền 1.0. Dùng messageId cho thông điệp, contextId cho ngữ cảnh, taskId cho vòng đời và operation ID cho hiệu ứng. request id của JSON-RPC chỉ ghép phản hồi. Gửi nền dùng returnImmediately. Khi không biết taskId thì đối soát trước, khi đã biết thì GetTask. Phía chat và HTTP cùng đi qua ResearchA2A.accept. F01 tiếp tục MCP hai tool qua PreferenceService. Không giữ khóa tài khoản lúc đợi model.

[M1a](../../reports/roadmap-v5/group2.md) đã gom chat, form, thử phương án và làm mới qua một đường nhận việc. PostgreSQL lưu bước tiếp theo, hạn mức, khóa gốc, lease và biên nhận. Xem riêng tình trạng hoàn tất tác vụ và độ đầy đủ của báo cáo. Đã đo truy vấn có khóa khi nhiều client chờ. Chưa kiểm toàn bộ SDK hoặc TCK.

## M0.5 · Kịch bản duyệt không hướng dẫn trước

1. Từ trang chủ thử tìm hoặc mở Khám phá. Chọn một ghim, mở chi tiết, hỏi AI rồi Back. Kiểm phòng đang xem và vị trí cuộn.
2. Tìm tin thiếu ghim, thêm phòng ngoài bằng tay, lưu và tải lại trang. Phân biệt ảnh minh họa với dữ liệu nhập.
3. Đặt trần tổng chi 4 triệu, chọn hai phòng, cập nhật phí xe. Giải thích phòng nào vượt trần và khoản nào chưa rõ. Hoàn tác rồi đổi sang trần tiền thuê.
4. Ghi lịch, đổi giờ, hủy và kiểm tra danh sách đã lưu. Lịch cá nhân không phải xác nhận của chủ trọ.
5. Tắt kết nối model hoặc bản đồ. Vẫn phải dùng được danh sách, so sánh và ghi lịch. Kiểm tra từ màn hình hẹp, bàn phím và giảm chuyển động.

Ghi nhận bằng biểu mẫu không kèm dữ liệu riêng gồm mã người thử, loại thiết bị, tác vụ, làm được không trợ giúp, thời gian, điểm vướng, cách hiểu tổng chi và nhầm lẫn về trạng thái xác nhận. Mục tiêu M0 là quan sát 5–8 người vừa tìm phòng, tách khỏi nhóm đánh giá cuối. Chưa tuyển hay liên hệ người khác. Không coi Playwright là người dùng thật.
