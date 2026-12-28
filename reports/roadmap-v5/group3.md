# Nhóm 3 · Tài khoản và khám phá phòng trọ

Ngày 27/12/2026, nhánh `codex/m1a-coordination`, HEAD `793f24a` và thay đổi chưa commit. [Kế hoạch](../../docs/roadmap-v5/ke-hoach-phan-nhom.md) · [Phiếu quan sát](../../docs/roadmap-v5/duyet-nhom-3.md).

[Vòng kiểm thử tiếp theo](group3-audit.md) đã chạy đủ 14 ca backend live và 12 ca web còn lại. Số liệu dưới đây thuộc vòng đầu.

## Tài khoản

- Migration `0006_personal_access` gắn tên đăng nhập cá nhân và giá trị băm của mã khôi phục với chủ hồ sơ. Phiên khách có định danh do server tạo. Khi đăng ký, ứng dụng giữ cùng định danh, thay cookie và kết thúc phiên cũ. Tài khoản demo dùng chung không được đặt lại bằng luồng cá nhân.
- Đổi mã cần mật khẩu hiện tại. Khôi phục tiêu thụ mã một lần, thay mật khẩu, thu hồi mọi phiên trong một transaction. API liệt kê phiên trả mã tham chiếu và hạn dùng. Có thể thu hồi một phiên khác hoặc tất cả phiên khác.
- Thử trực tiếp trên PostgreSQL 17 bằng hai trình duyệt HTTP độc lập. Hai khách đăng ký cùng tên nhận 200 và 409. Hai yêu cầu khôi phục đồng thời cùng mã nhận 200 và 400. Cookie cũ nhận 401. Mật khẩu mới đăng nhập được. Khách nhận 403 khi yêu cầu bật bộ nhớ dài hạn, trạng thái vẫn tắt.

## Khám phá và hỏi về phòng

Từ màn hình đầu chọn **Khám phá phòng trọ**. Mở **Khám phá trên bản đồ** từ kết quả của biểu mẫu hoặc trò chuyện. Lọc theo ghim, mức khớp hoặc dữ liệu về tổng chi phí. Sắp xếp theo đề xuất, giá hoặc diện tích. Phòng thiếu ghim vẫn có trong danh sách. Nhãn chưa rõ phí không được tính thành phí 0.

Chi tiết và câu hỏi gắn với lượt tìm, mã chào thuê và đường dẫn nguồn. Không dùng vị trí trong danh sách hoặc địa chỉ để nhận diện. Backend lấy lại kết quả theo chủ sở hữu trước và sau khi hỏi, từ chối nếu hết hạn, đổi hồ sơ, thiếu liên kết hoặc không xác định duy nhất một tin. Đổi thứ tự không đổi lựa chọn. Nút Back đi từ câu hỏi về chi tiết, rồi về danh sách.

`POST /v1/research/jobs/{job_id}/question` chỉ gửi nội dung câu hỏi cho Gemini để chọn nhóm dữ kiện. Giá, phí, vị trí, đặc điểm, tình trạng và mức khớp hiển thị từ dữ liệu đã lưu của tin đó. Không gửi văn bản của chủ nhà cho model, không ghi hồ sơ, không tạo tác vụ hoặc liên hệ. Không hỗ trợ trả lời tự do ngoài các mục trên. Khi AI không dùng được người xem vẫn tra cứu được bằng các nút theo chủ đề.

## Bằng chứng với nguồn thật

- Cổng 13131, Gemini 3.1 Flash Lite và bộ đọc cục bộ. Khách tìm Đống Đa, Hà Nội với trần 5,2 triệu tiền thuê. Lượt đầu dừng do bộ chọn của bài kiểm thử trùng tiêu đề và giá. Đã sửa phạm vi chọn và chạy lại từ phiên mới. Qua 1/1 trong 31 giây. Đánh giá 20 tin, 5 tin khớp điều kiện. Hỏi về điện nước và phí dịch vụ trả HTTP 200, chủ đề chi phí và đúng tin. Quay lại giữ nguyên tiêu đề. Chưa xác nhận còn phòng.
- Tạo khách, tạo cuộc trò chuyện, ghi khu vực và đăng ký trên cùng định danh. Chạy `docker restart -t 0 hm-eight-live-api-1 hm-eight-live-worker-1` ở trạng thái READING sau lượt tìm nguồn đầu tiên. Giữ nguyên snapshot, digest, hai phiên bản, hạn xử lý và giới hạn tài nguyên. Một tác vụ hoàn tất, hai lần nhận, chi 8 lượt khám phá, 20 lượt chi tiết và 3 lượt phân tích. Trả 5 tin khớp. Tài khoản khác nhận 403 trước và sau restart. Đăng nhập đúng tài khoản trên trình duyệt khác vẫn đọc được một tác vụ với phiên bản đúng biên nhận.

