# HomeMatch · kiểm thử gián đoạn và bằng chứng trái ngược, 25/12/2026

Đo trên working tree của main tại a1b8ea3, có cả thay đổi chưa commit từ trước. Docker Compose hm-final25 dùng PostgreSQL 17 tạm, worker, API fixture và Next.js build mới trên 127.0.0.1:13482. Test DB và FalkorDB chạy riêng, không tái sử dụng volume của người dùng. Không thay đổi bản 3030. Không gọi Gemini.

## Ca đỏ trước khi sửa

| Sự cố tái hiện | Nguyên nhân và thay đổi | Bằng chứng |
|---|---|---|
| 409 khi tab khác đang chạy, 422 và 429 làm mất nội dung vừa gửi và khóa Gửi | Gộp từ chối đã biết với mất phản hồi. Tách mã lỗi ứng dụng trước sự kiện đầu tiên. Giữ đối soát cùng request ID khi chưa rõ kết quả, trả tin bị từ chối về nháp. | [Test Chromium](../../web/tests/aqua-calm.spec.ts) |
| Tin bị từ chối về sau khi đã gõ tin khác, tải lại mất một bản | Lưu hàng đợi chưa gửi theo tài khoản và thread trong tab. Không ghi đè nội dung đang gõ. Xóa khi đăng xuất. | Ca hai nháp, reload, xóa nháp đang gõ và đăng xuất |
| Bấm Dừng hai lượt liên tiếp chỉ có một POST | Khóa theo hội thoại còn hiệu lực khi POST cũ trả chậm. Định danh lượt đang dừng và bỏ phản hồi đã lỗi thời. | Hai stream thật, giữ rồi thả phản hồi bằng Playwright |
| Kết quả muộn vẫn có thể tạo job sau deadline, cả trước và sau ghi | Kiểm tra lại deadline đã lưu khi giữ khóa tài khoản và trước khi chấp nhận kết quả. Giữ receipt và snapshot đã commit khi kết thúc FAILED. | [Test deadline và replay](../../backend/tests/test_chat.py) |
| P02 chấp nhận kết quả của adapter nuốt tín hiệu hủy | Kiểm tra cả thời lượng thực lẫn trạng thái timeout trước khi ghi receipt. Vẫn tính lượt đã dùng. | [Test adapter trả muộn](../../backend/tests/test_evidence_boundaries.py) |
| Giá mới lớn hơn nằm trong tiêu đề hoặc dùng đơn vị khác, hai lượt đọc cùng trích giá cũ, tỷ giá che giá mới, câu có cả phí và sửa giá | Dùng lại cách đọc số và đơn vị cho toàn bộ bằng chứng của một tin. Không cho phép một con số khớp tự chứng minh giá. Chỉ loại số phí đã đối chiếu, không xóa cả câu. Với nhiều căn dùng phần bằng chứng riêng của căn. | [13 ca giá và đối chứng](../../backend/tests/test_price_disagreement.py) |

Đợt đầu siết mọi chênh lệch làm rớt hai tin có phí nhỏ hơn. [Mất phản hồi](lost.jsonl) chỉ còn 9/11. Sau sửa, khoản nhỏ hơn chưa phân loại có thể đi đường gợi ý tạm với ngân sách UNKNOWN. Xác nhận HARD vẫn cần đối chiếu đầy đủ. Phần đọc ký hiệu tiền chỉ được dùng để chặn kết luận thiếu căn cứ. Không thêm từ khóa suy ra ý định, HARD hay địa danh.

## Qwen local

Dữ liệu tổng hợp qua scheduler thật, tối đa ba lần đọc mỗi nhóm. Chấm tin hiển thị so với tập nhãn, tách riêng số đánh giá đạt. Hai chiều nạp của cùng nhóm là phép thử tính ổn định. Không cộng các lượt lặp thành phòng mới. Đây là thử nghiệm hồi quy, chưa đo recall thị trường.

