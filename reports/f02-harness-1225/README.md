# F02 · Phục hồi lượt đọc nhóm · 25/12/2026

**Giữ bản Git làm mặc định.** Phục hồi sau lỗi tốt hơn trong phép thử có kiểm soát. Holdout tự nhiên không có lần kích hoạt nào và chưa chứng minh cải thiện so với bản chính.

## Lỗi đã tái hiện

[Bản trước sửa](before.jsonl) chỉ giữ 2/6 tin hợp lệ theo cả hai chiều nạp. Hai nhóm mất tin không hoàn toàn là OTHER. Qwen còn trả SHARED và UNAVAILABLE, nhưng không có DWELLING nào trong hai nhóm này. Harness cũ trả toàn bộ mã đã xét là đã xử lý, dừng sau một lần gọi kể cả khi model không trả lời. Ở nhóm có giá trong mô tả, khi local_screen thất bại, đường đọc sâu từng tin lại tiêu hết hai lượt còn lại vào một ứng viên. Thất bại xảy ra ở hai chỗ khác nhau.

Khi thử trên cùng bộ mô tả, việc gộp đánh giá đối tượng thuê và ý nghĩa giá vào một nhãn vẫn gây nhầm lẫn giữa thiếu giá và có mâu thuẫn. Tiêu đề chung có thể gây nhiễu. Một bản thử ban đầu để lọt một giường khi mất lượt sàng lọc. Việc yêu cầu đánh giá lại riêng các tin vừa được phán định tích cực cũng làm thay đổi ngữ cảnh của lượt đọc thứ hai. Các phép thử phát triển này giúp chọn thiết kế, chưa đo riêng từng biến.

## Cơ chế

- [Hàng chờ](../../backend/app/research_queue.py) giữ phủ quyết rõ ràng từ các trường của nguồn và từ lần đọc đầu. Ở luồng giá cấu trúc, giữ lại nhóm chưa biết để rà cùng các căn có tín hiệu tích cực. Với mô tả có giá, chỉ đi đường phục hồi khi mất phản hồi hoặc toàn bộ kết quả đều bất định. Khi còn tín hiệu có thể dùng, giữ đường đọc sâu cũ.
- Rà giá và điều kiện trên cả tiêu đề lẫn mô tả. Nếu có giá trong văn bản, bắt buộc có một biểu thức giá duy nhất khớp thẻ và phán đoán thuê trọn với giá cố định. Nếu chỉ có giá cấu trúc, phải qua điều kiện của adapter và không tìm thấy số tiền khác hay phản chứng.
- Đọc độc lập phần mô tả để đánh giá loại đối tượng thuê và dấu hiệu đã có khách. Khi khôi phục giá trong văn bản, lượt cuối đọc lại toàn bộ tập có căn cứ giá theo thứ tự đảo, giữ nguyên ID và không biết các phán đoán giá trước đó. Chỉ giao của hai kết quả mới được hiển thị. Lượt đọc này không cấp bằng chứng còn trống. Vẫn cần xác minh ngân sách.
- [Adapter local](../../backend/app/research_local.py) và [sổ lượt gọi](../../backend/app/research_intelligence.py) dùng cùng giới hạn, cùng cơ chế giữ chỗ và lưu nhãn đóng theo nội dung. Không thêm quy tắc từ khóa, địa danh hoặc mức giá theo ca. [Test hồi quy](../../backend/tests/test_batch_recovery.py) gồm cả khai báo thiếu khóa, hết ngân sách, mất phản hồi giữa đường, đọc lại sau khởi động và đổi nội dung.
- Nhánh thử chỉ áp dụng cho compact. Giới hạn ba lượt tính luôn lượt lỗi, HTTP 6 giây, không có lượt bù riêng. Mất bước kiểm giá hoặc kiểm cuối vẫn phải giữ tin ở diện chưa xác minh. Không xử lý tự động mọi nhãn sai mà model trả về dứt khoát.

## Red team trên Qwen local

[Chạy lại nhóm mô tả](catalog.jsonl), [giả lập mất phản hồi đầu](timeout.jsonl), [nhóm bổ sung](extra.jsonl). Các ca này dùng tin tổng hợp và scheduler thật. Mất phản hồi được tiêm ngay ở biên gọi lần đầu, không tiêu hao sáu giây thực. Hai lượt còn lại gọi Qwen thật. Không diễn giải phép thử này thành tỷ lệ timeout thực tế.

| Phép thử | Số tin hợp lệ giữ lại | Lọt tin sai |
|---|---:|---:|
| 3 nhóm giá cấu trúc trước sửa | 2/6 mỗi chiều | 0 |
| 3 nhóm giá cấu trúc sau sửa | 6/6 mỗi chiều | 0 |
| Mất lần đầu, giá cấu trúc | 6/6 | 0 |
| Mất lần đầu, giá trong mô tả | 5/5 | 0 |
| 12 tin bổ sung, Qwen toàn bộ | 3/4 | 0 |
| 12 tin bổ sung, mất lượt đầu | 3/4 | 0 |

