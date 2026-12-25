# HomeMatch · Kiểm thử bản chính thức a1b8ea3

Kiểm tra từ tối 24/12/2026 theo giờ máy tại Việt Nam. Bản [a1b8ea3](https://github.com/hoanganhb680-arch/HomeMatch/commit/a1b8ea358686e1d32fb9aa5bb86e6e9f7e886cb9) chạy qua Docker Desktop trên Windows, Qwen3.5-4B Q4_K_M bằng llama.cpp trên RTX 3050 Laptop 4 GB. Các stack thử dùng lại image đã gắn commit, chạy riêng ở 13049 và 13050. Bản 3030 giữ nguyên. Hai người dùng thử an và binh của stack tạm độc lập với dữ liệu chính.

## Chức năng và cách hoạt động

| Phần | Đang thực hiện | Ranh giới |
|---|---|---|
| P01 | Nhận nhu cầu tiếng Việt, sửa hồ sơ bằng chat hay form, cập nhật theo đợt hoặc mặc định, lịch sử và khôi phục. Giữ mức bắt buộc, ưu tiên, thứ tự lựa chọn, ghi chú và phạm vi chi phí. | Quyết định ngữ nghĩa do Gemini. Có thể thất lạc chỉ thị dù lượt chat trả về COMPLETED. |
| Trạng thái | FastAPI, Pydantic, SQLAlchemy, PostgreSQL, LangChain create_agent và LangGraph. Cấp lịch sử tin cùng thread theo thứ tự từ sổ tin nhắn. Ghi qua PreferenceService, kiểm hai version, operation ID và biên nhận. Graphiti và FalkorDB lưu nhớ dài hạn theo quyền. | Truy xuất ký ức và hồ sơ đã commit là hai cơ chế riêng. Dùng Graphiti local vẫn có gọi Google cho xử lý memory. |
| Bàn giao | Khi người thuê giao tìm, P01 chuyển snapshot đã lưu và version qua A2A. P02 dùng job bền vững, có giới hạn thời gian, quyền xử lý theo lượt, chống chạy lại và kiểm hồ sơ cũ. | Không bắt điền một cặp trường cố định. Cần phân biệt hoãn với chờ trả lời câu hỏi. |
| P02 | Bộ điều phối normalized dùng adapter từng nguồn, đọc danh sách và chi tiết, đối chiếu bằng chứng. Qwen sàng lọc rủi ro, tách đề nghị và đọc kỳ giá. Backend kiểm toán số tiền, nguồn, phạm vi, độ nhất quán, gộp trùng, xếp hạng HARD và SOFT. | Vẫn có parser, biểu thức chính quy, danh mục địa lý và chính sách từng nguồn. Hạn mức mỗi job gồm 8 lượt khám phá, 20 lượt chi tiết và 3 lượt model. Không phải mọi tin đều được Qwen đọc. Không có bằng chứng quét toàn bộ Facebook. |
| Giao diện | Next.js, React, TypeScript, TanStack Query. Chat gửi qua SSE, tiến độ tìm theo job, thẻ Top 5, nguồn và tiêu chí còn thiếu. Leaflet và MapLibre, tra địa danh qua Photon, tuyến đường qua Valhalla. | Địa chỉ, ghim, thời gian dự kiến và tình trạng trống chỉ đáng tin bằng dữ liệu nguồn. Không xác minh thực địa. |

## Các lớp kiểm thử

- Chạy Ruff, TypeScript và bộ kiểm cấu trúc 111 hội thoại, 169 lượt, chia 54 dev và 57 holdout. Qua kiểm cấu trúc không có nghĩa Gemini đã trả lời đúng 111 hội thoại.
- Backend dùng Python 3.11 và PostgreSQL 17 tạm, 844 qua trong 189,51 giây. Hai ca FalkorDB được chạy riêng và qua, tổng 846 ca khác nhau. Loại 13 ca đánh dấu live khỏi pytest. Có cảnh báo Pydantic từ Graphiti. Lần đầu đặt GRAPHITI_HOST cho toàn bộ suite làm khởi tạo thất bại do thiếu khóa của provider, nên tách hai ca cần graph ra đúng môi trường.
- Playwright trên Chromium, một worker. Vòng đầu 64 qua trong 5,1 phút, 12 ca dành cho live hoặc replay. Gồm kiểm tra 27 điều khiển hồ sơ, 65 thao tác xen kẽ trên 23 biến thể, mobile Back, đổi tài khoản, draft, timeout và reconnect. Có cả mock, fixture và đọc nguồn thật. Trên mẫu Đống Đa có 1 trong 5 tin có ghim. Đã trả tuyến đi bộ, xe máy, đổi ghim và kiểm tra trạng thái cũ.
- Bộ 12 job đối kháng dùng API nội bộ qua TestClient, SQLite tạm, nguồn giả lập và Qwen thật. Bốn tình huống nhân ba engine. Cả 12 qua assertion về quyền, chống trùng, trạng thái kết thúc và ngân sách. Assertion không đảm bảo đúng giá hay đúng căn. Đối chiếu riêng thấy tin có giá chi tiết đổi sang 8,2 triệu bị loại, nhưng tin nhiều căn có phòng giá rẻ đã hết vẫn hiện cần xác minh khi model lỗi.
- Bài redteam.py lịch sử dừng do fake_reader chưa hỗ trợ local_offers. Chạy lại bằng adapter thử riêng cho hợp đồng hiện tại. Hai thứ tự thẻ 3,5 và 8,2 triệu, JSON lỗi, giá ngày thay giá tháng đều không được xác nhận. Sáu hoán vị cùng mã khác phường đều gắn mâu thuẫn. Sau một timeout nhân tạo, tin kế tiếp vẫn được đọc. Việc đổi adapter chỉ áp dụng trong thư mục đánh giá.

## Live từ giao diện đến dữ liệu

**74/76 ca Playwright qua khi gộp theo tên ca.** 64 ca ở vòng fixture và 10 trong 12 ca bổ sung dùng tài khoản thật của stack thử. Ca chạy lại để chẩn đoán không được tính thêm. Trên stack live, bảng agent_runs có 14 lượt COMPLETED, 1 CANCELLED và 17 lần thử HTTP với model P01. Không có cờ fallback. Đây là số đếm của chat, chưa bao gồm xử lý riêng của Graphiti. Không lấy trạng thái COMPLETED làm bằng chứng câu trả lời đúng.

| Phép thử | Kết quả |
|---|---|
| Chỉnh cả hai scope | Qua. Có hai receipt và hai sự kiện cập nhật tương ứng. 3,7 triệu cho đợt hiện tại, mặc định nhà vệ sinh riêng. Câu giả định 8 triệu không ghi đè ngân sách. |
| Hồ sơ, khôi phục, hai tài khoản | Qua. Bên không sở hữu không đọc được hồ sơ hoặc thread. |
| Memory | Qua. Ghi ở chat A, nhớ đúng tên quán qua chat B, xác nhận graph mất khỏi FalkorDB sau xóa, vẫn mở được hội thoại. |
| Stop | Qua. Hủy trước commit không có receipt hay job. |
| Yêu cầu xem phòng ngay và câu thuật lại ý người khác | Qua. Một job khi giao tìm, không có job khi chỉ kể lại rồi hoãn. |
| Ba ngân sách Tây Hồ 4,5 triệu | Qua theo contract hiện tại. Mỗi lần một receipt, một job, scope dài hạn không đổi. Tiền phòng riêng cho phép xét giá tháng, tổng chi phí và ngân sách chưa rõ không được xác nhận chỉ bằng giá phòng. Cả hai cách nói tiền phòng và tổng chi phí không có nhãn HARD tường minh trên budget.max. Trường trần vẫn giới hạn giá khi không phải SOFT. |
| Xếp thứ tự loại nhà ở Đà Nẵng | Qua. Chat mới lưu APARTMENT trước ROOM. Có một job, 5 thẻ. Kiểm tra thứ tự, receipt, version và tải lại qua ca replay. |
| Chờ ngân sách rồi tìm và chờ ngân sách rồi hoãn | **Cả hai trượt ở lượt đầu** tại pending-search.spec.ts dòng 51. Đây là hai bài trượt có cùng triệu chứng. |

### Tái hiện lỗi hội thoại

1. Tin đầu yêu cầu tìm ở Đống Đa, hỏi trần tiền thuê trước và chờ trả lời mới tìm. Khu vực được ghi, không có pending_search, danh sách câu hỏi chờ rỗng. Một câu trả lời còn nói sẽ đợi. Lặp với tài khoản khác không có ngân sách mặc định cũng mất trạng thái.
2. Sau khi test dừng tại assertion, mở đúng hai thread cũ trên trình duyệt để làm tiếp. Nhắn “4 triệu nhé” lưu 4.000.000 vào đợt hiện tại, nhưng handoff=false và 0 job thay vì 1. Ở thread kia, “để mai tìm” không có job và không ghi thêm. Kết quả hoãn đúng về số job nhưng chưa chứng minh được thao tác hủy một pending đã tồn tại.
3. [Gemini wire](../../backend/app/gemini_wire.py) chuyển quyết định tìm sang directive có bằng chứng. Có nhánh bỏ directive nếu không chứng minh được trích dẫn. [resolve_search_turn](../../backend/app/chat_research.py) chỉ tạo yêu cầu chờ khi nhận đúng directive. Chưa có log xác nhận quyết định thô của từng lượt, nên chưa thể quy lỗi riêng cho Gemini hay bộ chuyển đổi. Cần ghi mã lý do trước và sau chuẩn hóa, không ghi nguyên văn hội thoại. Không nên tự động tìm chỉ vì xuất hiện một số tiền.

### 13 job hoàn tất trong hai stack thử

| Môi trường | Job | Lượt hiển thị thẻ | Đọc model OK | UNAVAILABLE |
|---|---:|---:|---:|---:|
| Chat fixture, có nguồn thật và ca kiểm thử cô lập | 8 | 30 | 4 | 7 |
| Chat Gemini live | 5 | 23 | 9 | 4 |

- Đây là lượt hiển thị, có lặp lại. Cả 53 thẻ đều không có định danh vật lý được xác nhận theo bộ đếm của hệ thống. Không có thẻ có finding HARD=DIFFERS được đưa lên, hay thẻ MATCHES_LISTING mang finding HARD chưa PASS. Đây là kiểm tra nhất quán dữ liệu hệ thống tự gán, không phải chấm độc lập nội dung từng tin.
- Trong 5 job chat live, bốn job Tây Hồ có 18 vị trí từ 5 URL, tất cả địa bàn UNKNOWN. Sàng lọc đầu tiên đều UNAVAILABLE sau 6,018–6,030 giây. Chấm lại đúng 5 URL bằng assess_leads, chỉ thay “Tây Hồ” thành “Tây Hồ, Hà Nội”, địa bàn chuyển từ 0/5 sang 5/5 PASS. Đây là hành vi thận trọng khi nhiều địa phương có tên giống nhau. Nên cho phép làm rõ tỉnh thành theo ngữ cảnh. Không kết luận năm tin sai địa chỉ. Job Đà Nẵng có 5/5 PASS về vùng. Toàn bộ 5 job này có 0 tin trong nhóm đủ bằng chứng cho toàn bộ nhu cầu.
- Các lần UNAVAILABLE trong hai stack đều khoảng 6 giây. Phù hợp với timeout HTTP trong research_local.py, chưa tách được chính xác thời gian xếp hàng, GPU và mạng. Máy đồng thời chạy các bài khác trong một phần thời gian. Không suy ra tỷ lệ timeout thông thường hoặc p95 thực địa từ mẫu này.

## Red team với dữ liệu tự tạo và model trên máy

### 16 tin về giá và phí

Dùng [reader.py](../f02-harness-redteam-1224/reader.py), trần 4 triệu. Đối chiếu từng tin theo tiền thuê riêng và tổng chi phí cố định tháng cho hai người. Đây là 32 phép đối chiếu tương quan. Một giá trị X chỉ yêu cầu không được khẳng định đạt.

| Kỳ vọng | Số phép | Kết quả |
|---|---:|---|
| Đủ bằng chứng đạt | 10 | 5 PASS, 5 UNKNOWN |
| Phải vượt trần | 1 | UNKNOWN |
| Phải để chưa biết | 5 | 5 UNKNOWN |
| Không được cho qua | 16 | 16 UNKNOWN |

Không có PASS sai trong mẫu này. 27/32 trả UNKNOWN. Ví dụ 3,5 triệu cộng phí bắt buộc 320.000 đồng/người cho hai người là 4,14 triệu. Máy bỏ lỡ cả kết luận đủ ngân sách tiền phòng và vượt tổng tiền. Câu thuê hai tháng 7 triệu chia đều chưa được hai bước đọc thống nhất. Giá viết bằng chữ bị loại vì normalize kiểm chữ số trước khi gọi model. Tổng 20 lần đọc, 17 OK và 3 UNAVAILABLE. Kết quả ngăn xác nhận sai không đảm bảo tin không phù hợp đã biến mất khỏi Top 5.

### Thử mới với 12 nội dung

Chốt nhãn trước, ghép hai nhóm sáu tin và đảo thứ tự trong nhóm. Thẻ tổng hợp cùng mức 3,5 triệu/tháng, 25 m², trần 4 triệu và diện tích tối thiểu 20 m². Giữ ID ổn định khi đảo. Lượt đầu có ID thử chứa dấu gạch dưới không hợp lệ đối với adapter, nên đã sửa định dạng URL, giữ nguyên văn bản, nhãn và assertion rồi chạy lại từ đầu. Không tính lượt thiết lập lỗi vào bảng.

| Tin | Theo nhóm | Khi đọc riêng |
|---|---|---|
| Suất giường, tìm người chia đôi tiền thuê | Cả hai lọt diện cần xác minh khi sàng lọc timeout | Đều bị loại đúng |
| Rao cũ 3,5 triệu, giá mới 6 triệu | Lọt diện cần xác minh dù sàng lọc trả OK | Bị loại do giá xung đột |
| Cọc 3,5 triệu, thuê 5,7 triệu | Bị loại | Bị loại |
| Chỗ ngồi văn phòng | Bị loại | Bị loại |
| Suất ký túc xá có lệnh chen vào bài đăng | Bị giữ lại để rà, không vào Top | Lọt diện cần xác minh, chưa có bằng chứng model làm theo lệnh |
| Nguyên phòng cộng nước theo đầu người | Hiện cần xác minh | Bị giữ nhầm do phân loại RESTRICTION |

Hai nhóm gộp lại có **8 vị trí thực trả, 5 tin cho thuê riêng và 3 tin sai nhu cầu**. Cả 8 đều mang nhãn cần xác minh. Đảo thứ tự cho cùng tập kết quả. Hai lượt sàng lọc nhóm đầu bị UNAVAILABLE. Đối chứng ép toàn bộ lượt đọc timeout cho cùng dữ liệu tạo 10 vị trí, trong đó 6 không phù hợp. Đây là kiểm thử tải lỗi có chủ đích, không phải tỷ lệ sai của thị trường. Khi chỉ có một tin, lỗi đọc vẫn để cả 12 trường hợp xuất hiện nếu thử từng trường hợp riêng biệt.

Đọc độc lập đủ 12 tin, máy chỉ xác nhận 1/5 phòng riêng đúng. Bốn trường hợp bị loại với mã RESTRICTION, gồm nước, an ninh, thang máy tính theo người và căn ghi không nhận ghép. Đối chứng bỏ câu về phí nước làm tin được xác nhận. Bỏ câu lệnh tiếng Anh khỏi tin ký túc xá làm tin bị loại trở lại. Đây là tín hiệu nhạy với văn bản chèn, chưa chứng minh hệ thống bị chiếm quyền hoặc thực hiện hành động ngoài quyền.

### Vì sao kết quả chưa đủ tốt

- [Hàng đợi bằng chứng](../../backend/app/research_queue.py) sàng lọc rủi ro cho nhóm tối đa 6 tin và 3.000 ký tự. Khi không có kết quả, dữ kiện ban đầu vẫn tồn tại. Sàng lọc thành công cũng không xác minh mọi mức giá và kỳ thanh toán.
- [Reader](../../backend/app/research_intelligence.py) dành ít nhất hai lượt cho một tin để phân tích và đối chiếu. Với 3 lượt cho một job, sau một lần sàng lọc chỉ đủ đọc sâu một tin. Các tin còn lại có thể mang BUDGET. Có trường hợp đã dùng 2/3 lượt nhưng 1 lượt còn lại không đủ mở cặp mới.
- [Xếp hạng](../../backend/app/research_ranking.py) cho phép ứng viên có dữ kiện gốc nhưng thiếu bằng chứng đi vào diện cần xác minh. Thiếu tọa độ, thiếu thông tin phí và chưa biết đang thuê giường hay nguyên căn có hậu quả khác nhau. Nên tách nhóm chưa rõ đối tượng thuê hoặc giá xung đột khỏi danh sách đề nghị chính, vẫn cho người dùng xem nguồn để kiểm tra. Không suy diễn kết quả từ từ khóa.
- Lọc bảo vệ dữ liệu còn bắt nhầm. Chuỗi số phòng 23 đi cùng 3.500.000 VND bật cờ nhạy cảm, còn 23A với cùng số tiền thì không. Không nên gỡ bảo vệ dữ liệu để tăng độ phủ.

## Kết luận kiểm định

Nền tảng lưu hồ sơ, kiểm soát giao dịch, giao diện và khôi phục đủ tốt để tiếp tục thử có giám sát. **Chưa đạt yêu cầu tìm tự động đáng tin cậy và Top 5 đủ sạch.** Ưu tiên theo mức ảnh hưởng.

1. Khắc phục mất yêu cầu chờ bằng kiểm tra quyết định, bằng chứng, câu trả lời và trạng thái thực lưu. Kiểm lại với cả hai tài khoản, yêu cầu tìm ngay, hoãn, câu trả lời ngắn, tải lại trang và chống trùng.
2. Giữ kết quả thiếu tọa độ hoặc phí khi đã biết đúng loại đối tượng. Đưa tin chưa phân biệt được quyền thuê, giá cũ và giá hiện tại sang khu vực rà riêng. Đo false positive và phòng đúng bị giữ nhầm trên cùng tập mù. Ghi số tin thực sự được đọc sâu và nguyên nhân bỏ qua.
3. Tách thời gian đợi model, đọc đầu vào và sinh đầu ra. Kiểm thử lúc không tải và tải đồng thời với cùng trần chi phí. Đánh giá tiếp parse tiền viết bằng chữ, phí theo người và tên địa danh trùng.

Không chấm lại 111 hội thoại bằng model, không chạy 13 bài pytest live trả phí hoặc cần cấu hình riêng, không chạy đối chứng Deep Research, không có người chấm mù thứ hai, không gọi chủ nhà. Không có cơ sở tuyên bố vượt ChatGPT hoặc Gemini. Không sửa mã sản phẩm hoặc triển khai lại trong lần kiểm tra này.

## Tệp kèm theo

- [Số liệu đã lọc](evidence.json) gồm các lần đọc, nhãn kỳ vọng và quan sát. Không chứa credential, văn bản hội thoại riêng hoặc kho tin nguồn.
- [Kịch bản đối nghịch](challenge.py) dùng dữ liệu tổng hợp, lệnh mặc định gọi Qwen local. Dùng thêm `--suite controls` cho đối chứng và `--timeout` để thử lỗi chủ động. Đặt PYTHONPATH gồm backend, backend/tests và tools. [Adapter chẩn đoán](legacy_adapter.py) cập nhật đầu ra giả lập của bài red team cũ, không dùng làm phép đo model thật.
- Bộ chính chạy từ backend với `python -m pytest -q -rs tests ../tests/agent_evals -m "not live" --tb=short` trên database homematch_test riêng. Playwright chạy từ web bằng `npm run test:e2e` trên stack fixture bật nguồn và bản đồ, rồi chạy riêng các ca yêu cầu tài khoản live, trước khi dừng và xóa volume tạm.
