# F02 · Từ dữ liệu nguồn đến kết luận thuê nguyên căn

Ngày 24/12/2026. Worktree codex/architecture-verification. Nhánh thử là normalized, chạy Qwen3.5-4B Q4_K_M qua llama.cpp trên loopback, tắt suy luận dài. Không có lượt Gemini, không triển khai dịch vụ, không đổi engine mặc định.

## Vì sao lần trước 0/24

Chỉ số là số **yêu cầu** có ít nhất một tin vừa được máy xác nhận vừa được chấm đạt trong Top 5. Đó không phải 24 tin đều có thể xác nhận. Theo [nhãn cũ](../f02-offer-harness/labels.json) và [log cũ](../f02-offer-harness/key.json), chỉ 6 yêu cầu có tin được chấm đạt trong Top 5 của nhánh thử. Ở 6 ca này có 36 kết quả reader, gồm 23 BUDGET, 5 UNKNOWN, 2 BASIS_UNKNOWN, 2 UNBOUND_PERIOD, 2 NO_NUMERIC_ANCHOR, một CARD_DISAGREES và một REVIEW_MULTIPLE. Chưa thể kết luận cả 23 tin bị mất đều tốt. Bản ghi cũ chỉ có bộ đếm theo yêu cầu. 113/206 gói của toàn bộ phép so sánh thiếu ngữ cảnh chấm, gồm mọi vị trí của baseline. Không còn đủ nguyên liệu để gán nguyên nhân hồi tố cho từng căn.

[Đọc lại ca cũ](dev_replay.json) bằng cùng adapter cho thấy hai đường lỗi ở Thanh Xuân. Bản đầu phiên chọn tin đầu theo thời điểm nhánh trả về rồi tiêu cả ngân sách trước khi đọc tin theo giường. Ở tin khác, hai lượt cùng đọc ra giá 4,8 triệu nhưng lượt thứ hai ghi UNCLEAR và sao sai cụm chỉ căn. Reader từ chối là đúng với đầu ra đó. Không nên cho qua khi thiếu căn cứ. Bản thử nhận diện giường ghép trước, chuyển sang diện cần kiểm tra và đưa phòng có bằng chứng lên hạng 1. Đây là kiểm chứng trên cụm URL đã thấy, không chứng minh nội dung bất biến theo thời gian.

## Các thay đổi

- [Bộ thu](../../tools/f02_source_trial.py) quan sát phản hồi thành công trước khi adapter ứng dụng hoặc reader xử lý. Chỉ dùng nguồn được phép. Lấy dữ kiện và mô tả từ JSON-LD và phần mô tả công bố, MCP eno hoặc API HelpRent. Nhánh không gọi model cũng có gói chấm. Dùng chung phản hồi trùng trong một ca, lập phiên bản theo các trường nguồn liên quan, tách bộ nhớ giữa các nhánh. Nếu thiếu phản hồi đúng mã và URL hoặc có nhiều phiên bản thì không chọn bừa. Có dùng chung hàm tách mô tả HTML của cổng, nên không phát hiện mọi lỗi parser. Không chấm dựa vào nội dung ngoài trang nguồn. Gói mù không chứa thứ tự hay nhận xét máy. Dữ liệu thô chỉ phục vụ chấm tạm thời, không lưu vào báo cáo.
- [Hàng đợi](../../backend/app/research_queue.py) xét chung các đề nghị đủ điều kiện trước khi chi hai lượt để xác minh một giá. Khi có nhiều tin, model phải trả đúng một mục cho mỗi mã được gửi. Kiểm trích dẫn theo đúng tin, không tự động kết luận đạt dựa trên rà nhóm. Ngữ nghĩa do model đánh giá, không tìm theo từ khóa tiếng Việt. Nhãn rủi ro chỉ chuyển tin sang diện kiểm tra, không khẳng định đã vi phạm HARD. Mỗi gói tối đa sáu tin và 3.000 ký tự theo hạn mức giải mã. Tin quá dài, không đủ quyền, nhạy cảm, thiếu bằng chứng, hoặc ngoài gói có thể vẫn chưa được rà. Không đảm bảo loại hết tin ghép trên mọi nguồn.
- [Scheduler](../../backend/app/research_scheduler.py) không trả tin đang chờ rà trong danh sách đề xuất tạm thời. Khi còn lượt đọc chi tiết, thu thêm trước khi quyết định thay vì để tin tới sớm chi hết lượt. Đánh đổi là kết quả xác minh đến muộn và ít cơ hội dùng kết quả đọc để điều phối tiếp. [Reader](../../backend/app/research_offer_reader.py) và [đối chiếu](../../backend/app/research_normalize.py) yêu cầu cụm ngắn chỉ loại chỗ ở và giá gắn với kỳ tính, không bắt sao địa chỉ dài. Duy trì hai lần đọc độc lập về đầu vào, cùng model nên sai số có thể tương quan. Giữ nguyên kiểm tra số học, giá công bố, kỳ, phạm vi và phí. Không nhận giá theo giường làm giá cả phòng. Không nâng thông tin thiếu thành đã đạt.
- [Khôi phục](../../backend/app/research_intelligence.py) tái sử dụng quyết định đã có theo dấu băm đúng nhiệm vụ và đầu vào. Lưu vị trí trích dẫn, không lưu nguyên văn mô tả trong receipt. Tăng phiên bản đánh giá lại để tránh dùng kết luận cũ. [Kiểm thử](../../backend/tests/test_source_scope.py) bao gồm thay phiên bản, trích dẫn cuối tin, thiếu chỉ mục, giá mâu thuẫn, đảo thứ tự, không lộ tin đang rà và phát lại.

