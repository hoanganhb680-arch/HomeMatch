# P02 · Đọc giá thuê khi mất một lượt Qwen · 25/12/2026

**Tại thời điểm đo, chưa thay mặc định.** Sau đợt đo này người dùng đã duyệt bật bản mới trên localhost. Xem [tình trạng triển khai](../../HANDOFF.md). Bộ `corroborated` thử nghiệm cho engine `normalized` tăng số kết luận có căn cứ khi một lần đọc bị mất. Việc thắt điều kiện đưa tin vào danh sách làm giảm số ứng viên đúng. Không dùng kết quả này để tuyên bố phòng còn trống hoặc đã xác nhận với chủ nhà.

## Lỗi và thay đổi

Bản đầu phiên có thể giữ tin khi Qwen nhận nhầm quyền thuê từ tiêu đề hoặc khi giá và đối tượng thuộc hai mệnh đề khác nhau. Lượt đọc sâu chỉ phục vụ một ứng viên. Mất một trong hai lượt của chuỗi trích xuất và kiểm tra khiến giá không thể được xác nhận. Trên Qwen local, đảo các vị trí trong cùng gói còn làm thay đổi cả nhóm nhãn dù nội dung không đổi.

- Với nhóm có một giá cho mỗi tin, tách vai trò người đăng và điều kiện giao dịch khỏi kiểm tra đối tượng thuê. Đánh giá cả tiêu đề và nội dung, sau đó kiểm tra lại thân bài theo hai cách trình bày, đổi thứ tự tài liệu ở lần cuối. Các lượt cùng model vẫn có thể cùng đọc sai.
- Lượt đầu mất thì đọc lại theo câu trong hạn mức, còn một lượt kiểm tra đối tượng. Lượt sau mất thì giữ kết quả còn lại. Mọi phủ quyết đều chặn. Khi chỉ còn một lượt kiểm tra đối tượng, đòi hỏi kỳ tháng rõ và danh từ do model trích khớp tiêu đề hoặc gắn liền với số tiền. Đây là ràng buộc vị trí bảo thủ, có thể bỏ sót cách viết tự nhiên. Không dùng từ khóa, địa danh hay nhãn bộ chấm để suy đoán ý định. Vẫn dùng bộ phân tích đơn vị tiền sẵn có.
- Giá ở tin, dữ liệu tháng do nguồn công bố và số tiền trong trích dẫn phải trùng. Khớp đối tượng qua tiêu đề và mô tả nhưng khác câu về giá chỉ cho phép hiển thị cần kiểm chứng. Không suy ra tổng phí hoặc tình trạng còn phòng. Hồ sơ cần tổng chi phí và các gói không đủ điều kiện dùng đường đọc hiện có.
- Receipt của từng lượt gắn với nội dung, vị trí trích dẫn theo tin và phiên bản. Hai chế độ dùng phiên bản bằng chứng khác nhau. Khởi động lại không hoàn lượt đã chi. Không tăng 3 lượt model, 6 giây HTTP, 7 giây bao ngoài hay 240 token cho các bước mới. Không dùng Gemini.

## Phép đo

So với bản sao backend ngay trước phiên (main a1b8ea3 kèm thay đổi chưa commit). Benchmark qua hàng đợi, model, kiểm chứng và snapshot Top 5. Máy Windows, Qwen3.5 4B Q4_K_M chạy local, từng yêu cầu nối tiếp. Hai thứ tự gồm đảo đầu vào và hoán đổi vị trí trên dây rồi trả về đúng ID. Bốn tình huống gồm bình thường và chủ động gây TimeoutError ở lượt 1, 2 hoặc 3. Bỏ qua khi lượt cần gây lỗi không được thực hiện. Có dùng lại kết quả cho cùng gói, task và schema trong một lần chạy, vẫn tính lượt logic. Đây không phải benchmark độ trễ hoặc thử mất mạng ngoài đời. Test riêng dùng hủy thật bằng đồng hồ và kiểm tra câu trả lời đến muộn không có receipt.

