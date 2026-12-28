# HomeMatch · Kiểm thử live và khôi phục ngày 26/12/2026

Cây làm việc từ `793f24a`. Các lượt chạy dùng dữ liệu thử, không ghi vào hệ thống cổng 3030 và không liên hệ chủ tin. [Ma trận v5](../../docs/roadmap-v5/matrix.md) tách kết quả Decision-7 khỏi bằng chứng cho bản mẫu.

## Các luồng đã xác minh

- **B04 với Gemini thật.** Tin “Lần tìm này phòng phải rộng ít nhất 32 mét vuông. Nếu tăng trần lên 6 triệu thì sao? Khoan tìm phòng nhé.” từng ghi sai trần 6 triệu thành HARD. Sau sửa, luồng API trả một biên nhận, chỉ có `floor_area.min=32`, phiên bản hiện tại 1, mặc định 0, không có job. Hai lần gọi HTTP, không fallback. [Ca live và ca phát lại](../../backend/tests/test_gemini_agent.py) kiểm cả snapshot và bảng job. Lúc thử cùng lúc với một thay đổi mặc định đã thấy xung đột phiên bản, nên kiểm riêng từng tình huống.
- **Bảo toàn mặc định.** Một lượt tìm thật từng đổi trần dài hạn thành 8 triệu. Thử lại trên tài khoản có mặc định, yêu cầu giá 7,4 triệu cho đợt hiện tại, ưu tiên phòng trọ rồi căn hộ. Mặc định giữ phiên bản 4, hiện tại lên 1. Một job, 5 tin, tải lại đúng biên nhận, thứ tự và giá. Kiểm lại quyền trên các đề xuất lấy phạm vi dài hạn từ hồ sơ có sẵn, kể cả khi model trả patch ngay lượt đầu.
- **Chi phí và thời điểm tìm.** Bộ Playwright 5 ca trên cùng bản dựng đã qua cả RENT_ONLY, TOTAL_COST, chưa chỉ rõ khoản chi, trả lời số tiền và hoãn tìm. Ca trả lời lấy 2 tin. Cả ba ca Tây Hồ có kết quả rỗng sau lọc nên không dùng chúng làm bằng chứng rằng có tin đạt giá. Có kiểm tra riêng với nguồn trả tin thật. Trước sửa có lượt model tự yêu cầu chốt loại nhà, bỏ mất khoản chi hoặc đưa trích dẫn sai cho địa bàn. Giữ giá trị có căn cứ, kiểm lại trích dẫn bằng tin hiện tại. Không giao tìm nếu bước này không xác minh được phần cần sửa.
- **Nguồn, bản đồ và chi phí.** Thử đọc công khai qua reader local Qwen, mở lại chi tiết, đánh giá lại khi hồ sơ đổi, tìm ngoài Hà Nội và thử phương án khác một lần. Ca bản đồ có 3 ghim do nguồn công bố trên 5 tin. Hai tuyến trả 0,605 và 1,355 km. Khoảng cách này chỉ xác minh giao tiếp với dịch vụ định tuyến. Một số lượt thiếu tin khi cấu hình thử chưa gắn reader. Chạy lại với cấu hình reader của bản chính, không thay điều kiện lọc.
- **Bộ nhớ.** Kiểm tra Graphiti thật trên FalkorDB riêng, ghi một sự kiện tiếng Việt, truy hồi, kiểm tài khoản khác và xóa. Ca trình duyệt xác minh xóa trên graph sau khi mở hội thoại mới. Có lượt chat trước đó chạm MODEL_DEADLINE.
- **Lỗi phụ thuộc dịch vụ.** Trong các lượt khác nhau có HTTP 429, 503, ReadTimeout, MODEL_DEADLINE và model tự trả thông tin ngoài câu hỏi. Giữ nguyên giới hạn lượt gọi, thời hạn, kiểm tra bằng chứng và dữ liệu chuẩn. Kết quả từng nhóm qua ở các lần khác nhau không chứng minh toàn bộ dịch vụ luôn ổn định.

