# Rà lỗi F01 và F02 · 08/12/2026

Bản thử dùng worktree `codex/f02-hanoi`. Bản đối chứng F01 dùng `main` tại `c5dc2ed`. Các lần chạy ghi dữ liệu tổng hợp vào cơ sở dữ liệu test. Ca đọc tin thật dùng ngân sách thử 4 triệu đồng/tháng quanh PTIT Hà Đông.

## F01 · Hội thoại và hồ sơ

| Tái hiện | Trước | Sau | Bằng chứng |
| --- | --- | --- | --- |
| Chat đang chờ khu vực. Điền khu vực, ngân sách và loại nhà bằng form rồi mở lại chat trước khi gửi tin tiếp. | Trả câu hỏi khu vực cũ cùng trạng thái CORE cũ. | Đọc lại hồ sơ hiệu lực để tính CORE và lọc câu hỏi đã được giải quyết. Giữ ID lượt đã áp dụng. | `test_reopened_conversation_projects_pending_and_core_after_form_edit` |
| Gemini chuẩn bị hỏi lần đầu về một trường. Form lưu trường đó trong khi model đang trả lời. | Câu hỏi mất hiệu lực làm hỏng cả câu trả lời và tạm dừng hỏi. | Khi hoàn tất lượt, kiểm tra trường theo snapshot mới nhất, bỏ câu hỏi đã giải quyết và giữ phần trả lời hợp lệ. Kiểm tra cả trường hợp câu hỏi đã xuất hiện ở lượt trước. | `test_native_gemini_drops_a_question_resolved_by_the_form`, 3 thời điểm/trạng thái dùng transport giả lập |
| Lưu trần ngân sách rồi CLEAR phạm vi chi phí. Trường hợp ngược lại, CLEAR ngân sách khi chưa từng có mức tiền. | Bàn giao thiếu phạm vi chi phí ở ca đầu và báo thiếu thừa ở ca sau. | Chỉ yêu cầu phạm vi chưa rõ khi hồ sơ hiệu lực có giá trị tiền đã biết. | `test_handoff_budget_scope_follows_effective_state`, 2 ca qua Coordinator |

## F02 · Từ thẻ tin đến kết quả trả cho người thuê

| Tái hiện | Trước | Sau | Bằng chứng |
| --- | --- | --- | --- |
| Nhập giá cả phòng mỗi tháng trong khi nguyên văn ghi theo đêm, cho hai đêm, hoặc theo tháng/người. | Form có thể báo khớp. Pilot có thể ưu tiên giá theo người. | Cùng bộ đọc biểu thức tiền kiểm tra số lượng và mẫu số, kể cả mẫu số nối tiếp. Sai đơn vị chuyển sang cần xác minh. | `test_price_requires_numeric_evidence`, `test_monthly_amount_in_listing_details` |
| Nội dung có 8.000.000 chưa ghi đơn vị và một khoản nhỏ hơn kèm đơn vị. Hoặc trích “850 nghìn” từ “7 850 nghìn”. | Có thể nhặt riêng giá nhỏ làm bằng chứng. | Kiểm tra toàn đoạn nguồn và biên của số tiền. Giữ giá chưa rõ khi còn số tiền mâu thuẫn hoặc biểu thức không đọc được. | Bộ ca giá cùng ma trận đổi chữ số và năm dấu phân nhóm |
| Khoảng giá có chữ “từ”, hai đầu dùng chung đơn vị, hoặc có dấu cộng ở cận trên. | Có thể từ chối khoảng đóng hợp lệ hoặc đọc cận cuối như giá cố định. | Biểu diễn riêng cận dưới, cận trên, cận mở và kỳ tính. Đối chiếu cùng biểu diễn ở form, thẻ và trang chi tiết. | `test_explicit_closed_range_accepts_a_from_prefix_and_rejects_an_open_end`, `test_shared_currency_ranges_require_both_endpoints` |
| Năm thẻ rẻ nhất chỉ có giá khởi điểm, thẻ thứ sáu có giá tháng cố định. | Tin thứ sáu biến mất trước khi xếp hạng. | Khử trùng URL, đọc mỗi đợt tối đa 5, tiếp tục khi thiếu tin có căn cứ. Mỗi lượt đọc tối đa 15 trang chi tiết. Tin chỉ có thẻ giữ nhãn riêng. | `test_read_campus_checks_more_cards_after_uncertain_first_page` |
| Một bản ghi eno.vn thiếu tiêu đề, URL sai định dạng hoặc rỗng trong cùng phản hồi có tin tốt. | Lỗi một dòng có thể làm mất cả nguồn. | Kiểm tra schema từng tin. Bản ghi hợp lệ tiếp tục qua bộ lọc giá và loại phòng. | `test_eno_keeps_valid_siblings_when_one_record_has_invalid_metadata` |
| Người dùng hạ trần HARD trong lúc nguồn ngoài đang tìm. | API vẫn trả 200 và danh sách theo trần cũ. | API kiểm tra hai version trước và sau I/O nguồn. Khi xung đột, UI tải lại hồ sơ rồi mới cho tìm tiếp. Kết quả đã hiển thị mang version để UI nhận biết khi hồ sơ thay đổi. | `test_ptit_pilot_discards_results_after_concurrent_budget_edit` và test retry trong `web/tests/research.spec.ts` |

