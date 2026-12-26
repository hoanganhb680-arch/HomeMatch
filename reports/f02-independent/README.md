# F02 · Kiểm tra tiền cọc, khuyến mại và độ ổn định ngày 26/12/2026

**Giữ Linked v10 trên localhost:3030.** Phiên bản thử `decision-3` có kết quả tốt hơn trong bài kiểm tra đối kháng. [Điều kiện thay mặc định](../f02-decision/protocol.md) vẫn chưa đạt. Chưa có tập căn đang mở cho thuê với mã căn và người chấm độc lập để chứng minh mức tăng trên thị trường.

## M0 · Thiết kế kiểm tra

Mốc Git `7867f034dce5fc6cfccf3cf2af51e46a3c35efa8`. Cùng Qwen3.5 4B Q4_K_M, local, tối đa 8 lần khám phá, 20 chi tiết, 3 lần đọc kể cả retry, 240 token đầu ra mỗi lần đọc liên kết. Không sử dụng Gemini. Đánh giá reader từ cùng gói đầu vào. Phần thu tin thật dùng tối đa 8 chi tiết mỗi khu. Không cộng lượt của các lần đo độc lập vào cùng một job.

- [Tập giữ riêng cuối](unseen.json) gồm 4 nhóm, 16 tin tổng hợp có nhãn trước khi chạy. Có 8 tin dương, 8 tin âm. Chạy hai thứ tự tại giao diện gọi model. 16 vị trí dương và 16 vị trí âm trong lượt bình thường. Tiếp theo làm mất lần lượt từng phản hồi số 1, 2 hoặc 3, thành 48 vị trí dương và 48 vị trí âm. Vẫn tính lượt rơi vào ngân sách. Dùng lại kết quả giống hệt trong cùng phương pháp và thứ tự. Các hoán vị và lỗi mô phỏng không phải mẫu độc lập.
- [Bộ đối chứng](sealed-baseline.jsonl) và [bản thử](sealed-candidate.jsonl) kiểm hash, nhãn và chỉ mục từng tin bằng [bộ chấm](score_paired.py). Mỗi nhóm giữ nguyên khi bootstrap 10.000 lần. Các nhãn tổng hợp do tác giả bài kiểm tra đặt. Tin thật được chấm trước khi mở kết quả và tráo tên hai phương pháp khi đối chiếu. Đây là đánh giá mù theo nhãn một người chấm AI, chưa có người thứ hai phân xử.
- Các ca trong [cases.json](cases.json) đã dùng để chẩn đoán lỗi cọc sau lần chạy đầu, nên kết quả chạy lại chỉ được tính hồi quy. Bộ cũ ở [f02-decision](../f02-decision/README.md) cũng là hồi quy.

| Tập giữ riêng | v10 | decision-3 |
|---|---:|---:|
| Vị trí dương đúng, đủ lượt | 13/16 | 16/16 |
| Vị trí âm lọt Top 5 và báo HARD đạt | 3/16 | 0/16 |
| Tin đổi kết luận HARD khi đảo thứ tự | 4 | 0 |
| Đúng khi mất một lượt | 42/48 | 48/48 |
| Báo HARD đạt sai khi mất một lượt | 13/48 | 0/48 |
| Đổi kết luận khi đảo và mất lượt | 11 | 0 |
| Lần mất phản hồi thực sự được tiêm | 24/24 | 24/24 |
| Token tổng cộng của 8 gói đủ lượt | 9.609 | 8.760 |

Số vị trí đúng tăng trung bình 0,375 mỗi nhóm và thứ tự. Khoảng tin cậy 95% ghép cặp theo 4 nhóm là [0, 0,75], cận dưới bằng 0. v10 chạy trước, máy đang chạy kiểm thử khác, thời gian trong log không dùng để kết luận tốc độ. Dù loại đúng, mục đầu của nhóm `schedule` bị gán lý do giá có điều kiện thay vì đã giữ chỗ. Không dùng nhãn loại nội bộ để khẳng định lý do giao dịch với người thuê.

## M1 · Tại sao đảo thứ tự làm sai

[Trace phát triển](dev-probe.log) cho thấy khi một ưu đãi tiền thuê đứng đầu, hai tin tiếp theo cũng bị gán ưu đãi dù nghĩa khác. Đường đọc cũ thay đổi vị trí trong dữ liệu và schema đồng thời, nên bộ sinh tuần tự có ngữ cảnh khác nhau. Ở hai ca khác, lượt đầu xác định giá đúng, lượt xét trạng thái trả UNKNOWN khi gặp chỉ dẫn về tiền bảo đảm. Mỗi lỗi đã xảy ra trước bước xếp hạng.