**Tin thật** lấy từ [Trọ Hà Nội](https://trohanoi.com/llms-full.txt), giới hạn 5 triệu đồng/tháng, 24 thẻ trên mỗi trang, đọc 6 chi tiết Thanh Xuân và 7 Đống Đa, một tin ngoài phạm vi đơn giá. Đã xem và ghi nhãn 12 bài trước khi chấm. Không lưu nội dung tin thật. So sánh hai cách đọc trên cùng nhóm đủ điều kiện, không đo khả năng tìm hết thị trường. [Bài tính theo người](https://trohanoi.com/ha-noi/thanh-xuan/homestay-giuong-tang-day-du-noi-that-gia-tu-1-1-trieu-dong-moi-nguoi.dff906be1818) không lọt ở cả hai bản. [Bài có ưu đãi tháng 12](https://trohanoi.com/ha-noi/thanh-xuan/phong-tro-full-do-2-5-trieu-tai-kim-giang-thanh-xuan-ban-cong-rong.da29a1382f5b) được báo riêng vì giá thường và tiền phải trả trong tháng ưu đãi khác nhau. Bản mới xếp đạt theo giá niêm yết 7/8 lần, cần xác minh 1 lần. Không tính vào số đúng. Mười tin khác có giá phòng theo tin, chưa xác nhận với chủ phòng.

| Trạng thái | Top 5 đúng cũ → mới | HARD đúng cũ → mới | Tin ghép lọt cũ → mới |
|---|---:|---:|---:|
| Không chủ động gây lỗi | 18 → 16 | 4 → 14 | 0 → 0 |
| Mất một lượt, Thanh Xuân | 24 → 14 | 0 → 12 | 0 → 0 |
| Mất một lượt, Đống Đa | 30 → 30 | 0 → 30 | 0 → 0 |

Số đếm là lượt xuất hiện trên các lần chạy lặp. Khi gây lỗi có 60 lượt tin hợp lệ, tối đa 54 vị trí đúng vì Đống Đa có sáu ứng viên cho năm chỗ. Ví dụ [tin Chính Kinh](https://trohanoi.com/ha-noi/thanh-xuan/studio-full-do-co-ban-cong-may-giat-rieng-tai-ngo-72-chinh-kinh.397a151c8dc1) và [Hoàng Ngân](https://trohanoi.com/ha-noi/thanh-xuan/studio-co-thang-may-tai-ngach-40-ngo-73-hoang-ngan-gia-4-1-trieu.44a5a0cb4fad) tách giá khỏi câu nêu loại phòng. Bản mới lúc giữ được ở nhóm cần xác minh, lúc bỏ sót. Không coi thiếu ứng viên là cải thiện độ chính xác.

**Tin tổng hợp.** transfer là tập tái hiện với kết quả cũ lưu ở mốc trước. holdout và final đã được dùng trong quá trình sửa, nên đều là tập phát triển. Ba tập này dùng phát lại kết quả model thật theo toàn bộ gói đầu vào sau khi thay điều kiện kiểm chứng. sealed gồm 14 bài khác, khóa trước khi chạy. Nhãn tự biên soạn theo nội dung, chưa có người chấm mù độc lập. Bộ cũ dùng standard cho nhóm nhỏ và hybrid cho nhóm lớn theo phép đo trước. Các bảng tính từ snapshot bằng score.py, không dựa vào lời model.


| Tập khi thực sự bị rơi một lượt | Top 5 đúng cũ → mới | Sai Top 5 cũ → mới | HARD đúng cũ → mới |
|---|---:|---:|---:|
| transfer | 36/36 → 6/36 | 3 → 0 | 0 → 6 |
| holdout | 31/36 → 18/36 | 4 → 0 | 0 → 18 |
| final | 27/30 → 11/36 | 10 → 0 | 0 → 11 |
| sealed, giữ riêng | 31/36 → 11/36 | 1 → 0 | 0 → 11 |

Ở final, hai trường hợp bản cũ kết thúc trước vị trí gây lỗi. Tính cả hai thì số đúng của bản cũ là 33/36. Tập holdout có nhóm hoàn toàn âm nên số lượt lỗi khác nhau nhưng số cơ hội đúng bằng nhau. Khi không gây lỗi trên sealed, bản mới đạt 12/12 HARD đúng thay cho 3/12, Top 5 đúng 12/12 thay cho 11/12. Không thấy HARD sai ở bản mới trong các bảng này.

**Giới hạn nghiêm trọng** — Trong riêng nhóm relocation, tin nhượng chỗ ban đầu không lọt cả tám lần. Hai lượt thường giữ 6/6 ứng viên đúng, 4/6 HARD. Sáu lượt mất một lần đọc không còn ứng viên nào trong 18 cơ hội đúng. Loại bỏ hết không phải thành công. Kiểm tra vị trí từ trong câu hoặc trùng tiêu đề không đủ làm đại diện cho quan hệ giữa tài sản và số tiền. Cần kiểm tra quan hệ đó trực tiếp bằng hai lần đọc có căn cứ độc lập ngay cả khi thiếu một phản hồi. Chưa đủ bằng chứng phát hành.

## Chạy lại từ thư mục gốc

```powershell
$py="backend/.venv/Scripts/python.exe"
$dir="reports/f02-lease-1225"
$env:PYTHONUTF8="1"
$env:PYTHONPATH="backend;backend/tests;tools;reports/redteam-1225;reports/f02-hybrid-1225"
& $py "$dir/score.py"
& $py "$dir/run.py" --port 17827 --candidate --transfer --replay "$dir/transfer.trace"
& $py "$dir/run.py" --port 17827 --candidate --holdout --replay "$dir/holdout.trace"
& $py "$dir/run.py" --port 17827 --candidate --final --replay "$dir/role.trace"
& $py "$dir/run.py" --port 17827 --candidate --sealed
$old="$env:TEMP/hm-all25/r28base"
& $py "$dir/live.py" --before $old --port 17827 --area "Thanh Xuân, Hà Nội" --ceiling 5000000 --portal --limit 10
& $py "$dir/live.py" --before $old --port 17827 --area "Đống Đa, Hà Nội" --ceiling 5000000 --portal --limit 10
```

Ba lệnh replay dùng phản hồi cục bộ trên tin tổng hợp và kiểm tra cả nội dung lẫn vị trí. Không dùng thời gian replay để đánh giá hiệu năng. Lệnh sealed cần llama.cpp. Để chạy bản cũ dùng `$old` thay cho backend trong PYTHONPATH và bỏ --candidate. Hai lệnh live cần bản sao tạm trước sửa trên máy này, llama.cpp và nguồn trực tuyến. Tin mới có thể khác và phải chấm lại. Đoạn chấm điểm đọc được độc lập từ các tệp kết quả đã lưu.

Các tệp có hậu tố b là kết quả phát lại, before và prev là mốc đối chứng tương ứng của holdout và final. blindbase và blind là kết quả local trực tiếp trên sealed. portal và portal2 chứa URL, thời điểm đọc, nhóm kết quả, giá và trạng thái, không kèm thân bài. Không lưu trích dẫn thật trong trace. Chỉ kiểm thử từ bộ đọc đến snapshot, chưa chạy lại chat, UI hoặc worker end-to-end.
