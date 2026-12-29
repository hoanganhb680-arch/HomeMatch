# Kịch bản Thuyết trình & Phản biện Đề tài HomeMatch (Bản mới nhất)

> **Cập nhật 30/12/2026 — Đồng bộ trọn vẹn 5 phân hệ đã hoàn thiện (F01 → F05) cùng số liệu thực nghiệm đối chứng A/B/C (H1–H3).**
> Cấu trúc nói tự nhiên trong **5–7 phút**: *5 Vấn đề thực tế → Giải pháp 5 phân hệ F01–F05 → Điểm sáng kỹ thuật & Số liệu A/B/C → Kịch bản Demo 2 phút → Trả lời phản biện.*

---

## PHẦN 0 · MỞ ĐẦU (30 giây)

> *"Thưa thầy/cô, hôm nay em xin trình bày đề tài **HomeMatch — Hệ thống Trợ lý AI Thu thập Nhu cầu, Tìm kiếm và Hỗ trợ Ra quyết định Thuê nhà**.*
>
> *Đề tài xuất phát từ bài toán rất thực tế của sinh viên và người mới đi làm: tìm một phòng trọ phù hợp tốn rất nhiều thời gian nhưng cuối cùng vẫn rất dễ chọn nhầm vì giá mồi và phí ẩn. Trước khi nói về công nghệ, em xin nêu rõ **5 vấn đề lớn nhất** của người đi thuê, từ đó ánh xạ thẳng sang từng tính năng mà HomeMatch giải quyết."*

---

## PHẦN 1 · 5 VẤN ĐỀ THỰC TẾ CỦA NGƯỜI ĐI THUÊ (1 phút)

1. **Thông tin mập mờ & "bẫy giá mồi":** Giá đăng thường chỉ là tiền phòng cơ bản; cộng thêm phí dịch vụ, phí đầu người, gửi xe, điện nước công tơ thì tổng chi vượt xa ngân sách. Tiêu đề và mô tả thường mâu thuẫn.
2. **Tốn công lọc đi lọc lại nhiều tiêu chí đan xen:** Ngân sách, khu vực, diện tích, loại nhà, ở 1 người hay ở ghép — có điều kiện **bắt buộc**, có điều kiện **ưu tiên mềm**. Đổi một giả định (ví dụ ở ghép 2 người) là phải bấm máy tính lại toàn bộ danh sách.
3. **Mù mờ lộ trình & thời gian di chuyển thực tế:** Tin đăng hay ghi chung chung *"gần trường/gần trung tâm"*, buộc người thuê copy từng địa chỉ sang bản đồ để tự đo quãng đường và thời gian đi.
4. **Nguồn tin rời rạc đa kênh & dễ dính tin trùng:** Phòng đến từ web tìm trọ, nhóm Facebook, tin Zalo môi giới — không có nơi gom chung, khó so sánh khác biệt và dễ tưởng 2 tin đăng lại là 2 phòng khác nhau.
5. **Không biết hỏi chủ nhà câu nào trước để chốt nhanh:** Mỗi phòng trong top cuối lại thiếu một khoản chi khác nhau; hỏi lan man mất thời gian, còn đi xem tận nơi rồi mới vỡ lẽ vượt trần thì rất tốn công.

*(Chuyển ý)*: *"Nếu chỉ dùng chatbot LLM thuần như ChatGPT thì lại dính thêm rủi ro thứ 6: **AI ảo giác** — tự biến câu giả định thành điều kiện bắt buộc, tự coi khoản phí chưa rõ là **0 đồng**, và dễ cộng trừ sai tiền. HomeMatch được xây dựng để giải quyết trọn vẹn 5 vấn đề trên mà không rơi vào bẫy ảo giác đó."*

---

## PHẦN 2 · GIẢI PHÁP HOMEMATCH — 5 PHÂN HỆ LIÊN HOÀN (2 phút)

