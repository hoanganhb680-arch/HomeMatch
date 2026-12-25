# F02 · Đối chiếu reader theo nhóm · 25/12/2026

**Giữ a1b8ea3 làm bản chính.** Trên 24 truy vấn xác nhận, sau loại cụm cũ, bản sửa có 34 cặp hữu ích so với 39 của Git và 1 của cây trước sửa. Đơn vị đo là một nhu cầu ghép với một cụm tin. Cây trước sửa là ảnh chụp workspace đầu phiên, chưa chứng minh đồng nhất với cấu hình từng đạt 28 ở pilot cũ. Không so chéo điểm tuyệt đối giữa các tập.

## Vì sao chênh 28 và 64

Tính lại từ [nhãn](../m04-a1b8ea3/labels.json) và [kết quả thăm dò trước](../m04-a1b8ea3/results.json) theo **cặp nhu cầu và cụm tin**. Có 26 cặp chung. Bản thử mất 38 và thêm 2. [Phân rã theo nguồn](previous-delta.json) gồm 26 mất ở eno.vn, 7 ở HelpRent, 5 ở Trọ Hà Nội, và 2 thêm ở Trọ Hà Nội.

30/38 tin mất mang trạng thái BUDGET trong **bộ đã hiển thị chúng**, 5 UNKNOWN và 3 NO_NUMERIC_ANCHOR. Các mã này không nói rằng Qwen đã đọc sai cả 38 tin. Vết cũ chỉ lưu Top 5 cùng tối đa 2 mẫu ngoài mỗi truy vấn. Không thể xác định lý do loại của từng tin không có vết ở nhánh đối diện. Nguyên nhân quan sát được qua luồng xử lý và phép thử riêng gồm hai việc.

1. Tham chiếu dòng và mã tin cùng là số. Reader có thể chỉ một dòng không tồn tại. Khôi phục an toàn trả UNCERTAIN, sau đó không đủ ngân sách đọc sâu tất cả tin còn lại. Một lượt sàng lọc cùng hai lượt kiểm tra một tin đã tiêu hết ba lượt.
2. Khi có trần, bước sàng lọc đòi mô tả phải lặp lại số tiền của thẻ. Một tin có cùng đơn giá tháng trên danh sách và trang chi tiết, có loại nhà, nhưng chỉ mô tả diện tích và địa chỉ có thể mất toàn bộ cơ hội được đề xuất. Đọc thêm mô tả đó cũng không tạo thêm báo giá. Ngược lại, coi mọi mức giá trên thẻ là giá cả phòng dễ lọt giường, tiền cọc hoặc giá cũ.

## Thay đổi và giới hạn

- [research_queue.py](../../backend/app/research_queue.py) và [research_local.py](../../backend/app/research_local.py) đặt mã tin và tham chiếu dòng vào hai không gian riêng. Model xét loại giao dịch trước khi dẫn chứng. Mỗi bài chỉ có các số dòng thực, backend vẫn đối chiếu lại đúng bài và trích đoạn. Giữ toàn bộ câu sửa giá xuất hiện sau. Không thêm từ khóa tiếng Việt, địa danh, ngưỡng giá hay tên nguồn vào quyết định mới.
- Chỉ xem xét giá công bố thay thế khi adapter đã kiểm tra dữ kiện tháng của cùng tin, có trường loại nhà và không có xung đột. Đòi hỏi tín hiệu thuê riêng và kiểm tra thứ hai trên mô tả, tách khỏi giá và kết quả lần đầu. Nếu thấy giá khác, điều kiện thuê, ghép, nhiều căn hoặc không chắc thì không dùng đường này. Số có dấu phân nhóm hoặc thập phân chuyển sang đọc kỹ, có thể làm mất cả ca diện tích lẻ. Hai lượt cùng Qwen vẫn có khả năng cùng hiểu nhầm.
- PUBLISHED_ONLY là căn cứ hiển thị đề nghị có điều kiện trên các truy vấn có trần. Vẫn là UNCERTAIN_DETAIL, ngân sách chưa xác nhận. [research_intelligence.py](../../backend/app/research_intelligence.py) tính cả lượt rà mô tả vào giới hạn cũ, lưu phán quyết đóng gắn fingerprint. Không gửi thông tin riêng của người thuê cho reader. Không tăng timeout hay thêm Gemini. Chỉ bật qua F02_READER_POLICY=compact.
- [Test](../../backend/tests/test_batch_binding.py) gồm đảo thứ tự, vắng trường nguồn, số nghi mâu thuẫn, giá sai, ở ghép, từ chối, timeout, phản hồi sai hợp đồng và phát lại đúng nội dung. Test fixture kiểm tra trạng thái thực trong báo cáo. Không suy ra khả năng chống mọi dạng sửa giá chỉ từ một ca.

