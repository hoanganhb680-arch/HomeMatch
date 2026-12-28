# Kiểm thử cuối vòng nhóm 2 · 27/12/2026

[Ma trận rủi ro](../../docs/roadmap-v5/matrix.md) · [Kết quả từng lượt và liên kết đến bài kiểm thử](final-redteam.json) · [Lần kiểm tra bàn giao trước](handoff-recovery.md)

Nhánh `codex/m1a-coordination`, HEAD `793f24a` có thay đổi chưa commit. Chạy trên Docker Linux, PostgreSQL 17 tạm, Chromium trên Windows, mỗi lần một worker Playwright. Hai môi trường dùng cổng loopback 13131 và 13132. Gemini dùng `gemini-3.1-flash-lite`, bộ đọc F02 dùng máy chủ cục bộ. Không triển khai lên cổng 3030.

## Phạm vi

Mỗi dòng A01–D10 có ít nhất một bài liên quan đã chạy qua. Nhãn của ma trận được giữ riêng. Có 26 dòng mới kiểm tra một phần, 2 giới hạn giao thức và 14 dòng đạt trong phạm vi ghi trên từng dòng, gồm cả mô hình tham chiếu. Không suy ra 42 nhóm đã đạt trên ứng dụng. Chưa kiểm chứng SDK A2A độc lập, stream A2A, luồng hội thoại chủ nhà và tải kéo dài.

- Mở rộng `tests/test_research_a2a.py` và `tests/test_review_a2a.py`. Sau khi có kết quả, hủy muộn trả -32002, đọc lại và gửi lại giữ nguyên kết quả. Ngắt TCP sau khi hủy đã commit, gửi lại không hồi sinh tác vụ.
- Đợi cả năm client thực sự đọc trạng thái rồi mới xen sửa và hủy. Khi giữ hồ sơ, đúng một lệnh hủy thành công. Khi đổi phiên bản trước lệnh hủy, tác vụ cũ chuyển STALE và cả mười yêu cầu đều bị từ chối đọc dữ liệu cũ. Kiểm tra 14/14 ca giao thức, exit 0. Trong lượt riêng, 10 lần gửi lại với 5 client có p95 lần lượt 111 và 144 ms. Hai đoạn chờ và hủy có 86 và 96 câu SQL, trong đó 15 và 16 câu FOR UPDATE có p95 24,88 và 106,39 ms. Đây là thời gian cả câu lệnh trong mẫu nhỏ.
- Backend ban đầu 1.704 qua. Sau khi bổ sung test, chạy lại từ DB mới được 1.706 qua, 3 bỏ qua và 14 live tách riêng. Exit 0 trong 153,60 giây. Cả 3 ca thiếu đều có tên trong 22/22 ca với FalkorDB, không cộng trùng 19 ca. Một cảnh báo Pydantic từ Graphiti.
- Web mặc định qua 73, bỏ qua 21 ca có điều kiện, exit 0. Chín ca nguồn thật qua 9/9 ngay lần đầu trong 3,5 phút, gồm tìm ngoài Hà Nội, chỉ đường thật, nguồn tin, đánh giá lại, hủy, khôi phục và thử đổi ngân sách. Có hai tin khớp phương án thử, giữ ngân sách gốc. Form, khôi phục và cách ly tài khoản trên môi trường live qua 1/1.
- Prototype riêng qua 55 ca Python, 18 ca trình duyệt, 18 ca gián đoạn, một ca restart và 6 lượt đối chiếu ngữ nghĩa bằng model cục bộ, các lệnh đều exit 0.

## Phục hồi khi đang đọc tin

Với chat fixture và nguồn thật, dùng Playwright tạo hồ sơ phòng trọ tại Đống Đa, Hà Nội, trần riêng tiền thuê 5,2 triệu. Khi trạng thái là READING và đã dùng hai lượt tìm nguồn, chạy `docker restart -t 0 hm-seven-fixture-api-1 hm-seven-fixture-worker-1`. Đối chiếu API và PostgreSQL sau phục hồi. Một tác vụ, hai lần nhận việc. Giữ nguyên định danh và nội dung snapshot, hai phiên bản, hạn đọc, hạn kết thúc và ngân sách. Các bộ đếm không giảm.

