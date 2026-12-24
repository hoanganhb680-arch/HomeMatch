# F02 · Từ nội dung tin tới bằng chứng dùng được

Ngày chạy 24/12/2026 trên Windows, Qwen3.5-4B Q4_K_M qua llama.cpp, Vulkan1, 4.096 token, một slot, tắt reasoning, temperature 0. Không gọi Gemini. Chỉ chạy scheduler, reader và DB kiểm thử tách biệt. Giữ `baseline` mặc định.

## 9 lần bỏ sót trên bộ hồi quy

12 tin tổng hợp × 2 phép đối chiếu, gồm tiền thuê và tổng có phí. So sánh [trace cũ](../f02-evidence-1224/m1-guard.json) với [trace mới](normalized.json). Cả hai lần đều dùng cùng đầu vào, thẻ giá và nhãn. Không phải 24 người thuê hay 24 tin thật. Đếm cả UNKNOWN đúng dự kiến.

| Tin | Chẩn đoán | Bản mới |
|---|---|---|
| 3 | Dạng số có phần lẻ viết bằng chữ không tạo được ứng viên trùng giá thẻ. Trước đây model không được gọi. | Lượt trích xuất đọc 3,5 triệu, lượt kiểm toán đọc 3,14 triệu. Giữ cả hai phép ở UNKNOWN. Chưa có bộ chuẩn hóa số viết bằng chữ đủ độc lập để xác nhận. |
| 8 | Giá ưu đãi rồi tăng. Bộ đọc chỉ nhận một mức cố định. | Giá cao có trích dẫn chỉ bác được trần thấp. Không dùng để xác nhận đạt. |
| 9 | Giá cũ bị đính chính. Một cách viết kỳ xuất hiện hai lần nên bị loại trước kiểm toán. | Đối chiếu số gốc, số mới và đơn vị. Không ghi đè số công bố. |
| 10 | Giá cả quý không trùng số tháng ở thẻ. | Kiểm tra số gốc trong nguồn, số tháng, phép chia hết, khớp giá tháng ở thẻ và lượt đọc riêng. |
| 11 | Kiểm toán coi phí tùy chọn là bắt buộc. | Nếu có câu về phạm vi phí và hai lượt đầu bất đồng, dùng lượt còn lại đối chiếu. Không xác nhận miễn phí từ im lặng. |

Kết quả đúng 15/24 → 22/24. Trong 17 kết luận có thể xác định, số đúng tăng 8 → 15. Bảy lần phải để UNKNOWN vẫn giữ nguyên. Chi phí tăng từ 15 lên 28 lần gọi local, từ 6.829 lên 12.533 token được ghi nhận. Không vượt ba lần mỗi tin. Đây là kết quả trên tập đã dùng để sửa. [Lần thử thay toàn bộ đường đọc](diagnose.json) bỏ sót cả các ca đơn giản. Các tệp dev2–dev5 ghi quá trình chọn cách giữ lại đường đọc có trích dẫn tốt. Hai lượt là hai cách hỏi cùng một model nên có thể cùng sai.

## Giải thích điểm cũ 0/24

[Bảng cũ](../f02-evidence-1224/holdout-score.json) có 12/24 ca rỗng ở nhánh evidence. 12 ca còn lại có 56 thẻ đang thiếu xác minh. Trong 30 lượt model có 5 lỗi không khả dụng. Nhật ký cho thấy 20 lượt khám phá Hausto, không có lượt đọc chi tiết Hausto. HelpRent ở chế độ chỉ lấy trường cấu trúc, có giá theo tháng vẫn chưa chứng minh giá nguyên căn. Gói chấm cũ chỉ có một số trường đã trích ra. Không còn toàn văn lô cũ để quy toàn bộ 0/24 cho một nguyên nhân hay chấm lại theo cách mới.

## Cách thiết kế và giới hạn