| Vấn đề thực tế | Phân hệ trong HomeMatch | Giá trị mang lại cho người thuê |
| --- | --- | --- |
| **VĐ 2 (Nhập/sửa nhiều tiêu chí) & Chống AI ảo giác** | **F01 · Trợ lý Thu thập Nhu cầu (`PreferenceAgent`)** | Hội thoại tiếng Việt tự nhiên hoặc chỉnh bảng 12 nhóm tiêu chí (*Bắt buộc* vs *Linh hoạt*); tách **Đợt tìm hiện tại** và **Mặc định lâu dài**; **bắt buộc có trích dẫn nguyên văn** từ tin nhắn mới được ghi hồ sơ; có **Lịch sử & Khôi phục**. |
| **VĐ 1 (Tin sai lệch) & VĐ 3 (Lộ trình di chuyển)** | **F02 · Tìm kiếm Đa nguồn & Bản đồ Lộ trình** | Đóng băng hồ sơ thành `Snapshot` bất biến bàn giao qua chuẩn **A2A 1.0**; đối chiếu chéo trang danh sách và chi tiết (`CARD_DISAGREES`); tính đường đi & thời gian thực tế qua **Photon + Valhalla**; gợi ý phương án thử (`TRIAL`) không sửa hồ sơ gốc. |
| **Chờ tìm live lâu & muốn duyệt phòng ngay** | **F05 · Kho phòng Có sẵn (`Scheduled Catalog`)** | Mở app là thấy ngay danh mục phòng đã chuẩn hóa, khử trùng tự động, **đối chiếu sống trực tiếp với hồ sơ F01**; giao diện chia đôi **Thẻ phòng + Bản đồ ghim giá kiểu Airbnb**, lọc động theo khu vực/giá/loại phòng và lưu 1 chạm sang F03/F04. |
| **VĐ 4 (Tin rời rạc Facebook/Zalo & tin trùng)** | **F03 · Kho phòng Cá nhân & Quick-Paste** | Lưu bền trên PostgreSQL; có tính năng **Dán nhanh bài đăng Facebook/Zalo** tự trích xuất giá/diện tích/phí kèm **chip trích dẫn gốc** (không nhầm điện `3,8k/số` thành giá thuê); tự **cảnh báo nghi trùng** (không tự xóa) và bảng so sánh *"Chỉ hiện dòng khác nhau"*. |
| **VĐ 1 (Phí ẩn) & VĐ 5 (Hỏi gì để chốt nhanh)** | **F04 · Bàn làm việc Dòng tiền & Câu hỏi H3 (VOI v2 + Minimax Regret)** | Tính dòng tiền xác định (**0 LLM call**), tuyệt đối không gán phí thiếu bằng `0 ₫`; biểu đồ **Cost-Stack** hiển thị vùng bất định gạch chéo; **What-If** kéo trần/đổi số người không sửa F01; gắn nhãn **An toàn nhất (Minimax Regret)**; đẩy lên đầu đúng câu hỏi có khả năng loại phòng vượt trần hoặc đảo Top 2, kèm nút chép tin nhắn hỏi chủ nhà 1 chạm & **Hoàn tác**. |

---

## PHẦN 3 · 3 ĐIỂM SÁNG KỸ THUẬT & SỐ LIỆU THỰC NGHIỆM (1.5 phút)

1. **Tách bạch LLM & Nghiệp vụ xác định (Chống ảo giác & Chống lạm quyền):**
   - `PreferenceAgent` (LangChain/LangGraph) chỉ gọi đúng **2 business tool MCP** (`get_preferences`, `update_preferences`) qua **chữ ký HMAC-SHA256** do server cấp theo từng lượt chạy — model không thể tự chọn tài khoản hay tự vượt kiểm duyệt.
   - Bộ nhớ 3 tầng (Checkpointer + PostgreSQL JSONB + Graphiti/Zep qua **PostgreSQL Outbox** & `memory_epoch`) bảo đảm lỗi dịch vụ bộ nhớ không làm hỏng giao dịch chính và xóa dữ liệu triệt để.
