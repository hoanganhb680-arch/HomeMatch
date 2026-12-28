# Nhóm 1 · Hiểu nhu cầu và giao tìm F01–F02

26/12/2026 · Decision-7, cây làm việc từ `793f24a`. Kiểm tra trên tài khoản tổng hợp và cơ sở dữ liệu thử tách biệt. Hai bộ đối chứng đã đạt với Gemini thật. Kết quả dưới đây phân biệt từng lượt chạy với kết quả tích lũy qua nhiều lần thử.

## Nghiệm thu với khóa thử mới · 26/12/2026 (UTC+7)

- [Kết quả theo lượt](group1-live.json) ghi 4/4 lượt loại nhà và 5/5 lượt phạm vi giá, mỗi lượt một lần gửi, HTTP 200. Kiểm tra cả phiên bản, trường đã ghi, biên nhận và số tác vụ. Ca thuê phòng chuyển sang ở ghép với trần 4 triệu tạo đúng một tác vụ có snapshot khớp. Đổi ở ghép sang căn hộ rồi hoãn lưu căn hộ cho đợt này và tạo 0 tác vụ. Bộ này cô lập bước đọc tin của P02.
- Web thật trên cổng 13121 đã kiểm tra trả lời giá, hoãn, ghi riêng theo phạm vi, Graphiti qua hai cuộc trò chuyện và xem lại thứ tự lựa chọn trên 5 tin Đống Đa. Một lần trả lời giá có 2 tin phù hợp sau khi đọc 18 tin từ eno.vn, 72 từ Trọ Hà Nội và 0 từ Hausto. Số tin phụ thuộc thời điểm. Ba cách hiểu giá thuê, tổng chi và chưa xác định đã được kiểm tra riêng.
- Khởi động lại API và worker khi đang chờ trả lời giá. Gửi lại cùng mã sau khi trả lời cho đúng một biên nhận gồm trần 4 triệu và `RENT_ONLY`, một job `COMPLETED`. Ba lần thử thành công với Gemini và nguồn thật lần lượt trả 1, 2 và 2 tin Đống Đa. Lần cuối đã dùng bản sửa đối chiếu quyết định tiếp tục tìm. Mặc định 4,1 triệu không đổi.
- Từng gặp 429, 503, quá hạn và hai phản hồi bị cắt ở MAX_TOKENS trong cùng một hội thoại. Một lần khác, dữ liệu trả về không qua kiểm tra ở bước tạo phản hồi, nên kịch bản dừng trước restart. Cả ba lượt này không ghi hồ sơ. Một lần lặp web không thiết lập được trạng thái chờ giá. Những lần chạy lại được ghi riêng. Các ca đạt qua nhiều lần chạy. Không suy ra tỉ lệ ổn định hay p95. Không tăng hạn mức trong ứng dụng. Khóa thử chỉ cấp cho tiến trình kiểm thử, cấu hình thường dùng giữ nguyên.

### Phạm vi bằng chứng

- Lượt web live trên bản cuối đạt 3/4 ngay lần đầu, gồm Graphiti, hoãn tìm và mở lại các lựa chọn đã xếp hạng. Ca trả lời giá gặp `MAX_TOKENS` và không ghi dữ liệu. Chạy riêng ca này đạt 1/1, đọc 18 tin eno.vn, 96 tin Trọ Hà Nội và 0 tin Hausto, hiển thị 3 tin phù hợp. Lần chạy riêng không thay đổi kết quả 3/4 của lần đầu.
- Sau khi sửa ghi trùng phạm vi, hai bộ đối chứng qua 9/9. Sau thay đổi cuối về tiếp tục yêu cầu cũ, chạy lại cùng hai bộ, kiểm tra từng trường so với kết quả đã lưu và SHA-256 của dữ liệu chuẩn. Tệp JSON chỉ ghi lượt chạy sau cùng của mỗi bộ.
- 14 ca backend gắn nhãn live đã qua ít nhất một lần khi chạy theo nhóm qua các bản dựng, gồm ca single-write theo đối chứng chi phí hiện hành. Ba ca FalkorDB và một ca Graphiti đã qua khi chạy riêng. Không cộng các lần lặp vào số ca khác nhau. Vẫn giữ bộ chuẩn gốc để nhận diện sai khác về phạm vi chi phí.
- Các ca Playwright nguồn thật kiểm tra riêng bước đọc tin. Không cộng số link trên giao diện vào số tin đạt tiêu chí. Có lần bộ đọc báo thành công nhưng không có tin phù hợp.