## Những lỗi đã sửa và giới hạn còn lại

[Adapter Gemini](../../backend/app/gemini_wire.py) gửi danh sách thay đổi và câu trả lời độc lập dưới dạng mảng, giữ cách đọc checkpoint cũ. Câu hỏi ghép hai nội dung khi chỉ chờ một field được dựng lại theo nhãn catalog nếu là câu hỏi mở. Câu hỏi xác nhận giá trị vẫn phải qua kiểm tra đầy đủ. Không ghi tiêu chí phẳng nếu bằng chứng duy nhất trùng với ghi chú điều kiện được giữ lại trong cùng phạm vi. Không lấy một lệnh dừng hỏi thiếu căn cứ để hủy việc hoãn tìm đã có căn cứ.

[Bước kiểm tra trước ghi](../../backend/app/chat_model.py) đối chiếu ý đã chốt khi hoãn, kể cả lúc model gán nhầm STATED cho giá giả định. Khi bàn giao hoặc chờ, nếu trích dẫn SET bị sai, yêu cầu đối chiếu độc lập từ tin mới và chỉ nhận kết quả khớp field, giá trị, thứ tự, thay đổi tương đối và phạm vi. Khi thiếu căn cứ, giữ phần độc lập xác minh được và chặn tìm. Luồng trả lời đúng field giá đang chờ không tự tách thành quyết định mới về khoản chi. Bản cuối buộc Gemini trả quyết định về khoản chi cho câu hỏi có field, kể cả UNSPECIFIED. Phạm vi chi phí đã nêu trong câu yêu cầu hỏi giá được kiểm bằng trích dẫn, không dùng câu của trợ lý, không áp thêm lên một mức tiền đã có.

Có lần model gán luôn yêu cầu máy giặt của đợt này vào phạm vi dài hạn của một điều kiện nhận chìa khóa khác. Khi có nhiều đề xuất ghi mặc định, kiểm từng mục. Nếu đã phải kiểm tra ghi chú, dùng chung lần gọi nhưng tách hai danh sách chỉ số. Phát lại quyết định sai với ca F01-REP-D trên PostgreSQL, ép đầu ra lượt đầu rồi gọi Gemini thật cho đúng một lượt đối chiếu. Trước khi chỉ rõ hai tập chỉ số, có lần model đánh giá nhầm index và giao dịch bị chặn. Sau sửa, HTTP 200, chỉ số ghi chú 1 được KEEP, chỉ số phạm vi 0 là CURRENT_SEARCH và 1 là PERSISTENT. Phiên bản hai phạm vi cùng lên 1, snapshot chuyển sang P02 khớp, không có lỗi chấm. [Các ca kiểm hợp đồng](../../backend/tests/test_search_contract.py) cũng kiểm từ chối việc tự gán khoản chi cho số tiền đã có.

**Chưa ổn định ở bài kiểm một HTTP mỗi lượt.** Bài `test_live_single_write_audit` đã qua cả 5 tin nhắn ở một bản trung gian. Trong lượt bị lỗi có HTTP 200 cả 5 lần nhưng có WAIT_FOR_CLARIFICATION kèm NONE, một phản hồi không có cấu trúc hợp lệ và một phần information_answer thừa. Khi thiếu bằng chứng hoặc lẫn ý định, hệ thống cần đối chiếu và bị giới hạn của bài kiểm chặn. Luồng hai phạm vi trong cùng bài vẫn đúng. Không nâng giới hạn, sửa gold hay tự coi thiếu bằng chứng là đồng ý. Đây là rủi ro cho lượt chạy cần chốt trong một lần gọi.