2. **Thuật toán Ra quyết định chuẩn SOTA (Zero-hardcode):**
   - Khoảng bất định điện nước/gửi xe không gán cứng con số VND mà tự học theo phân vị thực nghiệm `[p10, p90]` chuẩn hóa theo tỷ lệ giá thuê từ nhóm phòng đã lưu (`COHORT`), lùi về tỷ lệ theo giá thuê & số người (`PROPORTIONAL`) khi chưa đủ mẫu.
   - Kết hợp **bất định đồng thời** (phát hiện bẫy gộp vượt trần), **cắt tỉa Pareto Top 2** và **Minimax Regret**.
3. **Bằng chứng thực nghiệm đối chứng A/B/C (H1–H3) & Độ tin cậy:**
   - **H1 (Trích xuất bài đăng Facebook/Zalo):** **100%** đúng trích dẫn gốc, **100%** không nhầm đơn giá công tơ `k/số`, `k/khối`, **0%** tự bịa mục thiếu thành `0`.
   - **H2 (Chống bẫy phí ẩn — 8 kịch bản chấm mù đa phân khúc 2,5tr–23tr):** số phòng vượt trần bị gắn nhầm khả thi: **HomeMatch = 0** so với **Naive Single-Agent = 10**; phát hiện sớm rủi ro gộp vượt trần **7/8** vs **0/8**.
   - **H3 (Hiệu quả câu hỏi chốt Top-2):** trung bình **3,88 câu** (giảm **24,2%** so với Static No-VOI `5,12 câu`), **87,5%** hỏi trúng câu đổi quyết định ngay lượt #1 (vs `0%` ở Naive và `25%` ở Static), **0** câu hỏi lãng phí vào phòng bị chi phối Top-2, độ chính xác chốt Top-2 **100%**.
   - **Kiểm chứng kỹ thuật:** `1.732` test offline, `27/27` test trực tiếp trên **PostgreSQL 17 thật** (gồm đua luồng 8 thread, rate-limit `429`, chặn JSON bomb `422`/`413`, NUL byte), và `86/86` Playwright E2E + `5/5` kiểm thử trực tiếp trên **Gemini live** + soi ảnh Light/Night & Mobile `390px`.

---

## PHẦN 4 · KỊCH BẢN DEMO 2 PHÚT (Vừa thao tác vừa nói)

**Tình huống:** *Lan tìm phòng cho 2 người khu Xuân La, tổng chi phí tối đa 4,5 triệu/tháng, cần điều hòa.*

1. **[F01 — Chat & Hồ sơ]:** Gõ nhu cầu tự nhiên → Hồ sơ bên phải tự cập nhật (`2 người`, `4,5tr tổng chi phí`, `Xuân La`, `điều hòa`); mở nhanh **Lịch sử** để thấy có thể xem trước & khôi phục.
2. **[F05 — Kho phòng có sẵn]:** Mở **Kho phòng có sẵn** → cho thấy ngay các thẻ phòng gắn badge khớp F01 + bản đồ ghim giá kiểu Airbnb đồng bộ hover/click → bấm **＋ Lưu để so sánh** 1 chạm.
3. **[F03 — Dán nhanh tin Facebook/Zalo]:** Mở **Phòng đã lưu** → bấm **＋ Thêm tin ngoài** → dán 1 đoạn bài Facebook có `điện 3,8k/số, nước 100k/người` → bấm **Phân tích tự động** → chỉ ra các **chip trích dẫn gốc** và hệ thống không bị nhầm đơn giá điện thành giá thuê → lưu vào kho.
4. **[F04 — Cost-Stack, Minimax Regret & Câu hỏi H3]:**
   - Chỉ biểu đồ **Cost-Stack** (vùng gạch chéo là biên bất định, vạch đứt là trần 4,5tr) và huy hiệu **An toàn nhất (Minimax Regret)**.
   - Kéo nhẹ thanh trượt **What-If** hoặc bấm `1 người` → số liệu đổi tức thì kèm badge *"Đang mô phỏng · Không sửa hồ sơ F01"*.
   - Ở **Câu hỏi ưu tiên #1 (H3)**, bấm **Ghi phản hồi** (chọn chip gợi ý hoặc nhập tiền điện nước từ chủ nhà) → phòng vượt trần lập tức đổi sang **Không đạt** kèm giải thích tiếng Việt → bấm **Hoàn tác ngay** để quay về trạng thái cũ.

