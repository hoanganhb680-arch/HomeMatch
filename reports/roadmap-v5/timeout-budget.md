# Thời gian chờ Gemini và ngân sách đọc tin · 26/12/2026

[Số đo và bằng chứng từng tin](timeout-budget.json) · [Vòng trước](regression-decisions.md)

## Kết quả với nguồn công khai

Tìm phòng trọ, ngân sách tính riêng tiền thuê. Mỗi lần chạy cho phép 8 lượt khám phá, 20 trang chi tiết và 3 lần phân tích. Các lần đo trực tiếp dùng Search.run, PublisherReads và HTTP thật, với chế độ normalized, F02_DECISION_SUPPORT=1 và bộ đọc cục bộ LINKED. Nguồn có thể thay đổi giữa hai lần đọc.

| Ca | Trần mỗi tháng | Số tin đánh giá | Đủ bốn tiêu chí |
| --- | ---: | ---: | ---: |
| Đống Đa trước sửa | 5.200.000 đ | 20 | 0 |
| Đống Đa sau sửa | 5.200.000 đ | 20 | 4 |
| Cầu Giấy, phép thử mở rộng trước bước siết danh từ chỉ loại nhà | 4.500.000 đ | 17 | 4 |
| Đống Đa, kiểm tra ngân sách thấp | 500.000 đ | 20 | 0 |

Ở Đống Đa, bốn tin có giá 3,3 triệu, 4,6 triệu, 4,6 triệu và 4,8 triệu. Từng tin đạt điều kiện về khu vực, loại chỗ ở, trần giá và phạm vi chi phí. Đã truy cập độc lập bốn trang Trọ Hà Nội, cả bốn trả HTTP 200, đối chiếu giá VND theo tháng và địa chỉ trong dữ liệu có cấu trúc. Đây là bốn bài đăng. Chưa xác nhận số căn độc lập, còn phòng hay tổng tiền sau phí. Không cộng số bài trùng qua các lượt chạy.

### Vì sao có thêm kết quả

- Lượt cũ dùng một lần phân tích để chọn từ khóa dù chỉ có một loại nhà. Chế độ LINKED hiện lấy nhãn trực tiếp từ danh mục nếu chỉ có một lựa chọn. Nếu có nhiều lựa chọn thì giữ truy vấn rộng. Ba lần phân tích dành cho hợp đồng thuê, tình trạng tin và đối tượng được thuê.
- Khi gói văn bản vượt giới hạn, ưu tiên mức giá có khả năng đáp ứng trước những tin vượt trần. Tin có giá thấp vẫn phải qua kiểm tra chứng cứ.
- Chỉ bổ sung loại chỗ ở khi các bước kiểm tra thuê riêng, tiêu đề, câu mô tả và đối tượng được trích dẫn cùng hỗ trợ kết luận. Giữ bằng chứng trong kết quả. Tránh ghi đè loại đã công bố hoặc mâu thuẫn. Cách nhận diện tiêu đề tiếng Việt còn bảo thủ. Đổi phiên bản kiểm chứng sang decision-8 để tránh dùng lại kết quả cũ.

## Thời gian chờ và phục hồi

Đo tám lần gọi thật tới gemini-3.1-flash-lite bằng dữ liệu tổng hợp. Bốn lần đọc trả header sau 1.483–5.991 ms, bốn lần lập kế hoạch sau 690–2.744 ms. Cả tám trả HTTP 200. Thời gian tính từ lúc bắt đầu yêu cầu, không cộng các mốc trong JSON. Mẫu nhỏ, chưa kết luận p95.

- F01 dùng lại cùng yêu cầu khi bị treo trước header. Tối đa một lần thử lại cho cả lượt, ba quyết định và bốn lần HTTP. Trừ khoảng nghỉ trước khi chia đều thời gian khả dụng. Khi không đủ chỗ cho hai lần, giữ một lần trong phần thời gian còn lại. Dừng bộ đếm chờ header khi bắt đầu nhận phản hồi. Hạn gốc 10 giây và phần dành cho hoàn tất 0,5 giây giữ nguyên.
- Hai bước xác minh tùy chọn về ý định tìm và cách tính tiền từng bị ngắt sau 2,5 giây dù còn gần 8 giây. Nay dành lại tối đa 2,5 giây hoặc một nửa thời gian còn lại cho phần sau, tùy giá trị nhỏ hơn. Kiểm tra khả năng thử lại theo hạn của chính bước đó. Nếu thiếu chứng cứ, giữ các thay đổi độc lập hợp lệ và chặn yêu cầu tìm chưa được xác nhận.
- F02 trên đường gọi Gemini chỉ thử lại lỗi timeout trước header, dùng khóa riêng và tính thêm một lượt trong hạn mức gốc. Không thử lại do nội dung sai định dạng, do bị giới hạn tần suất hoặc khi đã nhận header. Các bài đọc tin công khai dùng bộ đọc cục bộ. Gemini xử lý hội thoại và được kiểm tra riêng cho đọc và lập kế hoạch.
- Bài gây lỗi có kiểm soát dùng phản hồi đầu dựng sẵn, cố tình treo bước xác minh rồi gọi lại Gemini thật. Lần thử lại trả header sau 1.952 ms, ghi đúng hai biên nhận. Trong lượt web cuối, bước xác minh ca tổng chi phí thực sự chờ 2.586 ms, thử lại thành công sau 884 ms và tạo một tác vụ tìm.