## Red team

[Qwen thực](redteam.jsonl) trên hai nhóm tổng hợp 6 tin theo hai thứ tự, so với [đợt trước](../m04-a1b8ea3/finalchallenge.jsonl). STUDIO và SECURITY đã trở lại. Mỗi chiều giữ 5/5 tin ở riêng trên tổng hai nhóm, gồm 2 khớp theo tin và 3 còn cần xác minh. Không có suất ở ghép, chỗ làm việc, tiền cọc thay tiền thuê hoặc giá cũ vượt trần trong danh sách. Bộ ca này là hồi quy đã dùng trong quá trình sửa. [16 ca tiêm lỗi](timeouts.jsonl) không tạo đề nghị từ dữ kiện chưa kiểm. Một câu hỏi chưa nêu loại thuê không đồng nghĩa HARD thuê riêng.

[Lượt lặp trên bản cuối](confirm/redteam-final.jsonl) giữ 2/5 ở chiều thuận và 5/5 ở chiều ngược. Nhóm đầu chiều thuận trả local_screen UNAVAILABLE, hai lượt còn lại đọc sâu một tin không phải nhà ở, bỏ mất cả ba tin riêng. Chạy lại riêng hai nhóm cũng gặp tình trạng này. Khi đo tiếp nhóm đầu hai lần, bước sàng lọc mất 4,56 và 4,12 giây, cả hai đều giữ đủ ba tin. Giới hạn HTTP là 6 giây. Vết UNAVAILABLE không chứa loại ngoại lệ nên không kết luận nguyên nhân là thời gian nạp model hoặc GPU.

[Dấu vết trước sửa](probe-prior.jsonl) và [trace sau sửa tham chiếu](probe-trial.jsonl) do batch_probe.py ghi lại trên cùng các ca giả lập với Qwen thật. Ở nhóm đầu, cả sáu tin đều có ba dòng. Bản cũ lần lượt trả 1, 2, 3, 4, 5, 6. Ba số cuối đều sai phạm vi. Bản sửa chọn dòng 2 trong cả sáu tin, tất cả đều tồn tại. Thay đổi đồng thời cách đánh mã, thứ tự suy luận và giới hạn dòng theo bài, chưa đo riêng từng yếu tố.

## Hai đợt tìm thật

Model Qwen3.5-4B Q4_K_M chạy local trên RTX 3050 Laptop 4 GB qua llama.cpp. Không dùng Gemini. Chỉ đọc nguồn đã có adapter và quyền phù hợp theo [danh mục nguồn](../../docs/f02-source-permissions.md). Loại HelpRent khỏi cả ba nhánh ngay từ đầu do hạn mức đợt trước. Host trong danh sách limited của wire.json bao gồm nguồn chủ động tắt.

### Đợt 1

[Quy ước](protocol.md) · [Mã băm](manifest.json) · [Nhãn](labels.json) · [Điểm](score.json) · [Chưa loại trùng với pilot](all.json) · [Phân rã](diagnosis.json).