Cả hai lượt bổ sung bỏ sót cùng một tin thuê trọn phòng trả hằng tháng. Khi đọc bình thường model kết luận SHARE, còn khi phục hồi bước kiểm tra giá trả REJECT. Từ chối dứt khoát khác với không có câu trả lời. Không dùng ngoại lệ để sửa điểm. Chiều nạp liệu đảo có thể bị scheduler sắp lại. Không coi hai chiều là hai tập độc lập. Bộ bổ sung đã được dùng trong quá trình phát triển sau khi phát hiện lỗi nên chỉ là hồi quy.

## Holdout thị trường

[Quy ước](protocol.md) · [Mã băm ba phiên bản](holdout/manifest.json) · [24 yêu cầu](holdout/queries.json) · [Nhãn](holdout/labels.json) · [Kết quả thô đã ẩn danh](holdout/results.json) · [So sánh các lượt đọc](holdout/diagnosis.json).

72 lượt tìm, 183 yêu cầu mạng thực. Mỗi nhánh có 184 lượt đọc logic, dùng chung cache trong từng truy vấn. Một host tắt trước khi chạy vì hạn mức, ghi trong [thống kê](holdout/wire.json). Xoay thứ tự ba nhánh. Qwen3.5-4B Q4_K_M trên máy local, không gọi Gemini. 5 khám phá, 6 đọc chi tiết, 3 model calls, hạn 45 giây mỗi nhánh của mỗi truy vấn. Dùng cả Trọ Hà Nội lẫn eno.vn, trong đó bản cuối có lần lượt 31 và 24 vị trí. Độ phủ địa bàn hạn chế, 8 truy vấn không có lượt đọc chi tiết ở bản thử.

Chấm mù nội bộ từ gói bằng chứng của nguồn, người chấm là cùng một AI và không có giám khảo thứ hai. Xem nội dung rút gọn và đọc thêm các đoạn có chi tiết cần kiểm tra. Không biết thứ hạng hay nhánh khi gắn nhãn. Có 80 cặp, 62 trong hợp các Top và 18 ngoài. P 38, A 24, D 9, R 6, S 2 và L 1. Bảng giá quy đổi có thể chỉ là ước tính. Chỉ số P+A đo mức hữu ích sơ bộ, chưa có bằng chứng về số phòng vật lý duy nhất. Đã khóa nhãn trước khi mở kết quả, SHA-256 c506b1831e3041781a2c2e2654fc5f92834461d9afb478f196ce3aabf7c00119.

[Chỉ số chính](holdout/score.json) sau khi bỏ 57 cụm trùng với [203 cụm từng gặp](exclusions.json), không đôn bù. Còn 23 cụm, trong đó 19 cặp có ích. Tập mới nhỏ dù cả 24 tổ hợp đều mới.

| Nhánh | Hữu ích / hiển thị | Recall trên tập chấm | Nếu gộp cả nghi trùng | Khẳng định có căn cứ |
|---|---:|---:|---:|---:|
| Git a1b8ea3 | 16/16 | 84,2% | 15 | 1 |
| Compact trước sửa | 14/14 | 73,7% | 13 | 1 |
| Compact sau sửa | 14/14 | 73,7% | 13 | 1 |

[Trước khi loại trùng với tập cũ](holdout/all.json) phản ánh các mục người dùng sẽ thấy trong thử nghiệm. Thời gian chịu ảnh hưởng của cache, tải máy và độ phủ nguồn.

| Nhánh | Hữu ích / hiển thị | Rỗng | Xác nhận có căn cứ | Lượt Qwen | Token báo về | Trung vị ms |
|---|---:|---:|---:|---:|---:|---:|
| Git a1b8ea3 | 52/56 | 11 | 5 | 36 | 19.739 | 6.859 |
| Trước sửa | 54/55 | 10 | 5 | 44 | 23.909 | 5.890 |
| Sau sửa | 54/55 | 10 | 5 | 44 | 23.909 | 5.891 |

- Cả hai bản compact có đúng cùng thứ tự Top và cùng các kết luận đạt. Mỗi bản có một tin chưa rõ địa bàn, một phản hồi local_statement thiếu nội dung ở truy vấn 16, không có lỗi toàn job. Git có 4 vị trí giá hoặc điều kiện chưa rõ. Không có tin nhãn S, D, G, X, C trong Top và không thấy khẳng định sai trong mẫu này.
- Không phát sinh lượt local_recovery ở phép thử tự nhiên. Mức chênh tuyệt đối so với Git trên mẫu chính là −2 cặp. Hai cặp thiếu đến từ eno.vn ở truy vấn 3 và 9, vết ở bản sửa là BUDGET sau nhóm đọc hỗn hợp. Không suy ra cả hai tin đều đạt HARD. Khoảng 95% theo 8 cụm địa bàn cho chênh lệch trung bình mỗi yêu cầu từ −0,1875 đến 0. Chưa chứng minh hơn Git. [Độ nhạy](holdout/sensitivity.json) gộp thử 5 cặp có dấu hiệu cùng địa chỉ hoặc cùng tin, chưa xác nhận là trùng căn.

