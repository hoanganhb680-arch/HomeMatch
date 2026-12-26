# F02 · Gợi ý nới điều kiện, chi phí và hành trình

Ngày 26/12/2026. Bản thử decision-6, Git đối chứng `7867f034dce5fc6cfccf3cf2af51e46a3c35efa8`. Môi trường local riêng trên 13073. Cổng 3030 giữ v10. Không gọi Gemini. Giới hạn mỗi job vẫn là 8 lượt tìm, 20 lượt đọc chi tiết và tối đa 3 lượt model.

## Từ kết quả rỗng đến phương án có thể thử

- Một trang danh sách có thể đã chứa các mức giá gần trần. Lọc ngay khi đọc trang làm mất cả cơ hội đo mức nới cần thiết. Bản thử dành ưu tiên cho các lượt đọc có khả năng khớp. Thẻ giá vượt trần và nhánh mở rộng không còn giữ chỗ khi tính ngân sách phân trang. Hai nhánh phát hiện cùng một URL chi tiết dùng chung lượt đọc.
- Với nguồn hỗ trợ, nếu truy vấn hẹp rỗng, thử thêm một trang cùng tỉnh thành trong phần ngân sách còn lại. Tên khu vực được đối chiếu với dữ liệu hành chính. Khu thay thế phải có chứng cứ từ địa chỉ tin. Cùng tỉnh thành chưa chứng minh hai khu ở gần nhau.
- Độ phủ và bằng chứng được kiểm tra riêng. Nếu hết lượt nhưng các nguồn và model đã trả kết quả hợp lệ, vẫn có thể đưa ví dụ từ những tin đã đọc. Giữ cảnh báo khảo sát chưa đầy đủ. Lỗi đọc, mâu thuẫn, chi phí chưa rõ phạm vi và điều kiện HARD chưa chứng minh vẫn chặn gợi ý phụ thuộc vào chúng.
- Từ mỗi tin bị loại, tạo một thay đổi thử rồi đánh giá lại tất cả điều kiện bằng cùng bộ đối chiếu. Ưu tiên thay ít điều kiện, giữ thứ tự ưu tiên và trọng số. Nếu cùng phải đổi giá và diện tích, giữ các phương án đánh đổi khác nhau. Ví dụ tăng ít tiền nhưng mất nhiều diện tích và ngược lại. Không tự đổi thuê riêng sang thuê giường. Tiện ích được chuyển thành ưu tiên trong bản thử. Điều kiện phức hợp chưa biểu diễn được vẫn cần làm rõ.
- Gợi ý chỉ dùng dữ liệu có trong lượt đó. Khi chọn tìm thử, server kiểm tra chủ sở hữu, phiên bản hồ sơ, hạn dùng, chính sách đọc và phương án gốc. Một lần thử tiếp theo giữ các loại nhà đã thêm. Hồ sơ và các tin của lượt trước không đổi.

