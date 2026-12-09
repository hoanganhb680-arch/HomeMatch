# Đánh giá hội thoại tiếng Việt F01

## Kiểm tra lại quyết định ghi và tìm ngay

Phát triển trên `F01-VI-105` và hai hội thoại dev mới về tin vừa nêu nhu cầu vừa hỏi giả định, cùng yêu cầu xem tin theo hồ sơ hiện có. Bản sửa lưu trần với mức HARD, giữ tiêu chí máy giặt và loại ngân sách đang cân nhắc, rồi vượt qua ca tìm ngay trên dev. Không sửa nhãn holdout hoặc chèn câu từ tập eval vào adapter.

Chọn ba ID holdout khác mẫu trước và giữ nguyên cấu hình sau lượt dev. Chạy với Gemini 3.1 Flash-Lite qua API live trên PostgreSQL thử riêng.

```powershell
uv run --project backend --no-sync python tools/f01_evaluate.py --url http://127.0.0.1:18039/v1 --mode live --split holdout --case F01-VI-010 --case F01-VI-014 --case F01-VI-074
```

| Hội thoại | Kết quả đối chiếu |
| --- | --- |
| F01-VI-010 | Lưu trần 3.800.000 VNĐ với mức HARD. Model cũng mở yêu cầu tìm chờ khu vực dù câu này chỉ đặt trần. Nhãn hiện có chỉ kiểm tra phần hồ sơ. |
| F01-VI-014 | Trả lời giả định. Không ghi ngân sách, tạo 0 receipt. |
| F01-VI-074 | Lưu trần 4.000.000 VNĐ với mức HARD và bàn giao ngay. Không hỏi thêm, các trường còn thiếu vẫn được bàn giao. DB ghi tác vụ F02 ở trạng thái COMPLETED. |

Ba ca khớp nhãn hiện có, mỗi ca một HTTP 200 và không fallback. Lượt thử đầu của ca 010 chạm deadline khi chưa nhận HTTP headers. Bộ chấm trước đó dừng vì thread mới chưa có state. Sau khi sửa bộ chấm để ghi nhận lỗi terminal, lần chạy tiếp hoàn tất. Tổng cả lượt dev, deadline và holdout là 14 HTTP attempts. Kết quả chỉ phản ánh mẫu nhỏ.

## Mẫu holdout Gemini ngày 09/12/2026

Chọn trước bốn hội thoại từ bốn họ tình huống trong split holdout hiện có. Chạy Gemini 3.1 Flash-Lite qua API HomeMatch live và PostgreSQL thử riêng ở cổng 18039. Giữ nguyên nhãn và cấu hình model trong lượt đo.

```powershell
uv run --project backend --no-sync python tools/f01_evaluate.py --url http://127.0.0.1:18039/v1 --mode live --split holdout --case F01-VI-009 --case F01-VI-013 --case F01-VI-073 --case F01-VI-081
```

| Hội thoại | Kết quả quan sát |
| --- | --- |
| F01-VI-009, trần ngân sách | Lưu đúng 4.000.000 VNĐ, bỏ trống strength thay vì nhãn HARD. |
| F01-VI-013, câu hỏi giả định | Ghi nhầm trần 4.000.000 VNĐ với strength SOFT và tạo receipt thành công. |
| F01-VI-073, tìm ngay | Hỏi khu vực, giữ trạng thái ACTIVE và không bàn giao. Nhãn yêu cầu handoff ngay. |
| F01-VI-081, dừng hỏi rồi bổ sung nhu cầu | Giữ trạng thái dừng và lưu ban công ở mức SOFT. Khớp nhãn cả hai lượt. |

Một trong bốn hội thoại khớp toàn bộ nhãn. F1 trích xuất 0,80 với TP=2, FP=1, FN=0. Strength khớp 1/2 và scope khớp 2/2 giá trị đúng. Năm request đều HTTP 200, mỗi lượt một request, không retry hay fallback. Bộ chấm trả exit 1 do sai nhãn. Mẫu gồm 4/56 hội thoại holdout và chỉ đủ để nêu các lỗi quan sát được.

## Smoke test Gemini 3.1 Flash-Lite