**Lượt kiểm cuối với schema khoản chi bắt buộc.** Cả 5 tin nhắn đều hoàn tất, mỗi tin một HTTP, không fallback. Luồng tiếp tục tạo đúng một job, hoãn không có job và phạm vi thiết bị đúng. Bài vẫn trả exit 1 vì hồ sơ của ca continue có thêm hai tiêu chí. Mẫu cũ chỉ cho ghi địa bàn ở lượt đầu. Câu gốc chỉ rõ tiền thuê nên RENT_ONLY có căn cứ theo quy ước mới, đồng thời Gemini gán thêm ROOM ở mức HARD từ cụm “phòng thuê”. Đây là nguy cơ loại nhầm các loại chỗ ở khác. Giữ nguyên bộ chấm để khác biệt còn hiển thị. Cần kiểm lại với các câu đối chứng phân biệt tên gọi chung và lựa chọn loại nhà cụ thể.

**Tài khoản chưa có mặc định.** Khi chỉ đề nghị lưu nhu cầu hiện tại, có lượt Gemini đưa địa bàn vào PERSISTENT ngay cả trên hồ sơ trống. Nay đối chiếu độc lập cả đề xuất đặt toàn bộ tiêu chí làm mặc định lần đầu. Trường hợp đã có một lượt đọc hồ sơ và một lượt trả lời sẽ dùng thêm đúng một lần kiểm tra phạm vi, tổng 3 quyết định trong hạn mức. Kiểm thử SDK xác nhận đủ cả 3 lần và chưa ghi trước khi có kết quả kiểm tra. Phạm vi vẫn cần model hiểu chính xác câu chữ. Với hồ sơ trống và một mục dài hạn đi kèm mục hiện tại, luồng thông thường vẫn dựa vào quyết định đầu cùng trích dẫn được backend kiểm tra. Phần sửa trích dẫn cũng áp dụng khi chỉ lưu hồ sơ, không giao tìm.

Thử lại bằng bốn tin trên tài khoản trống, mỗi tin trong hội thoại mới. Các câu mở loại hình và chưa chọn loại nhà chỉ lưu địa bàn. Hai câu yêu cầu rõ phòng trọ và căn hộ lưu ROOM và APARTMENT. PostgreSQL xác nhận 4/4 phiên bản mặc định vẫn bằng 0, phiên bản hiện tại bằng 1, không có job. Đây là đối chứng riêng, chưa giải quyết sai khác “phòng thuê” ở bài kiểm đã khóa.

### Đối chứng cách gọi chung về loại hình

Thử bổ sung mô tả enum, tách ngữ cảnh khỏi lựa chọn và chiếu nhãn tiếng Việt thay cho mã lựa chọn khi gửi sang Gemini. Cách dùng nhãn vượt qua hai câu gọi chung trong một lần chạy, nhưng mất mã chuẩn trong catalog gửi model. Phép kiểm `test_first_gemini_request_keeps_catalog_without_repeating_openai_policy` đã phát hiện việc đó. Gửi cả mã lẫn nhãn vẫn có lần model trả ROOM HARD. Có lần model gửi NONE cho yêu cầu chờ và cần đối chiếu thêm, bị giới hạn một HTTP mỗi tin của bài đánh giá chặn.

Trên thử nghiệm nhãn, câu “Mình đang tìm phòng thuê ở Cầu Giấy. Chỉ lưu nhu cầu lần này thôi.” có thêm ROOM SOFT. Bốn đối chứng còn lại giữ đúng địa bàn và lựa chọn, kể cả thứ tự ưu tiên căn hộ rồi phòng trọ. Các thử nghiệm này đã được gỡ. Không dùng bảng dò từ trong tin nhắn, không thêm ngoại lệ theo địa bàn hoặc sửa mẫu chuẩn. Cần kiểm cả giá trị, độ bắt buộc và tác động đến danh sách tin khi đánh giá tiếp.

## Dừng tiến trình khi job đang đọc

Thử trên Compose dùng một lần, PostgreSQL `homematch_test`, đăng nhập tài khoản demo. Luồng chat dùng fixture, worker đọc nguồn công khai thật. Tạo cuộc trò chuyện mới, lấy hai phiên bản từ hồ sơ và gửi yêu cầu Đống Đa với UUID mới. Khi DB ghi READING, lần thử 1 và đã dự trù 2 hành động đọc, chạy lệnh sau trên hai container thử.

