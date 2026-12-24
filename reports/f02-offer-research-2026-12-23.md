# F02 · So sánh cách tìm và đối chiếu phương án thuê

Ngày 23/12/2026, nhánh `codex/architecture-verification`, localhost:13045. Đối chứng là mã đang chạy của worktree trước phiên này. Bản đó đã có A2A, lịch đọc, checkpoint, quyền hủy và nhiều adapter ngoài hai nguồn trong tài liệu đề xuất. HEAD 4eb7ed0 riêng lẻ không đại diện cho worktree.

## Quyết định phát hành local

Giữ `F02_RESEARCH_ENGINE=baseline` và dùng bộ biên dịch, đọc bằng chứng, chấm và hiển thị mới với mọi lịch. Có thể thử `adaptive` qua cấu hình API cho job mới. Chưa đủ bằng chứng thay lịch mặc định. Không dùng thêm Gemini, không có API tính phí, không gửi liên hệ, không đổi cấu hình F01 hay memory.

- **Đầu vào.** `research_plan.py` làm việc trên bản sao theo lượt. Điểm đến và khu vực có vai trò riêng. Trần tổng HARD vẫn được chấm khi người dùng nhập trần tiền thuê ở form. Trường `budget.total_max` chỉ tồn tại trong phép chấm hai trần. Khi số người hoặc chi phí còn thiếu, cận dưới có thể chứng minh vượt trần nhưng không chứng minh tổng nằm trong trần.
- **Đơn vị.** `research_offers.py` tách bảng có mã, m², đơn giá tháng và phụ phí cộng rõ theo người hoặc phòng. Mã phương án ổn định theo bài đăng và mã dòng. Một bài có thể đóng góp nhiều phương án. Không chuyển tiện ích của bài gộp sang từng phòng, không nâng mã tự ghi thành mã phòng có thẩm quyền. Thiếu kỳ thuê, xung đột mã, giá ngoài khoảng hay dòng mơ hồ thì không ghép dữ kiện. Các mẫu đa phòng tự do và bảng thiếu kỳ thuê vẫn chưa được hỗ trợ. Đường tách bảng đang nối vào nguồn Trọ Hà Nội, còn eno dùng bằng chứng một bài và feed có mã căn dùng hợp đồng riêng.
- **Kiểm chứng.** Diện tích có thêm đường xác minh bằng trường có nhãn và tiêu đề cùng số đo. Khoảng số khác trong tiêu đề không vô hiệu diện tích. Với giá MON và VND chỉ có trên thẻ và dữ liệu cấu trúc, có thể hiển thị giá niêm yết. Một giá như vậy chưa chứng minh giá nguyên phòng. Phân biệt trạng thái căn trống do nguồn công bố với xác nhận thực. Không có kênh xác nhận chủ nhà hay thời gian còn hiệu lực thì không dùng nhãn xác nhận.
- **Điều phối.** Giữ Python chọn trong các lượt đọc hợp lệ, kiểm tra ngân sách, chủ sở hữu và phiên bản sẵn có. Không cấp URL tùy ý cho model. Mở thêm trang eno theo offset tăng, giữ bộ lọc, dừng khi lặp, bị giới hạn hoặc đủ thẻ cho ngân sách. Tín hiệu diện tích trên thẻ chỉ ưu tiên thứ tự mở. Ưu tiên tin gộp có thể tiết kiệm lượt đọc, nhưng không giả định mọi khoảng giá đều có phòng. Không tạo tool VERIFY tách rời khi không có nguồn độc lập giải quyết điều kiện đó. Kiểm tra diễn ra trên dữ kiện thật ở từng lượt đọc. ETA, sức chứa, ngày nhận, chính sách thú cưng chưa có căn cứ vẫn chưa rõ.
- **API và UI.** Danh sách trường công khai dùng chung cho kết quả tạm và cuối, giữ nhật ký yêu cầu và checkpoint nội bộ. Mỗi kết quả có nhóm khớp, bằng chứng và tình trạng trống riêng. Dùng mã phương án trong chat, form và chọn điểm bản đồ, hỗ trợ báo cáo cũ qua URL. Câu hỏi cho người đăng chỉ là bản nháp.

## Đối chứng nguồn thật