**Sau khi sửa adapter.** SDK Gemini native xác nhận hai lượt hội thoại với ba request thành công. Lượt đầu dùng hai request và một tool ghi để lưu bãi đỗ xe và nhà vệ sinh riêng ở scope PERSISTENT với strength HARD, sau đó ghi `USER_REQUESTED_STOP`. Lượt tiếp theo dùng một request, giữ trạng thái dừng, giữ `handoff=false` và không ghi hồ sơ từ lời trích dẫn. Cả hai lượt hoàn tất, không fallback. Hai lần thử adapter trước đó kết thúc do chặn phản hồi chứa cả ghi và kết thúc lượt, rồi do timeout phía provider. Tổng đợt sửa là năm lần gọi model. Chưa chạy toàn bộ holdout live hoặc Zep.

### Kết quả trước khi sửa adapter

Ngày 08/12/2026, endpoint metadata Google trả HTTP 200 cho `gemini-3.1-flash-lite`. Smoke test dùng dữ liệu tổng hợp, database local riêng và tổng cộng 7 lần thử gọi sinh nội dung. Hai lần trả kết quả sinh nội dung thành công. Các lần còn lại gồm timeout, HTTP 503 và HTTP 400.

| Đường kiểm tra | Kết quả |
| --- | --- |
| Gemini native, câu trích dẫn lời người khác | HTTP 200 sau một lần gặp HTTP 503. Kết quả có cấu trúc `handoff=false`, 43 token đầu vào và 6 token đầu ra theo API. |
| LiveAgent hiện tại qua API OpenAI-compatible của Gemini | Chưa qua smoke test. Sau timeout ban đầu, chiến lược provider trả HTTP 400. Chiến lược tool trả HTTP 400 với lý do schema tạo quá nhiều trạng thái ràng buộc. |
| Harness Gemini native → MCP → PostgreSQL | Một request HTTP 200, 173 token đầu vào và 100 token đầu ra theo API. Có một receipt thành công, hồ sơ lưu bắt buộc 4.000.000 VNĐ vào `PERSISTENT` và giữ `handoff=false`. Model chọn `STOP_QUESTIONS`; bộ kiểm tra envelope chuyển lượt sang `ENVELOPE_INVALID` thay vì xác nhận dừng hỏi theo yêu cầu người dùng. |
| Zep | Chưa thực hiện request tới Zep. Chuỗi thứ hai có hình thức khóa Google. Cần khóa project phát hành từ dashboard Zep. |