## Kiểm thử hồi quy

- Backend Linux với PostgreSQL thử riêng, `python -m pytest -p no:cacheprovider -q --tb=short -rs --junitxml=/proof/again.xml tests ../tests/agent_evals -m "not live"` qua 1.710, bỏ qua 3, tách 14 bài live, 159,05 giây, exit 0. Chạy riêng `tests/test_memory.py -m "not live"` với FalkorDB qua 22/22 gồm ba ca cần dịch vụ. Có cảnh báo Pydantic từ Graphiti. Không chạy lại 14 ca backend live ở vòng này.
- Chạy `git diff --check`, `uv run --no-sync ruff check app tests migrations`, `uv run --no-sync ruff format --check app tests migrations`, `uv pip check`, `npm run typecheck`, `docker build -t hm-eight-web ./web`. Các lệnh cuối đều exit 0. Sửa vị trí chỉ thị use client trước import sau lỗi build đầu. Có cảnh báo Git về LF/CRLF.
- Web dùng `HOMEMATCH_TEST_URL` trỏ tới stack thử, `npx --no-install playwright test --reporter=list,junit --trace off`. Lần đầu 75 qua, 1 trượt, 22 bỏ qua, exit 1. Bộ chọn đăng nhập cũ lấy cả nút Tài khoản và phiên trong lúc đăng xuất. Đã yêu cầu chờ đúng textbox có tên chính xác. Lần sau build lại, chạy từ DB mới trên cổng 13136, qua 76/76 ca mặc định, 22 ca có điều kiện bỏ qua, exit 0 trong 3,5 phút. Giữ nguyên kiểm tra không mở hội thoại và không hiện nháp của chủ cũ.
- Chạy thêm `discovery.spec.ts -g "across sort"` ở 320 và 1440 px sau khi mở rộng kiểm tra bấm ghim. Bài kiểm thử ban đầu chọn cả nhãn địa danh, sau khi chuyển sang ghim của tin thuê qua 2/2, exit 0. Đã kiểm tra phòng có ghim, phòng thiếu ghim cùng địa chỉ và URL nhưng khác mã tin, sắp xếp lại, bấm Back nhiều lần và AI không khả dụng. Kiểm tra nút ở màn hình đầu tại 1366, 390, 320 và 812 px. Đã sửa kích thước icon tìm kiếm kế thừa kiểu của ảnh minh họa.
- Gemini thật với `LIVE_DISCOVERY=1` và `npx --no-install playwright test discovery.spec.ts -g "guest explores real sources" --workers=1 --trace off`, exit 0 sau khi sửa bộ chọn. Kiểm tra nguồn trên cổng 13132 bằng `ISOLATED_F02_STACK=1 LIVE_MAP_PROVIDERS=1 LIVE_RENTAL_SOURCES=1 LIVE_DECISIONS=1` và các bài trong evidence-stack, journey-live, listing-evidence-live, research-adversarial, research, tradeoff-live. Qua 9/9 ngay lượt đầu trong 4 phút, exit 0. Có 2 tin khớp phương án thử, vẫn giữ trần gốc 1 triệu. Tổng cộng đã chạy riêng 10/22 ca web có điều kiện, còn 12 ca chưa chạy ở vòng này.

Xem [số liệu tổng hợp](group3.json). Trong tệp JSON, again là backend cuối, web là lượt trình duyệt đầu, allweb là lượt cuối và sources là lượt nguồn thật. Các lượt trùng nhau không cộng dồn.

## Trước khi mở thử

Chưa có người dùng tham gia quan sát. Cần 5–8 người tìm trọ theo phiếu. Chưa có chính sách xóa tự động hồ sơ khách hết phiên, chưa đặt hạn mức theo khách cho môi trường công cộng. Mã khôi phục chỉ dùng cho người đã lưu mã hoặc còn phiên hợp lệ và biết mật khẩu để cấp lại. Không có khôi phục qua email. Chưa kết luận đã hết lỗi timeout hay mất phạm vi tổng chi phí đã ghi ở [nhóm 2](final-redteam.md). Không triển khai lên dịch vụ chính.
