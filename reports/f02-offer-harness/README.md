# F02 · Đối chứng reader và phục hồi worker

24/12/2026, worktree codex/architecture-verification. Tiếp nối [đợt red team](../f02-harness-redteam-1224/README.md). Không đổi cờ mặc định, không sử dụng Gemini hoặc tài khoản nguồn riêng. Mã đã đổi trong worktree, chưa cập nhật dịch vụ 3030.

## Phạm vi triển khai

1. So khớp dữ kiện công bố trước khi lọc. [eno](../../backend/app/research_eno.py) và [HelpRent](../../backend/app/research_helprent.py) giữ cặp giá thẻ và chi tiết khác nhau, báo nguồn PARTIAL, không chọn min hoặc max. HelpRent đối chiếu cùng slug qua các trang đã thu trước khi dùng giá hoặc địa bàn để loại. Giữ tin tốt trong lô lỗi. [Hợp nhất](../../backend/app/research_identity.py) giữ tranh chấp của cả nhóm. [Top 5](../../backend/app/research_ranking.py) không hiển thị số cũ như lựa chọn khả dụng. Tăng phiên bản chính sách tái sử dụng hồ sơ để tránh dùng nhận định theo nghĩa cũ.
2. [Reader](../../backend/app/research_offer_reader.py) nhận tiêu đề và mô tả có quyền, không nhận hồ sơ, ngân sách hoặc số tiền gợi ý từ thẻ. Trích các đề nghị theo từng căn, tình trạng và điều kiện áp dụng. Đối chiếu độc lập với [khoản tiền, kỳ thuê và phí](../../backend/app/research_normalize.py). Hai đoạn có thể dài ngắn khác nhau nếu cùng trỏ về một câu có số tiền và kỳ thuê. Khi giá cơ bản đã có chứng cứ nhưng tổng phí chưa rõ, giữ riêng hai kết luận. Không dùng sự đồng ý của hai nhãn để coi chi phí chưa xác định bằng 0.
3. [Khôi phục](../../backend/app/research_runtime.py) lưu trạng thái chờ cùng kết quả adapter, ghi receipt model với vị trí các đoạn trong đầu vào và dữ kiện có kiểu. Không cất toàn bộ mô tả. Sau khi mất lease, đối chiếu phiên bản, đọc lại bằng adapter nếu cần và còn hạn mức, chỉ phục hồi receipt khớp hash đầu vào. Lượt đã đặt chỗ vẫn bị tính phí kể cả khi worker ngắt. Nhật ký model còn trong báo cáo nội bộ khi hết hạn. Mất phản hồi sau khi đã gửi nhưng chưa có receipt có thể buộc hệ thống dừng ở chưa xác minh.
4. [Hàng đợi](../../backend/app/research_queue.py) ưu tiên tin có khả năng giải quyết điều kiện giá khi các HARD còn lại đã đủ chứng cứ. [Lịch đọc](../../backend/app/research_scheduler.py) cập nhật kết quả và đóng góp của nhánh trước khi xét bước kế tiếp. Tin kém chắc chắn được chờ đến cuối nếu còn ngân sách. Khi tắt lịch thích ứng, vẫn dùng reader mới. Timeout đơn lẻ không vô hiệu toàn bộ lượt sau. Giữ giới hạn ba lượt local trên mỗi job.
5. [Bộ chấm](../../tools/f02_normalized_trial.py) tách phiên bản quan sát và dữ liệu từng nhánh. Không mang mô tả của URL ở nhánh khác sang bổ sung khi thiếu. Mỗi yêu cầu dùng bộ đệm phản hồi HTTP trong RAM giữa các nhánh. Không lưu tập tin nguồn, URL hay mô tả thật vào repo.

Không thêm bộ từ khóa tiếng Việt để suy diễn điều kiện, giá, quận hoặc ý định. Các adapter cũ vẫn dùng schema nhà cung cấp, parser và quy tắc định dạng số. Việc hiểu nghĩa còn phụ thuộc model. Nhiều căn cùng hoạt động trong một bài văn xuôi chưa có cách ràng buộc an toàn thì chỉ đưa sang xác minh. Bảng có mã phòng, giá và diện tích đầy đủ vẫn qua bộ tách bảng cũ. Mã nội bộ của đề nghị không phải bằng chứng định danh căn vật lý.