## Red team

[16 tin tổng hợp cũ](../f02-harness-redteam-1224/reader.py) có hai cách xét chi phí mỗi tin. [Kết quả](regression.jsonl) có 6/10 kết luận PASS cần đạt, trước đó 3/10. Không có PASS trái nhãn trong 32 so sánh. Còn bỏ sót hai cách tính cho kỳ gộp, hai cách tính khi tiền viết bằng chữ và một kết luận tổng tiền vượt trần vì phí theo người. [Thử lượt cuối](residual.jsonl) nhận ra cả mặt bằng chỉ để kinh doanh lẫn suất giường ngủ và giữ lại hai lựa chọn nhà ở. Hai thứ tự đều được sắp về cùng đầu vào. Không tính là hai mẫu độc lập. Ở thí nghiệm thay cách trình bày ngoài pipeline, model có lúc đánh dấu nhầm phòng riêng có phí nước theo người hay vệ sinh chung. Không dùng độ chính xác của bộ cũ thay cho kiểm chứng ngoài mẫu.

[Thử thách riêng](scope_probe.py) với [10 tin tổng hợp](scope_probe.jsonl) cho thấy cả bốn đề nghị chia chỗ ở và một mặt bằng kinh doanh nằm ngoài Top 5. Bốn trong năm phòng riêng còn được đề xuất. Một căn có lời phủ định ở ghép bị giữ nhầm ở RESTRICTION. [12 job](jobs.json) chạy qua API và SQLite với Qwen thật trên nguồn tổng hợp. Nhánh thử xác nhận tin dương và tránh xác nhận sai ở giá thay đổi, nhiều phòng và điều kiện ở tiêu đề.

## Đối chứng đã khóa

[Quy trình](protocol.md) · [24 yêu cầu](holdout.json) · [Phiên bản](lock.json) · [Nhãn](labels.json) · [Mã kiểm](labels.sha256) · [Kết quả các nhánh](key.json) · [Điểm](score.json) · [Chẩn đoán](diagnosis.json).

72 lượt tìm theo 24 yêu cầu, 260 HTTP thực nhờ dùng chung phản hồi trùng trong từng ca, không quan sát HTTP 402 hoặc 429. Trọ Hà Nội, eno.vn và HelpRent có mặt trong gói chấm. Tất cả nhánh cùng trần 5 khám phá, 6 đọc chi tiết, 3 gọi model và 45 giây. Số thực dùng khác nhau. Đã ẩn nhánh, thứ hạng và trạng thái trước khi chấm theo mã gói. Người chấm là cùng trợ lý AI triển khai, không có người duyệt thứ hai. Đánh giá theo dữ kiện đăng tin, không xác minh tại địa chỉ thực.

