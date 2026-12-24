# HomeMatch F02 · Kế hoạch cuối sau thẩm định

**24/12/2026 · Bản duy nhất dùng cho đợt M0–M4 tiếp theo.** [Thử nghiệm mới](../../../reports/f02-multisource/final-review-2026-12-24.md) · [Dữ liệu kiểm tra](../../../reports/f02-multisource/final-review-2026-12-24.json) · [Phương án cũ để đối chiếu](2026-12-24-f02-research-prior-review.md). Mới kiểm thử giả thuyết. Chưa triển khai phiên bản này vào ứng dụng.

## 1. Phán quyết từ phía người thuê

**Mục tiêu** — Sau một yêu cầu tự nhiên, người thuê có thể chọn ít nhất một nơi đáng liên hệ, hiểu tiền phải trả, biết căn cứ nào đáng tin và biết chính xác điều gì còn phải hỏi. Trường hợp không có lựa chọn phù hợp cũng cần trả lời trung thực.

**Chọn một phương án** — Tìm theo yêu cầu trên nguồn có thể đọc, gắn từng dữ kiện với đúng căn, rồi tính và so sánh theo nhu cầu. Chỉ dùng model cho phần cần hiểu lời văn hoặc tìm hướng khai thác mới. Giữ lịch tìm đơn giản làm đối chứng mặc định. Chọn riêng model cho từng nhiệm vụ bằng thực nghiệm.

| Giả thuyết cũ | Bằng chứng | Quyết định |
|---|---|---|
| Nhiều URL hơn sẽ giúp người thuê | [66 URL không qua cổng đọc web](../../../reports/f02-multisource/web-probe-2026-12-24.md). Ba địa bàn thử lần này cũng có độ phủ rất khác nhau. | Đầu tư vào đường đọc hợp lệ và quyền sử dụng trước khi tăng truy vấn. |
| Giao model kết luận HARD | Cùng 12 tin và 12 lượt gọi, model tự kết luận đúng 14/24, trích khoản rồi tính đúng 22/24. Cách sau vẫn báo đạt sai một lần do nhầm phí theo người. | Tách bằng chứng, đơn vị và phép tính. Kiểm chứng độc lập cả đầu vào. Chưa cho phát hành. |
| Qwen3.5-4B có thể điều hành toàn bộ tìm kiếm | [Bài thử trước](../../../reports/f02-multisource/local-model-2026-12-24.md) chọn đúng 8/8 loại hành động nhưng có truy vấn đổi khu. | Giữ làm ứng viên local. So hành động thực hiện được và kết quả thực tế. |
| Tạo truy vấn mới luôn đáng hơn lật trang | Thử TP.HCM cho thêm 7 và 10 ID tương ứng. Trong mẫu đọc giới hạn, cả hai có cùng tin ghi ban công nhưng chỉ báo giá khởi điểm. | So hai hành động cùng chi phí. Đừng dùng số tin mới làm phần thưởng duy nhất. |
| Cần nhiều agent, kho riêng và thuật toán học ngay | Chưa có bằng chứng những khoản đầu tư này giải quyết việc không đọc được hay đọc nhầm. | Hoãn. Chỉ mở lại khi đo được vấn đề mà giải pháp đơn giản chưa xử lý được. |

## 2. Hợp đồng sản phẩm

**Đầu vào** — F01 tiếp tục trò chuyện tự nhiên, hiểu yêu cầu tìm hay hoãn và quản lý hai scope. Qua A2A, một yêu cầu tìm hợp lệ tạo đúng một job cho snapshot đã commit. Giữ phiên bản hiện tại và mặc định, HARD/SOFT, thứ tự ưu tiên, phạm vi chi phí và điều kiện phức hợp. Không thêm bước bắt nhập khu, giá hoặc bấm xác nhận. Không suy phạm vi tổng hay tiền phòng khi người dùng chưa nói rõ.

**Luồng** — Nhận nhu cầu → xác định nguồn có thể dùng → tìm rộng → đọc từng bản đăng → gắn dữ kiện vào từng căn → kiểm chứng → trả kết quả tạm → chỉ tìm tiếp khi có cơ hội cải thiện → chốt tối đa năm lựa chọn.

