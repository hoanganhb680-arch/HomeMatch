# Thẩm định F02 từ góc nhìn người thuê · 24/12/2026

**Phán quyết** — Đủ cơ sở làm thử một luồng tìm và chứng minh được giá, chưa đủ cơ sở chọn model sản xuất hoặc thay lịch tìm. [Kế hoạch cuối](../../docs/superpowers/plans/2026-12-24-homematch-f02-research.md) · [Đề bài, nhãn, prompt và kết quả](final-review-2026-12-24.json).

## 1. Nếu có cùng lượt gọi, giao cho model phần nào?

Không nhập logic từ ứng dụng. Tạo 12 tin tổng hợp mới bằng tiếng Việt với nhãn đặt trước khi chạy, mỗi tin hỏi hai cách tính ngân sách. Với bài thử này, người thuê xét từng tháng trong hợp đồng 12 tháng, tổng gồm phí bắt buộc cố định và loại cọc, dịch vụ tùy chọn, điện nước theo mức dùng. Đây chỉ là giả thiết của bài thử. Không suy ra mặc định cho người dùng thật.

Chạy Qwen3.5-4B Q4_K_M trên RTX 3050 Laptop 4 GB, llama.cpp b13683 Vulkan, một slot, 4.096 context, reasoning off, temperature 0, seed 42, tối đa 96 token sinh, timeout 6 giây sau làm nóng. Cùng tệp trọng số đã kiểm SHA-256 trong [lần đo model](local-model-2026-12-24.md). 48 lượt chấm local, thêm ba lượt làm nóng tổng hợp. Không gọi Gemini.

| Phương pháp | Lượt model | Đúng trên 24 quyết định | Đúng cả hai trên 12 tin | Báo đạt sai | Tổng thời gian gọi sau làm nóng |
|---|---:|---:|---:|---:|---:|
| Model trả quyết định từng phạm vi riêng | 24 | 12 | 4 | 3 | 15,12 s |
| Model trả cả hai quyết định cùng lúc | 12 | 14 | 5 | 4 | 9,84 s |
| Model đọc khoản tiền, tính bằng công thức | 12 | 22 | 10 | 1 | 11,89 s |

Đối chứng trả hai quyết định cùng lúc được thêm sau phép đo đầu để cân bằng số lượt. Nhánh tính toán nhận mô tả và số người, không nhận trần. Tính tiền thuê cộng phí theo phòng cộng số người nhân phí đầu người. Nếu tổng phần đã biết vượt trần thì loại. Khi còn khoản chưa rõ thì chưa cho đạt. Không để model viết hay thực thi công thức. Không sử dụng từ khóa để chấm. JSON kèm phép so sánh và số liệu từng lần.

**Hai thất bại có giá trị hơn điểm tổng.**

- Tin 3 thu 3.500.000 đồng và 140.000 đồng mỗi người. Hai người phải trả 3.780.000 đồng. Model đưa phí vào cột theo phòng, công thức tính 3.640.000 đồng và cho qua trần 3.700.000 đồng. Phải kiểm chứng đơn vị tính của từng khoản ngay trên nguồn.
- Tin 4 nói rõ tiền phòng 3.700.000 đồng nhưng phí dịch vụ chưa rõ. Model bỏ cả tiền phòng. Chỉ nên giữ chưa rõ cho tổng, bảo toàn dữ kiện tiền thuê riêng.
- Ngoài ra ở tin 9, model tự gán phí bằng 0 trong khi phí chưa biết. Dù hai quyết định loại đều đúng do riêng tiền thuê đã vượt trần, dữ kiện trung gian vẫn sai. Vì thế cần chấm cả căn cứ và phán quyết.

Không có xác nhận độc lập của người thứ hai. Hai phán quyết cùng tin có tương quan. Prompt, định dạng và số token giữa các phương pháp có khác biệt. Mẫu ngắn, không có điện nước biến động, ảnh hay chuỗi nhiều đợt thay giá phức tạp. Thử nghiệm ủng hộ việc đầu tư kiểm chứng từng khoản. Chưa chứng minh hiệu năng sản phẩm, thống kê tổng thể hoặc mức tiết kiệm API. Bộ này từ nay chỉ dùng hồi quy.

## 2. Một lượt tìm tiếp nên đổi truy vấn hay lật trang?

