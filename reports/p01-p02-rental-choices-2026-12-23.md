# Giá thuê và ưu tiên loại nhà trên bản local ngày 23/12/2026

## Đọc lại hai Top 5 TP.HCM cũ

Hai danh sách [lần trước](p01-p02-geography-rent-live-2026-12-23.md) có sáu mã tin khác nhau. Mỗi danh sách có hai tin kiểm được giá thuê tháng và ba tin còn thiếu căn cứ về đơn vị thuê. Dữ liệu lấy qua [MCP công khai của eno.vn](https://eno.vn/developers/mcp). Đọc lại bằng read_eno, đối chiếu thẻ với chi tiết và chạy assess_leads với phạm vi RENT_ONLY. Không sửa kết quả lịch sử.

| Tin | Giá công bố mỗi tháng | Căn cứ |
| --- | ---: | --- |
| [Tân Sơn Nhất](https://eno.vn/listings/cmxzpmhjn000j01s2c8x2bick) | 5.000.000 | Giá thuê riêng trong bảng chi phí, cùng giá tháng với thẻ |
| [Xuân Hoà](https://eno.vn/listings/cmy00dt6n000m01pm0crbxfn7) | 5.300.000 | Dòng giá thuê trong mô tả khớp thẻ |
| [Quận 1](https://eno.vn/listings/cmww4r0nr001v5kq40a5r9lvh) | 8.500.000 | Dòng tiền thuê theo tháng tách riêng với phí |
| [Tân Bình](https://eno.vn/listings/cmxpbdob00028zwq4gahpj4dq) | 3.900.000 | Thiếu căn cứ cho cả căn hoặc cả phòng |
| [Tân Bình](https://eno.vn/listings/cmxpbeh56002ozwq4t3tvchyk) | 4.600.000 | Thiếu căn cứ cho cả căn hoặc cả phòng |
| [Tân Bình](https://eno.vn/listings/cmxpbf8wm0032zwq4rtu6rhkt) | 5.900.000 | Thiếu căn cứ cho cả căn hoặc cả phòng |

Giá trên tin không xác nhận phòng còn trống, tổng phí hay số phòng vật lý. Mã tin và URL chỉ định danh bài đăng. Khi mô tả không chứng minh đơn vị tính, hai trường giá khớp chỉ cho phép hiển thị giá công bố kèm cảnh báo. Không suy ra điều kiện bắt buộc đã đạt. Parser nhận định dạng tiền, đơn vị và nhãn dòng trong bảng phí. Các câu tiền chưa phân tích được hoặc mâu thuẫn giữ trạng thái chưa xác minh. Không dò từ khóa trong lời người thuê.

## Chat và phiên bản

Chạy Chromium Playwright trên localhost:13045, tài khoản thử tester1, mở chat mới, gửi bằng Enter, đọc SSE, kiểm tra receipt, job, từng thẻ và reload. Kiểm tra PostgreSQL trên operation_receipts, research_jobs, profile_snapshots và agent_runs. Tổng sáu lượt HTTP Gemini trong cả phiên, mỗi lượt chat dùng một request.

- Quận 1 là phạm vi quận mới. Lượt đầu hết hạn, không ghi. Lượt sau yêu cầu tìm kèm hồ sơ trống ở scope hiện tại, tạo một job dùng mặc định cũ. Sau khi sửa thứ tự ra quyết định và yêu cầu xác định rõ phần thay đổi, gửi lại cùng câu được receipt SUCCESS. Run `d5ce3843-2f4d-4298-a0ee-b5a4a1564b93`, thread `25c0d87e-ef12-4542-81ee-f62b95e94a18`. Snapshot có địa bàn, trần 16 triệu, RENT_ONLY, ROOM trước APARTMENT. Năm căn hộ trong đúng quận, ba giá có căn cứ và hai giá niêm yết. Đây là lượt trước khi thêm truy vấn riêng theo loại ưu tiên.
- Lần thử TP.HCM tiếp theo model hỏi phạm vi phí, không ghi. Ở lượt trả lời, model chọn không sửa dù có ngân sách mới dẫn tới job dùng 4,1 triệu. Hai lượt này cho thấy chỉ đổi schema chưa đủ. Nay khi Gemini yêu cầu tìm nhưng trả null cho phần cập nhật, cùng model tách riêng nhu cầu một lần trong budget cũ. Chỉ tin hiện tại được quyền cung cấp chứng cứ. Kết quả hợp lệ đi qua cùng MCP. Quyết định thiếu hoặc lỗi cấu trúc chặn tìm. Bước bổ sung đã thử bằng adapter offline, chưa phát sinh trên lượt thành công cuối. Nếu cả hai lần suy luận cùng bỏ sót ý, backend không tự đoán theo từ khóa.
- Lặp lại câu đầu của ca TP.HCM trên bản cuối với chat mới. Run `1addcdb1-7f3a-4a06-87de-97412e6d1092`, thread `9a1c5129-fc0e-478b-a7a0-4e99c906243f`. Receipt SUCCESS, TP Hồ Chí Minh, trần 7 triệu, ROOM trước APARTMENT. Hai truy vấn, mười lần đọc chi tiết. Phòng trọ 5,3 triệu xếp trên căn hộ 5 triệu, sau đó ba tin 4 / 5,5 / 3,9 triệu chưa rõ đơn vị. Gemini không lưu budget.cost_scope ở lượt này, nên dù có hai giá tháng theo tin, P02 vẫn báo COST_SCOPE chưa rõ. Không gắn nhãn đạt ngân sách khi chưa biết có tính phí. Cả hai chat thành công còn thiếu thông tin nhà vệ sinh riêng theo mặc định.
- Cả hai lượt thành công đều có một receipt, một job cùng phiên bản với snapshot (persistent 3, current_search 1), option_order giống hệt ở receipt và snapshot. Mỗi chat giữ năm URL riêng sau reload. Chưa có phép đo thống kê tổng quát.

## Phạm vi và kiểm thử

- Domain, preferences và Gemini dùng chung thứ tự con option_order tách với tập giá trị chấp nhận và HARD/SOFT. Giữ fingerprint cũ khi không có thứ tự. P02 tách research_matching và research_ranking, dùng chung phân loại khi tìm và chấm, không nâng nhóm rộng thành bằng chứng cho nhóm con. Khi nguồn có bộ lọc tương ứng thì tìm riêng lựa chọn đầu và giữ nhánh rộng, dùng chung hạn mức, khử URL trùng. Form cho chỉnh thứ tự, thẻ chat và màn tìm dùng chung ListingPrice.
- Các test mới ban đầu tái hiện lỗi giá, mất thứ tự, địa bàn trùng tiền tố, thiếu nhánh tìm, ánh xạ không có quyết định ghi. 46 ca trong tests/test_rental_evidence_order.py đạt. Bộ cuối trong container tạm gắn backend/app, backend/tests, reports, tests và PostgreSQL homematch_test riêng, `python -m pytest -q --tb=short -m 'not live'` đạt 495, bỏ qua 2, loại 10 live, một cảnh báo Graphiti. `ruff check app tests`, `ruff format --check app tests`, `npm run typecheck`, `npm run build` và `git diff --check` đạt. Build web dùng thư mục staging trong container sẵn có.
- Từ web, chạy `node node_modules/@playwright/test/cli.js test rental-choices --reporter=line`. Đặt HOMEMATCH_TEST_URL, HOMEMATCH_REPLAY_ACCOUNT, DEMO_PASSWORD trong môi trường và HOMEMATCH_REPLAY_THREAD, HOMEMATCH_REPLAY_RUN theo từng cặp trên. Hai ca qua cho mỗi cặp, không gửi tin mới. Phụ thuộc vào thời hạn giữ kết quả và phiên bản hồ sơ. Không chạy toàn bộ E2E.
- Bản chạy local dùng docker cp và docker restart cho API, worker và web, giữ volume. Cần build lại image từ worktree nếu tạo lại container. Chưa merge hay push.
