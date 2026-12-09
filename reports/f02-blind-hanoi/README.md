# Chấm mù F02 trên tin thuê Hà Nội · 09/12/2026

**Cùng 30 vị trí có thể trả, baseline giá thấp đưa lên 1 tin đủ bằng chứng, F02 cũ đưa lên 2, F02 mới đưa lên 5.** Lợi ích tập trung ở Cầu Giấy và Nam Từ Liêm. Ca xác nhận cuối cùng tại Thanh Xuân vẫn đạt 0 cho cả ba phương pháp. Một tin đạt nghĩa là bài đăng có bằng chứng cho ba điều kiện đã định. Tình trạng còn phòng chưa được người cho thuê xác nhận.

## Thiết kế phép thử

Đầu vào là quận theo tên quen dùng ở Hà Nội, trần tiền thuê nguyên phòng mỗi tháng trước phí và diện tích sử dụng tối thiểu. Chọn ngưỡng trước khi đọc tin từng đợt. Đọc Trọ Hà Nội và endpoint MCP chỉ đọc của eno.vn qua các adapter F02. Nguồn thứ nhất công bố cho phép đọc và trích dẫn có ghi nguồn. Nguồn thứ hai công bố tìm tin và đọc chi tiết không cần tài khoản. Không liên hệ chủ phòng hoặc đọc trực tiếp hội nhóm. [Quyền trích dẫn Trọ Hà Nội](https://trohanoi.com/llms-full.txt) · [Tài liệu nguồn eno.vn](https://eno.vn/developers/mcp)

Đọc 246 thẻ qua các trang nguồn, thu được 100 URL ứng viên sau bộ lọc hiện có. eno.vn trả thành công nhưng có 0 kết quả cho sáu truy vấn cụ thể. Tất cả tin được chấm đến từ Trọ Hà Nội. Các hệ thống trong cùng truy vấn dùng lại đúng các phản hồi nguồn đã lưu tạm. Đợt đầu diễn ra lúc 10:10–10:11 giờ Hà Nội, Nam Từ Liêm lúc 10:15 và Thanh Xuân lúc 10:18. Dữ liệu bàn giao gồm các quan sát đã chuẩn hóa, URL, mã băm nội dung và nhãn.

Baseline dùng cùng tập ứng viên, xếp theo giá thẻ tăng dần, tin mới hơn rồi URL khi đồng hạng. F02 cũ yêu cầu có bằng chứng giá tháng ở trang chi tiết, rồi xếp theo ngày và giá. Baseline này đo việc chọn top 5 trong phần nguồn HomeMatch đọc được. Nó dùng chung bộ lọc thẻ ban đầu, nên chưa đo được lỗi bỏ sót tin trước bước đó.

Gộp các top 5 với toàn bộ ứng viên đã được đọc chi tiết. Chấm 80 tin, tổng 240 nhãn tiêu chí. Người chấm là Codex trong phiên này, đọc tin theo mã băm sắp xếp riêng, không thấy phương pháp hay vị trí khi gán nhãn. Đây là chấm mù thứ hạng với một người chấm AI. Người chấm biết cách sản phẩm hoạt động và cũng thực hiện sửa code. Chưa có người chấm độc lập thứ hai hay chỉ số đồng thuận. Quận chấm theo địa chỉ mà nhà xuất bản công bố; chưa đối chiếu tọa độ với ranh giới hành chính. Hai URL có thể cùng chỉ một phòng, nên đơn vị tính ở đây là tin. [Phương pháp pooling của NIST](https://trec.nist.gov/howto.html) · [NIST về sai lệch của tập tin được chọn để chấm](https://www.nist.gov/publications/comparison-pooled-and-sampled-relevance-judgments)

Chấm từng HARD bằng PASS, FAIL hoặc UNKNOWN. Một FAIL làm cả tin FAIL. Muốn đạt, cả ba nhãn phải PASS. Một đơn giá theo người hoặc một chỗ ở ghép không đáp ứng yêu cầu thuê cả phòng. Giá ưu đãi thiếu giá thông thường, diện tích tầng chung và tin nhiều phòng chưa xác định được căn nào đều có thể khiến một tiêu chí nhận UNKNOWN. Xem trường `reading` trong từng bản chấm để kiểm tra ca khó.

## Top 5 trên cùng dữ liệu

Mỗi ô ghi **số tin đạt / số tin vi phạm HARD / số tin chưa rõ**. Mỗi hệ thống được tối đa năm vị trí mỗi khu. Không điền bù vào vị trí trống.

| Khu và điều kiện HARD | Số tin chấm | Baseline giá thấp | F02 cũ | F02 mới |
| --- | ---: | ---: | ---: | ---: |
| Cầu Giấy, ≤5 triệu, ≥20 m² | 17 | 0 / 0 / 5 | 1 / 0 / 4 | **2 / 0 / 3** |
| Đống Đa, ≤5 triệu, ≥22 m² | 15 | 0 / 2 / 3 | 0 / 0 / 5 | 0 / 0 / 5 |
| Tây Hồ, ≤6 triệu, ≥25 m² | 15 | 0 / 1 / 4 | 0 / 0 / 5 | 0 / 0 / 5 |
| Hà Đông, ≤4,5 triệu, ≥18 m² | 2 | 0 / 1 / 1 | 0 / 0 / 0 | 0 / 0 / 0 |
| Nam Từ Liêm, ≤5,5 triệu, ≥24 m² | 16 | 1 / 0 / 4 | 1 / 1 / 3 | **3 / 0 / 2** |
| Thanh Xuân, ≤5 triệu, ≥23 m² | 15 | 0 / 0 / 5 | 0 / 0 / 3 | 0 / 0 / 3 |
| **Tổng** | **80** | **1 / 4 / 22** | **2 / 1 / 20** | **5 / 0 / 18** |

Số tin đủ căn cứ trên 30 vị trí lần lượt là **3,3%, 6,7%, 16,7%**. Trong các tin thực sự hiển thị, bản mới đạt 5/23. Ở Cầu Giấy, tin đạt đầu tiên từ hạng 3 lên hạng 1. Ở Nam Từ Liêm, từ hạng 2 lên hạng 1. Bốn khu còn lại thiếu tin đạt cả ba trong tập đã chấm. Không suy ra recall toàn thị trường từ 80 tin này.

## Sai ở đâu

| Tiêu chí trên 80 tin | Đạt | Vi phạm | Chưa rõ |
| --- | ---: | ---: | ---: |
| Địa bàn theo nguồn | 79 | 0 | 1 |
| Tiền thuê nguyên phòng theo tháng | 57 | 2 | 21 |
| Diện tích của đơn vị được cho thuê | 12 | 4 | 64 |

**Nguồn.** 64/80 tin thiếu căn cứ đủ rõ về diện tích. Ở Hà Đông chỉ còn hai ứng viên trong ngân sách sau bước lọc thẻ; mô tả một căn nêu diện tích và các loại phí nhưng thiếu tiền thuê tháng, căn còn lại chỉ rộng 14 m². Tại Thanh Xuân có tin ghi rõ phòng 30 m² nhưng thiếu giá riêng trong mô tả. Đổi thứ tự sẽ không bổ sung được dữ kiện này. [Ví dụ ở Nhân Hòa, nguồn Trọ Hà Nội](https://trohanoi.com/ha-noi/thanh-xuan/phong-dep-30m2-co-thang-may-full-noi-that-tai-pho-nhan-hoa-thanh-xuan.deebe513b86f)

**Đọc tin.** F02 trước đây bỏ qua diện tích ngay cả khi nguồn ghi rõ. Chỉ đọc `floorSize` cũng có thể sai: có trang ghi 72 m² trong JSON-LD nhưng mô tả giải thích đó là tầng phòng khách chung. Bản mới kiểm đúng đối tượng chào thuê, đơn vị MTK, giá trị hợp lệ, đồng thời cần một số đo tương ứng ở tiêu đề. Khi chứng cứ xung đột hoặc thiếu, giữ UNKNOWN. Hai trường do cùng nhà xuất bản tạo nên vẫn có thể cùng sai. [Tin đường Đặng Thai Mai, nguồn Trọ Hà Nội](https://trohanoi.com/ha-noi/tay-ho/phong-du-do-tai-dang-thai-mai-tay-ho-ban-cong-va-cua-so-lon.d7a8b265c134) · [Schema.org về floorSize](https://schema.org/floorSize)

**Đơn vị giá.** Bộ đọc trước đây bỏ toàn bộ chứng cứ giá nếu cùng mô tả có đơn giá tính theo công tơ. Bản mới loại riêng biểu thức có mẫu số là đơn vị điện hoặc nước khỏi bước đối chiếu giá thuê tháng. Giá theo người, theo ngày và các giá tháng xung đột vẫn cần xác minh. Thử bật riêng từng thay đổi cho kết quả **2 tin đạt khi chỉ sửa đơn vị giá, 4 khi chỉ sửa diện tích và thứ tự, 5 khi dùng cả hai**. Ví dụ phòng Mễ Trì có giá thuê 2,8 triệu/tháng và tiền điện tính riêng. [Tin Mễ Trì, nguồn Trọ Hà Nội](https://trohanoi.com/ha-noi/nam-tu-liem/phong-35m2-gia-2-8-trieu-thang-tai-duong-me-tri-tang-5-khong-thang-may.144adcadc319)

**Xếp hạng.** Worker và API nay nhận diện tích tối thiểu HARD từ hồ sơ đã lưu. Trong các đầu mối có bằng chứng giá tháng, F02 loại số đo chắc chắn dưới ngưỡng, ưu tiên số đo đạt và ghi rõ diện tích chưa xác minh cho phần còn lại. Cả chat lẫn form dùng cùng đường xếp. Điều kiện SOFT không thành bộ lọc cứng. Một tin đủ ba tiêu chí trong tập chấm Nam Từ Liêm vẫn bị bỏ lỡ: người đọc phân biệt được hai mức giá trước và sau giảm đều dưới trần; bộ đọc cố định giá của F02 còn giữ nó ngoài shortlist. [Nhãn và lý do từng tin](judgments-fresh.jsonl)

**Độ khái quát.** Cầu Giấy và Đống Đa là dev. Tây Hồ và Hà Đông là holdout đầu, và phát hiện ở Tây Hồ dẫn đến bổ sung kiểm tra diện tích. Nam Từ Liêm dùng để thử bản sửa diện tích trên địa bàn mới; sau khi thấy lỗi đơn giá điện, dùng lại khu này để đo tác động bản sửa giá. Chỉ Thanh Xuân được thu và chấm sau khi khóa cả hai thay đổi. Tại đó, chưa có bằng chứng rằng bản sửa tăng số tin đạt. Mẫu có một nhà xuất bản, sáu kịch bản, một thời điểm và thiếu kiểm tra chéo giữa người chấm. Chưa đủ căn cứ để kết luận hơn các hệ thống tìm kiếm khác trên Hà Nội.

## Chạy lại

Từ thư mục gốc, chạy các lệnh sau để tính lại điểm và kiểm thứ hạng bằng code F02 trên các quan sát đã đóng băng. Hai lệnh chạy offline.

```powershell
uv run --project backend --no-sync python tools/f02_blind_score.py
uv run --project backend --no-sync python tools/f02_replay_rank.py
```

[Tiêu chí và thiết kế từng đợt](protocol.json) · [Quan sát và danh sách theo phương pháp](snapshot.json) · [Nhãn dev](judgments-dev.jsonl) · [Nhãn holdout đầu](judgments-holdout.jsonl) · [Nhãn Nam Từ Liêm](judgments-fresh.jsonl) · [Nhãn Thanh Xuân](judgments-confirmation.jsonl)
