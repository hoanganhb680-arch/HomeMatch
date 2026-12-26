# F02 trước F03 · Kiểm chứng ngày 25/12/2026

**Giữ Linked v10 làm mặc định.** Bản thử sửa được lỗi tính phí trong tháng cao giá và giảm lỗi ở bộ hồi quy. Số căn đạt đúng trên mỗi nhu cầu chưa tăng có ý nghĩa. Vẫn có một nhãn tranh chấp và lỗi bỏ sót phụ thuộc thứ tự. Chưa có căn cứ xác nhận độ chính xác của tuyến thực địa.

## Phạm vi và điều kiện thử

- [Quy ước đánh giá](protocol.md), đối chứng từ Git `7867f034dce5fc6cfccf3cf2af51e46a3c35efa8`. Chạy cục bộ với Qwen3.5 4B Q4_K_M qua llama-server. Không dùng Gemini. Giữ hạn mức job 8 lượt khám phá, 20 chi tiết, 3 quyết định model. Mỗi nhánh được chấm cùng tập đầu vào. Các lần làm rơi phản hồi là lỗi giả lập trên suy luận thật. Chỉ dùng lại kết quả có cùng đầu vào, task và schema trong cùng nhánh và thứ tự.
- Bộ mô phỏng kiểm chứng sau khi đọc. [Bộ sinh](pool.py) độc lập với code ứng dụng, 12 nhu cầu phát triển và 36 giữ riêng, mỗi nhu cầu 15 căn có mã. Bộ chấm tráo nhãn hai phương pháp theo từng cặp, tính chênh lệch bootstrap 10.000 mẫu theo nhu cầu. Các ID tách biệt nhưng cùng phân phối mô phỏng. Không suy rộng ra thị trường.
- Tin thật được gán nhãn từ nội dung trước khi xem đầu ra. Một người chấm AI. Chưa có người thứ hai phân xử. Mỗi tin được nhận diện theo URL, đối chiếu hash nội dung. Không lưu thân bài hay thông tin liên hệ. Tập này không có mã căn có thẩm quyền, nên kết quả là số tin. Địa bàn theo nguồn và tiền thuê riêng tối đa 5,7 triệu/tháng. Chưa kiểm chứng tổng phí hay còn trống ngoài đời.
- Thu một lần cho mỗi cặp để tránh nguồn thay đổi giữa các phương pháp. Giới hạn thực tế của bộ thu là 8 lần đọc chi tiết, tối đa 6 tài liệu và 3.000 ký tự mỗi khu. Đây là đo reader và đánh giá trên cùng gói, chưa đo hai worker tìm độc lập xen kẽ toàn thị trường.

## Kết quả

| Phép đo | v10 | Thử nghiệm |
| --- | ---: | ---: |
| Số căn đúng trong Top 5, 36 nhu cầu mô phỏng | 122 | 122 |
| Vị trí báo đạt HARD sai trên cùng tập | 8 | 0 |
| Recall trung bình trong tập đã chấm | 95,26% | 95,26% |
| nDCG@5 trung bình | 0,9822 | 1,0000 |
| Hồi quy đọc đủ, dương đúng và âm lọt Top 5 | 7/8 và 1 | 8/8 và 0 |
| Hồi quy bỏ từng lượt, dương đúng và âm lọt Top 5 | 21/24 và 6 | 24/24 và 0 |
| Tập đối kháng cuối, đủ lượt | 6/8 | 6/8 |
| Tập đối kháng cuối, yêu cầu bỏ lượt | 18/24 | 18/24 |
| 16 tin thật phát triển, lần đầu | 10 đúng, 1 chưa rõ | 8 đúng, 1 chưa rõ |
| Cùng 16 tin sau điều chỉnh, hash không đổi | 10 đúng, 1 chưa rõ | 10 đúng, 1 chưa rõ |
| 13 tin thật giữ riêng, 3 khu, gộp ba Top 5 | 11 đúng | 11 đúng |

Chênh lệch trung bình số căn đạt đúng là 0, khoảng tin cậy 95% theo cặp [0, 0] trên mô phỏng. Trong thí nghiệm tách thành phần, giữ cùng biểu diễn đầu vào v10 ở hai bên rồi tắt riêng xếp hạng mới vẫn ra cùng kết quả với bản thử trên cả 48 nhu cầu. Có bằng chứng cho việc sửa phép tính chi phí. Chưa chứng minh lợi ích tăng số căn nhờ xếp hạng.