| Trên 24 yêu cầu | Mặc định baseline | normalized đầu phiên | normalized thử |
|---|---:|---:|---:|
| Có tin được chấm đạt trong Top 5 | 10 | 15 | 15 |
| Có ít nhất một xác nhận đúng | 2 | 0 | 9 |
| Đề nghị đạt / vị trí hiển thị | 32/57 | 44/72 | 45/71 |
| Vi phạm trong Top 5 / xác nhận sai | 0/0 | 1/0 | 0/0 |
| Vị trí chưa chấm được | 1 | 1 | 0 |
| Yêu cầu không có kết quả | 9 | 8 | 8 |
| Tổng lượt đọc tính vào ngân sách | 166 | 198 | 198 |
| Lượt gọi model / token có số đo | 0/0 | 41/21.863 | 41/22.694 |
| p95 toàn lượt tìm | 4,22 s | 21,00 s | 15,28 s |

Bộ thu tìm được đúng một phiên bản nguồn cho 75/75, 89/89 và 88/88 lượt lấy mẫu tương ứng. Hợp lại thành 110 gói, gồm 51 PASS, 49 UNKNOWN, 9 FAIL và một UNJUDGED do văn bản nguồn đã ngắt ở dòng giá. Bộ cũ có 113/206 chưa chấm được trên tập khác, không so tỷ lệ này như thí nghiệm cùng mẫu. Không có xác nhận nào ở gói chưa chấm. Tỷ lệ xác nhận đúng theo yêu cầu tăng 37,5 điểm phần trăm so với đầu phiên, khoảng bootstrap ghép cặp 95% từ 20,8 đến 58,3 điểm. So với baseline tăng 29,2 điểm, khoảng từ 12,5 đến 50,0. Các khoảng chỉ mô tả tập này, vì có địa bàn và tin trùng. Không có bằng chứng ứng viên tìm được nhiều yêu cầu có tin phù hợp hơn bản đầu phiên. Hai nhánh đều là 15/24.

### Mất ở đâu

- **Tám yêu cầu rỗng.** Long Biên, Thủ Đức, Đà Lạt, Bắc Ninh và Vũng Tàu không có lượt đọc chi tiết. Gia Lâm, Thanh Trì và Đông Anh đã thực hiện tổng cộng 16 lượt chi tiết nhưng không còn đề nghị đủ điều kiện đến bước chấm. Không diễn giải thành hết phòng.
- **Bản đầu phiên.** Trong 44 đề nghị tốt ở Top 5 có 28 BUDGET, 8 UNKNOWN, 6 BASIS_UNKNOWN, 1 EXTRACT_FAILED và 1 UNBOUND_PERIOD. Hai bước cuối có thể trích được giá giống nhau nhưng trạng thái hoặc trích dẫn không khớp. Bản đầu phiên có ba lần model trả kết quả không hợp lệ và một lần không khả dụng. Bản thử có 41/41 đầu ra hợp lệ về cấu trúc. Điều đó không đảm bảo đúng nghĩa.
- **Bản thử.** Trong 45 đề nghị tốt ở Top 5 có 9 xác nhận, 31 BUDGET và 5 UNKNOWN. BUDGET ở đây là không đủ lượt để xác minh sâu, có thể đã được rà phạm vi theo nhóm. [Đối chiếu số tiền](literal_presence.json) chỉ xét có xuất hiện dạng số ở đơn vị đồng, nghìn hoặc triệu trong mô tả, không đánh giá nghĩa, không dùng làm căn cứ PASS. 21/31 trường hợp BUDGET và 5/5 UNKNOWN không lặp lại số tiền trong mô tả. Trường giá tháng của nguồn và đối tượng thuê có thể đủ cho người chấm nhưng reader vẫn đòi hỏi một câu có cả số tiền và kỳ. Đây là giới hạn còn mở. Một ca khác có căn cứ giá nhưng không đủ diện tích để xác nhận cả hồ sơ.
- **Chia chỗ ở.** Ở Nam Từ Liêm, tin theo người mã babecc1e7537f38e đứng hạng 1 của bản đầu phiên dưới dạng cần xác minh, không còn trong Top 5 mới. Nhánh thử chỉ trả 2 thay vì 5 tin. Có ít nhất hai phòng đạt bị giữ nhầm ở REVIEW_SHARE theo mẫu ngoài Top. Chưa thể quy kết từng lý do của các tin không được lấy mẫu. Trích dẫn có thật trong tin có thể chỉ chứng minh giá chứ không chứng minh người thuê chỉ được một chỗ.
- **Độ mới.** Có 91/106 cụm URL và mã đề nghị trùng lịch sử. Loại cụm cũ và lặp sau lần đầu, vẫn tính 24 yêu cầu, cả ba nhánh còn 0 xác nhận đúng. Bản thử còn 10 tin đạt ở 4 yêu cầu, gồm 7 hết lượt và 3 UNKNOWN, 8/10 thiếu số tiền lặp lại trong mô tả. Không nhánh thử nào xác định được căn riêng có mã thẩm quyền. Không đổi mặc định.

