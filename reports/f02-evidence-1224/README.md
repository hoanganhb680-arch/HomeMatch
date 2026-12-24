# F02 · Đối chiếu bằng chứng và quyết định phát hành

Ngày 24/12/2026. **Giữ baseline mặc định.** Nhánh evidence chạy local theo cờ. Chưa đủ bằng chứng để thay hệ thống hiện hành. Đã dùng 0 request Gemini. Không so sánh sản phẩm Deep Research bên ngoài.

## M0 · Tách phiên bản

Đã băm 51 tệp trước sửa, bao gồm thay đổi chưa commit trên 4eb7ed0 và băm riêng hai tài sản địa danh. [Manifest khóa](lock.sha256) bao gồm scorer, bộ nhu cầu, lịch sử và manifest cũ. [Giao thức](protocol.md) quy định tiêu chuẩn trước khi mở nhãn. Lô 5 vị trí báo đạt và 15 vị trí thiếu giá trước đây đã hết bằng chứng có thể chấm lại, xem [lịch sử](historical.json). Không thay bằng nội dung tải hôm nay.

Mỗi ca có 3 điều kiện bắt buộc về địa bàn, trần tiền thuê nguyên căn/phòng và diện tích tối thiểu. Các ca thử tuyến tìm thêm thứ tự loại nhà ở mức ưu tiên. So cùng giới hạn 5 lượt khám phá, 6 chi tiết, 45 giây và tối đa 3 lượt local mỗi nhánh. Xoay thứ tự và dùng chung phản hồi HTTP thật trong RAM ở cùng nhu cầu. Proxy thử nghiệm dùng MockTransport chuyển tới nguồn thật, không tự tạo kết quả. Không lưu HTML. Bộ chấm thấy gói dữ kiện ngắn của từng thẻ, đã bỏ nhánh và hạng. Mỗi gói tách theo bằng chứng được trình bày, nhiều gói có thể trỏ về cùng bản đăng. Băm URL và mã phòng để tránh đếm lặp trong cùng kết quả. Chưa xác nhận danh tính vật lý giữa nguồn.

Chỉ số chính là số nhu cầu có ít nhất một thẻ đủ chứng cứ trong Top 5. Kết quả rỗng nằm trong mẫu số. Tin có giá theo tháng nhưng thiếu căn cứ giá áp dụng cho cả căn được chấm thiếu. Bài chấm đo bằng chứng người dùng có thể xem. Một nhánh có thể đã đọc thêm ngữ cảnh mà gói chấm không hiển thị. Cột báo đạt thiếu căn cứ không chứng minh giá thật sai.

## M1 · Trích tiền và kiểm tra điều kiện

Một lượt Qwen chọn bằng chứng giá và trích các khoản. Lượt thứ hai nhận cùng dữ kiện gốc, không nhận kết luận trước, đối chiếu tiền thuê và khoản thêm theo phòng hoặc người. Hai lượt dùng cùng model, vẫn có thể sai giống nhau. Bộ tính chỉ cộng khoản có chứng cứ, kiểm số tiền, trùng vị trí, áp dụng số người và phân biệt cận dưới với tổng cố định. Thiếu dữ kiện về phí không xóa căn cứ tiền thuê. Một giá niêm yết trùng cọc cần hai lượt chọn đúng cùng đoạn. Từ chối biểu thức lặp cùng đơn vị và kỳ không tách được căn. Bảng có mã và từng dòng giá dùng lại bộ đọc bảng sẵn có. Không thêm luật đoán ý người thuê theo từ khóa địa phương.