Trên stack live đã có sẵn tài khoản thử, biến trỏ tới FalkorDB và mã lượt đã lưu để xem lại xếp hạng. Từ thư mục web chạy hai lệnh sau, lệnh thứ hai kiểm tra riêng ca gặp lỗi giới hạn đầu ra.

```powershell
npx --no-install playwright test --trace off --output "$env:TEMP/hmg1-pw-close-live" live-audit.spec.ts pending-search.spec.ts rental-choices.spec.ts -g "Graphiti ingestion|answers a budget question|defers the pending rental|saved ranked choices"
npx --no-install playwright test --trace off --output "$env:TEMP/hmg1-pw-close-amount" pending-search.spec.ts -g "answers a budget question"
```

## Lỗi và cách kiểm tra

| Trường hợp | Thay đổi và bằng chứng |
| --- | --- |
| Cách gọi chung bị gán `ROOM` | Tách danh từ và hành động thuê khỏi lựa chọn loại nhà có trích dẫn. Mỗi lựa chọn phải khớp mệnh đề đã chốt. Không nhận một phần của danh sách rồi tự thu hẹp kết quả. Kiểm tra tên trong danh mục, lựa chọn xếp hạng, từ đồng nghĩa, trích dẫn cũ và phương án sai. |
| Trích “chỗ ở ghép” và “ở ghép” ở hai vị trí | Một quyết định thật chọn đúng `SHARED_ROOM` nhưng bị loại vì khác độ dài trích dẫn. Chỉ căn chỉnh theo tên loại đã chọn trong trích dẫn nguyên văn. Đối chứng sai loại hoặc trích thêm địa danh khác đều bị từ chối. |
| Sửa nhu cầu rồi hoãn | Tách thời điểm tìm khỏi thay đổi hồ sơ. Nếu hai câu đã được trích đầy đủ và độc lập thì không cần gọi lại để tìm câu bị bỏ sót. Nếu trích thiếu, có câu hỏi hay có điều kiện chưa xử lý thì vẫn rà soát. |
| Thiếu điều kiện khi giao tìm | Ghi phần có căn cứ, chặn giao tìm khi điều kiện mới không xác minh được. Kiểm tra riêng dữ liệu lặp từ lịch sử. Đối chiếu quyền ghi mặc định khi cần phục hồi đề xuất. |
| Tài khoản có giá mặc định 4,1 triệu, hỏi giá thuê mới | Web tái hiện thiếu `budget.cost_scope` sau câu trả lời 4 triệu. Chỉ giữ loại chi phí có căn cứ trên câu hỏi đang chờ, cùng hai phiên bản. Khi tiếp tục đúng câu hỏi, ghi tiền và loại chi phí trong cùng biên nhận. Không đổi giá mặc định trong lúc chờ. Có đối chứng tổng chi phí, không rõ phạm vi, gián đoạn, đổi phiên bản, yêu cầu mới và sai trường. |
| Hoãn sau khi đổi loại nhà | Dùng câu đã chốt và câu hoãn trích riêng từ lượt hiện tại. Khi model viết thường chữ đầu trong bằng chứng của một trường, chỉ khôi phục theo câu gốc đã trích nguyên văn, đủ các kiểm tra hoãn và chỉ cho phạm vi hiện tại. Thay chữ trong câu hoặc thiếu bằng chứng vẫn cần rà soát. |
| Hiểu sai chờ trả lời thành hoãn | Khi chạy lại bộ chi phí, có lượt Gemini vừa chọn hoãn vừa hỏi giá. Rà soát bị chặn theo hạn mức của bài kiểm tra. Phân biệt `WAIT_FOR_CLARIFICATION` và `DEFER_UNTIL_NEW_REQUEST` ngay trong schema sinh quyết định. Giữ `POSTPONE` trong dữ liệu lưu và thử đọc lại quyết định cũ. |
| Nhớ địa điểm cũ, trả lời giá ngắn hoặc sửa nhiều phạm vi | Kiểm tra căn cứ về quan hệ vị trí và sự đồng ý lưu lâu dài riêng. Câu trả lời khớp trường giá đang chờ được xử lý trong lượt hiện tại. |
| Tạo thêm bản ghi cho đợt hiện tại từ câu đặt mặc định | Phát lại đầu ra thật có ba đề xuất. Cùng một giá trị đã có trong mặc định, đoạn trích cho đợt hiện tại chỉ xuất hiện một lần và nằm trong lời đồng ý lưu. Sau sửa còn đúng hai thay đổi gồm máy giặt cho đợt hiện tại và vệ sinh riêng cho mặc định. Đối chứng bằng thang máy có hai câu yêu cầu riêng vẫn giữ cả hai phạm vi. |
| Không tiếp tục sau restart dù đã nhận câu trả lời | Một lần lặp cho thấy yêu cầu cũ còn nguyên, giá đã ghi nhưng quyết định đầu là `REQUEST_LISTINGS_NOW` thiếu dẫn chứng và rà soát là `CONTINUE`. Chỉ cho tiếp tục yêu cầu cũ khi còn hiệu lực, đúng hai phiên bản, đúng một trường giá, bằng chứng giá nằm trong câu được rà soát. Kiểm tra cả trường hợp ngắt, đổi phiên bản, sai trích dẫn, chờ trường khác, kèm câu hỏi và hoãn. |
| Xóa bộ nhớ lần nữa | Web đối chiếu mã yêu cầu xóa và tiếp tục hỏi trạng thái nếu máy chủ còn trả kết quả cũ. Playwright kiểm tra trạng thái đang chờ, khóa công tắc và chỉ xác nhận khi đúng yêu cầu đã hoàn tất. |