## Phục hồi khi đang đọc tin

Dùng Playwright trên stack riêng cổng 13131. Tạo hội thoại mới và yêu cầu tìm phòng Đống Đa. Đợi biên nhận, trạng thái READING và ít nhất một lượt khám phá. Chạy `docker restart -t 0 hm-a-live-api-1 hm-a-live-worker-1`. Đối chiếu PostgreSQL với API sau khi nhận lại tác vụ. Không khởi động lại DB hay cả máy.

- Cả 5 lần thực sự restart đều có đúng một job được nhận hai lần, cùng snapshot, hai phiên bản, hạn chót và giới hạn. Mỗi lần đọc 20 trang chi tiết, trạng thái COMPLETED với BUDGET_EXHAUSTED. Bốn lượt tìm lại cùng bốn liên kết trong năm gợi ý, gồm lượt cuối. Một lần gửi chat khác hết hạn trước khi có job nên không tính vào 5 lần này.
- Lượt thứ ba có 0 tin khớp. Bộ đọc cục bộ hết 7 giây hai lần. Nhật ký máy chủ ghi nhận hủy lúc 25:27,704 và giải phóng lúc 25:34,126 tính từ khi chạy máy chủ. Lần sau chỉ còn khoảng 0,6 giây để xử lý. Chưa biết nguyên nhân máy chủ chậm ở lượt đầu.
- Đã thêm kiểm tra [trạng thái slot của llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) trước khi ghi nhận lần thử lại sau timeout cục bộ. Chỉ đọc mã HTTP, không lưu nội dung slot. Nếu máy chủ bận, chờ có giới hạn trong hạn đọc cũ. Nếu không xác minh được khả năng nhận việc, bỏ qua lần thử lại. Cần hỗ trợ `/slots?fail_on_no_slot=1` trên máy chủ đọc. Thử trực tiếp bằng gói tổng hợp đồng thời trả 503 rồi báo rảnh sau 3.702 ms, lúc đó yêu cầu trước đã xong. Lượt restart thứ năm chạy bản sửa này, không tái tạo được chính xác lần treo máy chủ trước đó.

## Kiểm thử và giới hạn

- Backend Linux, PostgreSQL tạm, MODEL_MODE=fixture và F02_DECISION_SUPPORT=1. `python -m pytest -p no:cacheprovider -q --tb=short -rs tests ../tests/agent_evals -m "not live"` qua 1.678, bỏ qua 3, tách 14 bài live, 458,16 giây, exit 0. Chạy riêng test_memory với FalkorDB qua 22/22, gồm ba ca trên. Có cảnh báo Pydantic của Graphiti.
- Bộ đầy đủ chạy trước các điều chỉnh cuối về chia thời gian và kiểm tra slot. Sau đó chạy riêng 434 ca qua, 1 bỏ qua do cần PostgreSQL riêng. Sau lần sửa F01 cuối chạy 38 ca liên quan thời hạn, thử lại, câu hỏi chờ và xác minh từ test_gemini_agent và test_search_contract. Sau lần sửa F02 cuối, `uv run --no-sync pytest -q -p no:cacheprovider --tb=short tests/test_linked_reader.py tests/test_independent_reader.py tests/test_verified_research.py tests/test_decision_support.py -m "not live"` qua 136/136. Các bộ có phần trùng nhau.
- Backend live theo cụm bằng `python -m pytest -p no:cacheprovider -m live --tb=short` với các cờ tương ứng. Qua 11/14 ban đầu, ba ca quá hạn qua 3/3 khi chạy riêng với cùng hạn mức. Các lần này diễn ra trước khi hoàn tất điều chỉnh thời gian chờ. Không chứng minh đã loại bỏ timeout của nhà cung cấp.
- Web fixture `npx --no-install playwright test --trace off` qua 73, bỏ qua 21 ca có điều kiện. Chạy riêng 8 ca Gemini bằng một worker trên chat-research, cost-scope-live, live-audit và pending-search. Theo thứ tự qua 4/8, 7/8, 2/8, 6/8, 6/8, các lượt đều exit 1. Có hai HTTP 503 liên tiếp và bốn lượt bị chặn trong thời gian tạm ngừng ở lần thứ ba. Một lần trước bản cuối hiểu nhầm ngân sách chưa rõ thành tiền thuê riêng.
- Hai ca chưa qua ở lượt cuối gồm yêu cầu xem ngay bị hết thời gian ở bước xác minh và ngân sách chưa rõ phạm vi có một tiêu chí bị từ chối do thiếu căn cứ. Ca thứ hai lưu trần tiền và khu vực, không gán phạm vi phí, không mở tìm kiếm. Cần phân biệt tiêu chí thiếu căn cứ do model tự thêm với tiêu chí có thật bị trích sai trước khi cho phép bàn giao. Không hạ yêu cầu về chứng cứ để qua bài.
- `uv run --no-sync ruff check app tests migrations`, `uv run --no-sync ruff format --check app tests migrations`, `uv pip check`, `npm run typecheck` và `git diff --check` đều exit 0. Git cảnh báo chuyển LF sang CRLF. Không thay mã web, không triển khai lên dịch vụ 3030. Các báo cáo không chứa khóa hay lịch sử trò chuyện.