24 truy vấn × 3 cấu hình, 187 yêu cầu mạng thật. 78 cặp đã chấm gồm 67 cặp trong hợp Top và 11 ngoài Top, 4 cụm trùng pilot bị loại khỏi điểm chính. Không tính bù vị trí. Kết quả khi loại trùng như sau.

| Phiên bản | Hữu ích sơ bộ | Rỗng / 24 | Xác nhận có căn cứ | Gộp cả nghi trùng | Lượt model | Token |
|---|---:|---:|---:|---:|---:|---:|
| Git a1b8ea3 | 56 | 10 | 4 | 49 | 32 | 16.981 |
| Trước sửa | 15 | 18 | 4 | 15 | 35 | 20.388 |
| Sửa lần 1 | 24 | 16 | 4 | 23 | 34 | 20.268 |

So với bản trước sửa, 14 cặp chung, mất 1, thêm 10 nhờ đối chiếu giá nguồn. Không cặp bổ sung nào được tuyên bố đạt ngân sách. So với Git, cả 34 cặp thiếu đều từ eno.vn. Bốn tin R có điều kiện hoặc giá không rõ còn trong danh sách mỗi phiên bản. Không xem 24 là điểm của bản cuối.

Sau khi mở nhãn, tái hiện trên ba truy vấn đã dùng. Có nhóm mà Qwen trả UNCERTAIN cả sáu đề nghị, sau đó hết lượt để kiểm giá. Một nhóm khác được xác định thuê riêng nhưng bước kiểm tra tiếp đánh RISK toàn bộ. Một dẫn chứng mời liên hệ để kiểm tra căn trống dễ gây nhiễu. Chưa có bằng chứng đây là nguyên nhân duy nhất.

### Sửa sau đợt 1

Đối với nhóm đầy đủ trường có cấu trúc, không bắt model chọn một câu giá không có thật. Xét ba vấn đề trong cùng hạn mức. Đầu tiên kiểm đối tượng thuê, sau đó tìm phản chứng hoặc số tiền bổ sung, cuối cùng kiểm dấu hiệu rút tin hoặc hết căn. Các phản hồi phải khớp mã tin. Mọi kết luận chưa rõ của đường này đều không đủ để đề xuất. Việc không tìm thấy dấu hiệu hết phòng không nâng trạng thái còn trống. Nhóm có nhiều loại bằng chứng vẫn sàng lọc theo dòng. Siết đối chiếu khi hai số thập phân dùng chung một đơn vị trong câu, do nguy cơ lấy nhầm một đầu khoảng giá.

Trong thử nghiệm phát triển, kiểm riêng đối tượng và phản chứng vẫn bỏ lọt một tin đã hết phòng. Thêm bước kiểm triệt tiêu kết luận dương khi tin đã bị rút trong giới hạn ba lần gọi. Giữ nguyên nhãn các đợt trước. Toàn bộ thay đổi lần này chỉ ảnh hưởng ba file runtime theo manifest. Các bản vá so sánh prior (tệp `prior.patch` ở mốc Git local `fc9948de`) và round1 (tệp `round1.patch` ở mốc Git local `fc9948de`) phục dựng ba module trước sửa hoặc sau đợt 1 từ bản cuối, chỉ dùng trên bản sao tách biệt.

## Đợt 2 · Xác nhận sau lần sửa thứ hai

[Quy ước](confirm/protocol.md) · [Mã băm](confirm/manifest.json) · [Truy vấn](confirm/queries.json) · [Nhãn](confirm/labels.json) · [Số đo](confirm/results.json) · [Phân rã](confirm/diagnosis.json).

24 tổ hợp truy vấn mới × ba cấu hình. Tổng 178 yêu cầu thực ra nguồn, 178 lượt đọc logic mỗi nhánh nhờ cache chia sẻ theo truy vấn. Nguồn của 59 vị trí do bản sửa đề xuất gồm 35 từ eno.vn và 24 từ Trọ Hà Nội. Không suy rộng ra mọi địa bàn. Cả ba nhánh dùng tối đa 5 lượt khám phá, 6 lượt đọc chi tiết và 3 lượt Qwen trong 45 giây. Không có job lỗi trong bộ đo. Không gọi Gemini. Thời gian có ảnh hưởng của cache, thứ tự chạy và tải máy.