Trên [12 tin tổng hợp](../f02-multisource/final-review-2026-12-24.json), mỗi tin xét tiền phòng và tổng. [Đợt chẩn đoán](m1-diagnostic.json) trả UNKNOWN cả 24 lần. Trường applicable bị model trả false, model còn điền tiền thuê vào phụ phí. Đã tách số tiền thuê cần kiểm tra khỏi hai loại phí, yêu cầu chỉ số trích dẫn rõ ràng và kiểm kỳ giá. [Bước trung gian](m1-runtime.json) còn một lỗi cho đạt sai trên bài có hai phòng. [Lần siết kỳ giá](m1-release.json) bỏ sót tổng vượt trần ở ca 1. [Bản cuối có kiểm tra đối tượng thuê](m1-guard.json) dùng 15 lượt local, có 5 PASS, 3 DIFFERS và 7 UNKNOWN đúng. Đã tính được tổng tối thiểu vượt trần ở ca 1. Vẫn bỏ sót 9/17 kết luận đáng lẽ xác định được, gồm 4 ca đạt và 5 ca vượt. Không có PASS sai trên 24 phép so, chưa đạt yêu cầu độ phủ. Các cách diễn đạt số bằng chữ, chia tiền theo quý, giá thay đổi hoặc đính chính và một số phụ phí còn mất dữ kiện. Các JSON m1 khác là các lần dò dev, chưa phải holdout mới. Không so trực tiếp với bài thử cũ có dữ liệu đầu vào khác.

## M2–M3 · Đọc thật và điều phối

[Dev](dev-score.json) có 12 nhu cầu, 192 lượt HTTP thực, 135 gói, 28 gói chỉ ở mẫu ngoài danh sách. Phiên bản dev đang điều chỉnh đạt 4/12 so với 0/12 của baseline. Không dùng số đó để phát hành.

[Holdout đầu](holdout-score.json) đã đóng băng [phiên bản thử](holdout-freeze.json) trước khi chạy. 330 lượt HTTP nguồn, 165 gói, 113 mã bản đăng và phòng, 54 gói ngoài Top 5. Có 3 mã trùng dev. Hai lượt chấm AI che nhánh [lượt một](holdout-labels.json) và [lượt độc lập](holdout-independent-labels.json) đều không tìm được thẻ đủ cả ba HARD. Bất đồng 21 gói về FAIL hoặc UNKNOWN do địa danh và giá niêm yết vượt trần chưa rõ phạm vi. Các tranh chấp không làm đổi số đạt hoặc số vi phạm Top 5. Chưa có người chấm độc lập. Tuy địa bàn khác nhau, vẫn là cùng một họ yêu cầu. Chưa đủ cụm độc lập để suy diễn thắng hay đủ sức mạnh thống kê.