| Lớp | Được quyết định | Giới hạn |
|---|---|---|
| Model | Hiểu lời văn, giá áp dụng cho ai, ngoại lệ, phủ định và sở thích. Đề xuất cách tìm tiếp. | Không tự đổi tiêu chí, cấp quyền, xác nhận còn trống hoặc ra lệnh thanh toán, liên hệ. |
| Nguồn | Địa bàn chính nguồn đó hỗ trợ, trường có nghĩa công bố, đơn vị và phân trang. | Không dùng phạm vi một nguồn làm phạm vi cả sản phẩm. Không suy danh tính căn từ ID tin. |
| Bộ đối chiếu | Ràng buộc chứng cứ, so sánh số học, phát hiện mâu thuẫn, ngân sách, quyền, hủy, version và chống trùng. | Không đoán nghĩa tiếng Việt từ regex, từ điển, tên khu hay câu mẫu. Không đẩy nhãn bài kiểm tra sang prompt, config hoặc schema. |
| Giao diện | Thể hiện đã đọc gì, điều kiện đạt, còn thiếu, mâu thuẫn, bằng chứng và thời điểm. | Không trộn thẻ giả, kết quả cũ hoặc URL chưa đọc vào danh sách đề xuất. |

**Quy tắc chọn tin**

1. Đơn vị cần so là một đề nghị thuê có thể xác định trong một bản đăng. Tách các căn trong cùng bài. Khử URL lặp. Chỉ hợp nhất giữa nguồn khi có căn cứ cấp căn. Với nghi trùng thì ghi rõ và tránh để bản sao chiếm danh sách khi có lựa chọn tương đương. Không chuyển tiện ích, giá hoặc tình trạng trống giữa căn.
2. Từng HARD có bốn kết quả gồm đủ chứng cứ, thiếu, mâu thuẫn, vi phạm. Không hạ HARD thành SOFT khi khó xử lý. Nếu các bằng chứng còn hiệu lực cùng chỉ ra vi phạm thì loại. Nếu còn khả năng áp dụng khác nhau thì nêu mâu thuẫn và không cho đạt. Tin xác nhận đã hết phải ra khỏi đề xuất.
3. Ưu tiên đủ bằng chứng, sau đó bổ sung lựa chọn còn thiếu nhưng đáng kiểm tra. Trong cùng nhóm xét ưu tiên người thuê, độ mới đáng tin và mức trùng lặp. Có thể trả dưới năm. Thiếu ghim vẫn được xét. Chỉ báo địa bàn hoặc thời gian đi lại đúng mức có thể chứng minh. Không tự động lấy ETA thiếu kiểm chứng làm căn cứ đạt hoặc loại.
4. Mỗi thẻ ghi giá áp dụng cho ai và kỳ nào, phí đã tính, điều kiện hưởng giá, địa bàn, nguồn, ngày quan sát, tình trạng còn phòng và câu cần hỏi nhất. Tách “tin còn hiển thị” khỏi “còn căn”. Khi không có kết quả, phân biệt không thấy, không có quyền đọc, lỗi nguồn, hết ngân sách và đã loại vì điều kiện nào.

## 3. Triển khai theo rủi ro

### M0 · Khóa phép đo trước khi sửa

- [ ] Lưu manifest mã gồm thay đổi local, phiên bản model, prompt, quyền, hạn mức, dữ liệu và tiêu chí chấm. Tách [14 ca lịch sử](../../../reports/f02-multisource/README.md) và mọi ca đã xem thành hồi quy. Không chọn model hoặc ngưỡng bằng holdout.
- [ ] Che nhánh và thứ hạng. Kiểm trước 5 tin máy báo đạt và 15 vị trí chỉ thiếu giá. Đánh dấu không kiểm lại được nếu bằng chứng hết hạn. Không dùng nội dung mới để kết luận trạng thái cũ. So người chấm với từng trường máy lấy, cả lý do bỏ sót.
- [ ] Chọn 12 nhu cầu dev mới. Lập ít nhất 24 nhu cầu giữ riêng làm đợt đầu, tách họ nhu cầu, thời điểm và cụm đăng lại. Có vùng nguồn thưa, cặp địa danh trùng, vùng chưa thử, ý định trì hoãn và nhu cầu không có kết quả. Gộp kết quả mọi nhánh để chấm, lấy thêm mẫu ngoài Top 5 và ca bị loại. Người thứ hai xử lý tranh chấp HARD và gộp căn. Nếu thiếu người chấm độc lập, chỉ báo thăm dò.