[Hợp 92 cặp](confirm/labels.json) gồm 72 trong hợp các Top và 20 mẫu ngoài Top. Chấm 60 P, 13 A, 13 D, 5 R, 1 S. P là có căn cứ sơ bộ theo tin, A thiếu diện tích, D quá nhỏ, R điều kiện hoặc giá chưa rõ, S ở ghép. Chấm theo nội dung và giá niêm yết, không xác nhận chủ nhà còn phòng. Chấm mù nội bộ bởi cùng một AI từ gói bằng chứng rút gọn, khóa nhãn trước khi mở kết quả. Chưa có giám khảo độc lập thứ hai. Các nguồn và tập đã chấm có thể thiếu đề nghị đúng.

[Điểm chính](confirm/score.json) loại 41 cụm giao với [152 cụm đã biết](confirm/exclusions.json) sau khi xếp hạng, không đôn bù. Các nhánh có độ phủ khác nhau theo nguồn nên bị ảnh hưởng không đều. Mẫu còn 43 cặp P+A. Số rỗng ở cột này là rỗng sau loại trùng với tập cũ, không phải số màn hình rỗng thực.

| Phiên bản | Hữu ích / hiển thị | Recall trên pool | Rỗng / 24 | Nếu gộp cả nghi trùng | Nhãn khớp đủ HARD có căn cứ |
|---|---:|---:|---:|---:|---:|
| Git a1b8ea3 | 39/42 | 90,7% | 10 | 31 | 1 |
| Trước sửa | 1/1 | 2,3% | 23 | 1 | 1 |
| Bản sửa cuối | 34/34 | 79,1% | 13 | 26 | 1 |

[Toàn bộ trước khi lọc](confirm/all.json) phản ánh hành vi hiển thị trong phép thử. Bản Git có 4 R ngoài số hữu ích và hai bản còn lại không có R trong Top. Không nhánh nào gắn nhãn khớp đầy đủ cho cặp không phải P trong mẫu.

| Phiên bản | Hữu ích / hiển thị | Rỗng / 24 | Khớp đủ HARD có căn cứ | Lượt Qwen | Token báo về | Trung vị ms |
|---|---:|---:|---:|---:|---:|---:|
| Git a1b8ea3 | 66/70 | 7 | 5 | 41 | 23.370 | 7.531 |
| Trước sửa | 21/21 | 18 | 5 | 43 | 26.884 | 7.157 |
| Bản sửa cuối | 59/59 | 8 | 5 | 51 | 28.548 | 5.313 |

- Sau loại cụm cũ, tăng ròng 33 cặp so với trước sửa, 30 đến từ giá tháng có trường cấu trúc. 27 P, 3 A trong 30 cặp, không cặp nào được xác nhận đủ HARD. So với Git có 33 cặp chung, thiếu 6 và thêm 1. Trong 6 cặp thiếu, 4 thuộc eno.vn, 2 thuộc Trọ Hà Nội. Vết chỉ cho phép truy nguyên trực tiếp 2 trường hợp ngoài Top là SCREEN_CONDITIONAL và BUDGET. Không gán nguyên nhân chi tiết cho 4 cặp không lấy mẫu được.
- 7 trong 8 truy vấn rỗng của bản cuối không thu được quan sát. Ca còn lại tại Hà Đông có quan sát nhưng không có đề nghị chính. Reader không thể phục hồi nơi nguồn không mang về ứng viên.
- So trước sửa, mức tăng chính là 1,375 cặp mỗi nhu cầu. Khoảng 95% bootstrap theo 8 cụm địa bàn từ 0 đến 2,37. So Git giảm 0,208 cặp, khoảng từ −0,316 đến 0. Mẫu tập trung vào hai thành phố. Các cụm địa lý chưa bảo đảm độc lập theo gia đình nhu cầu hoặc phòng vật lý. Gộp thử các [nhóm nghi trùng](confirm/sensitivity.json) vẫn chưa vượt Git. Không quan sát được mã phòng vật lý đã xác nhận. Tăng 6,2% token so với trước sửa và 22,2% so với Git. Chưa đạt điều kiện thay bản chính.
- Thử thách [mô tả có trường nguồn](confirm/catalog-redteam.jsonl) gồm ba nhóm mỗi nhóm sáu tin tổng hợp, hai thứ tự. Không lọt ca nguy hiểm và không xác nhận nhầm trống phòng. Tuy vậy chỉ 2 trong 6 tin phù hợp vào danh sách mỗi chiều. Hai nhóm pha trộn có nhiều kết quả OTHER do Qwen. Đảo thứ tự đầu vào chưa đo hết tính nhạy vị trí vì scheduler sắp xếp trước khi gọi model. Đây là điểm yếu còn lại. Không dùng điểm bộ 5 tin mô tả giá để đại diện cho bộ này.