Đánh giá 20 tin, hiển thị 5, có 4 tin đạt 4 điều kiện. Truy cập lại từng URL đều HTTP 200, JSON-LD đúng quận, thành phố, đơn vị và giá tháng lần lượt 3,3 triệu, 4,6 triệu, 4,6 triệu và 4,8 triệu. Hết ngân sách đọc nên độ bao phủ còn thiếu. Đây là dữ liệu đăng tin, chưa xác nhận phòng còn trống.

## Nghiệm thu Gemini bằng khóa bổ sung

Chỉ dùng khóa mới trong môi trường kiểm thử. Không đổi khóa chính hoặc ba giá trị có sẵn. Lượt 429 đầu tiên trả thời gian chờ 53 giây. Đã ngừng phát yêu cầu mới rồi tiếp tục sau thời gian này.

- Web `chat-research` qua 5/5, trong đó hai ca Gemini thật. Yêu cầu Tây Hồ 4 triệu dùng 3 lượt HTTP gồm 1 lần thử lại, lưu riêng tiền phòng, tạo 1 tác vụ. Câu kể lại dùng 2 lượt HTTP, không tạo tác vụ. Cả hai không dùng phản hồi dự phòng.
- `pending-search` trượt 2/2 lượt đầu, exit 1. Cả hai câu trả lời hết hạn trong lúc chờ header sau hai lần thử khoảng 4,6 giây mỗi lần, không ghi ở lượt lỗi. Lần sau qua 2/2, exit 0. Câu trả lời 4 triệu tạo đúng 1 tác vụ, hiển thị 3 tin khớp, tải lại không nhân đôi. Hoãn tìm tạo 0 tác vụ.
- `cost-scope-live` qua 2/3, exit 1. Riêng tiền thuê và chưa rõ phạm vi đều đúng. Với tổng chi phí 4,5 triệu, cả hai lần gọi trả 200 nhưng bước kiểm chứng không chấp nhận bằng chứng cho budget.cost_scope. Chỉ lưu trần và khu vực, không tạo tác vụ. Chưa đủ thông tin để xác định chính xác nội dung model nào gây sai lệch. Chạy lại riêng qua 1/1 với 2 HTTP 200, 1 biên nhận, 1 tác vụ, 0 tin khớp trong 6 tin đánh giá. Giữ nguyên cả hai kết quả.
- Backend qua bàn giao chi phí với 4 HTTP 200, 3 ca ý định và câu trả lời ngắn, 2 ca nhiều phạm vi, 2 ca biểu diễn nhu cầu, bộ ghi một lần cost_scope gồm 5 mẫu với trần 5 và 2 ca bộ đọc/lập kế hoạch dùng dữ liệu tổng hợp. Cụm residual qua 1/2, exit 1 do 429 ở tập đầu. Chạy riêng tập đầu sau thời gian chờ qua 1/1.
- Graphiti trên FalkorDB riêng qua 1/1 backend với 4 lượt sinh và 10 lượt embedding. Web qua kiểm tra lưu, nhớ từ cuộc trò chuyện khác và xóa vật lý. Ca Stop không ghi và không tạo job. Ca hai phạm vi ghi đúng 2 biên nhận và không dùng giá giả định.
- Khởi tạo ca xếp thứ tự đầu tiên gặp 429 ở lượt kiểm chứng, không ghi và không tạo job. Sau thời gian chờ, yêu cầu mới tạo 1 biên nhận và 1 job, 3 lượt HTTP gồm một lần thử lại. Khởi động lại đột ngột cả API và worker khi đang đọc với cùng lệnh như trên, đổi tên dự án thành `hm-seven-live`. Hệ thống bảo toàn snapshot, 2 phiên bản, thời hạn và ngân sách, đúng 2 lần nhận việc. Replay `rental-choices` qua 1/1 cả trước và sau tải lại. Đối chiếu lại 5/5 URL đúng giá, quận và thành phố. Tiêu chí cứng là giá và khu vực, loại nhà là ưu tiên mềm. Bốn tin có bằng chứng phòng trọ, tin 4,2 triệu thiếu bằng chứng loại nhà. Đã dùng hết 20 lượt đọc chi tiết.

