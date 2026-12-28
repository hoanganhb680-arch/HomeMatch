# Xác minh quyết định, tin thật và phục hồi · 26/12/2026

Nhánh `codex/m1a-coordination`, nền `793f24a` và thay đổi chưa commit. Kiểm thử trên tài khoản tổng hợp và cơ sở dữ liệu biệt lập. [Số liệu phục hồi](regression-decisions.json) chỉ giữ thống kê. [Kết quả trước khi sửa](stabilization.md) dùng để đối chiếu.

## Kiểm tra phục hồi khi đang đọc tin

| Tìm ở Đống Đa, Hà Nội | Số job | Lần nhận | Tin đánh giá | Tin cần kiểm chứng thêm | Khớp đã xác minh |
| --- | ---: | ---: | ---: | ---: | ---: |
| Phòng trọ, tiền thuê tối đa 5,2 triệu | 1 | 2 | 20 | 3 | 0 |
| Ưu tiên căn hộ rồi đến phòng trọ hoặc nhà nguyên căn, tối đa 6,2 triệu | 1 | 2 | 20 | 5 | 0 |
| Lặp lại ca 5,2 triệu trên bản cuối | 1 | 2 | 20 | 3 | 0 |

Cả ba lần đã dùng một lượt khám phá trước restart. Sau phục hồi, mỗi tác vụ kết thúc ở 8 lượt khám phá, 20 lượt đọc chi tiết và 3 lần gọi model cục bộ. Snapshot, phiên bản, thời hạn và hạn mức không đổi. Cả ba có trạng thái `COMPLETED` với `BUDGET_EXHAUSTED` và `complete=false`. Dữ liệu còn thiếu bằng chứng về giá, địa bàn hoặc loại nhà. Các lần chạy có thể cùng đọc một tin.

## Backend và Gemini

Bộ ngoài live trên bản cuối qua 1.655 trong 387,89 giây, 3 bỏ qua vì cần FalkorDB và 14 bài live không chọn, exit 0. Bật `HOMEMATCH_TEST_FALKORDB=1` trên FalkorDB riêng, bộ memory qua 22/22 trong 20,72 giây, exit 0. Chỉ 3 bài bổ sung, tổng cộng 1.658 bài khác nhau. Còn cảnh báo Pydantic từ Graphiti.

Lượt cuối của 14 bài live trên cùng bản mã qua 11/14 ở lần chạy theo cụm. Ba bài bị quá hạn đều qua khi kiểm tra lại riêng. Chưa có một lượt liên tục đạt đủ 14/14 trên bản cuối.

| Đầu vào cho pytest với `-m live` | Qua ở lần chạy theo cụm | Exit |
| --- | ---: | ---: |
| `tests/test_verified_live.py tests/test_budget_live.py tests/test_mixed_holdout.py -k "not representation and not residual"` | 3/5 | 1 |
| `tests/test_mixed_holdout.py -k "representation or residual"` | 3/4 | 1 |
| `tests/test_single_write_audit.py` với `cost_scope` | 1/1 | 0 |
| `tests/test_gemini_agent.py` gồm hoãn tìm, trả lời ngắn và hoãn khi đang chờ | 3/3 | 0 |
| `tests/test_memory.py` dùng Gemini và FalkorDB | 1/1 | 0 |

- Các cờ liên quan gồm `F02_SYNTHETIC_LIVE=1`, `F01_LIVE_COST=1`, `LIVE_MIXED_HOLDOUT=1`, `LIVE_MIXED_FOLLOWUP=1`, `LIVE_REPRESENTATION_HOLDOUT=1`, `LIVE_RESIDUAL_REVIEW=1`, `LIVE_SINGLE_WRITE=1`, `LIVE_PENDING_ANSWER=1` và `HOMEMATCH_TEST_GRAPHITI=1` cho bài tương ứng. Graphiti dùng 4 lượt generate và 10 lượt embed. Đối chứng riêng `housing` qua 1/1 ở vòng trước trong phiên.
- Reader và planner vượt cửa sổ 7 giây, lần lượt 7.010 và 7.005 ms. Khi thêm quan sát HTTP, planner qua, reader gửi xong sau 415 ms nhưng chưa nhận header trước hạn. Ca `reserve` dừng ở mẫu F01-REP-C khi chưa nhận header sau 8.151 ms của quyết định thứ hai, 0 biên nhận. Không xác định được nguyên nhân ở phía mạng hay dịch vụ chỉ từ quan sát này.
- Kiểm tra lại sau khoảng nghỉ bằng `tests/test_verified_live.py tests/test_mixed_holdout.py::test_live_representation_holdout[reserve]` trên cùng cấu hình có đo HTTP, không tăng thời hạn hay đổi khóa. Qua 3/3 trong 31,75 giây, exit 0. Reader 5.760 ms, planner 6.029 ms. Đây là lần chạy kiểm thử mới, không phải tự động thử lại trong lượt người thuê.

## Web và nguồn thật