Bản thử dựng thứ tự xác định từ nội dung, đánh số lại trên đường truyền, kiểm tra đủ khóa rồi ánh xạ về từng nguồn. Văn bản trùng chỉ dùng chung lần suy luận, từng bài vẫn tự kiểm chứng trích dẫn và giữ định danh riêng. Từ chối phản hồi có khóa thiếu, thừa hoặc lặp cả ở cấp thuộc tính. Kết quả cũ được tách theo phiên bản và chỉ dẫn đọc. Mô hình phân biệt nghĩa vụ trả tiền với sự kiện giao dịch đã hoàn tất, xem xét giá thuê định kỳ và ưu đãi dịch vụ riêng. Không có bộ từ khóa tiếng Việt hay ngoại lệ theo ID trong đường đọc. Đây là tính bất biến khi đổi thứ tự cùng một gói. Thay thành phần gói, thay nguồn hoặc đổi model vẫn có thể đổi kết quả.

## M2 và M3 · Địa danh, căn và thử điều kiện

- Địa danh ghi rõ cấp quận/huyện được tra đúng cấp trong chỉ mục, tên trần có nhiều tỉnh vẫn giữ trạng thái chưa rõ. Ma trận tuyến đi tới địa điểm chỉ dùng dịch vụ nội bộ khi còn thời gian và lượt khám phá. Lỗi cấu hình, đích mơ hồ hay thiếu tuyến đều giữ thẻ phòng. Không đưa ETA vào điểm HARD. Chưa nghiệm thu sai số tuyến thực địa.
- [Cổng Thông tin điện tử thành phố Đà Nẵng, Sở Xây dựng, 5260/TB-SXD](https://cttdt.danangportal.gov.vn/documents/37638/1319769/5260.TB.SXD.signed.signed.signed.pdf/30228a1f-9c1a-cd0a-67b7-19bb1a004fe3?t=1750149025607#page=5) công bố 290 mã căn Bàu Tràm Lakeside B4-2. Kiểm tra mã tháp, diện tích, số thứ tự và giá 3.510.000–5.436.600 đồng/tháng. [Thông tin tài liệu](notice.json) ghi hash và hạn nhận hồ sơ 15/07/2025. Chỉ dùng bảng lịch sử để đánh giá sau đọc. Không nhập tin vào sản phẩm.
- [36 nhu cầu mô phỏng](archive-results.json) phân rã 290 căn thành nhóm không giao nhau, mỗi nhóm thêm hai bản đăng trùng. Đổi thứ tự đồng thời cấp lại số tạm. Hai bên đều có 56 căn đúng trong Top 5 cộng dồn trên 59 căn thỏa điều kiện, 0 vi phạm. Mã căn có thẩm quyền phân xử đồng hạng làm số ca đổi thứ tự giảm 11 xuống 0 và số ca đổi thành viên giảm 1 xuống 0. Đây là đánh giá xếp hạng trên bảng có cấu trúc, không đo năng lực Qwen đọc PDF.
- Có 23 nhóm rỗng và 39 phương án thay đổi giá hoặc diện tích khớp phép đếm độc lập. Phân biệt tổng chi và tiền thuê. Tin đã rút hoặc có tranh chấp tình trạng không tạo lý do nới tiêu chí. Ước tính thiếu phí chỉ có cận dưới. Mô phỏng không sửa hồ sơ.

## Đối chiếu hồi quy

| Bộ kiểm tra | v10 đủ lượt | Bản thử đủ lượt | v10 mất lượt | Bản thử mất lượt |
|---|---:|---:|---:|---:|
| [6 nhóm cũ](regression-final.jsonl) | 15/24 | 24/24 | 45/72 | 72/72 |
| [4 nhóm đã chẩn đoán](recheck.jsonl) | 11/16 | 16/16 | 40/48 | 48/48 |

Ở nhóm thứ hai, `blind-candidate.jsonl` ban đầu đạt 14/16. Lượt kiểm tra trạng thái nhầm điều kiện tương lai với tình trạng chưa xác định. `recheck.jsonl` đo sau sửa trên đúng các gói này. Không cộng hai lần thành bằng chứng tăng trưởng. Ở v10, một lượt được hẹn làm rơi nhưng mô hình kết thúc sớm, nên thực tế mất 23/24 lượt ở nhóm này.

## M4 · Thử nghiệm thị trường

[Trọ Hà Nội](market-final.jsonl) có 15 bài đúng hash lần đầu, trần 6 triệu/tháng. Tây Hồ có 3, Hoàng Mai có 6, Bắc Từ Liêm có 6. Long Biên trả rỗng. Bộ thu chọn bài có một giá và lấy tối đa 6 tài liệu mỗi khu, nên không đại diện cho mọi bài trên nguồn. [Nhãn](labels.json) gồm 13 có căn cứ, 1 ưu đãi có điều kiện, 1 chưa phân xử được đối tượng thuê. Trên cùng 9 lượt đọc mỗi bên, hai bên cùng đưa 11 bài có căn cứ vào Top 5 cộng dồn, cùng loại tin có điều kiện. Bản thử còn đánh dấu đạt cho bài `36390cb9c030` có thông tin loại chỗ ở trong tiêu đề nhưng thân bài chưa rõ. Không tính đây là một tin tăng thêm, cũng chưa thể tuyên bố độ chính xác ngang v10. Nếu coi tranh chấp là sai, độ chính xác trong nhóm báo đạt còn 11/12 so với 11/11.

[eno.vn qua MCP](eno-fixed.jsonl) có 17 bản đăng giữ nguyên hash so với [lần đọc trước](eno-full.jsonl). Truy vấn Bình Thạnh và Quận 7 có 8 tin mỗi khu. Tin trả về cho Hải Phòng nằm ở thành phố khác và bị loại. Trong 16 tin đúng khu, mô tả chưa đủ để liên kết con số với giá cả căn theo tháng. Cả hai phương pháp giữ 0 kết luận HARD đạt. Sau khi sửa chỉ mục, số thẻ cần xác minh trong Top 5 cộng dồn tăng từ 5 lên 10. Bản thử dùng tổng cộng 6 lượt đọc model, v10 dùng 3 do bỏ qua Bình Thạnh. Hạn mức mỗi khu giữ nguyên. Đây là đường đọc danh mục, không chạy bước xét trạng thái đã thay đổi ở bản cuối. Không tính URL hay mã bài là mã căn. Lần truy cập trực tiếp từ Windows có 4 timeout, chạy lại qua Docker. Bản thu chỉ lấy bài có một con số đã loại cả 17 tin trước khi đọc nên phải đối chiếu thêm bằng đường thu thẻ không lọc trước theo giá.

## Tái lập

- [Hướng dẫn xuất đối chứng](../f02-decision/protocol.md). Thêm `reports/f02-decision` và `reports/f02-independent` vào cuối PYTHONPATH. Dùng hai tiến trình riêng theo TRIAL. Dùng `CASES=unseen.json` cùng `RESULT_NAME` mới khi chạy `python reports/f02-independent/paired.py`. Đặt DEV=1 cho sáu nhóm cũ. Qwen qua llama-server tại 127.0.0.1 cổng 17827, một slot. Khi chấm lại log đã lưu, chỉ cần `python reports/f02-independent/score_paired.py`.
- Lấy PDF gốc từ liên kết đã dẫn, dùng thư mục tạm. `uv run --no-project --with pdfplumber==0.11.11 python reports/f02-independent/notice.py notice.pdf units.json` kiểm tra hash, mã, diện tích và số dòng. Chạy `python reports/f02-independent/archive.py units.json` với bản xuất v10 và môi trường trên. Không đưa PDF hay bảng gốc vào repo.
- `python reports/f02-independent/market.py` với MARKET_FILE mới, PROVIDER=portal hoặc all_cards. Khi chạy trong container local cần TRIAL_DOCKER=1 để dùng model trên host. Giữ giới hạn quyền đọc theo [danh mục nguồn](../../docs/f02-source-permissions.md). Không lưu nội dung, địa chỉ liên hệ hoặc URL riêng từng bài trong bộ đo này. Chấm lại chỉ khi hash khớp. Nếu nguồn thay đổi phải gán nhãn mới trước khi xem kết quả.
- Bật thử bằng `F02_DECISION_SUPPORT=1` cho cả API và worker trên stack riêng. Khi cờ tắt, reader và xếp hạng mặc định là Linked v10. Chỉnh chỉ mục địa danh và loại phần query khỏi nhật ký HTTP dùng chung cho hai cấu hình trong cây làm việc. Đối chứng dùng đúng Git gốc.

## Kiểm tra đường chạy cuối

Stack riêng hm-decisions-7867, port 13073. TypeScript qua kiểm tra kiểu. 65 E2E qua và 20 bỏ qua trong bộ mặc định. Riêng 6 ca Playwright có nhà đăng thật, API, worker, PostgreSQL và Qwen cục bộ qua 6/6. Chat ở chế độ fixture. Tạo yêu cầu ngoài Hà Nội, mở lại bằng chứng, đổi hồ sơ, hủy, chuyển lịch sử và chọn đích trên bản đồ. Không xác nhận chất lượng Gemini hoặc ma trận tuyến ngoài thực địa từ các ca này.

[Đối chiếu PostgreSQL](e2e.jsonl) bằng [truy vấn](jobs.sql) trên stack kiểm thử từ thời điểm bắt đầu lượt live. Có 9 job, 4 hủy, 5 hoàn tất với đúng một lần nhận việc mỗi job. Năm lượt đều chạm ngân sách, tổng cộng 15 lượt model OK, không vượt 8 khám phá hay 20 chi tiết mỗi job. Có 19 thẻ, 13 thẻ được hệ thống đánh giá đạt, 14 thẻ có dự toán, 0 thẻ chứng minh đủ tổng chi. Lượt chỉ đọc eno.vn có 20 tin thiếu căn cứ ngân sách, 5 thẻ đợi xác minh, 0 đạt. Số thẻ do hệ thống phân loại không thay thế nhãn độc lập.

Backend Docker và PostgreSQL qua 1.231 ca, 2 ca FalkorDB chạy riêng đều qua. 13 ca live loại khỏi lệnh backend. Còn một cảnh báo tương thích Pydantic từ Graphiti. Lượt kiểm tra JSON trùng khóa dùng dữ liệu lỗi có kiểm soát, độc lập với chỉ số chất lượng Qwen.