## Kiểm thử trước và sau

- Đã thấy bảy test đầu tiên thất bại trước sửa. Có kiểm thử riêng cho giả định sai về miễn phí, cọc quy đổi thành kỳ thuê, đảo thứ tự các bản ghi, căn đã hết, điều kiện ưu đãi, nguồn lỗi và replay. Cập nhật fixture của test cũ cho hợp đồng reader mới, giữ yêu cầu kết quả tiền thuê, phí, số lượt và quyền.
- PostgreSQL 17.12 tạm trên loopback và SQLite. [Kiểm thử mất lease](../../backend/tests/test_offer_replay.py) tại bốn ranh giới gồm khi chờ, sau kiểm kê, sau trích xuất và sau ghi kết quả. Lượt model có receipt hợp lệ không bị gọi lại khi dùng cùng đầu vào. Test dùng nguồn tổng hợp và đầu ra có kiểm soát, không kill máy chủ người dùng. Có kiểm tra quyết định trước replan khi bật và tắt lịch.
- [13 phép thử cô lập](boundaries.json) so với [trước](../f02-harness-redteam-1224/observed.json). Cả hai thứ tự slug mâu thuẫn đều bị giữ lại để xem xét, cùng mã khác phường vẫn xác định xung đột. JSON hỏng báo PARTIAL. Mẫu phí thỏa thuận không còn được cho đạt. Trích dẫn giữa một từ không thể loại nhầm nhà ở. Lần đọc kế tiếp sau một timeout thành công. Hai nội dung cùng URL giữ được cả hai bản. Guard riêng tư vẫn từ chối nhầm một chuỗi có số căn sát giá tiền, giữ nguyên thay vì nới lỏng kiểm tra dữ liệu nhạy cảm. Số read ở nguồn theo lô vẫn có thể đếm theo thẻ.
- [12 job thật qua TestClient, worker và API](jobs.json) trên SQLite tạm, HTTP nhà đăng tổng hợp, model local thật cho hai nhánh thử. So với [trước sửa](../f02-harness-redteam-1224/jobs.json), cả evidence và normalized từ hai báo khớp sai xuống 0 cho mỗi nhánh và đều nhận đúng tin dương. Ba nhánh đều bỏ thẻ giá cũ trong ca chi tiết tăng từ 3,5 lên 8,2 triệu. Baseline chưa xác minh đúng tin dương. Cùng request không sinh job thứ hai, chủ khác không đọc được.
- [16 tin đối kháng cũ](regression.jsonl), 32 phép so theo hai cách tính chi phí. So với [lần đầu](../f02-harness-redteam-1224/qwen.jsonl), báo đạt sai 2 → 0, xác nhận đúng trong 10 trường hợp cần PASS tăng 0 → 3. Bỏ sót 7 PASS và một DIFFERS, tập trung ở phí theo người, khoản tùy chọn, tiền gộp nhiều tháng và số dạng chữ. 36 → 20 lượt và 16.003 → 9.740 token ghi nhận trong phép đo này. Đây là regression sau phát triển, không phải độ chính xác ngoài thị trường.
- Backend và agent eval với PostgreSQL tạm, 836 qua, 2 bỏ qua cần FalkorDB, 13 ca live bị loại theo marker, một cảnh báo Pydantic từ Graphiti. Không chạy UI, chat Gemini hay đối chứng dịch vụ Deep Research.

## Chấm mù trên tin thật

[Khóa giao thức](protocol.md) · [Đầu vào](holdout.json) · [Manifest trước khi chạy](lock.json) · [Nhãn](labels.json) · [SHA-256 nhãn](labels.sha256) · [Khóa nhánh](key.json) · [Số đo](score.json) · [HTTP](wire.json).

24 nhu cầu, bốn cấu hình, 96 lượt tìm, 303 yêu cầu thật sau khi chia sẻ phản hồi trùng trong từng ca. Không gặp hạn chế 402/429. Mỗi cấu hình được tối đa 5 lượt khám phá, 6 chi tiết, 3 lượt model và 45 giây trên một nhu cầu. Đảo thứ tự nhánh. Qwen3.5-4B Q4_K_M, llama.cpp Vulkan1, 4096 token, một slot, tắt reasoning, temperature 0. Cùng trần chi phí, số lần thực dùng khác nhau. p95 dưới đây tính trên 24 lượt của từng nhánh, gồm cache HTTP theo ca và có thời gian chạy đồng thời với pytest. Không phải SLO sản phẩm.