| Nhánh | Đủ HARD /24 | Top 5 rỗng | Báo đạt thiếu căn cứ | Lượt đọc trừ ngân sách | Gọi local | p50 / p95 replay (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 0 | 12 | 4 | 142 | 0 | 406 / 2985 |
| Adaptive cũ | 0 | 12 | 5 | 142 | 0 | 93 / 1781 |
| Federated cũ | 0 | 12 | 5 | 169 | 0 | 859 / 3110 |
| Luân phiên + reader | 0 | 17 | 0 | 191 | 37 | 7531 / 13078 |
| Evidence tắt model | 0 | 12 | 0 | 187 | 0 | 312 / 2125 |
| Evidence | 0 | 12 | 0 | 187 | 30 | 3953 / 13234 |

P50/p95 chỉ là thời gian từng lần chạy trong thử nghiệm chia sẻ phản hồi, có tải kiểm thử khác đồng thời. Không dùng để suy ra độ trễ sản phẩm. Evidence ghi nhận 25 lần gọi model hoàn tất, 5 lần không khả dụng, 12.152 token có báo cáo. Một bước nguồn không khả dụng và ba bước chỉ đọc một phần. Chênh lệch Success@5 bằng 0 ở tất cả các cặp. Lấy mẫu lặp từ toàn số 0 không thể chứng minh cải thiện. Thiếu điều kiện về xác nhận độc lập, cỡ mẫu và chất lượng để phát hành.

Sau khi chạy lô này, kiểm thử và review đã phát hiện nhánh có model làm mất diện tích và ngày đăng của eno, thiếu tiêu đề khi đọc, bỏ qua bảng nhiều phòng, và bỏ qua nguồn có thể đọc khi địa danh trùng tỉnh. Đã sửa và giữ tách số đo [bản mới](route-freeze.json). Địa danh mơ hồ được tìm qua nguồn có phạm vi phù hợp dữ liệu hành chính, không tự xác nhận tỉnh. Kiểm chứng hiện áp dụng cho mô tả đủ điều kiện từ Trọ Hà Nội và eno qua loopback. Nguồn khác vẫn theo hợp đồng riêng. Tin dẫn Facebook là dữ kiện do bên đăng lại cung cấp, chưa đọc bài nhóm gốc. Không phát sinh quyền mới.

Bộ 24 ca không có loại nhà hay tiện ích cho model chọn truy vấn. [Thử riêng router](route-score.json) ở ba nhu cầu dev có ưu tiên loại nhà cho kết quả baseline 0/3, reader không lập lại truy vấn 1/3, reader có lập lại truy vấn 1/3. Tương ứng 28, 27, 28 lượt đọc. Router thực sự chạy hai lần, tốn thêm 489 token và không tăng số lựa chọn đủ chứng cứ. Chỉ cho model chọn chỉ số phương án từ nhu cầu đang có. Hệ thống ghép địa danh gốc và giữ nhánh trực tiếp. Chưa chứng minh lợi ích khi mở rộng lịch tìm, chưa triển khai reranker học máy hoặc tự mở rộng HARD.

[Trước bước kiểm tra đối tượng thuê](fresh-score.json), sáu ca mới, 88 lượt HTTP, 45 gói chấm và 32 mã. Bảy mã xuất hiện ở các lô trước. Cả ba nhánh đều đạt 0/6, hai nhu cầu rỗng mỗi nhánh và mỗi nhánh có một thẻ ghi đạt dù giá thiếu chứng cứ cả căn. Nhánh có router dùng 14 lượt local và 61 lượt đọc. Tắt router còn 8 lượt local và 59 lượt đọc. Baseline dùng 56 lượt đọc, 0 local. Lô này chỉ có một lượt chấm AI. Không xem là holdout độc lập.

Đã bổ sung ràng buộc tên hoặc loại không gian thuê trong cùng đoạn giá, tránh dựa trên tiêu đề đứng riêng. Cụm bằng chứng do model trích, kiểm tra xuất hiện nguyên văn, không thêm từ điển loại nhà để đoán ngữ nghĩa. Có thể làm mất tin có chủ thể ở câu trước. Cả hai model call vẫn dùng cùng trọng số nên đây chưa phải xác minh độc lập ngữ nghĩa.

[Chạy hồi quy lại đúng 6 nhu cầu sau bước kiểm tra](check-score.json) với 88 lượt HTTP. Baseline 0/6 và một thẻ báo đạt thiếu căn cứ. Evidence cùng phiên bản tắt router đều 1/6 và không báo đạt sai trong gói chấm. Thẻ được chấm đạt tại Hoài Đức ghi phòng 30 m², giá thuê 3,8 triệu/tháng. Chưa có xác nhận còn trống. Evidence dùng 61 lượt đọc, 12 lượt local, 6.127 token. Tắt router dùng 59 lượt đọc, 8 lượt local, 5.678 token. Cả 34 mã bản đăng đều từng xuất hiện. Đây là hồi quy trên dữ liệu công khai có thay đổi theo thời gian. Không cộng 1/6 vào kết quả holdout 0/24, không quy chênh lệch cho riêng thay đổi prompt.

## M4 · Luồng hệ thống và giao diện

PostgreSQL 17 tạm, API 18922, Next.js production build 13922, bộ xử lý tìm thật trong backend và tiến trình app.memory. Không sửa dịch vụ ở 3030. F01 dùng fixture, chưa đo hiểu ngôn ngữ Gemini. Đường đọc nguồn thật dùng Qwen3.5-4B Q4_K_M qua llama.cpp Vulkan, một slot 4.096 token, nhiệt độ 0, không bật reasoning. Working set cực đại tiến trình model khoảng 3,19 GiB. Chưa có phép đo tách VRAM, khởi động lạnh, thời gian tới thẻ đầu, độ trễ theo tải hoặc chi phí điện.

- 789 test backend qua, 2 bỏ qua và 13 không chọn, một cảnh báo dependency. Có PostgreSQL, cạnh tranh, receipt, job, chống trùng, hủy, hết lease, đổi hồ sơ, hoãn theo fixture và các ca đảo thứ tự. 25 ca reader và scheduler trong test_evidence_engine.py.
- Typecheck và build qua. 22 test Playwright qua, gồm 3 ca đọc nguồn thật, mở lại bằng chứng, sửa hồ sơ rồi đối chiếu, hủy, lịch sử, mobile, điều hướng và các kịch bản có fixture. Một ca Playwright API bổ sung dùng hai tài khoản fixture của database tạm, gửi hai lần cùng ID, xác nhận 1 job, hai version đều bằng 1, từ chối đọc và hủy chéo, nhận [5 thẻ của 18 tin đối chiếu](stack.json). Không thẻ nào trong job này đủ tất cả HARD. Giao diện phân biệt tổng cố định, cận dưới, phí từng người và địa bàn chưa rõ.
- Lần đầu UI có 2 lỗi. Chưa cung cấp DEMO_PASSWORD cho một test cũ và không có gợi ý với địa danh Hà Đông. Đã chạy lại cùng assertion sau khi cấp biến môi trường cho test và sửa logic tìm vùng. Tập 23 ca bao gồm fixture, không phải 23 yêu cầu model. Chưa thử mất điện thật hoặc dừng máy giữa lúc đọc nguồn.
- Ruff qua trong danh sách tệp sản phẩm, test và công cụ mới trừ bản scorer đã khóa. Bản đó còn hai cảnh báo định dạng import I001 và tạo dict C408. Không sửa scorer sau khi xem kết quả.

## Tái lập

Các bài Playwright chạy một worker với a2a, login, research-progress, research-adversarial, research-map, comparison, ui-return, listing-evidence-live và evidence-stack. Chỉ bật ISOLATED_F02_STACK trên cơ sở dữ liệu dùng một lần vì bài này cập nhật hồ sơ mặc định.

Từ gốc worktree, dùng backend/.venv với phụ thuộc khóa sẵn. Công cụ restore chỉ viết vào đường dẫn mới, tái tạo bản baseline và reader cũ theo byte và kiểm SHA. Các tệp có hậu tố key và labels chứa mã băm cùng nhãn, không có nội dung gốc. Có thể chấm lại số tổng hợp offline. Việc tải lại một URL không tái tạo bằng chứng lịch sử.

```powershell
$py = (Resolve-Path backend/.venv/Scripts/python.exe).Path
$report = 'reports/f02-evidence-1224'
$tmp = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
& $py tools/f02_restore_trial.py $tmp
Copy-Item "$report/holdout-key.json" "$tmp/key.json"
Copy-Item "$report/holdout-labels.json" "$tmp/labels.json"
& $py tools/f02_evidence_score.py $tmp
# Sau khi bật model local riêng và xác nhận nguồn còn quyền đọc
& $py tools/f02_terms_trial.py --port 17824 --output "$tmp/terms.json"
& $py tools/f02_evidence_trial.py --snapshot $tmp --frozen-trial --port 17824 --live --split holdout --output "$tmp/replay"
& $py tools/f02_evidence_trial.py --snapshot $tmp --frozen-fresh --port 17824 --live --split fresh --output "$tmp/initial"
& $py tools/f02_evidence_trial.py --snapshot $tmp --port 17824 --live --split fresh --output "$tmp/current"
```

Khi thu lô mới, chỉ chuyển pool.json cho người chấm. Không mở key.json trước khi khóa nhãn. Xóa pool tạm trong hạn giữ, không đồng bộ mô tả. Đánh giá trên cụm đăng lại và họ nhu cầu độc lập trước khi quyết định thay mặc định. Tiếp theo ưu tiên khôi phục các phép so chi phí còn thiếu bằng chứng và thử lại trên dữ liệu mới.