- [Bộ mới](adverse.py) có mười tin, ba tin hữu ích. Có sửa giá, phí điện, giường, chia tiền theo người, thuê chỗ để xe và căn đã có khách. [Lượt lỗi](final-adverse.jsonl) giữ 4/6 lượt tin đúng do cả ba lần đọc nhóm đầu bị timeout. [Chạy khi đã nóng](warm.jsonl) và [đo lại](retest.jsonl) giữ 6/6, trong đó 4 lượt đạt, 2 cần kiểm tra thêm. Không lọt tin ngoài nhãn.
- [Giả lập timeout lần đầu](final-lost.jsonl) thay lượt đầu bằng lỗi tức thì, hai lượt sau gọi Qwen thật. Giữ 11/11 tin hợp lệ ở mức cần xác minh. Phép thử này không đo thời gian chờ thật.
- [Bộ cũ mô phỏng từ chối](final-abstain.jsonl) có một ValidationError vì chọn kiểu trả lời theo nguồn thay vì tác vụ. [Đã sửa cách tiêm lỗi](../f02-harness-1225/challenge.py). [Đo lại](valid-abstain.jsonl) giữ 9/11 khi lượt tiếp theo timeout thực. [Lặp lại](repeat-abstain.jsonl) giữ 11/11, không có ValidationError. Không đổi nhãn.
- [Ngoại tệ](final-fx.jsonl) giữ duy nhất tin có bằng chứng quy đổi, ở mức cần kiểm tra. Năm phản ví dụ gồm cọc, giường, khuyến mại, đã cho thuê và tiền tuần đều không được chọn.

Quan sát được ReadTimeout khi chạy đồng thời các bài kiểm thử. Chưa cô lập được chi phí nạp model, xếp hàng và tranh chấp tài nguyên. Lượt quá hạn mất ứng viên khi thiếu bằng chứng. Không kéo dài timeout, không tăng hạn mức và không coi kết quả thiếu kiểm chứng là đạt.

## Kiểm chứng chéo

[Đọc bình thường](replay-live.jsonl) giữ 11/11, một lượt đạt toàn bộ tiêu chí. [Lặp lại mất phản hồi](replay-lost.jsonl) có thêm ba timeout thật ngoài năm lỗi chủ động tiêm, chỉ giữ 7/11. [Quy đổi](replay-fx.jsonl) không đổi. Không lấy riêng số 11/11 để đánh giá độ ổn định. Cả 16 tệp đều có 0 lượt xuất hiện ngoài nhãn ở các vị trí đề xuất. Các nhãn tổng hợp do người viết test đặt trước, chưa có giám khảo độc lập.

Playwright trên Chromium với seed 459921 có 61 ca qua, 20 ca tích hợp tùy chọn không bật mặc định. Bao gồm 96 bước trộn thao tác ở 6 kích thước màn hình, 65 click chạm 24 biến thể điều khiển, 27 mục sửa hồ sơ, Back và Forward, đổi tài khoản, lỗi phản hồi trước SSE, lịch sử và kết quả STALE. [A2A](../../web/tests/a2a.spec.ts) gửi 5 POST đồng thời cùng ID từ Playwright API và một POST cùng ID khác nội dung. Nhận một cặp tin nhắn, một job, mỗi stream có đúng một sự kiện hoàn tất, nội dung đổi bị từ chối. Lần trước seed 618193 báo một lỗi test do bộ chọn đếm cả textarea đã phục hồi, đã giới hạn bộ chọn vào vùng thông báo và chạy lại. Các tình huống lỗi HTTP dùng chặn phản hồi có chủ đích. P01 dùng fixture, không suy diễn chất lượng Gemini từ kết quả này.

### Kết nối nguồn thật

Khi API chưa bật reader, Hà Đông đọc và đánh giá được 14 tin, không có lead và có 5 tin chờ kiểm tra. Chỉ bật reader cho worker vẫn không phát sinh model_actions. F02 được chạy trong ChatRuntime của API. Worker chuyên trách memory. Đổi [kiểm tra lúc khởi động](../../tools/start-homematch.ps1) sang kiểm tra từ api. Xác minh cú pháp PowerShell và chạy lệnh kiểm tra ở cả API thử nghiệm và API hiện hữu, đều nhận HTTP 200. Không khởi động lại stack chính.

Khi cấu hình API thử nghiệm bằng F02_PORTAL_LOCAL_PORT=17827 và F02_READER_NETWORK=docker-desktop, lần đầu sàng lọc Hà Đông timeout 6022 ms, hai lượt phục hồi lần lượt 1115 và 1570 ms. Được 2 tin đạt điều kiện khu vực duy nhất, chưa xác minh còn trống, không xác nhận tiền thuê. Đổi diện tích tối thiểu thành 27 m², reload, kiểm tra phiên bản mới, đánh giá lại tin đã có và chỉ một job được trả về với trạng thái STALE. Không lưu tin cá nhân vào báo cáo.