- Playwright mặc định qua 73, bỏ qua có điều kiện 21, exit 0 ở lượt cuối trong 2,5 phút. 21 ca còn lại được chạy riêng theo môi trường trong phiên, không cộng các lần chạy lặp.
- 10/10 qua trong 3,7 phút với nguồn thật và các luồng vị trí ngoài Hà Nội, lộ trình, mở lại bằng chứng, đánh giá lại sau sửa, khôi phục, phân quyền, hủy và thử phương án một lần. Thêm 1/1 mở lại kết quả theo thứ tự ưu tiên sau restart, 1/1 cách ly hai tài khoản và kiểm tra một tác vụ cho hai biên nhận, 1/1 ghi, truy hồi và xóa Graphiti sau khi xử lý lỗi xác nhận ghi. Các ca này chạy trong quá trình sửa, không lặp lại toàn bộ sau thay đổi cuối về tham chiếu cấp quyền.
- 8 ca web có Gemini lần lượt qua 8, 7 và 8. Lần cuối exit 0 trong 1,5 phút, có cả hoãn tìm, thông tin tường thuật, hai phạm vi, ba cách hiểu chi phí và câu trả lời ngắn. Riêng luồng trả lời giá trả hai liên kết, kiểm tra nguồn ghi nhận 18 lượt đọc eno.vn, 72 lượt Trọ Hà Nội và 0 lượt Hausto. Số lượt đọc không phải số tin khớp.
- Build ảnh web, typecheck, Ruff, kiểm tra định dạng 130 tệp và dependency 103 gói đều exit 0. Git cảnh báo chuẩn hóa LF/CRLF ở `research_intelligence.py`.

## Lỗi đã tái hiện và cách kiểm chứng

| Tình huống | Nguyên nhân quan sát được | Cách xử lý và giới hạn |
| --- | --- | --- |
| Hai phạm vi trong một lượt | Gemini đổi chữ hoa đầu câu trong cả hai trích dẫn. Một lượt web khác dừng ở `profile_scope` với danh sách quyết định đầy đủ nhưng không xác minh được quyền. Cả hai HTTP đều 200. | Chỉ khôi phục chữ đầu của một câu đầy đủ xuất hiện duy nhất, hai bằng chứng phải khớp và không phải câu hỏi. Khi kiểm tra riêng phạm vi, model chọn chỉ số của chính đề xuất. Máy chủ lấy lại đoạn cấp quyền đã đối chiếu với tin hiện tại. Không chấp nhận chỉ số chéo, cả chỉ số lẫn trích dẫn, hay mượn lời từ lượt khác. Các bước tự trích xuất vẫn phải trả nguyên văn. |
| Đã trả lời mức giá nhưng hệ thống hỏi tiếp | Model đề nghị chờ một chi tiết chi phí tùy chọn hoặc đưa lại loại nhà từ lượt trước. | Xét đúng yêu cầu đang chờ, câu hỏi đã hiển thị, phiên bản và câu trả lời hiện tại. Khi xét thời điểm giao tìm, loại bằng chứng cũ sao chép từ yêu cầu ban đầu. Không phục hồi lệnh bị gián đoạn hoặc thiếu căn cứ. Kiểm tra biên nhận và số tác vụ. |
| Hoãn tìm kèm giả định về giá và yêu cầu diện tích | Có phản hồi bị cắt ở `MAX_TOKENS`. Một lần khác Gemini đánh dấu tham chiếu là `NONE` nhưng kèm văn bản. Lỗi cấu trúc chặn cả bước xét diện tích. | Dùng mức suy luận MINIMAL cho nhiều câu hoặc quyết định tiếp theo. Nếu không có việc chờ, bỏ tham chiếu hoãn vô hiệu của tin nhiều câu, kiểm tra lại toàn bộ cấu trúc và xác minh riêng hồ sơ. Khi đang chờ, không cho phép tham chiếu này hủy việc. Không tăng hạn mức. |
| Yêu cầu bắt buộc bị mất hoặc điều kiện bị rút thành có/không | Lược đồ ánh xạ thiếu quyết định về mức ưu tiên. Một điều kiện nhận chìa khóa đã biến thành quy định giờ giấc. | Yêu cầu trả giá trị và mức ưu tiên, cho phép null khi chưa rõ. Giữ mức đã có. Với mặc định dạng có/không đi trực tiếp đến tìm kiếm, xác minh độc lập khi chưa qua bước xét phạm vi và không có ghi chú. Giữ nguyên điều kiện chưa biểu diễn được. Quyết định mâu thuẫn không được ghi hay giao tìm. |
| Lưu ký ức nhưng model nói đã ghi tiêu chí | Xác minh riêng trả rỗng nhưng lời xác nhận hồ sơ vẫn tồn tại. | Chặn lời xác nhận thiếu biên nhận và thông báo chưa đổi hồ sơ. Kiểm tra ghi, truy hồi ở cuộc trò chuyện khác và xóa trên Graphiti. |
| Đọc tin bị ngắt sớm | HTTP client chờ 6 giây, ngắn hơn cửa sổ 7 giây đã cấp cho lần đọc. | Dùng cùng cấu hình với bộ điều phối. Thời gian còn lại của tác vụ vẫn giới hạn mỗi lần đọc. Không loại được độ trễ từ nhà cung cấp. |