```powershell
docker restart -t 0 hm-flowfixture26-api-1 hm-flowfixture26-worker-1
```

Đối chiếu PostgreSQL trước và sau qua `research_jobs`. Job chuyển qua READING lần thử 2, kết thúc COMPLETED, giải phóng lease, không đổi snapshot hoặc deadline. Có 27 hành động nguồn gồm 7 khám phá và 20 chi tiết, 3 hành động model, 5 tin. Gửi lại đúng request_id và payload trả đúng job cũ, danh sách chỉ có một bản ghi. [Kiểm thử service](../../backend/tests/test_research_recovery.py) tách tình huống kết quả muộn từ lease cũ. Không mô phỏng mất cả ổ dữ liệu.

[Kiểm thử khởi động lại v5](../../prototype/checks/restart.cjs) mở máy chủ Uvicorn tạm trên cổng tự chọn, lưu phòng bằng Chromium, dừng đột ngột, xác nhận mất kết nối và khởi động lại cùng địa chỉ. Phòng giữ đúng ID trong cùng trình duyệt, ngữ cảnh mới không thấy. Hàng đợi và khóa chống trùng của coordinator mẫu vẫn ở bộ nhớ tiến trình. Chưa chứng minh phục hồi tác vụ v5 qua restart.

### Khôi phục cả lượt hội thoại live

Trên bản dựng cuối của `hm-liveflow26`, chat bằng Gemini thật yêu cầu xem ngay tin ở Đống Đa, tiền thuê tối đa 8 triệu. Kiểm ba trường đã ghi, mã job trùng mã run, không fallback. Sau khi DB ghi 2 hành động ở lần thử 1, chạy `docker restart -t 0 hm-liveflow26-api-1 hm-liveflow26-worker-1`. Lần thử 2 hoàn tất, 28 hành động nguồn, 3 hành động model phía worker, không đổi snapshot và deadline, không còn lease. Câu lệnh kiểm tra đầu tiên đọc nhầm report từ dòng lịch sử nên lỗi ở bước in số tin. Đã dùng đúng API chi tiết job và đối chiếu với PostgreSQL.

Phát lại cùng request_id, thread và nội dung qua messages:stream ngay sau restart, sau đó thêm hai lần. Vẫn một run, một biên nhận, một job và một HTTP Gemini phía chat. Kết quả chi tiết có 5 tin. Chromium mở lại đúng thread, so từng tiêu đề theo thứ tự trước và sau reload, không có POST chat hoặc tìm mới. Phép thử dùng container và dữ liệu tạm, không dừng stack chính.

## Cách chạy và kết quả

| Bộ kiểm tra | Kết quả |
| --- | --- |
| Backend PostgreSQL, fixture | Exit 0, 1.357 đạt, 3 bỏ qua và 14 live tách riêng, 1 cảnh báo Pydantic. Ba ca bỏ qua đã qua trên FalkorDB riêng. |
| Backend live | Tổng hợp theo ca trên nhiều bản dựng, 13 đạt và 1 lỗi trong 14 ca. Bộ single-write trả exit 1. Hai bài planner và reader dùng tài liệu tổng hợp với model thật. |
| Web Chromium | Exit 0, 69 đạt và 21 ca cần cấu hình riêng. Đã thấy từng ca trong 21 ca đó đạt ít nhất một lần khi chạy theo nhóm, gồm fixture cách ly và replay. Có lần phải chạy lại sau lỗi. |
| Agent eval | Exit 0, 38 đạt. Kiểm tra cấu trúc 111 hội thoại với 169 lượt, chưa chấm live toàn bộ tập này. |
| Prototype v5 | Exit 0, 55 pytest đạt và kiểm tra restart trình duyệt đạt. |
| Kiểm tra mã | TypeScript, build Compose, Ruff check, format bốn file, uv pip check và git diff --check đều qua. |

Các số trên không cộng các lần thử lại. Không có một lần chạy duy nhất qua toàn bộ backend và web live trên cùng bản dựng.