[Tổng hợp không chứa nội dung tin](observations.ndjson). Các số này đo từng lượt chạy. Địa chỉ, tài khoản, ID và văn bản tin không được xuất. Đã thử LIVE_RENTAL_SOURCES=1 trên tài khoản tạm với Qwen thật ở API.

| Lượt tìm và thao tác | Đã đánh giá | Vào danh sách | Đủ điều kiện theo tin |
|---|---:|---:|---:|
| Đà Nẵng, kiểm tra nguồn và khu | 20 | 4 | 4 theo khu vực |
| Đống Đa, 4,5 triệu, đóng rồi mở bằng chứng | 17 | 4 | 1, ba tin còn thiếu bằng chứng giá |
| Hà Đông, đổi diện tích và kiểm tra lịch sử | 14 | 4 | 4 theo khu vực trước sửa |
| Cầu Giấy, 4 triệu, sau đó xóa vùng lọc | 19 | 4 | 1 |
| Không giới hạn vùng, giữ trần tiền | 20 | 0 | 0 |

Ca xóa bộ lọc không tự gán lại Hà Nội, trả 5 tin chưa xác minh bên ngoài danh sách đề xuất. 14 tin vượt sức chứa gói, 5 tin chưa kết luận được và 1 tin có xung đột giá. Đã tiêu ba lượt đọc, không đủ dữ kiện để kết luận thị trường không có phòng. Không có xác nhận phòng còn trống hay mã căn vật lý trong các nhóm trên.

Ngoài ra đã chạy ca hủy liên tiếp, mở lịch sử cũ, khôi phục bản nháp và gửi lại đúng giá trị đang hiển thị, hủy rồi reload, và ISOLATED_F02_STACK=1 để kiểm hai scope, gửi lặp, đúng một job, phiên bản và cách ly hai tài khoản.

Kiểm tra bản đồ với LIVE_MAP_PROVIDERS=1 có 3/5 tin có ghim. Cùng cặp mốc công cộng cho đường đi bộ 605 m và xe máy 1.355 m. Chuyển ghim tính lại tuyến, đổi điểm đến xóa tuyến và thời gian cũ. Không dùng phép thử này để xác nhận địa chỉ cửa nhà hay thời gian giao thông thực tế.

Tổng 69/81 ca Playwright qua khi gộp theo ca duy nhất, gồm 61 mặc định và 8 chạy riêng với tích hợp. 12 ca chưa chạy cần phiên live, Gemini hoặc bản ghi có thứ tự ưu tiên. 13 test backend đánh dấu live không thuộc lượt offline. Đã dừng project hm-final25, kiểm tra 3030 trả 200. Chưa triển khai các sửa đổi lên 3030.

## Chạy lại

- Trong backend dùng `python -m pytest -q --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m "not live" -rs` với TEST_DATABASE_URL của PostgreSQL tạm. Kết quả 938 qua, 2 bỏ qua, 13 loại theo marker. Bật riêng HOMEMATCH_TEST_FALKORDB=1 và GRAPHITI_HOST=127.0.0.1 trên network riêng rồi chạy `python -m pytest tests/test_memory.py -k "local_graphiti_retrieval or recall_distinguishes" -q`, cả 2 qua. Graphiti còn cảnh báo Pydantic. Không bật biến Graphiti trên toàn bộ suite vì bootstrap mặc định đòi cấu hình model khi có host.
- Trong web chạy `npm.cmd run typecheck` và `npm.cmd run test:e2e` với HOMEMATCH_TEST_URL của stack tạm. Lần kiểm tra Windows ban đầu thiếu Leaflet và MapLibre. Khôi phục dependency từ manifest bằng `npm.cmd install --ignore-scripts --no-save --no-audit --no-fund --prefer-offline`. Không thay manifest, lockfile. Build và typecheck trong image cũng qua.
- Từ repo đặt PYTHONPATH bằng `backend;backend/tests;tools` trên Windows và F02_READER_POLICY bằng `compact`. Dùng Python trong backend/.venv. Chạy `reports/f02-red-final-1225/adverse.py --port 17827`, `reports/f02-harness-1225/challenge.py --port 17827 --mode timeout` (lặp với abstain và live), `reports/f02-recall-1225/redteam.py --port 17827`. Chạy `python reports/f02-red-final-1225/score.py` để kiểm tra bảng kết quả đã lưu.