---

## PHẦN 5 · GỢI Ý TRẢ LỜI NHANH 5 CÂU HỎI PHẢN BIỆN

1. **"Tại sao phải dùng kiến trúc đa tác tử / tách F01–F02–F04 thay vì 1 con LLM làm hết?"**
   → *Trả lời:* Một LLM đơn lẻ gộp cả hội thoại, tìm kiếm và tính toán dễ gặp 3 lỗi chí mạng: (a) lệch ngữ cảnh khi đang tìm mà người dùng sửa tiêu chí; (b) tự coi phí thiếu là `0 ₫` và cộng trừ sai (thực nghiệm B gắn nhầm **10 phòng vượt trần**); (c) tự cấp quyền sửa dữ liệu. Tách **P01 (LLM hội thoại)** → **Snapshot bất biến qua A2A** → **P02 (tìm nguồn xác định có trần ngân sách)** → **F04 (tính toán VOI v2 + Minimax Regret xác định)** cho phép kiểm soát từng biên giới và đạt **0 lỗi gắn nhầm** với **−24,2% số câu hỏi**.
2. **"Khác gì với các app tìm trọ truyền thống (Chợ Tốt, Batdongsan, PhòngTrọ123)?"**
   → *Trả lời:* App truyền thống chỉ lọc từng trường rời rạc trên giá thuê cơ bản của riêng sàn mình. HomeMatch giải quyết **giai đoạn khó nhất sau khi lọc**: gom tin đa kênh (cả Facebook/Zalo qua Quick-Paste), đối chiếu tổng chi phí đa người ở không bịa phí thiếu bằng `0`, đo lộ trình thực tế, phát hiện bẫy gộp vượt trần và chỉ rõ nên hỏi chủ nhà câu nào trước.
3. **"Tại sao không cào trực tiếp Facebook hay các sàn lớn để nhiều tin hơn?"**
   → *Trả lời:* Các sàn đó có login wall, Cloudflare/CAPTCHA và cấm crawl trong điều khoản. Thay vì làm bot dễ gãy và vi phạm chính sách, HomeMatch dùng hướng **tuân thủ + Human-in-the-loop**: tự động quét/đồng bộ các nguồn mở hợp lệ qua `SourceRegistry` (F02/F05), còn tin từ nhóm Facebook/Zalo người dùng dán vào **Quick-Paste (F03)** là tách dữ kiện có trích dẫn gốc trong vài mili-giây để đưa thẳng vào bảng so sánh F04.
4. **"Làm sao bảo đảm hệ thống không hardcode cứng con số khi dùng cho căn hộ 20 triệu?"**
   → *Trả lời:* Mọi giới hạn chính sách đều tập trung trong `Settings`, khoảng ước điện nước/gửi xe tự chuẩn hóa theo tỷ lệ giá thuê (`COHORT`/`PROPORTIONAL`), bộ lọc F05 sinh động 100% từ `facets` DB, thanh trượt What-If tự co giãn theo giá phòng đang so sánh. Thực nghiệm kịch bản `s04-luxury-20m` (căn hộ 20tr) đã kiểm chứng cơ chế co giãn này.
5. **"Nếu dịch vụ LLM hoặc bộ nhớ ngoài (Gemini/Zep/FalkorDB) bị lỗi `503` hoặc rớt mạng thì sao?"**
   → *Trả lời:* Mọi dữ liệu nghiệp vụ nằm trên PostgreSQL 17. Bộ nhớ dài hạn chạy qua Outbox bất đồng bộ nên lỗi provider không bao giờ làm hỏng việc lưu hồ sơ. F01 có cơ chế retry có trần deadline và fallback an toàn không bịa dữ kiện; giao diện F03/F04/F05 dùng `networkMode: "always"` nên báo lỗi rõ ràng kèm nút `Thử lại` khi rớt mạng thay vì treo màn hình.