Mã thay đổi nằm trong `backend/app/chat_model.py`, `chat_middleware.py`, `gemini_wire.py`, `research_intelligence.py`. Các ca hồi quy nằm trong `backend/tests/test_gemini_agent.py`, `test_search_contract.py` và `test_verified_research.py`. Không sửa giao diện trong vòng này.

## Đối chứng và lỗi trung gian

- Bốn ca `vi-idle` thất bại trước sửa. Sau sửa và tách đúng dữ liệu khởi tạo lượt chờ, `-k "vi-idle or vi-busy or invalid_turn_reference"` qua 10/10. Hai ca kiểm tra tham chiếu cấp quyền mới thất bại trước sửa. `-k "scope_reference or review_positions"` qua 3/3 sau sửa.
- Bộ thử bổ sung dùng `LiveAgent` với Gemini thật trên SQLite, không bật `F01_NARROW_DEFERRED_REVIEW`. Đảo ba thứ tự mệnh đề của `test_deferred_clause_order_and_inherited_price` trên hồ sơ trống và hồ sơ có giá mặc định. Truyền `parent_usage` đã dùng một quyết định, một HTTP và một lần thử lại. Yêu cầu đúng một biên nhận diện tích 27 m², không đổi giá, không tạo job, không còn yêu cầu chờ. Một lượt qua 3/6, hai lần hết thời gian và một lần lỗi cấu trúc. Lượt sau sửa qua 6/6 với 12 HTTP 200. Lượt này không phát sinh lại tham chiếu sai, nên bằng chứng trực tiếp cho nhánh đó là các ca mô phỏng.
- Trước sửa bước xét phạm vi, đối chứng riêng hai lượt với dữ liệu của `live-audit.spec.ts` gặp một lần hết hạn. Sau sửa, hai lượt đều có đủ hai biên nhận, giữ giá hiện tại, thay đổi đúng mặc định và không tạo tác vụ. Một lần chạy công cụ quan sát bị lỗi import trong mã thử tạm, không tính vào số liệu sản phẩm.
- Bài đọc Gemini từng bị ReadTimeout. Ba bài kiểm tra biểu diễn và điều kiện gặp HTTP 429 ở cùng đợt, sau khi nghỉ và dùng cùng khóa thì cả bốn bài qua. Không thay khóa khi gặp giới hạn. Kết quả là các mẫu kiểm thử rời, không dùng để kết luận tỉ lệ ổn định hay p95.

## Phương pháp

- Trong container backend Linux, gắn mã workspace chỉ đọc, PostgreSQL tạm, `MODEL_MODE=fixture`, `F02_DECISION_SUPPORT=1`. Chạy `python -m pytest -p no:cacheprovider -q --tb=short -rs tests ../tests/agent_evals -m "not live"`. Chạy riêng `tests/test_memory.py -m "not live"` trên FalkorDB. Các lần trung gian có 5 ca còn chấm LOW cho nhiều câu, đã đổi thành MINIMAL đúng chính sách và vẫn kiểm tra LOW cho một câu. Một lượt dừng chủ động để nạp lại dữ liệu kiểm thử vừa sửa.
- Gemini `gemini-3.1-flash-lite` qua `python -m pytest -p no:cacheprovider -m live --tb=short` theo từng cụm, với cờ live của từng bài. Dùng `F01_SINGLE_WRITE_CONTRACT=cost_scope` với SHA-256 bộ chuẩn và trần 5 yêu cầu. Chạy thêm `housing` với trần 4. Bộ gốc có khác biệt về tiền thuê đã nêu ở [nhóm 1](group1.md), không tính bộ gốc là đã qua ở vòng này. Bài reader và planner gọi Gemini với dữ liệu tổng hợp, nguồn thật được kiểm riêng qua trình duyệt.
- Trong web, chạy `npm run typecheck` và `npx --no-install playwright test --trace off` trên stack fixture. Dùng `HOMEMATCH_TEST_URL` riêng cho các bài có điều kiện, một worker cho nhóm Gemini và nguồn. Build bằng `docker build --progress plain -t hm-r4-check-web web`. Dùng `uv run --no-sync ruff check app tests migrations`, `uv run --no-sync ruff format --check app tests migrations`, `uv pip check` và `git diff --check`.
- Phục hồi bằng Playwright với tin nhắn thật gửi qua giao diện, Gemini thật và worker đọc nguồn công khai. Sau khi DB báo READING và đã tiêu ít nhất một lượt khám phá, chạy `docker restart -t 0 hm-a-live-api-1 hm-a-live-worker-1` trên môi trường tạm. Đối chiếu biên nhận, số job, số lần nhận, ID và digest snapshot, hai phiên bản, deadline, hạn đọc, hạn mức và số lượt đã tiêu trước/sau. Xác minh lại trạng thái qua API. Không dừng DB hay khởi động lại toàn bộ máy.