Sau lượt đủ 1.357 ca đạt, bản thử nhãn có 1.363 đạt và 1 lỗi catalog, gồm bảy ca riêng cho thử nghiệm. Đã gỡ phần thử nghiệm cùng bảy ca đó, khôi phục mã gửi sang model và chạy lại `uv run --no-sync pytest -q -m 'not live' tests/test_gemini_agent.py tests/test_search_contract.py tests/test_single_write_audit.py --tb=short` trong backend. Kết quả exit 0, 172 đạt gồm ca catalog, 4 live tách riêng. Ruff và kiểm tra định dạng đều qua sau khôi phục.

Cấu hình đã dùng gồm `hm-liveflow26` trên 13084, `hm-flowfixture26` trên 13085, PostgreSQL 17 tạm trên 15477 và 15478, FalkorDB trên 16376. Cổng chỉ dùng cho phiên thử. Dùng `MODEL_MODE=fixture` và `F02_DECISION_SUPPORT=1` cho backend offline, `TEST_DATABASE_URL` trỏ riêng tới DB tên `homematch_test`. Lần đầu đặt sai tên DB bị kiểm tra môi trường từ chối. Không nới kiểm tra này. Cập nhật đối tượng giả lập để gọi phương thức kiểm tra phạm vi thật và cập nhật phép kiểm schema đúng dạng gửi qua SDK.

```powershell
# Từ backend
uv run --no-sync pytest -q -m 'not live' --tb=short
uv run --no-sync pytest -q ../tests/agent_evals -o asyncio_default_fixture_loop_scope=function
uv run --no-sync python ../tools/f01_evaluate.py --validate-only --split all
uv run --no-sync ruff check app tests ../prototype
uv run --no-sync ruff format --check app/gemini_wire.py app/chat_model.py tests/test_gemini_agent.py tests/test_search_contract.py
uv pip check
# Từ web với HOMEMATCH_TEST_URL của môi trường fixture
npm run typecheck
npm run test:e2e -- --trace off --output "$env:TEMP/pw-off26verified"
# Từ gốc repo
backend/.venv/Scripts/python.exe -m pytest -q prototype/checks -o asyncio_default_fixture_loop_scope=function
node prototype/checks/restart.cjs
git diff --check
```

Các ca Gemini chạy theo nhóm với `uv run --no-sync pytest -q -s -m live --tb=short --show-capture=stdout` trên test_budget_live, test_gemini_agent, test_mixed_holdout, test_single_write_audit và test_verified_live. Bật F01_LIVE_COST, LIVE_PENDING_ANSWER, LIVE_MIXED_HOLDOUT, LIVE_MIXED_FOLLOWUP, LIVE_REPRESENTATION_HOLDOUT, LIVE_RESIDUAL_REVIEW, LIVE_SINGLE_WRITE và F02_SYNTHETIC_LIVE. Giữ F01_CASE_REQUEST_CAP bằng 5 và checksum của [bộ gốc](../../tests/agent_evals/f01_single_write.json). Dùng gemini-3.1-flash-lite, mức suy luận low cho quyết định chính và minimal cho đối chiếu hẹp. Ca Graphiti dùng tiến trình khác với HOMEMATCH_TEST_FALKORDB và HOMEMATCH_TEST_GRAPHITI.

Web chạy `npx --no-install playwright test --trace off` theo nhóm. LIVE_CHAT_RESEARCH, LIVE_COST_SCOPE, LIVE_MAP_PROVIDERS, LIVE_RENTAL_SOURCES, LIVE_HOME_AUDIT, LIVE_PENDING_SEARCH và LIVE_DECISIONS bật trên stack live, HOMEMATCH_AUDIT_FALKORDB trỏ container thử. Hai ca còn lại dùng ISOLATED_F02_STACK trên stack fixture và HOMEMATCH_REPLAY_THREAD cùng HOMEMATCH_REPLAY_RUN từ một lượt tìm thật. Không lưu khóa dịch vụ, nội dung tài khoản hay trace trình duyệt vào repo.