Dùng [MCP công khai eno.vn](https://eno.vn/developers/mcp) từ một client độc lập, chỉ đọc. Không lưu văn bản nguồn và thông tin liên hệ. Lấy tối đa 10 thẻ mỗi lượt cho căn hộ thuê theo tháng, so truy vấn chỉ có bộ lọc với bộ lọc kèm mong muốn có ban công. Kiểm lại thành phố và giá tháng trên thẻ. Không quy ID tin thành ID căn.

| Bộ lọc | Chỉ bộ lọc | Thêm truy vấn | ID mới theo truy vấn |
|---|---:|---:|---:|
| Đà Nẵng · 6,5 triệu | 0 | 0 | 0 |
| Hà Nội · 7 triệu | 0 | 0 | 0 |
| TP.HCM · 8 triệu | 10 | 10 | 7 |

Ở lượt đối chứng tiếp theo tại TP.HCM, sau trang đầu cố định, phân trang thêm 10 ID mới và đổi truy vấn thêm 7. Hai nhóm ID mới chỉ trùng một. Nhánh truy vấn có 6 ID riêng và phân trang có 9 ID riêng. Điều này cho thấy hai cách có thể bổ sung cho nhau, chưa kết luận nhánh nào có nhiều phòng tốt hơn.

Đọc kiểm tra riêng 4 ID mới đầu tiên mỗi phương pháp ở lần lấy mẫu thứ ba tại TP.HCM. Có 7 ID riêng sau khử trùng. Trộn thứ tự và ẩn phương pháp tới khi ghi nhãn. Trong tiêu đề và tối đa 880 ký tự đầu được xem, chỉ một mẫu nêu rõ ban công và cả hai nhánh đều có mẫu này. Giá của mẫu đó là mức khởi điểm. Các mẫu khác chỉ được ghi “chưa thấy căn cứ trong phần đã đọc”. Không suy ra không có ban công. Có thể nhận ra nhánh qua câu chữ, cùng một người chấm, chưa phải chấm mù độc lập và chưa xác minh còn trống.

Tổng số lần gọi thành công ở phép thăm dò này là 1 lần xem schema, 12 search_listings và 7 get_listing_details. Bộ lọc category rentals, subcategory apartment-rental, type rent, province theo thành phố, price_max theo bảng, limit 10. Truy vấn bổ sung là “căn hộ có ban công”, trang sau dùng next_offset của lần đầu. Không dò theo nhóm Facebook. Không coi kết quả rỗng ở một nguồn là thiếu phòng tại địa phương.

## 3. Căn cứ độc lập và giới hạn suy rộng

- [Airbnb về địa lý trước xếp hạng](https://arxiv.org/abs/2408.13399) tách quyết định vùng lấy ứng viên khỏi xếp hạng. [Airbnb về đa dạng lựa chọn](https://airbnb.tech/ai-ml/learning-to-rank-diversely/) đánh giá cả danh sách thay vì chỉ điểm từng mục. Ở HomeMatch cần xử lý sai địa bàn và đăng lại trước khi tối ưu thứ tự.
- [Nghiên cứu thực địa của QuintoAndar](https://arxiv.org/abs/2607.14835) báo cáo lợi ích khi dùng ngữ cảnh hội thoại để xếp lại nhà có trong danh mục. Đây là lý do giữ phương án thử cho sở thích mềm. Kết quả trên kho riêng và thị trường khác không chứng minh model local có thể xác minh giá hoặc tự tạo nguồn.
- [FollowIR](https://aclanthology.org/2025.naacl-long.597/) và [tìm kiếm có ràng buộc phủ định](https://aclanthology.org/2025.findings-acl.92/) gợi ý chấm theo thay đổi ý nghĩa. Ví dụ rút yêu cầu gần trường không đồng nghĩa muốn ở xa. [Program of Thoughts](https://arxiv.org/abs/2211.12588) gợi ý tách suy luận khỏi số học. Phép thử 1 kiểm tra chính quyết định này bằng hàm có sẵn.
- [NIST về thiên lệch tập chấm](https://www.nist.gov/publications/bias-and-limits-pooling-large-collections) cho thấy chỉ chấm tập hẹp có thể thiên vị. Bổ sung mẫu ngoài Top 5, ca rỗng và ứng viên chỉ một nhánh tìm thấy. Không ước lượng recall trên toàn thị trường từ những tin đã thấy.