Tổng hợp theo tên kiểm thử trong JUnit, backend live qua 13/14 lần đầu và 1/1 khi chạy lại. Trong 21 bài web có điều kiện, 18 qua ngay lần đầu chạy từng bài, 3 qua khi chạy lại. Trong đó nhóm 8 bài Gemini chính qua 5/8 và sau đó qua 3/3 bài chạy lại. Ca tạo dữ liệu cho replay tính riêng. Không cộng lượt chạy lại vào số bài duy nhất. Đối chiếu 20 lượt chat trên stack live có 37 lần thử HTTP của F01 và 6 job. Mỗi lượt bàn giao có đúng 1 job, các lượt còn lại đều có 0. Số này không bao gồm model của bộ nhớ, bộ đọc hoặc backend pytest.

**Quyết định** — Các luồng đều có bằng chứng qua, chưa đạt độ ổn định để chuyển nhóm. Ưu tiên tiếp theo là tái hiện nguyên nhân mất phạm vi tổng chi phí với đầu vào tổng hợp và đo nguyên nhân từ chối ở bước xác minh. Giữ trường hợp chờ header hai lần trong bộ kiểm tra độ trễ. Chưa thay đổi logic sản phẩm, thời hạn hoặc số lượt thử trong vòng này.

## Lệnh và cách đọc dữ liệu

- Từ backend chạy `uv run --no-sync ruff check app tests migrations`, `uv run --no-sync ruff format --check app tests migrations`, `uv pip check`. Từ web chạy `npm run typecheck`. Từ gốc chạy `git diff --check`. Đều exit 0, có cảnh báo LF/CRLF trên Windows.
- Backend trong container chạy `python -m pytest -p no:cacheprovider -q --tb=short -rs --junitxml=/proof/final.xml tests ../tests/agent_evals -m "not live"`. Chạy riêng hai file A2A với `-s` và `tests/test_memory.py` với FalkorDB. Tệp JSON dùng suite cho lượt đầu, final cho lượt cuối, target cho A2A và memory cho FalkorDB. Tên bài trong ma trận lấy từ lượt cuối.
- Backend live dùng cùng runner với `-m live -s` và các cờ trong [bảng chạy live](foundation-solutions.md). Nhóm budget, short, mixed, rep, residual, single, verified, graph lần lượt là giá, trả lời ngắn, nhiều phạm vi, biểu diễn, kiểm tra điều kiện, ghi một lần, F02 và Graphiti. Tập single dùng [checksum cost_scope](group1.md). Lượt residualretry chỉ chọn tập first.
- Web dùng `npx --no-install playwright test --reporter=list,junit --trace off` và cờ của từng spec trên stack tách biệt. Web là bộ mặc định, sources là 9 ca nguồn thật. Handoff có 2 ca live và 3 ca giao diện đã tính trong bộ mặc định. Follow và total lần lượt chạy lại pending và một ca cost. Formlive, livescope, recall thuộc live-audit. Rankreplay dùng phiên vừa phục hồi.
- Từ gốc chạy `backend/.venv/Scripts/python.exe -m pytest -q prototype/checks -o asyncio_default_fixture_loop_scope=function`. Trên preview tạm cổng 13055 chạy `node prototype/checks/browser.cjs --local`, `node prototype/checks/interruptions.cjs`, `node prototype/checks/restart.cjs` và `backend/.venv/Scripts/python.exe -m prototype.checks.semantic`.