- Theo [Anthropic về đánh giá agent](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents), đo kết quả và hành trình riêng. Mỗi job có số thẻ, số đọc, lỗi, trường còn thiếu, `audit.reader_outcomes`, lượt model và trạng thái. Phân biệt tìm được tin có căn cứ, trích ra bằng chứng và thực sự kết luận đúng.
- Theo cách [LangExtract](https://github.com/google/langextract) gắn trích xuất vào nguồn, model chỉ đọc dữ liệu công khai trong phạm vi được phép. Không tự truy cập URL, cấp quyền hay thay ngân sách. Tách kỳ, đơn vị và giá theo ý tưởng [UnitPriceSpecification](https://schema.org/UnitPriceSpecification). Không thêm từ điển ý định, địa bàn hay đáp án. Chuẩn hóa cơ học và kiểm tra số vẫn là code. Các adapter cũ vẫn có quy tắc định dạng.
- [HelpRent](https://helprentdanang.com/for-agents/) dùng bộ lọc quận trên API và đối chiếu lại thẻ cùng chi tiết, có thử tìm rộng khi bộ lọc rỗng. Dừng khi gặp giới hạn. [eno](https://eno.vn/developers/mcp) nhận giá trần qua bộ lọc nguồn. Chưa có bảo đảm mỗi ID bản đăng là một căn riêng. Không suy diễn còn phòng. Xem thêm [quyền nguồn](../../docs/f02-source-permissions.md).
- Khi chấm, hợp các thẻ Top 5 cùng tối đa hai thẻ khác mỗi nhánh và mỗi ca. Nhóm theo ca và mã băm URL cùng mã phòng. Dùng chung trích đoạn nguồn trong nhóm. Một người chấm AI cũng là người phát triển, ẩn nhánh và hạng trước khi mở khóa. Chưa có người chấm thứ hai. Chấm theo nhóm bản đăng, không gộp các tin cùng phố. Các biến thể cùng nhóm dùng chung nhãn. Mẫu ngoài Top 5 có thể gồm tin đã loại.
- PASS cần đủ bằng chứng tại nguồn cho địa bàn, giá thuê cả đơn vị mỗi tháng, trần và diện tích khi yêu cầu. Để UNKNOWN nếu chỉ có trường giá tháng, giá từ, chưa rõ đơn vị hoặc đoạn nguồn bị cắt mà không loại trừ được ngoại lệ. FAIL khi có mâu thuẫn với yêu cầu, như dưới diện tích, quá trần, sai địa bàn hoặc mặt bằng kinh doanh. Không đồng nhất UNKNOWN với tin sai. Mã băm và nhãn đủ để tính lại điểm, không đủ để người khác chấm lại nội dung sau khi xóa gói tạm.
- Mỗi nhánh tối đa 5 lượt khám phá, 6 lượt chi tiết, 3 lần model, 45 giây. Đổi thứ tự, cùng phản hồi HTTP trong RAM cho truy vấn trùng trong một ca. Không coi thời gian này là SLO. API có thể trả tin khác khi chạy lại. Phép chạy dùng nguồn thật và model local. Không đo giao diện hoặc toàn bộ hành trình chat. Bộ test DB chạy song song trong một phần thời gian.

## Đối chứng 24 nhu cầu mới

[Khóa ban đầu](lock.json) khớp code trước sửa, bộ chấm gốc, quyền nguồn và 24 nhu cầu. Văn bản protocol có thay đổi giữa lúc ghi dấu đầu và lúc bắt đầu thử, nên giữ cả [dấu văn bản trước chạy](protocol-before-run.sha256) và dấu đầu, không coi đây là đăng ký trước độc lập. [Kết quả](score.json) · [Độ phủ gói chấm](coverage.json) · [Nhãn](labels.json) · [Phiên bản](freeze.json).

| Nhánh | Có nguồn đủ trong Top 5 | Hệ thống xác nhận đúng ít nhất một tin | Ca rỗng | Thẻ vi phạm / số thẻ | Xác nhận chưa chứng minh | Lượt đọc / model | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 3/24 | 1/24 | 7 | 1/76 | 4 | 191 / 0 | 1188 / 3109 |
| evidence trước sửa | 5/24 | 3/24 | 7 | 0/78 | 1 | 223 / 35 | 7422 / 12109 |
| normalized lần đầu | 5/24 | 2/24 | 4 | 3/96 | 1 | 222 / 45 | 6406 / 12937 |

- Với ba HARD, số ca có nguồn đủ lần lượt 0, 2, 2 trên 12. Với hai HARD đều là 3/12. Chênh lệch normalized so với baseline về nguồn là +8,3 điểm phần trăm, khoảng bootstrap theo ca 95% từ 0 tới +20,8. Chênh lệch xác nhận đúng là +4,2 điểm, khoảng từ −8,3 tới +16,7. Nhánh mới kém evidence một ca xác nhận đúng. Không kết luận vượt trội.
- 341 request nguồn thật sau chia sẻ phản hồi. Số thẻ HelpRent trong Top 5 tăng từ 2 lên 20. Cả hai nhánh thử có 48 thẻ Trọ Hà Nội và 28 thẻ eno. Số lượng tăng không bảo đảm chất lượng. Ba thẻ vi phạm trong nhánh mới gồm một mặt bằng và hai tin có dấu hiệu diện tích thấp hơn ngưỡng, trong đó có diện tích trong mô tả hoặc tiêu đề chưa được parser ràng buộc. Đánh dấu FAIL theo thông tin trong gói chấm. Không tuyên bố những tin còn để UNKNOWN là sai thực tế.
- 178 gói, 148 mã, **101 mã từng xuất hiện** ở ít nhất một lô trước. Sau khi loại mã cũ và lần lặp về sau, giữ nguyên mẫu số, cả ba nhánh đạt **0/24**. Tập nhu cầu mới chưa phải tập phòng độc lập. 67 gói đủ đoạn mô tả từ adapter, 79 bị cắt ở 180 ký tự, 32 thiếu ngữ cảnh. Một xác nhận chưa chứng minh ở normalized liên quan ngữ cảnh bị cắt. Giữ riêng độ phủ và kết luận, không dùng điểm này để tuyên bố model bịa.
- Ở nhánh mới, 71 lần đánh giá trả BUDGET vì cần ít nhất hai lượt mà không còn đủ, 17 lần chưa rõ đơn vị, 2 lượt model không khả dụng. Tin đầu theo thời điểm tải có thể lấy hết ba lượt dù các điều kiện khác chưa đủ. Đây là lỗi phân bổ có thể can thiệp. Bộ đọc riêng cho giá không thể tự chứng minh diện tích hay mục đích ở.

## Lô tiếp theo với hàng đợi chứng cứ

[12 nhu cầu khác](followup/holdout.json) đã khóa trước thay đổi hàng đợi. [Kết quả](followup/score.json) · [Độ phủ](followup/coverage.json) · [Nhãn](followup/labels.json). Không gộp hai lô. Phiên bản sau gom tài liệu đủ quyền trong RAM của từng job, bỏ bản đã bị thay hoặc có tranh chấp, xếp theo số HARD khác còn thiếu, có giá khớp dạng số, độ mơ hồ và độ dài. Chỉ sàng lọc theo nhóm khi không tin nào có biểu diễn giá thẻ trực tiếp. Trích dẫn sai tin không được dùng. Rủi ro chỉ đẩy sang xác minh. Không tạo kết luận đạt từ tín hiệu yếu. Với yêu cầu diện tích, một kích thước thấp nhưng chưa rõ thuộc phần nào của căn chỉ chuyển tin sang xem lại. Có thể làm giảm độ phủ nếu số đó chỉ là diện tích phụ.

| Nhánh | Có nguồn đủ | Xác nhận đúng | Ca rỗng | Vi phạm / số thẻ | Xác nhận chưa chứng minh | Đọc / model | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1/12 | 0/12 | 4 | 0/34 | 1 | 91 / 0 | 656 / 3985 |
| evidence | 1/12 | 1/12 | 4 | 0/35 | 1 | 112 / 15 | 4047 / 9328 |
| normalized có hàng đợi | 1/12 | 1/12 | 3 | 0/41 | 1 | 106 / 23 | 7031 / 12703 |

167 request nguồn thật. 74 gói, 62 mã, 35 mã đã gặp. Sau loại lặp cả ba đạt 0/12. Trong 74 gói có 31 đầy đủ, 27 bị cắt và 16 thiếu mô tả. Lượt xác nhận chưa chứng minh của mỗi nhánh đều nằm trong phần bị cắt hoặc thiếu. Có một lượt local_screen không khả dụng. 34 lần không còn đủ ngân sách. Không thể so trực tiếp số này với 71/24 để suy ra hiệu quả hàng đợi do khác đầu vào. Mức tăng xác nhận đúng so với baseline có cận dưới 0. Chưa đạt điều kiện đổi mặc định.

HelpRent xuất hiện trong danh sách giới hạn tại lô thứ hai, client ngừng gửi request tiếp tới host này. Không xác định chính xác 402 hay 429 từ báo cáo đã lọc. Trước khi sửa bộ gom, lỗi giữa lô làm mất năm quan sát đang chờ. Sau chấm đã sửa để giữ phần thành công, ghi nhật ký lỗi và không đọc thêm. Bản sửa cuối chỉ xác minh bằng test trả 402/429/503 và suite offline. Không gọi lại nguồn đã giới hạn. Kết quả lô trên giữ nguyên.

## Tái lập

Dùng Python trong backend/.venv từ thư mục gốc repo. Cổng 17824 chỉ là cổng tạm của lần chạy. Dùng thư mục tạm mới cho từng lượt. Chạy live tiêu tốn hạn mức nguồn.

```powershell
$python = "backend/.venv/Scripts/python.exe"
& $python tools/f02_restore_trial.py "$env:TEMP/hm-restore-new"
& $python tools/f02_terms_trial.py --normalized --port 17824 --output "$env:TEMP/hm-dev-new.json"
& $python tools/f02_normalized_trial.py --snapshot "$env:TEMP/hm-restore-new" --output "$env:TEMP/hm-blind-new" --port 17824 --live
& $python tools/f02_normalized_trial.py --snapshot "$env:TEMP/hm-restore-new" --output "$env:TEMP/hm-blind-next" --port 17824 --live --followup
& $python tools/f02_normalized_score.py reports/f02-norm-1224
& $python tools/f02_followup_score.py
```

Lệnh chạy lại dùng snapshot đã khóa để đối chiếu, không phải bản có sửa xử lý gián đoạn sau chấm. Không dùng nhãn lô đã lưu cho kết quả web mới. Gửi riêng pool.json cho người chấm có quyền đọc trong TTL. Chấm theo case và cluster, ghi status và cluster theo từng khóa ẩn. Khóa labels.json bằng SHA-256 trước khi mở key.json. Chỉ lưu kết quả tổng hợp và mã ẩn. Code tính coverage chạy khi còn tệp tạm. Điểm có thể tái tính từ hai lô đã lưu. Lệnh tái dựng đã được kiểm tra trên đúng worktree. Snapshot dùng delta ngược, có kiểm hash để phát hiện code nền thay đổi.

## Sau khi loại các mã đã gặp

- Lô đầu còn 47 mã trong hợp gói. Bản normalized có 14/24 ca không còn thẻ nào ở Top 5, 31 thẻ cần thêm bằng chứng và 2 vi phạm. Không đẩy thẻ từ dưới lên thay các vị trí bị loại.
- Lô sau còn 27 mã. Bản có hàng đợi còn 7/12 ca rỗng, 18 thẻ thiếu thông tin. Vì vậy 0 trên phần mới có cả vấn đề nguồn lặp, thiếu bằng chứng và độ phủ của gói chấm. Không có căn cứ quy toàn bộ điểm thấp cho xếp hạng.
- Hai lô này đã mở nhãn, chỉ dùng lại cho hồi quy. Tệp pool chứa trích dẫn để chấm đã được xóa sau đối chiếu, không lưu nội dung liên hệ vào báo cáo.

## Quyết định

Giữ cờ thử tắt. Ưu tiên lấy được bằng chứng rõ cho từng đơn vị thuê trên các bản đăng chưa từng chấm. Trước vòng tiếp cần gói chấm đủ điều khoản và ngoại lệ trong phạm vi được phép đọc, có người chấm độc lập. Đừng tăng ngân sách model khi chưa đo số trường hợp thật sự có bằng chứng trong đầu vào.