**Qua mốc khi** có bộ chấm không phụ thuộc quyết định của model sản phẩm, baseline tái lập được và bảng lỗi tách không tìm thấy, không đọc được, sai nghĩa, sai căn, tính sai và xếp sai. Các bước M1 và M2 sau đó có thể thử độc lập.

### M1 · Kiểm chứng tiền và điều kiện của đúng căn

- [ ] Viết ca tái hiện trước. Ưu tiên phí theo người bị tính theo phòng, bỏ mất giá thuê khi thiếu phí, tự gán phí bằng 0. Thêm phủ định, đính chính cuối bài, giá theo giường, giá từ, nhiều phòng cùng bài, ưu đãi, điều kiện thời hạn và cọc. Kiểm cặp đổi cách viết giữ nghĩa và đổi nghĩa giữ số.
- [ ] Model hoặc nguồn có cấu trúc cung cấp từng quan sát gồm căn áp dụng, khoản, số tiền và đơn vị, người hay phòng, kỳ thu, bắt buộc hay tùy chọn, thời gian hiệu lực, nguồn, vị trí chứng cứ và thời điểm. Cho phép thiếu. Nếu dữ liệu không biểu diễn được thì giữ điều kiện nguyên ý. Các thuộc tính này là khái niệm nghiệp vụ, không thêm trường theo từng câu lỗi.
- [ ] Kiểm giá trị, đoạn hỗ trợ và mối liên hệ giữa khoản với đối tượng. Một số tiền xuất hiện đúng chữ vẫn có thể thuộc căn khác. Nếu có nhiều cách hiểu làm thay đổi kết luận thì giữ chưa xác minh và ưu tiên đọc thêm. Không tự điền 0 cho phí chưa biết. Tách tiền một lần, giá định kỳ và phí theo sử dụng. Tính bằng hàm nghiệp vụ đã kiểm thử, không chạy mã do model sinh.
- [ ] Nếu biết cận dưới vượt trần thì loại. Nếu chỉ biết giá khởi điểm dưới trần thì chưa đạt. Khi chưa rõ số người, kỳ thuê hoặc phí, giữ các dữ kiện độc lập đã biết. Không áp mặc định hợp đồng 12 tháng của bài thử cho sản phẩm.

**Qua mốc khi** bộ bắt buộc có 0 lỗi báo đạt sai, gán nhầm khoản hoặc tự bịa dữ kiện. Đồng thời không mất ca hợp lệ đã xác minh. So cùng chứng cứ giữa không model, model đọc và model tự kết luận để phát hiện việc né chấm bằng cách trả thiếu hàng loạt.

### M2 · Độ phủ và đọc được tin thật