## Lịch sử trước khi thử khóa mới

Khóa cấu hình cục bộ trả HTTP 429 khi sinh nội dung lúc 19:03. Các kết quả dưới đây thuộc vòng trước, các ca còn thiếu lúc đó đã được chạy lại như ghi ở trên.

- Gemini `gemini-3.1-flash-lite` dùng mức suy luận low cho lượt chính và minimal cho rà soát hẹp. 14 ca backend gắn nhãn live từng đạt khi chạy theo nhóm ở các thời điểm khác nhau, gồm 1 chi phí, 3 hội thoại, 6 ca hỗn hợp và điều kiện, 1 single-write theo hợp đồng hiện hành, 2 ca đọc và lập kế hoạch, 1 Graphiti. Các ca cô lập đầu vào P02 sử dụng hàm đọc mô phỏng. Không gộp số này thành một lượt chạy trên bản cuối.
- Giữ [bộ gốc](../../tests/agent_evals/f01_single_write.json). [Đối chứng chi phí](../../tests/agent_evals/f01_single_write_cost_scope.json) chỉ thêm `RENT_ONLY` ở hai lượt đầu nói rõ tiền thuê. Kiểm tra tự động so sánh toàn bộ hai bộ. Đã có lượt đạt 5/5 với 5 HTTP 200, mỗi lượt tối đa một lần gửi. Tiếp tục tạo một tác vụ, hoãn tạo 0, tin nhắn sửa hai phạm vi trả hai biên nhận. Bộ gốc không kỳ vọng khoản chi này.
- [B01](../../tests/agent_evals/f01_pending_housing.json) bổ sung hai hội thoại. Phòng trọ → ở ghép, trần 4 triệu, đạt cả hai lượt với Gemini thật. Kiểm tra hồ sơ hai phạm vi, lịch sử, biên nhận SSE, gửi lại cùng mã, số job và snapshot P02. Ở ghép → căn hộ rồi hoãn từng gặp 429. Lượt sau trả hai HTTP 200 nhưng sai trích dẫn ở lượt đầu và cần thêm lần rà soát ở lượt sau. [Bốn quyết định đã ghi](../../tests/agent_evals/f01_pending_housing_calls.json) chỉ gồm đối số công khai của ca tổng hợp. Kiểm thử phát lại giữ nguyên chiều đầu. Ở chiều sau, thử lại với phần trích của câu sửa được mở rộng trong bộ nhớ kiểm thử. Chiều sau được xác nhận trong lượt nghiệm thu ở đầu báo cáo.
- Web trên cổng thử 13121 có 14/19 ca live đạt lượt đầu. Phạm vi chi phí chưa rõ và ghi hai phạm vi đạt khi chạy lại. Đã có 16/19 ca đạt ít nhất một lần. Ba ca còn thiếu xác nhận gồm Graphiti xuyên hội thoại và hai ca trả lời hoặc hoãn khi hỏi giá. Ba ca FalkorDB và một ca Graphiti backend chạy riêng đạt, gồm ghi, truy hồi cách ly và xóa. Thời gian ghi một mẫu 7,187 giây, tìm 0,032 giây. Không suy ra p95.
- Nguồn và bản đồ thật đã chạy ở Hà Nội và Đà Nẵng. Hai tuyến thử dài 0,605 và 1,355 km. Kiểm tra thêm hủy tác vụ, mở lại lịch sử và thử điều kiện khác. Ca `evidence-stack.spec.ts` dùng hội thoại fixture và bộ đọc thật đã qua riêng.
- Từng gặp quá hạn khi chờ response headers, 503 và 429. Lần 429 cuối trả `GenerateRequestsPerDayPerProjectPerModel-FreeTier`, giới hạn 500 và thời gian chờ 72.631 giây. Dừng gọi Gemini ở thời điểm đó. Không tăng ngân sách hay chuyển khóa.