### Cách tái kiểm

PowerShell từ gốc worktree. PostgreSQL 17.12 kiểm thử riêng biệt với TEST_DATABASE_URL trỏ tới homematch_test, không dùng dữ liệu dịch vụ. Qwen3.5-4B Q4_K_M, llama.cpp Vulkan1, 1 slot 4096 token, 5 luồng, không chạy song song hai nhánh model. Trong một phần phép đo có bộ test offline cùng máy. p95 là số đo trong phép thử, chưa phải kiểm định tải. Không gọi Gemini.

```powershell
$py=(Resolve-Path backend/.venv/Scripts/python.exe).Path
$env:PYTHONPATH=(Resolve-Path backend).Path+';'+(Resolve-Path backend/tests).Path+';'+(Resolve-Path tools).Path
$f='reports/f02-source-audit'
$red='reports/f02-harness-redteam-1224'
& $py tools/f02_offer_review.py $f
& $py "$f/diagnose.py"
Push-Location backend
& $py -m pytest -q -rs tests ../tests/agent_evals -m 'not live' --tb=short
& $py -m pytest -q tests/test_source_scope.py
Pop-Location
$env:HM_AUDIT_LOCAL='17827'
& $py "$red/reader.py" 17827 (Join-Path $env:TEMP ([guid]::NewGuid().ToString()+'.jsonl'))
& $py reports/f02-offer-harness/residual.py 17827
& $py "$f/scope_probe.py" 17827
& $py -m pytest -c backend/pyproject.toml -q -s "$red/job_probe.py" --tb=short
```

Bộ offline ban đầu đạt 840 qua, 2 bỏ qua FalkorDB và 13 loại theo marker live, một cảnh báo Graphiti. Ba ca bổ sung được kiểm riêng cùng bốn ca đầu trong test_source_scope.py, đạt 7/7. Không cộng trùng.

Đã dùng tools/f02_source_trial.py với --live --before trỏ đến thư mục bản sao app đầu phiên, --port 17827 và --output trỏ đến thư mục tạm chưa tồn tại. Chỉ đọc theo [danh mục quyền](../../docs/f02-source-permissions.md). Luồng stdout chứa gói chấm tạm, chỉ xem cục bộ, không đưa vào log, Git hoặc báo cáo. Nhãn được khóa trước khi đọc key.json. Thư mục tạm và model không đưa vào Git. Không thể chấm lại ngữ nghĩa từ nhãn khi gói thô đã bỏ. Muốn kiểm nghiệm giả thuyết mới phải dùng tập khác.

Đã kiểm đúng SHA-256 mã ứng dụng và công cụ khi mở khóa. Sau đó chỉ chuyển lựa chọn nhãn lịch sử của hai script thử và chấm sang [danh sách có kiểm SHA-256](history.json), thay điều kiện dựa trên tên thư mục. Mã băm hai script hiện khác lock ban đầu. Tính lại score.json của đợt này, đợt trước và diagnosis.json cho kết quả y nguyên. Không sửa mã app sau khi khóa.

**Ưu tiên kế tiếp** là kiểm chứng trên tập dev riêng cách gắn giá tháng có cấu trúc với đúng đối tượng thuê bằng chứng cứ cấp căn. Cần phân biệt trường giá với bằng chứng tính theo người, phí theo người và căn có nhiều giường. Khi chỉ trích được số tiền thì chưa đủ căn cứ để loại phòng. Kiểm tra bằng holdout tách cụm từ đầu trước khi bật.