## Phần chưa nghiệm thu

Kết quả bộ regression cuối ở dưới. Các ca tái hiện hành vi cũ được chạy đỏ trước khi sửa.

| Đường kiểm tra | Lệnh và kết quả |
| --- | --- |
| Backend, gồm transaction PostgreSQL thật | Trong backend, `python -m pytest -q -m "not live" -rs --tb=short` với `TEST_DATABASE_URL` của DB test. **163 đạt**, 1 skip FalkorDB trên host, 1 ca live dùng Gemini và FalkorDB được loại theo marker. |
| Đọc memory trong container dùng FalkorDB | `HOMEMATCH_TEST_FALKORDB=1 python -m pytest -q tests/test_memory.py -k local_graphiti_retrieval -s` đạt. |
| UI cả hai feature | Build Next production, chạy `npm run test:e2e` với `HOMEMATCH_TEST_URL=http://localhost:13036` và `LIVE_RENTAL_SOURCES=1`. **20/20 đạt**, gồm xóa memory trên DB thử riêng, Stop/reconnect, restore, quyền hai tài khoản, tìm tin thật và xung đột khi đổi ngân sách. |
| Kiểm tra tĩnh | `ruff check app tests`, `ruff format --check app tests`, `npm run build` và TypeScript đều đạt. |

**Tiếng Việt tự do.** Cùng 108 hội thoại và 166 lượt trong chế độ fixture cho 28 hội thoại khớp toàn bộ nhãn và 80 hội thoại có sai khác trên cả hai nhánh. Danh sách ca và chi tiết lỗi trùng nhau. Fixture chạy kịch bản nguyên câu, nên 76 giá trị mong đợi không được trích. Ví dụ `F01-VI-005` dùng “Tầm 3 triệu.”. Phép đo này không ước lượng độ chính xác của Gemini. Không bổ sung câu trong corpus vào runtime.

**Gemini thật.** Chạy riêng ví dụ trên hai lần qua adapter Gemini của worktree, với session và checkpointer thử riêng. Mỗi lần gửi một HTTP request thật, cả hai nhận 503, không tạo receipt hay sửa hồ sơ. Các ca race với form và envelope chạy bằng transport kiểm soát được thời điểm phản hồi. Cần chạy lại ca ngữ nghĩa bằng model khi dịch vụ phục hồi.

[Kết quả chi tiết từng ca lệch nhãn, chỉ số và danh sách các kịch bản bên ngoài bộ eval](f01-fixture-regression.json) được lưu từ lần chạy cuối. Hai lệnh `tools/f01_evaluate.py --mode fixture --split all` trỏ đến API riêng của từng nhánh đều hoàn tất với exit code 1 do các sai khác đã ghi.

**Memory.** Bộ test xác minh consent/epoch, cách ly người dùng, drain ingestion và trạng thái xóa. Ca đọc episode thật trên FalkorDB local dùng graph tổng hợp riêng, đo 8 ms một lần và chặn gọi embedding từ xa. Đường Gemini ghi episode mới chưa được chạy end-to-end trong lượt rà này.

**Tin thuê thật.** Trọ Hà Nội trả 17 thẻ, eno.vn trả 0 cho truy vấn Hà Đông. Một đầu mối có giá tháng 3,8 triệu trong mô tả và hai tin cần kiểm tra giá. Một mức tiền đúng vẫn cần xác minh đúng phòng, vị trí và tình trạng còn trống. Các ca tiếng Việt diễn đạt tiền bằng câu tự do, phí, cọc hoặc điều kiện phức tạp có thể cần người dùng xác minh. Top 5 so sánh độc lập với ChatGPT/Gemini chưa có số đo. [Báo cáo PTIT](f02-ptit-pilot.md)