## Vòng trước dùng mô phỏng khi hết hạn mức

Trên API thử tạm thời, thay transport của Gemini bằng phản hồi mô phỏng, giữ nguyên PostgreSQL, MCP, A2A, worker, bộ đọc và nguồn thật. Chạy Playwright với bốn ca dừng, trả lời giá, hoãn và xem lại kết quả có thứ tự. Cả bốn qua. Trả lời giá tạo một tác vụ trả 2 tin ở Đống Đa. Các nguồn báo đọc 18 mục từ eno.vn, 72 mục từ Trọ Hà Nội và 0 mục từ Hausto. Ca xem lại giữ 5 thẻ khớp thứ tự và phiên bản của job qua reload.

Kiểm tra restart riêng qua HTTP trên cùng môi trường. Dừng và khởi động lại API cùng worker khi đang đợi `budget.max`, phiên bản mặc định 3 và hiện tại 1. Sau restart, câu hỏi vẫn có `RENT_ONLY`. Gửi “4 triệu nhé” hai lần cùng request ID cho một run, một biên nhận gồm hai trường, một job COMPLETED với 2 tin. Đây là kiểm tra phục hồi câu hỏi đang chờ. Phục hồi khi đang đọc nguồn đã được thử ở [vòng trước](live-recovery.md).

## Lệnh và điều kiện chạy lại

Lần kiểm tra fixture bị gián đoạn khi máy mất kết nối Docker. Nhật ký backend dừng ở 92% và một ca Playwright ghi thời lượng 25 phút. Đã khởi động lại Docker Desktop, kiểm tra mã SHA-256 của hai tệp ứng dụng và hai tệp kiểm thử thay đổi trong image, dựng lại môi trường kiểm thử từ container có sẵn rồi chạy từ đầu. Kết quả của lần gián đoạn không tính vào lượt sau.