Mẫu số 8 tương ứng 4 tin dương, mỗi tin hai thứ tự. Mẫu số 24 lặp lại trên ba vị trí lỗi. Ở tập cuối chỉ 10/12 lần yêu cầu bỏ lượt thật sự chạm được lượt cần bỏ vì có nhóm dừng sớm. Hai bên đều không lọt tin âm ở tập này. Khi đảo nhóm điều khoản thanh toán, Qwen trả nhầm ngoại lệ giá thuê cho cả tin miễn phí gửi xe và tin chỉ yêu cầu cọc. Còn một trường hợp nhượng chỗ bị gán lý do đã đóng. Kết quả loại khỏi Top 5 đúng nhưng lý do sai. Mỗi bên chỉ có 4 gói đủ lượt, p50/p95 thời gian xử lý gói của v10 là 7,69/7,95 giây và bản thử là 7,12/7,84 giây. Không xem đây là SLO của ứng dụng.

Tập đối kháng trước đó cho 2/8 ở cả hai nhánh. Sau khi xem lỗi, thử dùng hai lượt dự phòng khi cả nhóm chưa kết luận và chỉ đọc lại phần bất định, kết quả 3/8 và 6/24 khi yêu cầu bỏ lượt. Đây là dữ liệu phát triển. Lần đọc bổ sung làm p50 tăng từ 2,88 lên 7,27 giây trên bốn gói. Không đọc lại kết luận phủ định chắc chắn để tìm phiếu thuận.

**Độ phủ tin thực.** Cầu Giấy, Thanh Xuân, Đống Đa có 20 lượt chi tiết và 16 tin đủ điều kiện đưa vào bộ thử. Nhãn gồm 11 có căn cứ, 2 giá điều kiện, 1 ở ghép, 2 chưa rõ. Tin `c7cd41af4307` có tên loại nhà ở tiêu đề nhưng thiếu căn cứ rõ trong thân bài theo nhãn bảo thủ, cả hai bản vẫn cho đạt. Hà Đông, Nam Từ Liêm, Hai Bà Trưng có 20 chi tiết, 13 tin đều dương, 1 + 5 + 5 vị trí được chọn. Riêng Hà Đông có 7/8 bài ngoài điều kiện kiểm tra một giá. Cả sáu khu chỉ có Trọ Hà Nội. Chưa có độ phủ đa nguồn, mẫu âm độc lập ở thị trường và đối soát trùng phòng.

**Đảo và rơi lượt trên 16 tin thật.** [48 kết quả theo gói](stress.jsonl) dùng cùng hash gốc, 3 khu × 2 thứ tự × 4 chế độ × 2 nhánh. Cả hai nhánh có 20 vị trí đạt có căn cứ và 2 vị trí tranh chấp khi đủ lượt. Khi rơi 1 trong 3 lượt, mỗi nhánh có 60 vị trí đạt có căn cứ và 6 vị trí tranh chấp. Tất cả 18 lần bỏ lượt mỗi nhánh đều thực sự xảy ra. Không có ca lỗi transport phát sinh ngoài lỗi mô phỏng. Tất cả vị trí tranh chấp đều là một bài lặp lại. Không có tin giá điều kiện hoặc ở ghép lọt vào Top 5 trong phép thử này.

## Triển khai thử và giới hạn

- M0 dùng [bộ chấm](grade.py) và [so sánh theo gói](metrics.py). Các file `candidate`, `bound`, `separate`, `terminal`, `vacancy` dạng JSONL là thí nghiệm trung gian. Hồi quy đối chiếu `baseline` với `final`, tập cuối dùng `third-baseline` và `third-candidate`. Các lần phát triển không được gộp thành mẫu giữ riêng.
- M1 kiểm quan hệ giá, tình trạng giao dịch và quyền thuê riêng trong giới hạn chung. Lỗi kiểm trạng thái chưa được giải quyết thì không xác nhận. Giữ dấu hiệu đóng và tranh chấp qua các bài có cùng mã căn. Chi phí dùng cả giá kỳ cao và phí cố định đúng phạm vi. Khoản theo người thiếu số người hoặc thiếu căn cứ bao phí chỉ có cận dưới. Giao diện tính thử chi phí vào ở từ số người dùng nhập, không suy ra khoản cọc hoặc điện nước bị thiếu.
- M2 dùng địa danh có xuất xứ khi xen kẽ tin đồng hạng. Ma trận đi từ nhiều ghim đến một đích, tối đa 20 điểm đầu, dùng hai lượt khám phá còn dư khi tự tra. Cần `F02_PHOTON_URL` và `F02_LOCAL_MATRIX_URL` trỏ đến dịch vụ local tương thích. Không gửi yêu cầu ma trận hàng loạt lên dịch vụ demo. Chỉ thử hợp đồng bằng HTTP giả lập. Chưa đo cửa nhà, sai số giờ cao điểm, nhiều đích, độ phủ dữ liệu hành chính mới hoặc RAM khi chạy chung máy định tuyến. ETA chỉ tham khảo.
- M3 chỉ so sánh trên ứng viên đã quan sát. Với kết quả rỗng, tách thiếu dữ kiện, thiếu độ phủ, nguồn lỗi và vi phạm điều kiện. Khi có đủ căn cứ, thử mốc giá thuê, tổng phí hoặc diện tích trên bản sao, đếm riêng căn và tin chưa có mã. Không dò ngoài hạn mức, không tự áp dụng. Nguồn lọc trước có thể không còn tin nào để so. Chưa có trường riêng cho phép hoặc cấm thương lượng theo từng điều kiện. Phần xem thử được thu gọn, cần lệnh riêng để tạo lượt tìm tạm. Chưa nghiệm thu ngữ nghĩa của Gemini với các lệnh đó. Tìm lại sau lần thử dùng hồ sơ hiện hành.
- M4 đặt `F02_DECISION_SUPPORT=1` trên cả API và worker của môi trường thử. Có thể đặt `F02_DECISION_READER=0` hoặc `F02_DECISION_RANKING=0` để tắt từng thay đổi. Phiên bản bằng chứng tách các cấu hình này. Tắt cờ tổng để trở về v10. Không triển khai lên 3030.