## Thử lỗi có kiểm soát trên tin thật

Vì holdout tự nhiên không chạm đường phục hồi, chạy riêng [8 truy vấn](stress.json) sau khi khóa nhãn. Lấy số lượng bằng nhau theo loại lượt đọc đầu của bản trước trong thứ tự truy vấn, 4 local_screen và 4 local_tenure. Dùng 78 yêu cầu mạng mới qua cùng bộ nhớ đệm, luân phiên thứ tự. Tiêm ReadTimeout vào lượt model đầu, ghi nhận như một lần gọi. Những lượt sau chạy Qwen local thật. Chỉ ghép với nhãn bằng mã băm có cả phiên bản nội dung, không có mục cần chấm thêm trong các Top. Đây là thử nghiệm chịu lỗi, không phải một holdout độc lập nữa hay kết quả đo độ trễ khi mạng chậm.

| Nhánh | Cặp hữu ích / hiển thị | Sau khi loại cụm cũ | Rỗng / 8 | Khẳng định có căn cứ | Lượt đã dùng / trần |
|---|---:|---:|---:|---:|---:|
| Trước sửa | 3/3 | 0 | 5 | 2 | 15/24 |
| Sau sửa | 22/23 | 3 | 2 | 0 | 24/24 |

Lợi ích đến từ việc dùng hết các lượt trước đây bỏ trống để kiểm theo nhóm. Chi phí thực tăng trong điều kiện lỗi mặc dù trần giữ nguyên. Mất hai xác nhận do không còn lượt đọc sâu. Tất cả đề xuất phục hồi chỉ là ứng viên, có 16 P, 6 A và 1 L chưa rõ quận. Hai truy vấn 5 và 7 vẫn trống dù có nguồn. Kết quả không chứng minh mọi lỗi timeout đã được giải quyết.

Ở [lượt không tiêm lỗi](normal.jsonl) trên 5 nhóm tổng hợp giữ 11/11 hợp lệ, 2 được xác nhận theo tin. Khi buộc lượt đầu trả [toàn OTHER hoặc UNCERTAIN](abstain.jsonl) giữ 11/11, không xác nhận đủ, không lọt ca sai. Các nhãn lỗi này do script cấp có chủ đích. Chưa đo trường hợp server vẫn chiếm GPU sau khi client mất phản hồi.

## Kiểm chứng và giới hạn vận hành

Đợt đầu chạy nhầm image cũ homematch-api thiếu num2words, đã dừng ở mã thoát 137 sau khi thấy lỗi. Đợt chạy lại dùng hm-m04-backend:trial có num2words 0.5.14 theo uv.lock với source hiện tại gắn chỉ đọc. Dùng PostgreSQL 17 riêng và container cô lập mạng. Chạy python -m pytest -q --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m 'not live' -rs trong thư mục backend. Kết quả 911 qua, 2 FalkorDB bỏ qua, 13 live loại, 1 cảnh báo Pydantic của Graphiti. Ruff check và format check qua. Không chạy lại E2E giao diện hoặc P01 live.

Từ thư mục gốc, kiểm điểm offline bằng các lệnh dưới đây.

```powershell
$py = "backend/.venv/Scripts/python.exe"
$d = "reports/f02-harness-1225"
& $py tools/f02_pilot_score.py "$d/holdout" --exclude "$d/exclusions.json"
& $py tools/f02_pilot_score.py "$d/holdout"
& $py reports/f02-group-reader-1225/diagnose.py "$d/holdout" --exclude "$d/exclusions.json"
```

Chạy red team với PYTHONUTF8=1, PYTHONPATH gồm backend, backend/tests và tools, F02_READER_POLICY=compact, llama.cpp local cổng 17827. [challenge.py](challenge.py) nhận --mode live, timeout hoặc abstain và --port 17827. [extra.py](extra.py) chạy nhóm bổ sung. [catalog_cases.py](../f02-group-reader-1225/catalog_cases.py) nhận --port 17827. Dữ liệu mỗi đợt có thể dao động theo thời gian model phản hồi.

Lệnh đo thị trường dùng tools/f02_paired_pilot.py --old <backend xuất từ a1b8ea3> --prior <thư mục before26> --queries reports/f02-harness-1225/queries.json --out <thư mục mới> --port 17827 --skip-host helprentdanang.com --live. Thư mục trước sửa chứa app được sao chép từ đầu phiên. Bản vá ngược (tệp `prior.patch` ở mốc Git local `fc9948de`) phục dựng ba module cũ từ bản cuối trên bản sao tách biệt. Đã kiểm tra hash trùng với nhánh trial ở lần xác nhận trước. [stress.py](stress.py) dùng --prior, --port, --skip-host, --live với cùng giá trị và nhãn đã có. Truy vấn thị trường có thể đổi kết quả theo thời gian. Không lưu nguyên văn tin để phát lại.