Kiểm tra lại sau gián đoạn Docker, tất cả lệnh dưới đây exit 0. Backend và agent_evals đạt 1.473 ca trong 228,67 giây, 3 ca FalkorDB qua riêng, 14 ca live tách riêng, 1 cảnh báo Pydantic từ Graphiti. Typecheck qua, Playwright fixture đạt 70 ca trong 3,2 phút, 21 ca phụ thuộc điều kiện không chạy trong lượt này. Ca xóa bộ nhớ lần hai đạt trong 3,7 giây. Ruff kiểm tra và định dạng 122 tệp, uv kiểm tra 103 gói, git diff --check qua.

Vòng trước trên Docker kết thúc với exit 0 sau 266,53 giây, 1.435 ca đạt gồm backend và agent_evals, 3 ca FalkorDB bỏ qua ở lượt này đã qua riêng, 14 live tách riêng. Bản trong container khớp mã kiểm tra của bốn tệp ứng dụng trong workspace. Có cảnh báo Pydantic từ Graphiti. Ruff, định dạng 7 tệp Python, kiểm tra 103 gói và diff đều qua. Đã kiểm tra cấu trúc 111 hội thoại gồm 169 lượt, chưa chạy toàn bộ số này qua model. Web vòng trước exit 0, typecheck qua, 69 ca Playwright đạt trong 3,1 phút, 21 ca cần bật riêng. Các lần chạy riêng được phân loại ở trên.

Backend dùng PostgreSQL 17 tách biệt, DB `homematch_test`, `MODEL_MODE=fixture`, `F02_DECISION_SUPPORT=1`. Web fixture cổng 13122. Đường dẫn xuất Playwright đặt ở thư mục tạm. Sau gián đoạn Docker, khởi động lại đúng năm container cục bộ đã chạy trước đó bằng `docker container start`, không build lại hoặc chạy migration trên stack chính. Cổng 3030 trả HTTP 200 trên bản cũ. Bản sửa chỉ chạy ở môi trường thử.

```powershell
# backend
uv run --no-sync pytest -q -m "not live" --tb=short
uv run --no-sync pytest -q ../tests/agent_evals -o asyncio_default_fixture_loop_scope=function
uv run --no-sync python ../tools/f01_evaluate.py --validate-only --split all
uv run --no-sync ruff check app tests
uv run --no-sync ruff format --check app tests
uv pip check
# Trong container backend có mount tests, reports và tools
python -m pytest -p no:cacheprovider -o faulthandler_timeout=55 -q --tb=short -rs tests ../tests/agent_evals -m "not live"
# web
npm run typecheck
npx --no-install playwright test --trace off --output "$env:TEMP/hmg1-pw-recovered"
```

Để thử lại khi có hạn mức Gemini, dùng lệnh `uv run --no-sync pytest -q -s -m live --tb=short --show-capture=stdout tests/test_single_write_audit.py` với `LIVE_SINGLE_WRITE=1`, `TEST_DATABASE_URL` tách biệt, khóa từ môi trường và các biến dưới đây. Digest tính trên UTF-8 sau khi chuẩn hóa xuống dòng LF.

| F01_SINGLE_WRITE_CONTRACT | F01_CASE_REQUEST_CAP | F01_SINGLE_WRITE_GOLD_SHA256 |
| --- | --- | --- |
| original | 5 | `9fc4b8a53ca49d1e5dbe6f4e738e31f06dcc7553bb95dd5aa34998ea495bf47a` |
| cost_scope | 5 | `236931b1ba5b2ab5b098849a7dec66752572f3a514e4b09eb21769770b146bd9` |
| housing | 4 | `075c42fe1dd964ef4688258fbe962d5c6945b5b091883e03c3ea657db3c31d6c` |

Ưu tiên `housing`, sau đó `cost_scope` và web với tài khoản thử có mức mặc định. Các biến bật riêng cho nguồn, Graphiti và Playwright theo [hướng dẫn vòng trước](live-recovery.md). Khi xem lại xếp hạng, dùng một lượt đã lưu có `option_order` bằng Gemini thật trên stack thử.