| Nhánh | Nhu cầu có tin đạt trong Top 5 | Nhu cầu có tin được máy xác nhận đúng | Thẻ đạt, tính theo cụm trong ca | Thẻ vi phạm trong Top 5 | Chưa chấm được / vị trí | Lượt đọc / chi tiết | Lượt model / token ghi nhận | p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline trước sửa | 0/24 | 0/24 | 0 | 0 quan sát được | 66/66 | 170 / 111 | 0 / 0 | 3,03 s |
| normalized trước sửa | 6/24 | 3/24 | 8 | 1 | 32/88 | 197 / 114 | 40 / 17.408 | 9,81 s |
| normalized tại thời điểm khóa | 6/24 | 0/24 | 9 | 1 | 32/88 | 197 / 114 | 37 / 17.709 | 13,56 s |
| Cùng reader, tắt lịch thích ứng | 1/24 | 0/24 | 1 | 0 quan sát được | 18/50 | 204 / 120 | 25 / 12.334 | 13,80 s |

**Không thay mặc định.** Cả 66 thẻ baseline đều thiếu gói mô tả đủ để chấm, kể cả bốn thẻ mà máy báo khớp. Observer chỉ bắt được mô tả khi đi qua reader. Không được suy ra baseline có 0 tin phù hợp hoặc lấy chênh lệch này làm bằng chứng thắng. Nhánh so sánh hữu ích hơn là normalized trước sửa. So với nó, thay đổi tỷ lệ có tin đạt là 0 điểm phần trăm, chênh lệch xác nhận đúng −12,5 điểm, khoảng bootstrap theo cặp nhu cầu 95% từ −25 đến 0. So với tắt lịch thích ứng, chênh lệch có tin đạt +20,8 điểm, khoảng từ +4,2 đến +37,5. Việc tắt lịch cũng ảnh hưởng chọn truy vấn và thời điểm đọc. Không quy riêng hiệu quả cho một công thức. Các nhu cầu có thể dùng chung cụm nên khoảng này chỉ mô tả mẫu.

**Chấm và giới hạn.** Một người chấm AI cũng là người phát triển đã xem các gói theo ca, ẩn nhánh, hạng và nhãn máy, khóa nhãn trước khi mở khóa nhánh. Chưa có người thứ hai. Hợp Top 5 và mẫu ngoài Top 5 có 206 gói của 116 cụm bản đăng. Có 12 gói đạt, 55 thiếu căn cứ, 26 không đạt, 113 không chấm dứt khoát. Gói có đoạn bị cắt vẫn có thể cho FAIL nếu chứng cứ vi phạm đã rõ. Địa bàn, số tiền, kỳ tháng, đối tượng cả căn và diện tích nếu có đều phải khớp. Giá tháng cấu trúc và tiêu đề chung chung chưa chứng minh đơn vị tính. Không chấm tình trạng còn trống thực tế. Cụm có thể lặp qua nhiều phiên bản.

- 83/116 cụm đã gặp trong các lô cũ. Khi bỏ cụm cũ và lặp sau lần đầu, cả bốn còn 0/24. Không thu được số căn mới có mã định danh vật lý và đủ HARD có thể chứng minh tăng. Sáu nhu cầu không có gói ở bất kỳ nhánh nào. Mẫu chấm có Trọ Hà Nội, HelpRent và eno.vn.
- Ca new-03 có giá theo người ở vị trí 3 của cả hai nhánh normalized. Không nhánh nào xác nhận giá đó đạt. Mặt bằng kinh doanh ca new-14 chỉ ở mẫu ngoài Top. Nhánh thử không có xác nhận đúng để chứng minh độ chính xác, nên 0 báo đạt sai không phải tín hiệu thắng.
- Nhật ký nhánh thử có 25 lần kiểm kê thành công nhưng chỉ ba lần trích xuất thứ hai thành công, một lần không khả dụng. 18 trạng thái UNKNOWN. Có 63/67 trạng thái BUDGET ở 17 job dùng hai lượt. Không suy ra 63 phòng cứu được. Cần so riêng tỷ lệ reader nhìn thấy tin đạt và tỷ lệ trích được đúng từ tin đó với chứng cứ cùng phiên bản.
- Token chỉ gồm lượt có số đo. Không có chi phí API Gemini. Các lệnh lấy tin chạy qua adapter theo [danh mục quyền](../../docs/f02-source-permissions.md). Không dùng Facebook trực tiếp, không thu dữ liệu liên hệ. Chỉ giữ nhãn, mã băm và chỉ số để tính lại. Không thể chấm lại ngữ nghĩa trên gói đã bỏ.