## UI và worker thật

Chạy 6/6 Playwright có nguồn thật trên stack riêng cổng 13073. Tạo yêu cầu từ form, chat ở chế độ fixture, worker dùng Qwen local. [Tóm tắt từ PostgreSQL](e2e-live.jsonl) lưu trạng thái và số liệu, không giữ tin nhắn, liên hệ hay ID người thuê. Chín job gồm 5 hoàn thành và 4 hủy. Mỗi job hoàn thành đọc 20 chi tiết và 3 lượt model đều OK. Tất cả đều chạm giới hạn đọc, nên chưa thể suy ra độ phủ toàn thị trường.

| Lượt tìm | Thẻ hiển thị | Hệ thống đánh giá đạt HARD | Có dự toán chi phí |
| --- | ---: | ---: | ---: |
| Đà Nẵng | 1 | 1 | 1 |
| Đống Đa, trần thuê 4,5 triệu | 5 | 5 | 5 |
| Hà Đông, Hà Nội | 3 | 2 | 3 |
| Cầu Giấy, trần thuê 4 triệu | 5 | 5 | 5 |
| Xóa khu vực, giữ trần thuê 4 triệu | 5 | 0 | 0 |

Đây là nhãn do hệ thống trả. Không cộng vào chấm mù. Cả 14 bảng chi phí đều thiếu căn cứ xác nhận trọn phí. Chưa có ca live tạo được phương án nới từ nguồn thật. Luồng thử đã kiểm tra bằng dữ liệu kiểm soát qua API, A2A và giao dịch đồng thời trên PostgreSQL. Kiểm tra UI có đóng mở căn cứ, thay đổi hồ sơ rồi tính lại mà không sinh job, thao tác lịch sử, hủy, mở lại và xóa bộ lọc địa bàn.

## Kiểm tra lại

Chấm bằng dữ liệu đã lưu từ thư mục gốc, không gọi nguồn hoặc model.

```powershell
python reports/f02-decision/metrics.py
python reports/f02-decision/grade.py
```

Để tạo phép thử mới, dùng Python của backend với `PYTHONPATH=backend;backend/tests;reports/f02-reader-contest;reports/f02-lease-1225;tools`. Xuất `backend/app` của commit đã nêu bằng git archive vào thư mục riêng. Đặt `TRIAL_BASELINE_BACKEND` trỏ đến thư mục `backend` đã xuất. Với `TRIAL=baseline` đưa thư mục backend của bản xuất lên đầu PYTHONPATH, với `TRIAL=candidate` dùng cây hiện tại. Đặt `RESULT_NAME` mới cho mỗi lần chạy để bảo toàn kết quả. Chạy `replay.py` cho dữ liệu cấu trúc. Từ 26/12 cả hai bản luôn dùng chung biểu diễn v10. Đặt `F02_DECISION_RANKING=0` để tách vai trò xếp hạng. Chạy `trial.py` với llama-server ở cổng 17827 và `HOLDOUT=final` cho nhóm cuối. Chạy `market.py` từ cây hiện tại với `MARKET_FILE` mới và theo quyền nguồn. Biến `STRESS=1` yêu cầu cùng hash với mẫu trước. Dữ liệu web có thể đã thay đổi.