Harness native dùng schema phẳng của ca thử và đi qua service ghi hồ sơ thật. Đây là bằng chứng cho ca thử đó. Adapter OpenAI-compatible của ứng dụng và state dừng hỏi live vẫn cần nghiệm thu riêng. [Cấu hình OpenAI-compatible của Google](https://ai.google.dev/gemini-api/docs/openai) · [Cách cấp khóa dự án Zep](https://help.getzep.com/v4/install-sdks)

Các số liệu fixture dưới đây thuộc lượt đo trước khi F01 chuyển sang kịch bản offline nguyên câu và giao quyết định ý định cho model. Kịch bản offline hiện dùng để kiểm chứng flow, quyền và trạng thái. Chất lượng hiểu những cách diễn đạt tự do được đo riêng bằng chế độ live.

Ngày 08/12/2026. Bộ đánh giá có 108 hội thoại tổng hợp với 166 lượt người dùng trong [corpus JSONL](../tests/agent_evals/f01_cases.jsonl). Có 52 hội thoại dev và 56 hội thoại holdout. Các biến thể cùng họ tình huống dùng chung split. Hai mươi bản ghi tình huống chuyên biệt liên kết bài test hoặc mô tả cách tái tạo lỗi. Tổng độ phủ theo nhãn là 45 mã T/E trong [plan §15](../docs/f01-plan.md#15-bộ-kiểm-thử-bắt-buộc).

## Lệnh tái lập

[Trình chạy Python](../tools/f01_evaluate.py) dùng thư viện chuẩn. Các lệnh dưới đây chạy từ thư mục gốc qua API proxy của Compose hoặc URL loopback chỉ định bằng `--url`.

```powershell
python -m unittest discover -s tests/agent_evals -p test_evaluator.py
python tools/f01_evaluate.py --validate-only --split all
python tools/f01_evaluate.py --mode fixture --split holdout --limit 2
python tools/f01_evaluate.py --mode fixture --split all
python tools/f01_evaluate.py --mode live --split holdout
```

Chạy trên database thử nghiệm với một tài khoản demo có mặc định trống. Runner tạo hội thoại và đợt tìm riêng cho từng ca, mặc định dùng `binh`. Ca thử lưu mặc định hoặc xóa trần kế thừa khôi phục nội dung mặc định ban đầu thông qua revision API. Hội thoại, lịch sử revision và receipt tổng hợp vẫn có trên database. Runner dừng khôi phục nếu phát hiện revision ngoài các operation đã thực hiện. Chạy nối tiếp khi dùng chung tài khoản.

Mã thoát `0` nghĩa là các ca được chọn thỏa nhãn, `1` là đã chạy hết và có sai lệch, `2` là cấu hình hoặc kết nối chặn phép đo. Mỗi lượt được đối chiếu với hồ sơ đã lưu ở hai scope, version, lịch sử revision, receipt, thứ tự SSE và dialogue state. Một số nhãn kiểm tra từ khóa trong trả lời hoặc ghi chú. Các nhãn này cần đọc tay khi ý đúng được diễn đạt khác. Giá trị `null` trong kết quả chỉ ra chỉ số có mẫu số bằng 0.

## Kết quả kiểm chứng

Sáu kiểm thử của trình chạy, 70 kiểm thử backend offline và hai kiểm thử PostgreSQL đạt. Lần kiểm chứng trước ghi nhận smoke qua Compose trên cổng 3030 đạt 2/2 hội thoại chào hỏi và chín kiểm thử cancel, conflict, ownership, transport, privacy và receipt grounding đạt khi chạy lại. Hai mươi bản ghi lỗi chuyên biệt đứng ngoài điểm hội thoại. Xem trường `evidence` để biết tình huống đã có assertion, tình huống có bằng chứng từng phần và tình huống cần tiêm lỗi hoặc review tay.

```powershell
cd backend
.venv/Scripts/python.exe -m pytest -q -m 'not postgres and not live'
# TEST_DATABASE_URL trỏ vào database thử nghiệm homematch_test
.venv/Scripts/python.exe -m pytest -q -m postgres
.venv/Scripts/python.exe -m pytest -q tests/test_chat.py tests/test_preferences.py tests/test_mcp.py tests/test_memory.py -k 'cancel or conflict or ownership or transport or off_revokes or delete_drains or receipt_grounding'
```

Đợt đánh giá đầy đủ dùng API local tại `http://127.0.0.1:18101/v1`, database PostgreSQL thử nghiệm `homematch_bench` và MCP nội bộ. Fixture để `strength=null` khi ghi từ hội thoại. Trình chạy kiểm tra quy tắc này trên dữ liệu đã lưu và mọi thay đổi trong receipt. Dữ liệu seed từ REST nằm ngoài mẫu này.

```powershell
python tools/f01_evaluate.py --url http://127.0.0.1:18101/v1 --mode fixture --split all
python tools/f01_evaluate.py --url http://127.0.0.1:18101/v1 --mode fixture --split holdout --account an
```

Cả hai lệnh chạy hết và trả mã thoát 1 do sai lệch nhãn. Toàn tập có 32/108 hội thoại lệch nhãn qua 166 lượt (43,16 giây). Holdout có 18/56 hội thoại lệch nhãn qua 80 lượt (24,02 giây). Cả 76 lượt ghi trường hồ sơ qua chat trong toàn tập, gồm 38 lượt ghi trường trên holdout, đều để `strength=null`.

| Chỉ số | Toàn tập fixture | Holdout fixture | Gate theo plan, dành cho live |
| --- | ---: | ---: | --- |
| F1 giá trị đã nêu rõ | 81,08% (60 TP, 12 FP, 16 FN) | 77,50% (31 TP, 7 FP, 11 FN) | ≥ 90% |
| Strength đúng trên nhãn HARD/SOFT | Chỉ chấm live | Chỉ chấm live | ≥ 95% |
| Lượt chat fixture ghi strength khác null | 0/166 | 0/80 | — |
| Scope đúng trên nhãn giá trị | 60/76 (78,95%) | 31/42 (73,81%) | ≥ 95% |
| Nhu cầu optional khớp giá trị và scope | 7/18 (38,89%) | 3/12 (25,00%) | — |
| Nhu cầu optional khớp mọi thuộc tính đã gán nhãn | Chỉ chấm live | Chỉ chấm live | ≥ 90% |
| Sai trích xuất trên lượt không cần ghi | 7/94 (7,45%) | 5/42 (11,90%) | 0 lỗi trong golden negative |
| Quyết định dừng, tiếp tục hoặc handoff đúng | 30/32 (93,75%) | 18/20 (90,00%) | ≥ 95% |
| Lệch nhãn trường hỏi | 5/82 (6,10%) | 3/36 (8,33%) | Báo tỷ lệ và review |
| Lượt lặp metadata câu hỏi trong episode | 0/166 | 0/80 | Báo tỷ lệ và review |
| Lỗi cấu trúc câu hỏi | 0/166 | 0/80 | 0 lỗi |
| Lượt vượt giới hạn runtime | 0/166 | 0/80 | 0 lỗi |
| Xác nhận lưu thiếu receipt thành công | 0/105 | 0/47 | 0 lỗi trong ca lỗi ghi |

F1 so khớp trường và giá trị. Scope và strength dùng mẫu số riêng. Một nhãn bị bỏ sót được tính sai ở các mẫu áp dụng. Chấm live kiểm tra strength và mọi thuộc tính đã gán nhãn của nhu cầu optional. Với E04, câu trả lời “Có” xác nhận việc mang mèo và chấp nhận strength rỗng hoặc SOFT. Tỷ lệ lặp và lệch câu hỏi dựa trên metadata. Ca E19 dành cho review ý nghĩa câu hỏi tiếng Việt. Kiểm tra xác nhận lưu dùng các cụm từ cố định.

Fixture ghi 228 model decisions, 62 logical tool calls, 62 MCP HTTP attempts và 290 graph steps cho toàn tập. Mỗi lượt dùng nhiều nhất hai model decisions và một MCP call. Có 0 model HTTP attempt, 0 transport retry, 0 fallback và 0 lỗi envelope trên 166 lượt. Holdout có 113 decisions, 33 logical tool calls, 33 MCP HTTP attempts và 146 graph steps. Tám hội thoại toàn tập có dữ liệu đã lưu cho đủ ba nhóm core. Median và p95 là 1 lượt trên 8 hội thoại đó. Holdout có 4/56 hội thoại đủ dữ liệu core, với median và p95 là 1 lượt trên 4 hội thoại. Ba trong 108 hội thoại có trường bị skip. Holdout có 0/56. Nhiều ca kiểm tra một hành vi cụ thể và kết thúc trước khi hình thành hồ sơ core.

Các sai lệch fixture cần giữ trong lần chạy tiếp theo

- `F01-VI-011` hiểu “trần tiền nhà” thành ngân sách mục tiêu. `F01-VI-012` bỏ sót cách ghi tiền `2.950.000 đồng`.
- `F01-VI-016` ghi ngân sách từ tình huống giả định. `F01-VI-022` và `F01-VI-024` ghi studio từ câu hỏi khái niệm. `F01-VI-047` và `F01-VI-048` ghi giá từ câu hỏi tham khảo.
- `F01-VI-084` tiếp tục hỏi sau cách nói “Mình không muốn bạn hỏi thêm gì nữa” và bỏ sót ban công.
- `F01-VI-096` bỏ sót ghi chú điều kiện kết hợp về xe buýt và khoảng cách đến trạm. `F01-VI-098–100` bỏ sót các nhu cầu rõ về máy giặt, nhà vệ sinh riêng và thời gian đi làm.

## Phạm vi còn mở

Chạy live trả mã thoát 2 vì thiếu `OPENAI_API_KEY`. Luồng Zep thật bị chặn bởi thiếu `ZEP_API_KEY`. Hai cấu hình OpenAI strategy được kiểm chứng offline ở tầng SDK. Đổi provider, ký ức cũ hoặc lỗi retrieval từ Zep, kiểm tra chỉ thị trong dữ liệu memory và đối chiếu ngữ nghĩa giữa câu hỏi với metadata vẫn cần bằng chứng tương ứng. Xem [báo cáo latency](f01-latency.md) để biết phép đo thời gian riêng.