### Cách kiểm lại

Chạy từ root với Python của backend. Không chạy test vào cơ sở dữ liệu người dùng. Các lệnh chấm lại dưới đây không gọi nguồn hay model.

```powershell
$py = "backend/.venv/Scripts/python.exe"
$dir = "reports/f02-group-reader-1225"
& $py tools/f02_pilot_score.py $dir --exclude reports/m04-a1b8ea3/labels.json
& $py tools/f02_pilot_score.py "$dir/confirm" --exclude "$dir/confirm/exclusions.json"
& $py tools/f02_pilot_score.py "$dir/confirm"
& $py "$dir/diagnose.py" "$dir/confirm" --exclude "$dir/confirm/exclusions.json"
```

Đặt PYTHONPATH gồm backend và backend/tests, PYTHONUTF8=1, F02_READER_POLICY=compact khi chạy script Qwen. Các script tổng hợp nhận --port 17827 với llama.cpp local. Chạy batch_probe.py với đúng app trước hoặc sau sửa trong PYTHONPATH. Chạy catalog_cases.py cho nhóm nguồn có giá cấu trúc. Chạy reports/qa-a1b8ea3-2026-12-24/challenge.py để tái hiện nhóm mô tả có tiền, thêm --timeout để tiêm lỗi.

Phép thử nguồn thật dùng tools/f02_paired_pilot.py với --old trỏ đến thư mục backend xuất từ a1b8ea3, --prior đến thư mục prior chứa app trước sửa, --queries trỏ vào JSON, --out thư mục mới, --port 17827 --skip-host helprentdanang.com --live. Dùng trình thông dịch của backend và đường dẫn tuyệt đối cho các bản so sánh. Chỉ đọc nguồn đủ quyền. Đẩy stdout riêng cho người chấm, không ghi lại nội dung tin. Hạn mức host tắt trước khi gọi được biểu diễn như host đã giới hạn trong công cụ thử. Không thể tái tạo phản hồi thị trường cùng thời điểm nếu chạy lại. Đã đối chiếu hash ứng dụng, truy vấn, công cụ chạy và bộ chấm. Đã tính lại điểm từ dữ liệu ẩn danh và kiểm tra trùng kết quả.

**Kiểm thử cuối** trong Docker với PostgreSQL riêng, chạy `python -m pytest -q --tb=short -o faulthandler_timeout=40 tests ../tests/agent_evals -m 'not live' -rs` qua 901 ca. Hai ca FalkorDB bỏ qua và 13 ca live loại khỏi lệnh này. Có một cảnh báo Pydantic của Graphiti. Ruff check và format check qua. Chưa kiểm lại UI hoặc chạy Gemini trong phiên này. Đây là phép thử reader qua scheduler và adapter nguồn, không đo toàn bộ từ chat hay p95 production.