[Trọ Hà Nội](https://trohanoi.com/llms-full.txt) và [MCP công khai của eno.vn](https://eno.vn/developers/mcp). Giữ phản hồi dùng chung trong bộ nhớ của phép đo, mỗi yêu cầu khác nhau chỉ đọc một lần, không lưu trang hay thông tin liên hệ. Tổng 24 yêu cầu mạng khác nhau ở lần so cuối. Mỗi nhánh tối đa 4 lượt tìm và 5 lượt đọc chi tiết mỗi hồ sơ. Cột giá đếm tiền thuê có căn cứ cho cả phòng. Cột niêm yết gồm cả các tin chỉ có giá công bố. Kết quả do máy đối chiếu, không phải nhãn chấm mù.

| Hồ sơ và lịch | Top | Đủ 3 HARD | Có diện tích | Có giá thuê | Có giá niêm yết | HTTP logic |
|---|---:|---:|---:|---:|---:|---:|
| Hà Nội 5 triệu, 20 m² · cũ | 5 | 0 | 0 | 0 | 0 | 9 |
| Cùng hồ sơ · mới mặc định | 5 | 0 | 0 | 0 | 5 | 9 |
| Cùng hồ sơ · thích ứng | 5 | 0 | 1 | 0 | 5 | 9 |
| Hà Đông 4,8 triệu, 18 m² · cũ | 2 | 0 | 1 | 0 | 0 | 6 |
| Cùng hồ sơ · mới mặc định | 2 | 0 | 1 | 0 | 2 | 6 |
| Cùng hồ sơ · thích ứng | 2 | 0 | 1 | 0 | 2 | 6 |
| TP.HCM 7 triệu, 18 m² · cũ | 5 | 0 | 0 | 2 | 5 | 6 |
| Cùng hồ sơ · mới mặc định | 5 | 1 | 1 | 2 | 5 | 6 |
| Cùng hồ sơ · thích ứng | 5 | 1 | 1 | 1 | 5 | 6 |

[Tin 40 m², 5 triệu](https://eno.vn/listings/cmxzpmhjn000j01s2c8x2bick) là trường hợp cải thiện ở TP.HCM. Mẫu Hà Nội chưa có bằng chứng thắng về số phòng đủ điều kiện. Chưa có giao dịch hay xác nhận ngày trống. Các tin lặp qua nhiều lượt tìm không được tính thành phòng vật lý mới.

## Phép đo tổng hợp đã khớp ngân sách

24 hồ sơ sinh cố định theo seed 0–23. Mỗi phiên có 12 tin đơn, 4 bảng mỗi bảng 3 căn, một khoảng mơ hồ và một thẻ lặp. Sáu tin đơn có dữ liệu cấu trúc, sáu tin có trường diện tích trong mô tả. Nhãn sinh từ giá và diện tích từng phòng trước khi tạo HTML. Bộ đọc chỉ thấy chi tiết sau khi trả chi phí. Trần tính theo giá thuê tháng. Đếm số lựa chọn đúng cả hai HARD và có giá trị khớp nhãn trong 120 vị trí tối đa. Một lựa chọn chỉ tính một lần trong một hồ sơ. Không suy rộng thành recall toàn thị trường.

| Trần đọc | Phiên bản | Chi tiết | Tổng HTTP | Đủ căn cứ | p50 / p95 ms |
|---|---|---:|---:|---:|---:|
| 5 | Trước sửa | 114 | 162 | 27 | 15,6 / 39,9 |
| 5 | Mới mặc định | 114 | 162 | 73 | 18,5 / 42,7 |
| 5 | Luân phiên | 114 | 162 | 73 | 17,4 / 43,8 |
| 5 | Thích ứng | 114 | 162 | 104 | 17,8 / 46,4 |
| 12 | Trước sửa | 196 | 244 | 57 | 19,3 / 28,4 |
| 12 | Mới mặc định | 196 | 244 | 97 | 22,6 / 40,1 |
| 12 | Luân phiên | 196 | 244 | 97 | 23,3 / 36,7 |
| 12 | Thích ứng | 196 | 244 | 107 | 24,8 / 38,0 |

Mỗi hồ sơ được cấp đúng số lượt đọc chi tiết bản cũ đã tiêu. Mọi nhánh có 0 vi phạm, 0 kết luận đủ căn cứ sai và 0 trùng khóa trong bài đo. Thích ứng so với cũ thắng/hòa/thua 23/1/0 và 20/4/0. Các số 105 và 112 ở thử nghiệm sơ bộ dùng 120 và 259 lượt đọc nên đã được thay bằng phép đo trên. Thời gian là chạy lại cục bộ bằng transport trong bộ nhớ, chưa tính mạng, worker hay PostgreSQL. Lịch mới có chi phí xử lý cao hơn. Dữ liệu tổng hợp cố ý tập trung vào định dạng bảng, một nguồn có tin và một nguồn rỗng. Đây chưa phải tập giữ riêng độc lập.

## Kiểm chứng và cách chạy

Bản tham chiếu trước sửa nằm trong thư mục tạm ngoài Git `C:\Users\hoang\AppData\Local\Temp\hm-replay-4f014490-5b27-4e8d-9a34-8fc54dbf3994`. Dữ liệu từng ca được giữ trong [tham chiếu](f02-offer-reference.json) và [thích ứng](f02-offer-adaptive.json). Nếu mất thư mục tạm, vẫn so được bản mới với mức chi đã ghi. Để chạy lại cả đối chứng mạng cần mã bản cũ có thư mục app tương ứng.

Từ gốc worktree, dùng Python của backend, thay BEFORE bằng thư mục tham chiếu.

```text
python tools/f02_offer_benchmark.py --backend BEFORE --record reports/f02-offer-reference.json
python tools/f02_offer_benchmark.py --spend reports/f02-offer-reference.json
python tools/f02_offer_benchmark.py --spend reports/f02-offer-reference.json --engine round_robin
python tools/f02_offer_benchmark.py --spend reports/f02-offer-reference.json --engine adaptive --record reports/f02-offer-adaptive.json
python -X utf8 tools/f02_paired_sources.py --before BEFORE
python -X utf8 tools/f02_blind_score.py
python -X utf8 tools/f02_replay_rank.py
```

- Backend trên PostgreSQL test riêng đạt 518, bỏ qua 2 và loại 10 live. Một cảnh báo Graphiti. Sáu bộ xếp hạng cũ tái hiện đúng. Ruff, TypeScript và Next production build đạt. Playwright rental-choices đạt 2, bỏ qua 1 vì không cấp chat replay. Không chạy lại toàn bộ E2E hay chat model.
- Kiểm tra Playwright trực tiếp form ở localhost:13045, tài khoản thử. TP.HCM 7 triệu trả năm tin, hai tin đủ căn cứ theo điều kiện trong form, 23 lượt nguồn. Hà Nội 5 triệu trả năm tin cần kiểm tra, 28 lượt nguồn. Mở lại Hà Nội ở 390 px và mở bản nháp. Đây là form theo phiên riêng, khác ba hồ sơ benchmark có thêm diện tích tối thiểu.
- Không thay volume. Web build ở thư mục tạm trong container. Cần dựng lại image từ worktree nếu tạo lại container. Không thay nhánh chính hoặc push.