- [ ] Kiểm [quyền từng nguồn](../../f02-source-permissions.md) cho tìm, tải chi tiết, xử lý model local hoặc cloud, lưu, TTL và hiển thị. Ưu tiên API, danh mục và feed được phép, tham khảo [ChatGPT Product Discovery](https://openai.com/index/powering-product-discovery-in-chatgpt/). Thử một đường đi từ truy vấn tới thẻ có bằng chứng trước khi mua hay tăng lượt tìm web.
- [ ] Không yêu cầu chọn nhóm. Có thể tìm đầu mối công khai từ nhiều nhóm khi nhà cung cấp hỗ trợ. Phân biệt link, bài sàn dẫn xuất xứ, bài gốc đã đọc hợp lệ và xác nhận còn phòng. Không dùng đoạn trích web để cho HARD đạt. Không tự động thu thập bài Facebook khi chưa có [quyền phù hợp](https://about.fb.com/news/2021/04/how-we-combat-scraping/). Không tách link [Google Search Grounding](https://ai.google.dev/gemini-api/terms#grounding-with-google-search) thành danh sách để crawl.
- [ ] Với địa danh mơ hồ, giữ địa danh gốc, xác minh vùng ở nguồn và tách phường/quận trùng tên. Không mặc định Hà Nội. Nếu người dùng cho phép lân cận, mở rộng truy vấn nhưng ghi khoảng cách và độ chính xác. Bộ lọc đầu nguồn chỉ dùng khi ngữ nghĩa tương thích. Khi có nguy cơ bỏ sót, bỏ riêng bộ lọc trong lượt tìm thử và vẫn chấm theo hồ sơ gốc.
- [ ] Trên cùng trang đầu, so phân trang với truy vấn theo tiêu chí còn thiếu. Chấm cả ứng viên chỉ có ở một nhánh. Đếm riêng URL, bài đã đọc, đề nghị đúng vùng, căn đủ chứng cứ, số nhu cầu được cải thiện và chi phí. Kiểm lỗi 429, hết quyền, parser lỗi và nguồn rỗng.

**Qua mốc khi** có bằng chứng truy ngược trên tin thật và báo được lý do mất ứng viên. Nếu một kênh chỉ thêm URL thì để tắt. Nếu nguồn không cung cấp đủ thông tin để khẳng định, ghi giới hạn thay vì cố tăng số lượt model.

### M3 · Tìm tiếp dựa trên phần còn thiếu

- [ ] Giữ một bộ điều phối, sổ lượt gọi và deadline. Đối chứng là luân phiên các nguồn hợp lệ. Nhánh thử cho model thấy giá trị và ưu tiên liên quan đã lọc, nguồn còn quyền, phần đã thử và lý do từng ứng viên chưa đủ bằng chứng. Học cách [Gemini tìm lại theo khoảng trống thông tin](https://blog.google/innovation-and-ai/technology/developers-tools/deep-research-agent-gemini-api/). Không gửi lịch sử riêng tư ra web.
- [ ] Cho phép đề xuất đọc thêm, đối chiếu mâu thuẫn, đổi truy vấn hoặc dừng. Mỗi lượt cần chỉ rõ quyết định nào có thể thay đổi. Nếu chưa có tin đúng vùng thì xem lại phạm vi nguồn. Nếu còn thẻ có thể đổi Top 5 thì thử kiểm chứng. Không bắt buộc chạy theo thứ tự này. Không chủ động nới HARD.
- [ ] Địa danh và bộ lọc ràng buộc lấy từ snapshot cùng tham chiếu đã xác minh. Đề xuất phát sinh thêm khu hoặc khôi phục ưu tiên đã rút phải bị cách ly. Khi không chắc, giữ nhánh trực tiếp và không dùng phần suy diễn làm điều kiện loại. Tráo thứ tự, chèn bản sao, chỉ dẫn giả và tin đính chính để kiểm độ ổn định.
- [ ] Thử riêng xếp lại theo ngữ cảnh trên các thẻ cùng nhóm bằng chứng, chấm sở thích mềm và độ đa dạng. Không thêm điểm thưởng từ tần suất đăng lại. Không để lỗi một model vô hiệu hóa truy vấn trực tiếp. Chỉ mở rộng nếu có lợi ích ở cùng chi phí.

**Qua mốc khi** thử tách biệt từng thành phần cho thấy thêm giá trị sau khi trừ lượt đọc, không làm tăng lỗi HARD, sai vùng hay giảm độ phủ. Nếu lịch mới không thắng thì dùng lịch đơn giản với bộ chứng cứ đã sửa.

### M4 · Nghiệm thu từ hội thoại đến Top 5

- [ ] Dùng hai tài khoản, hai scope, PostgreSQL thật và worker chạy thật. Đối chiếu receipt, snapshot, version, job và thẻ. Tìm ngay hoặc bổ sung qua nhiều lượt tạo đúng một job khi được bàn giao. Hoãn tạo 0 job. Hủy, retry, khởi động lại, chuyển chat và reconnect không nhân đôi chi phí hoặc lộ dữ liệu. Khi hồ sơ đổi, ngừng công bố kết quả cũ.
- [ ] Hiện tiến độ thật và kết quả từng phần. Giữ thẻ ổn định khi đang xem. Cho so sánh chi phí trên cùng căn cứ và sửa nhu cầu ngay trong chat. Một lượt bỏ qua tin không tự biến thành HARD dài hạn. Kiểm desktop, mobile, bản đồ, thao tác quay lại và mất kết nối.
- [ ] Chạy holdout một lần sau khi đóng băng. Đo thời gian tới thẻ hữu ích đầu tiên, tới thẻ đủ HARD đầu tiên, p50/p95, số lượt, token, lỗi, phí, RAM và VRAM. Chạy lại riêng khi tắt từng thành phần. Nếu thay đổi sau khi xem nhãn thì chuyển lô đó sang hồi quy và lấy tập mới.

## 4. Ngân sách và quyết định thay thế

**Model local.** [Qwen3.5-4B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/e87f176479d0855a907a41277aca2f8ee7a09523) là ứng viên đầu tiên, một slot Vulkan, context thử 4.096. Kiểm tra readiness bằng lượt thử tổng hợp cho từng loại tác vụ. Không cắt bỏ đính chính cuối tin. Đo khởi động lạnh và sau làm nóng cùng toàn bộ stack 16 GB RAM, GPU 4 GB. Chưa bật model thường trực, chưa chạy song song reranker. Khi hết RAM, quá hạn hoặc không đọc được, tiếp tục bằng dữ kiện có căn cứ.

**Chi phí.** Thử local trước với 0 Gemini. Tối đa 12 request Gemini cho đợt khả thi đầu, tính cả retry, tối đa 6 nhu cầu dev, mỗi nhu cầu tối đa hai lượt gồm đọc và đề xuất. Không tự chuyển lên cloud khi lỗi, không xoay khóa để né quota. Chỉ thử trên dữ liệu được phép gửi. Đợt lớn cần dự toán riêng. Trong phép đối chứng cũ giữ 5 lượt khám phá, 6 lượt chi tiết, 45 giây mỗi nhánh. Đây là trần thí nghiệm. Không đổi hạn mức sản phẩm. Khi so điều phối giữ cả nguồn, model, deadline, trần chi phí và quyền như nhau. Trừ ngân sách trước I/O.

**Chỉ số chính** — Tỷ lệ nhu cầu có ít nhất một lựa chọn trong năm vị trí đầu được người chấm xác nhận đủ mọi HARD theo bằng chứng của đúng đề nghị, mẫu số gồm cả ca rỗng. Không đánh đồng với căn đã xác nhận còn trống. Báo riêng số lựa chọn có chứng cứ trong Top 5, đề nghị thiếu nhưng hữu ích, tin trùng, ca chưa chấm, sai địa lý, tỷ lệ báo đạt sai và số câu người thuê vẫn phải hỏi.

**Điều kiện thay mặc định** — Khóa mức cải thiện đáng đầu tư và cỡ mẫu theo dev trước khi mở nhãn. So theo cặp nhu cầu, lấy khoảng tin cậy 95% theo cụm độc lập. Cận dưới chênh lệch so với mặc định phải lớn hơn 0, số lựa chọn đủ chứng cứ trong Top 5 không giảm, chi phí nằm trong hạn mức và bộ bắt buộc có 0 lỗi báo HARD sai, lọt tin vi phạm, gộp căn khác nhau, lẫn tài khoản, job trùng hay dữ liệu cũ. Nếu cách tính ca chưa chấm có thể đảo kết luận thì giữ mặc định. Mẫu 24 chỉ là đợt đầu. Thử local qua cờ cấu hình. Khi có lỗi quay về lịch cũ và giữ kiểm chứng đúng đã qua hồi quy.

**Đối chứng bên ngoài** — Chỉ so ChatGPT/Gemini Deep Research khi chạy sản phẩm thật, cùng yêu cầu và thời điểm, ghi khác biệt truy cập và chi phí không quan sát được. Không tuyên bố vượt trội từ replay, số URL hay bộ giả lập.

## 5. Điểm bắt đầu

Việc đầu tiên là **M0, kiểm mù 5 tin đang được máy cho đạt và 15 vị trí chỉ thiếu giá**. Nếu không còn quyền hay bằng chứng, đánh dấu không chấm được và thu mẫu tương đương mới. Bàn giao bảng lý do rơi theo nguồn và trường, nhãn tranh chấp, manifest, baseline, hạn mức và quyết định tiếp tục hay giữ nguyên. Chưa có căn cứ để xóa module, thay mặc định hay thay F01.