### Phần sửa sau thời điểm khóa

Trong khi chạy, test đảo thứ tự bản ghi đã phát hiện bước hợp nhất có thể làm mất tranh chấp. Sửa [research_identity.py](../../backend/app/research_identity.py) để hợp mọi mức giá từng thấy trong cụm. Sau khi mở nhãn, bổ sung dùng một lượt dư để rà nhóm tài liệu chưa đọc trong [queue](../../backend/app/research_queue.py) và giữ đúng các mục chờ trong [scheduler](../../backend/app/research_scheduler.py). Không chỉnh quy tắc ngôn ngữ theo tin holdout. Không gán điểm trong bảng cho ba thay đổi sau khóa.

[Thử nghiệm riêng](residual.py) dùng bốn tin tổng hợp và giả định đã tiêu hai lượt. Qwen thật phát hiện mặt bằng kinh doanh, bỏ sót giường thuê lẻ, không nâng tin lên khớp, hai thứ tự đầu vào được sắp về cùng một yêu cầu nên không phải hai mẫu độc lập. Bốn thử nghiệm thay prompt hoặc cách trình bày dữ liệu trong bộ nhớ có lúc nhận ra cả hai nhưng đánh dấu sai phòng ở gần cửa hàng hay thay đổi theo thứ tự. Không đưa các biến thể đó vào sản phẩm. Cần holdout độc lập khác trước khi xem xét đổi mặc định.

## Cách kiểm tra

PowerShell từ gốc worktree. Đặt TEST_DATABASE_URL tới PostgreSQL 17 riêng, database homematch_test. Không trỏ vào DB người dùng. Chạy chấm lại từ nhãn không cần model. Bộ chẩn đoán local cần llama.cpp ở cổng loopback 17827 với Qwen đã nêu. File đầu ra regression phải là đường dẫn mới.

```powershell
$py=(Resolve-Path backend/.venv/Scripts/python.exe).Path
$env:PYTHONPATH=(Resolve-Path backend).Path+';'+(Resolve-Path backend/tests).Path+';'+(Resolve-Path tools).Path
$d='reports/f02-offer-harness'
$red='reports/f02-harness-redteam-1224'
& $py tools/f02_offer_review.py
& $py "$d/check_boundaries.py"
Push-Location backend
& $py -m pytest -q -rs tests ../tests/agent_evals -m 'not live' --tb=short
Pop-Location
$env:HM_AUDIT_LOCAL='17827'
& $py -m pytest -c backend/pyproject.toml -s -q "$red/job_probe.py" --tb=short
& $py "$red/reader.py" 17827 (Join-Path $env:TEMP ([guid]::NewGuid().ToString()+'.jsonl'))
& $py "$d/residual.py" 17827
```

Lệnh đã thu mẫu thật dưới đây dùng thư mục bản sao trước sửa chứa app, tên khác backend, và thư mục đầu ra tạm chưa tồn tại. Nếu chạy lại phải có quyền nguồn còn hiệu lực. Kết quả live có thể thay đổi. So với manifest trong lock.json trước khi so mã. Thư mục tạm, bản sao trước sửa và binary model không được đưa vào Git.

```powershell
& $py tools/f02_offer_trial.py --live --before $before --port 17827 --output $temporary
```

Khi chấm mới chỉ xem pool.json, khóa nhãn theo mã gói và SHA-256 rồi mới xem key.json. Dùng bộ mới để kiểm định nếu đã biết nhãn. Việc cần làm tiếp theo là kiểm chứng cùng một phiên bản nguồn ở mọi nhánh bằng bộ thu trước reader, đo phần mất ở chọn tin, kiểm kê và đối chiếu trên một lô giữ riêng khác.