Thiết kế có tham khảo [IQR về truy vấn không có kết quả](https://mott.in/papers/MottinSIGMOD2014IQR.pdf) và [truy vấn skyline tương tác](https://www.sciencedirect.com/science/article/pii/S0020025512002514). Chỉ so mức nới giữa các phương án cùng nhóm điều kiện. Không quy đổi m² sang tiền bằng một hệ số giả định.

## Chi phí và vị trí

- Tiền thuê, phí theo phòng, phí theo đầu người và giá sau khuyến mại được tính riêng. Chỉ kết luận tổng tiền khi nguồn xác nhận phạm vi phí, số người nếu cần và giá tháng cao có bằng chứng. Tham khảo cách [Zillow phân biệt giá cơ bản và giá gồm các khoản bắt buộc](https://www.zillow.com/learn/rental-pricing-transparency/). Số người dùng nhập để tính thử chỉ ở UI.
- Hai bài cùng mã căn nhưng có lịch giá khác nhau không thể tạo kết luận đạt nhờ chọn bài mới nhất. Hai tọa độ khác nhau không tạo một ghim đại diện tùy ý. Nếu tỉnh thành không xác định thì tên phường trùng chưa đủ xác nhận vị trí.
- Dùng [ma trận Valhalla](https://valhalla.github.io/valhalla/api/matrix/) từ mỗi ghim tới một đích. Loại dữ liệu sai kiểu, sai đơn vị và đường đi tức thời bất hợp lý. Cho phép nhập số phút dự phòng. Giao thông giờ cao điểm và lối vào thực tế chưa được xác nhận, nên ETA không dùng để đánh dấu HARD hoặc đổi hạng.

## Bằng chứng ngoài luồng

- [35 test](../../backend/tests/test_search_tradeoffs.py) gồm cả 100 bộ chi phí sinh theo seed, 8 tin mỗi bộ. Tính độc lập giá tháng cao cộng phí từng người, so tin được thêm vào và URL minh họa, đảo thứ tự, kiểm tra hồ sơ gốc. Có giá trị giả kiểu số, phí âm, địa danh trùng, nhân đôi lượt đọc, điều kiện thiếu và thử nhiều lần.
- [8 ca UI live](e2e.jsonl) ghi nhận 8 job hoàn thành và 4 hủy. 24 lượt model trả OK, 25 vị trí hiển thị, 20 thẻ có dự toán, 0 đủ căn cứ tổng phí. Có thao tác hủy ngay sau tạo, mở lịch sử, đổi hồ sơ khi đã có kết quả, đổi điểm đến, chuyển tin và xóa hành trình. Chat F01 dùng fixture. F02 dùng Chromium, PostgreSQL, worker, Qwen và nguồn thật.
- [Lặp lại trên bản sửa phân trang và bật ma trận local](e2e-final.jsonl). Hai ca UI tạo ba job. Hai Bà Trưng với trần 1 triệu không có tin đạt. Từ 11 quan sát, hệ thống đưa ra phương án 3,8 triệu. Thử một lần có một tin đạt theo nội dung đăng, chưa có mã căn hay xác nhận còn trống. Trần ban đầu vẫn 1 triệu. Kiểm tra nhập phí tháng, thử phí âm, tiền cọc, tiền trả trước và khoản một lần ngay trên thẻ này.
- Đống Đa có 3/5 tin kèm tọa độ. Màn hình so sánh hiển thị 4 điểm đi sau khi chọn thêm điểm thủ công. Không tính đó là 4 địa chỉ có ghim từ nguồn. Đi bộ 605 m và xe máy 1.355 m giữa hai mốc do người dùng chọn. Khi chuyển tin, tuyến xe máy từ một ghim nhà đăng là 3.687 m. Thử xóa đích không còn tuyến cũ. Đo lại 48 tuyến và 8 ma trận trên [đồ thị OSM](../f02-boundaries/README.md) cho tệp kết quả khớp hash.

## Đối chứng

| Phép thử | v10 | Bản thử |
|---|---:|---:|
| 36 ca mô phỏng cũ, số vị trí xác nhận đúng | 122 | 122 |
| Số báo đạt HARD sai trên mô phỏng | 8 | 0 |
| Recall trung bình trong Top 5 mô phỏng | 95,26% | 95,26% |
| nDCG@5 mô phỏng | 0,9822 | 1,0000 |
| 290 mã căn lịch sử, số vị trí đúng | 55 | 55 |
| Đổi thứ tự Top 5 khi đảo đầu vào trên 36 nhóm lịch sử | 10 | 0 |
| Đổi thành viên Top 5 khi đảo đầu vào trên 36 nhóm lịch sử | 3 | 0 |

[Mô phỏng v10](final-baseline-pool.json) và [bản thử](final-candidate-pool.json) dùng cùng đầu vào. Chênh lệch số vị trí xác nhận đúng có khoảng bootstrap 95% [0, 0]. [Đo trên bảng giá Đà Nẵng](final-archive.json) dùng seed 20261226, gộp tin lặp theo mã, có 20 nhóm rỗng và kiểm tra 36 phương án bằng phép lọc độc lập. Đợt đăng ký đã đóng. Không đưa các căn này vào nguồn nhà đang cho thuê.


### Mẫu thật và quyết định phát hành

Chấm 34 tin thu từ Trọ Hà Nội và eno.vn. Trần thử 6 triệu tiền thuê riêng, khu theo yêu cầu. [Nhãn](labels.json) gắn với hash nội dung, lập trước khi mở điểm từng bên. Một người chấm AI. Hai nhánh đọc cùng mẫu đã lấy một lần, đảo thứ tự chạy giữa các khu. Đây là phép đo sau thu thập. Chưa đo lợi thế tìm rộng trên toàn thị trường.

| Khu | Số tin đọc được đưa vào chấm | Số vị trí đề xuất mỗi bên | Đủ bằng chứng theo tin mỗi bên |
|---|---:|---:|---:|
| Hai Bà Trưng | 6 | 5 | 5 |
| Thanh Xuân | 6 | 4 | 4 |
| Nam Từ Liêm | 6 | 5 | 5 |
| Quận 3 | 8 | 5 | 0 |
| Phú Nhuận | 8 | 5 | 0 |

Cả hai có 14 vị trí xác nhận đúng và 10 cần kiểm tra thêm. Không có báo đạt sai so với nhãn, tin thuê giường bị loại. 17 tin được gắn đủ bằng chứng trong toàn tập, 16 chưa rõ giá tháng cho cả căn và 1 bị loại. Chưa thể coi các tin này là căn phân biệt hoặc còn trống. Hai bản dùng 15 lượt local mỗi bên cho 5 cặp, cùng thứ tự ở cả 5 khu.

Lần đầu [market.jsonl](market.jsonl) được đối chiếu lại trên mã cuối. [Lượt lặp](final-market.jsonl) gặp ReadError khi lấy Quận 3. Bộ chấm từ chối mẫu thiếu. Dùng [recover_sample.py](recover_sample.py) thu lại riêng [cặp Quận 3](recollected.jsonl) ở một lần đo mới, bảo toàn 4 cặp đã hoàn tất. Ghi nhận riêng chi phí thu thất bại. [Kết quả ghép](paired.jsonl) qua `python reports/f02-tradeoffs/score.py paired.jsonl` sau khi kiểm đủ cùng hash, nguồn, khu vực và trần. Kết quả không đại diện cho độ sẵn sàng liên tục của nguồn.

**Giữ v10.** Không có cải thiện về số vị trí đúng trên mẫu thật hoặc bằng chứng về số phòng riêng biệt tăng. Thiếu kho căn đang mở có mã xác thực và người phân xử thứ hai. Chưa có dữ liệu giao thông thực địa hoặc tổng phí đầy đủ để nâng mức xác nhận.

## Cách lặp lại

- Dùng Python của backend theo uv.lock. Thêm backend, backend/tests, reports/f02-reader-contest, reports/f02-lease-1225, tools, reports/f02-independent rồi reports/f02-decision vào PYTHONPATH theo đúng thứ tự. Xuất backend/app của Git v10 bằng git archive, đặt TRIAL_BASELINE_BACKEND trỏ tới thư mục backend đã xuất. Dùng Qwen qua llama-server ở loopback cổng 17827. Trong Docker thử, đặt F02_READER_NETWORK=docker-desktop và F02_PORTAL_LOCAL_PORT=17827. Không cấu hình Gemini.
- [Đọc tin](sample.py) qua các adapter được nêu trong [danh mục quyền](../../docs/f02-source-permissions.md). Chạy `python reports/f02-tradeoffs/sample.py` với SAMPLE_OUTPUT mới. Phạm vi mẫu nằm trong script đánh giá. [Chấm](score.py) bằng `python reports/f02-tradeoffs/score.py final-market.jsonl`. Dừng khi tập hash, khu, nguồn hoặc trần giá thay đổi. Khi chấm mẫu mới, giữ riêng nhãn trước khi mở kết quả. Không lưu văn bản bài đăng, ảnh hay số liên hệ trong báo cáo.
- Chạy `python reports/f02-decision/replay.py` ở hai tiến trình theo TRIAL=baseline và TRIAL=candidate, đặt RESULT_NAME mới cho mỗi lượt và đưa backend v10 lên đầu PYTHONPATH riêng ở nhánh đối chứng. Chấm bằng grade.compare() trong reports/f02-decision với hai tệp tương ứng. Chạy `python reports/f02-independent/archive.py <units.json>` theo [quy trình dữ liệu lịch sử](../f02-independent/README.md), TRIAL_SEED=20261226 và ARCHIVE_RESULT mới.
- Dựng stack cô lập với MODEL_MODE=fixture, F02_DECISION_SUPPORT=1 và database riêng. Trong web chạy `npm run test:e2e` khi tắt các cờ live. Để lặp lại phần live, đặt HOMEMATCH_TEST_URL trỏ tới stack thử, bật LIVE_RENTAL_SOURCES, LIVE_MAP_PROVIDERS và LIVE_DECISIONS bằng 1. Chạy `npm run test:e2e -- tradeoff-live.spec.ts journey-live.spec.ts listing-evidence-live.spec.ts research-adversarial.spec.ts research.spec.ts -g "real evidence supports|routes between selected|live search outside|actual publisher|evidence|reassess|cancel, switch|cancel a source|reads attributed"`. Tùy thời điểm, dữ liệu và số phương án có thể thay đổi.
- Kiểm tra bổ sung ma trận bằng `python reports/f02-tradeoffs/serve_matrix.py <valhalla.json> 17636 230` với môi trường và đồ thị từ [M2](../f02-boundaries/README.md). Bridge chỉ nghe loopback, chạy Valhalla native cho từng yêu cầu trong 230 giây. Đặt F02_LOCAL_MATRIX_URL=http://host.docker.internal:17636 cho API và worker Docker Desktop, bật LIVE_LOCAL_MATRIX=1 khi chạy lại hai file journey-live và tradeoff-live. Không truyền tọa độ hàng loạt tới dịch vụ công cộng.
