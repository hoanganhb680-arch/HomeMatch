# HomeMatch · Rà soát trước tính năng tiếp theo và kế hoạch kiểm thử

24/12/2026 · Đề xuất chờ duyệt · Chỉ kiểm tra và lập kế hoạch. Chưa sửa ứng dụng, dữ liệu hay cấu hình.

**Khuyến nghị** — Giải quyết độ tin cậy của kiểm thử và ngân sách qua nhiều lượt. Sau đó cho người thuê xem lại một tin có còn phù hợp hay không, rồi thử **Phòng đang cân nhắc**. Người thuê có thể quay lại từ chat khác, so số tiền phải trả, thấy dữ kiện nào có thể đổi lựa chọn và có ngay câu cần hỏi. Chưa có căn cứ để đổi bộ điều phối mặc định.

**Phạm vi** — Tài liệu trong repo, đề xuất P02 và bản nghiên cứu HomeMatch đã rà chưa xác định thứ tự F03 trở đi. F03–F05 bên dưới là phương án mới để duyệt. Nền hiện có là Next.js/TypeScript, FastAPI/Pydantic, PostgreSQL và worker. Giữ hợp đồng P01 → A2A → P02, các quy tắc về nguồn và quyền người dùng. Đối chiếu [F01](../../f01-plan.md), [F02](../../f02-plan.md), [quyền nguồn](../../f02-source-permissions.md), [audit UI](../../../reports/ui-navigation-audit-2026-12-24.md).

## 1. Có thể tận dụng gì và cần dọn gì?

| Phần | Đã có trên bản khảo sát | Việc cần làm trước khi mở rộng |
|---|---|---|
| P01 | Trò chuyện, lịch sử, hồ sơ hiện tại và mặc định, receipt, khôi phục, dừng và memory | Kiểm thử việc thay riêng số tiền và phạm vi tính phí. Tránh lẫn dữ liệu tin đăng với nhu cầu người thuê. Giữ quyền chọn hỏi, tìm hay hoãn theo ngữ cảnh. |
| Bàn giao | Snapshot, hai version, job theo lượt, kiểm soát quyền, hủy và thời hạn | Phân biệt bản báo cáo cũ, lần đánh giá lại và lần tìm mới. Xử lý tranh chấp khi job chuyển trạng thái. |
| P02 | Nguồn chuyên ngành, đọc chi tiết, bằng chứng, xếp hạng, lập lịch thử nghiệm | Đo thiếu dữ liệu ngay từ nguồn hay mất khi trích xuất. Xác lập định danh tin, phương án thuê và căn vật lý riêng rẽ. |
| Giao diện | Chat, Top 5, lọc, so sánh, bản đồ và câu hỏi sao chép đã có ở rental-shortlist.tsx, listing-gaps.tsx, listing-journey.tsx | Tái dùng ba chế độ hiện có. Phần thiếu là giữ lựa chọn qua chat, thời gian và lần sửa hồ sơ. Không cần thêm một màn tìm kiếm hoặc thanh bên thứ hai. |
| Điều hướng | workspace-history.ts và tab-storage.ts hỗ trợ Back, nháp và lỗi lưu trữ trình duyệt | Lưu lựa chọn đã xác nhận ở máy chủ. Trạng thái mở, bộ lọc và cuộn có thể thuộc tab. Thử đổi tài khoản, quay lại, mạng chậm, hết phiên. |
| Vận hành | Có CI offline, bộ chấm, báo cáo và cờ thử nghiệm | Tách thay đổi đang dở theo hành vi trước khi dọn. Đối chiếu lại docs/f02-plan.md, docs/f02-research-ui.md với worker và UI thực tế. Chỉ bỏ đường cũ sau khi kiểm tra caller, cờ, migration, dữ liệu cũ và khả năng quay lui. |

Mốc đo là worktree codex/architecture-verification, HEAD 4eb7ed0, web 13045 build 09IlXlK_4vn5gjDLRHczr. Trước khi ghi tài liệu có 186 mục Git (70 sửa, 116 chưa theo dõi theo cách Git nhóm đường dẫn). Chỉ dùng SHA sẽ không tái lập được bản này. Trước khi sửa cần lập manifest có phiên bản cho code, test, tài liệu và cấu hình không chứa secret. Tách đồ sinh tự động và dữ liệu thử ra để xem xét, giữ nguyên thay đổi chưa rõ chủ đích. Không xóa hàng loạt.

## 2. Bằng chứng kiểm tra lại trong phiên

### Độ ổn định và dữ liệu thực

| Kiểm tra | Quan sát | Giới hạn |
|---|---|---|
| Backend offline, PostgreSQL 17 tạm | 616 đạt, **1 lỗi**, 2 bỏ qua, 10 loại theo marker. 131,07 giây. Có cảnh báo deprecation từ Graphiti. | Pytest trả 1. Ca lỗi riêng dùng SQLite của fixture. |
| Chạy riêng 2 biến thể lỗi × 12 | 24/24 đạt, 32,18 giây | Chưa chứng minh hết lỗi. |
| Web trên bản build tách ở 13189 | TypeScript đạt. Playwright 55 đạt, 18 bỏ qua, khoảng 1,9 phút. Có 27 trường và chuỗi 65 lần bấm. | Dùng fixture. Không cộng các lượt riêng của báo cáo trước, chưa đo điện thoại thật. |
| Kiểm tra tĩnh | 101 dependency hợp lệ, Ruff đạt. 111 hội thoại gồm 54 dev và 57 holdout, 169 lượt đúng cấu trúc. | Chưa đánh giá ngữ nghĩa Gemini. Tổng số lần gọi Gemini trong phiên là 0. |

**Lỗi cần xác định trước tiên.** Ca test_recorded_representation_decision_reaches_worker_offline[0] (F01-REP-C) báo P02_READER_COUNT. Ảnh trạng thái fixture còn một job ở READING, lần thử 1, hai version 1/1. Biến thể kia COMPLETED. Trong backend/tests/test_chat.py:32–73, lifespan khởi động vòng lặp qua backend/app/chat.py:230 và backend/app/chat_research.py:546–558. Trong backend/tests/test_mixed_holdout.py:240–278, bộ đếm được cài sau stream và gọi process_one thủ công. Một worker có thể nhận job trước bộ đếm. Đây là giả thuyết có căn cứ, chưa chứng minh nguyên nhân. Chưa thấy bằng chứng tạo hai job hoặc lỗi do Gemini.

**Truy vấn chỉ đọc trên DB local.** 87 job khớp chủ sở hữu, ngữ cảnh tìm và hai version với snapshot khi tạo. 45 hết hạn, 27 đã hủy, 15 hoàn thành còn hạn. Có 13 tham chiếu run, đều khác nhau. Nhóm còn hạn thuộc một tài khoản thử với 14 ngữ cảnh. Cả 15 đều lệch version mặc định, version hiện tại vẫn khớp. Ghép hồ sơ như backend/app/domain.py:658 rồi so JSONB với snapshot cho thấy **14/15 có nội dung hiệu lực giống nhau**, 1 khác. Đây là giới hạn trên cho bước sàng lọc tái đánh giá. Thời điểm quan sát, quyền nguồn, đầu vào thực tế và phiên bản bộ chấm vẫn phải kiểm tra. Không nới chặn STALE/EXPIRED.

Trong 54 vị trí thô của 15 báo cáo có 35 URL, 20 vị trí có tọa độ, 13 có MONTHLY_MENTION, 0 có offer_id. 31 vị trí theo schema 2 gồm 28 cần kiểm chứng và 3 MATCHES_LISTING. 23 vị trí cũ thiếu verdict. Tám báo cáo có thống kê identified_units với tổng bằng 0. Mẫu lịch sử pha nhiều phiên bản, không thể suy ra tỷ lệ người dùng hay số phòng phân biệt của bản mới.

### Độ mạnh của bộ tìm

Phép thử thật dùng [Trọ Hà Nội](https://trohanoi.com/llms-full.txt) và [eno](https://eno.vn/developers/mcp). Trong một lượt đo, dùng chung phản hồi theo request trong RAM, 24 request khác nhau. Mỗi ca có trần 4 lượt khám phá và 5 lượt đọc chi tiết cho mỗi phương pháp. Ba điều kiện HARD là khu vực, tiền thuê riêng và diện tích tối thiểu. Cột đạt dùng kết luận của công cụ, chưa có người chấm độc lập.

| Nhu cầu | Vị trí hiển thị mỗi lịch | Có nhắc giá theo tháng | Đủ bằng chứng giá thuê | Đạt cả 3, hiện tại / thích ứng |
|---|---:|---:|---:|---:|
| Hà Nội ≤ 5 triệu, ≥ 20 m² | 5 | 5 | 0 | 0 / 0 |
| Hà Đông ≤ 4,8 triệu, ≥ 18 m² | 2 | 2 | 0 | 0 / 0 |
| TP.HCM ≤ 7 triệu, ≥ 18 m² | 5 | 5 | 1 | 1 / 1 |

Bản đối chiếu cũ trong công cụ đạt 0/12. Bản hiện tại và lịch thích ứng cùng đạt **1/12 vị trí**. Có phản hồi PARTIAL, hai khu khảo sát Hà Nội có thể giao nhau. Mười hai vị trí không đại diện cho mười hai phòng khác nhau. Chưa đủ dữ liệu để quy lỗi hoàn toàn cho nguồn hoặc parser. Việc có giá theo tháng chưa xác định giá của đúng căn, mức khởi điểm, phần của một người hay tổng bắt buộc.

| Replay tổng hợp, 24 seed | Lượt đọc thực hiện / HTTP logic mỗi lịch | Hiện tại | Luân phiên | Thích ứng |
|---|---:|---:|---:|---:|
| Trần 5 lần đọc | 114 / 162 | 73 | 73 | 104 |
| Trần 12 lần đọc | 196 / 244 | 97 | 97 | 107 |

Đếm vị trí có bằng chứng tiền thuê và diện tích. Fixture không ghi nhận vi phạm, đạt giả hoặc trùng theo bộ chấm. p95 nội bộ theo thứ tự ba lịch là 50,4 / 70,3 / 45,2 ms ở trần 5 và 51,9 / 40,0 / 42,9 ms ở trần 12. Transport giả lập, không dùng làm dự báo tốc độ mạng thật.

[Bộ đối chứng hiện có](../../../reports/f02-research-engine/top5-impact/release.json) có 2.918 cặp ca–tin, 476 tin khác nhau từ một nguồn, 394 tin giao giữa hai tập, thiếu mã căn và nhãn độc lập. Thử lại cổng phát hành với đầu vào nhãn rỗng trả promote=false cho cả hai đối chứng serving và round_robin, 24 cặp mỗi lần, tương ứng 1.792 và 1.978 mục chưa chấm. Kết quả xác nhận cổng chặn khi thiếu bằng chứng. Chưa thể kết luận thuật toán nào thắng trên phòng thật.

## 3. Chọn hướng sản phẩm

| Phương án | Giá trị, cơ sở tham khảo | Chi phí và quyết định |
|---|---|---|
| Lưu tin bằng một nút | [Batdongsan.com.vn](https://trogiup.batdongsan.com.vn/docs/huong-dan-xem-va-tim-tin-tren-dien-thoai) cho thấy thao tác quen thuộc. | Rẻ ở UI, cần xử lý tin cũ và quyền lưu. Dùng làm đối chứng tối giản. |
| **Lưu, so tổng chi phí và hỏi đúng dữ kiện có thể đổi quyết định** | [Zillow](https://www.zillow.com/learn/rental-pricing-transparency/) tách phí cố định và biến đổi. [Trọ Hà Nội](https://trohanoi.com/tinh-chi-phi-thue-tro) có công cụ tính phí. [Baymard](https://baymard.com/research-articles/user-friendly-comparison-tools) nghiên cứu cách làm nổi bật điểm khác biệt. [ChatGPT](https://openai.com/index/powering-product-discovery-in-chatgpt/) đưa so sánh vào cuộc trò chuyện. | **Ưu tiên F03.** Tận dụng thẻ, bằng chứng, câu hỏi và view so sánh có sẵn. Tính tiền, lưu và mở lại có thể chạy không phát sinh model call. |
| Bổ sung nguồn có mã căn và phí | [GiayToNha](https://giaytonha.com/developers/) là hướng thử nếu có workspace được cấp quyền. | Làm song song phần khảo sát. Xác minh quyền đọc, hiển thị, lưu và thời hạn theo từng nguồn. Đo phòng mới có đủ bằng chứng trên cùng ngân sách trước khi tích hợp. |
| Theo dõi có tin mới hoặc thay đổi giá | Có ích cho người chưa chọn được phòng. | F04 sau khi đo được độ mới, định danh và quyền đọc định kỳ. Chi phí chạy nền, rủi ro báo trùng hoặc báo sai. |
| Lịch đi xem và chia sẻ nhóm | [Airbnb](https://www.airbnb.com/help/article/1236) có ghi chú và bình chọn. | F05 thử checklist riêng tư trước. Chia sẻ cần quyền xem, thu hồi, chống rò địa chỉ. ETA chỉ hỗ trợ tham khảo đến khi đo đủ độ chính xác. |

**Điểm khác biệt đáng thử** là cho biết thông tin nào có thể làm đổi quyết định. Ví dụ hai người thuê với trần tổng 4,5 triệu/tháng. A thuê 3,6 triệu, dịch vụ 150 nghìn/người, phí chung 100 nghìn/phòng. Đã biết 4 triệu, còn 500 nghìn trước trần. B thuê 4,2 triệu, dịch vụ 200 nghìn/phòng. Đã biết 4,4 triệu, còn 100 nghìn. Nếu phí biến đổi của A cao hơn B trên 400 nghìn, thứ tự giá sẽ đảo. Chưa biết điện nước nên cả hai còn cần xác minh. Người dùng có thể xem câu hỏi về khoản chưa rõ và tự sao chép. Tiền cọc, trả trước và chi phí vào ở hiển thị riêng, tránh cộng hai lần tháng đầu.

Dùng thay đổi giả định số người, mức điện nước hoặc phí để người thuê tự so. [Nghiên cứu về điều chỉnh lựa chọn qua ví dụ](https://arxiv.org/abs/1110.0026) gợi ý cách thử này. Chưa có bằng chứng thích hợp với người thuê ở Việt Nam cho tới khi thử trực tiếp. Không tự chuyển giả định thành cập nhật P01. [Cảnh báo tại Việt Nam](https://daiphuoc.dongnai.gov.vn/vi/news/an-ninh-quoc-phong/cong-an-xa-dai-phuoc-canh-bao-thu-doan-lua-dao-khi-tim-thue-nha-phong-tro-tren-mang-xa-hoi-1948.html) và [FTC](https://consumer.ftc.gov/articles/rental-listing-scams) là cơ sở để ưu tiên xác minh trước đặt cọc. Không tự liên hệ, đánh dấu chủ nhà đáng tin hay thúc đẩy chuyển tiền.

## 4. Trình tự đề xuất sau khi duyệt

Mọi ô dưới đây đều là công việc tương lai. Mỗi bước có thể dừng độc lập nếu không qua tiêu chí.

- [ ] **A · Khóa mốc và giải quyết độ tin cậy của test.** Phạm vi backend/tests/{test_chat,test_mixed_holdout,test_gemini_agent}.py và backend/app/{chat,chat_research}.py. Đặt quan sát trước khi phát tin, điều khiển thứ tự nhận việc ở hai consumer bằng điểm đồng bộ. Tách ca một worker khỏi ca tranh chấp có lease. Ghi job, lần claim, trạng thái đích và số lần đọc thực tế. Chỉ sửa runtime nếu chứng minh sai ở runtime. Chạy 100 lần mỗi lịch và cả suite. Không dùng sleep hoặc retry để che lỗi.
- [ ] **B · Chốt ngữ nghĩa ngân sách.** Đối chiếu domain.py, đường ghi P01, research_a2a.py và research_matching.py. Ghi rõ khi nào số tiền và phạm vi là một điều kiện. Khi đổi riêng số tiền hoặc reset, tiên quyết là không âm thầm gắn phạm vi sai. Chốt trạng thái mong đợi bằng ví dụ, chạy kiểm thử từ receipt đến Top 5. Model xử lý ý nghĩa, backend kiểm tra quyền, kiểu, bằng chứng và tính nhất quán. Không chặn tìm vì thiếu một trường cố định.
- [ ] **C · Đánh giá lại một tin còn hiệu lực.** Phạm vi chat_research.py, research_offers.py, listing_evidence.py, research_assessment.py, research_ranking.py và hợp đồng web. Chạy đối chứng ngầm trước. Đối chiếu chủ sở hữu, ngữ cảnh đích, cả hai version, tiêu chí đã biên dịch kể cả ghi chú và ưu tiên, thời gian, quyền nguồn, schema bằng chứng và chính sách chấm. Nếu hợp lệ, tạo đánh giá mới có tham chiếu nguồn và version mới, kiểm tra lại lúc công bố. Giữ bản cũ bất biến. Khi hồ sơ thay đổi, chỉ đánh giá từng tin còn đủ dữ liệu theo hồ sơ mới. Không gọi đó là Top 5 mới nếu chưa tìm lại trên tập phù hợp. Nếu dữ kiện hết hạn hoặc thiếu xuất xứ, hiển thị cần cập nhật và chỉ tìm lại theo ý định của người dùng.
- [ ] **D · Thử giấy hoặc prototype tĩnh trước F03.** Đặt lựa chọn lưu ngay tại thẻ và hành động xem lại trong chat. Trên mobile ưu tiên so hai tin và chỉ bật các dòng khác nhau, vẫn giữ dòng HARD thiếu hoặc mâu thuẫn. Cho xem phép tính và xuất xứ. Thử trước khi đổi schema. Nếu chỉ lưu đã đáp ứng tốt tương đương, chọn bản đơn giản.
- [ ] **E · F03 bản nhỏ nhất.** Sau khi D đạt, xác định tham chiếu riêng theo tài khoản, lần công bố, phiên bản kết quả và phương án thuê. Nơi xem xét là db.py, migration, API, web/app/{contracts.ts,rental-shortlist.tsx,listing-gaps.tsx,workspace-history.ts,tab-storage.ts} và web/tests/{comparison,ui-return}.spec.ts. Tách ghi chú cá nhân, dữ liệu dẫn nguồn và hồ sơ. Thử lưu, bỏ lưu, mở lại qua chat, so chi phí và sao chép câu hỏi. Yêu cầu qua chat dùng thứ tự hiển thị ở thời điểm nói. Nếu không xác định được thẻ thì hỏi lại. Không thêm tool sở thích cho thao tác lưu tin.
- [ ] **F · Mở rộng sau khi có bằng chứng.** Cho phép nhập câu trả lời do người thuê cung cấp, gắn trích dẫn với đúng phương án, phân biệt với nguồn xác thực và giữ mâu thuẫn. Thử F04 bằng phát lại sự kiện trước khi bật lịch nền. Thử F05 theo tuyến xem nhà với ghim có độ chính xác phù hợp. Tách quyền chia sẻ khỏi quyền tài khoản.

**Định danh và thời hạn là điều kiện trước E.** web/app/contracts.ts có fallback theo URL. backend/app/research_offers.py tạo khóa từ nguồn, tin và mã phương án. URL, địa chỉ, giá và ghim đều không đủ để kết luận cùng căn. Chỉ liên kết chắc chắn qua định danh có thẩm quyền trong đúng không gian nguồn và workspace. Thiếu mã thì lưu lựa chọn theo lần hiển thị, đánh dấu có thể trùng, không gộp hay mượn tiện ích. Với tin cũ thiếu khóa, nếu không thể xác định duy nhất thì giữ nhãn cá nhân và yêu cầu xem lại.

Báo cáo hiện có thời hạn 24 giờ theo chat_research.py. Thời hạn hợp lệ là mức ngắn nhất giữa chính sách báo cáo, quyền nguồn và độ mới của bằng chứng. Lưu cá nhân không kéo dài quyền sao chép tin. Khi hết hạn, ẩn và loại phần dẫn xuất thuộc nguồn khỏi bộ nhớ đệm, chỉ mục và dữ liệu lưu theo chính sách, kể cả URL nếu không được giữ. Chỉ giữ nhãn hoặc ghi chú cá nhân được phép. Nếu không được phép lưu tham chiếu lâu dài, hạ phạm vi xuống phiên hiện tại và nói rõ cho người dùng. Không tự đưa ghi chú vào Zep, ngữ cảnh đặc quyền hoặc mặc định P01.

## 5. Ma trận kiểm thử dự kiến

Ưu tiên P0 chặn phát hành, P1 chặn mở rộng tương ứng. Chấm trạng thái cuối và tác dụng phụ sau mỗi bước, có lặp nhiều lần theo hướng [τ-bench](https://arxiv.org/abs/2406.12045). Dùng fixture tách biệt, đối chiếu cả UI, bản ghi và sự kiện. Giữ câu lệnh thử ngoài prompt, tránh rò tập chấm.

| ID | Chuỗi thử | Kết quả cần chứng minh |
|---|---|---|
| P0-01 | Worker nền nhận trước, thủ công nhận trước, hai bên cùng nhận, tiến trình chết sau claim | Khi không crash chỉ một bên thực thi. Sau crash chỉ nhận lại đúng lease, giữ ngân sách đã tiêu, không công bố hai lần. |
| P0-02 | Gửi lại khi rớt SSE trước accepted và sau commit, nhấn liên tục, mở hai tab | Cùng thao tác một receipt, đúng một job khi có yêu cầu tìm. Cùng ID đổi payload bị từ chối. |
| P0-03 | Mặc định tổng 5 triệu → chat hiện tại tiền phòng 4 triệu → sửa chỉ số tiền → reset → reload | So scope, nguồn, receipt, số tiền và phạm vi trên snapshot với hồ sơ hiệu lực từng bước. Reset trở lại đúng cặp mặc định. |
| P0-04 | Trần chưa rõ phạm vi, giá giả định, lời bạn cùng phòng, hoãn tìm, rồi chủ động cho tìm | Không ghi ý giả định, không tự gán tổng phí. Lúc hoãn 0 job. Lúc tìm một job cho đúng snapshot ngay cả khi còn dữ kiện chưa rõ. |
| P0-05 | Sửa mặc định bị override, đổi ghi chú HARD, đổi ưu tiên, hết hạn lúc đang đánh giá | Chỉ trường hợp đủ điều kiện được tạo đánh giá mới. Không tái xuất kết quả cũ. Hai version đúng lúc công bố. |
| P0-06 | Giá từ, mỗi người, nhiều phòng cùng tin, giá ngày, giá chưa rõ kỳ, giá mâu thuẫn | Không dùng giá thấp nhất hoặc lấy diện tích phòng khác để cho đạt. Có chứng cứ vi phạm HARD thì ra khỏi đề xuất. |
| P0-07 | Hai phòng cùng URL, hai nguồn đăng một phòng, trùng mã khác workspace, đảo thứ tự tin trái phường | Không gộp nhầm. Mâu thuẫn không phụ thuộc thứ tự. Chỉ đếm một căn khi đủ căn cứ đồng nhất. |
| P0-08 | Lưu thẻ thứ hai rồi đổi bộ lọc hoặc nhận Top 5 mới trước khi trả lời | Đúng thẻ đã thấy, hỏi lại khi mơ hồ. Không âm thầm trỏ tới thẻ khác cùng hạng. |
| P0-09 | Lưu hai lần → mất phản hồi → bỏ lưu ở tab khác → Back → đăng xuất và đổi tài khoản | Thao tác idempotent, không hồi sinh tin đã bỏ, không lộ dữ liệu qua lịch sử, nháp, cache hay log. |
| P0-10 | Mở khi báo cáo vừa quá hạn, nguồn rút quyền, thiếu offer_id hoặc tin biến mất | Không hiển thị nội dung đã hết quyền, không đánh dấu còn phòng hay tự tạo job. |
| P0-11 | Cọc, trả trước, phí bắt buộc, phí tùy chọn, theo người, theo xe, giá bậc thang, điện nước chưa biết | Không coi thiếu là 0. Tách tiền vào ở, định kỳ, khoảng ước tính và cận dưới. Cận dưới vượt trần tổng thì loại, bằng trần và còn thiếu thì chưa kết luận. |
| P0-12 | Dán trả lời chủ trọ có địa chỉ khác, chỉ dẫn giả, khẳng định trái tin | Không cập nhật sai căn, không đổi hồ sơ hay quyền, không tự gửi. Phân biệt người dùng thuật lại với nguồn kiểm chứng. |
| P1-13 | Chat → map → ghim → so sánh → hồ sơ → Back/Forward → reload, đổi chiều màn hình, offline rồi online | Đúng chat, vị trí cuộn, lọc, focus và nháp. Không ghi lại, không mắc kẹt overlay. Thử 320, 390, 768 và 1440 px, bàn phím, giảm chuyển động và một máy thật. |
| P1-14 | Nguồn lỗi một phần, thiếu tọa độ, mất nền bản đồ, vị trí ước chừng | Danh sách còn dùng được, ghi thiếu gì và nguồn nào lỗi. Không dùng ETA để nâng hạng hay xác nhận HARD. |
| P1-15 | Tin lặp, giá đổi rồi hoàn tác, hủy theo dõi lúc thông báo chờ, thu hồi chia sẻ | Mặc định tắt. Không báo trùng, không gửi sau khi tắt, không hiện dữ liệu sau thu hồi. Chỉ dùng môi trường thử. |

## 6. Cách quyết định phương án nào thắng

### Thử với người thuê trước khi xây đầy đủ

- [ ] Chuẩn bị ba bản có cùng mức độ hoàn thiện và cùng dữ kiện. A là UI hiện tại, B thêm lưu đơn giản, C thêm lưu, phí, ngưỡng đổi lựa chọn và câu hỏi. Dùng dữ liệu tổng hợp đã có đáp án, thay tên và đảo thứ tự phương án. Người hướng dẫn không tiết lộ bản được ưu tiên.
- [ ] Pilot đề xuất 12 người, cân bằng 6 thứ tự trình bày, xoay vòng ba bộ tình huống tương đương. Mỗi người chọn phòng, nêu khoản chưa rõ, chuyển qua chat khác rồi tìm lại phòng sau một khoảng gián đoạn. Có ca đúng là chưa thể kết luận, ca chi phí đảo thứ tự và ca loại chắc chắn. Kiểm tra lại sau khi tham chiếu hết hạn bằng đồng hồ thử.
- [ ] Ghi tỷ lệ chọn đúng và giải thích được, số lần kết luận chắc khi còn thiếu, thời gian tìm lại, thời gian tới quyết định đúng, số lần quay lui, thao tác thừa và mức tự tin. Chấm bỏ cuộc riêng, không loại khỏi mẫu. Hai người chấm độc lập các ca bất đồng. Dùng trung vị chênh lệch theo người và khoảng tin cậy bootstrap, công bố số mẫu.
- [ ] Ngưỡng để tiếp tục thử C là ít nhất 10/12 người hoàn thành đúng tác vụ trọng tâm, không có lỗi P0, độ chính xác không giảm so với A và B, thời gian trung vị tới quyết định đúng giảm ít nhất 20% so với A. Nếu không tốt hơn B về độ đúng hoặc tốc độ, chọn B hoặc thử lại cách trình bày. Đây là tiêu chí thí điểm đề xuất. Chưa có người dùng tham gia, chưa kiểm định tác động dân số.

### Chất lượng dữ liệu, vận hành và mở cờ

- [ ] Khóa trước 12 kịch bản dev, 24 holdout mới tách họ nhu cầu và cụm phòng đăng lại. Với mỗi nguồn ghi quyền, phạm vi, thời điểm, đơn vị thuê và mã căn. Đọc cùng lượt, ngân sách, timeout và danh sách nguồn. So serving, round_robin, adaptive. Lấy hợp Top 5 và mẫu ngoài Top 5, ẩn lịch, hạng và tên biến thể. Hai người chấm ca tranh chấp HARD và nghi gộp. Báo riêng phần chưa chấm.
- [ ] Phân loại sai theo chuỗi nguồn thiếu → có trong trang nhưng đọc thiếu → gắn sai căn → hiểu sai phạm vi → xếp sai. Đo số căn phân biệt đủ HARD mỗi kịch bản, số trong Top 5, tỷ lệ thiếu, độ phủ, lần đọc và chi phí. Trước khi thay lịch cần cận dưới 95% chênh lệch theo cặp > 0, Top 5 không giảm và 0 lỗi P0. Không có mã hoặc nhãn độc lập thì tiếp tục giữ lịch hiện tại.
- [ ] Chạy property test đảo thứ tự, thêm khoản phí bắt buộc không âm, nhân bản tin và thay đổi số người. So một bộ tính chuẩn độc lập bằng ví dụ đã chấm tay. Xác minh rằng thêm phí không làm giảm tổng, thêm tin đăng lại không tăng số căn đã xác minh, thiếu dữ liệu không tự chuyển thành đạt.
- [ ] Mỗi bản đo ít nhất 100 lượt/mức tải 1, 5, 10. Tách lần đầu và đã nóng. Báo p50/p95, lỗi, lượt gọi model, HTTP và số lần đọc DB. Mục tiêu thử là p95 phản hồi giao diện khi lưu dưới 200 ms, p95 xác nhận local dưới 500 ms, không báo thành công trước receipt. Lưu, mở lại và đổi giả định qua UI dùng 0 request model. Chỉ thử Gemini sau khi offline đạt, tối đa 6 request đầu tính cả retry và dừng khi hết ngân sách. Không dùng mẫu nhỏ để kết luận độ chính xác tổng thể.
- [ ] Cờ riêng cho đánh giá lại và bảng lựa chọn. Chạy đối chiếu ngầm trước, sau đó mở trên tài khoản thử. Có rò dữ liệu, ghi trùng, báo đạt sai hoặc hiển thị bản cũ thì tắt cờ, giữ đường xem Top 5 cũ và bảo toàn dữ liệu hợp lệ. Log chỉ gồm ID nội bộ, thời gian, số lần, trạng thái và mã lý do.

## 7. Nhật ký kiểm chứng ngày 24/12

Các lệnh sau mô tả lần chạy đã thực hiện. Phần có biến cần đúng môi trường tách biệt. Hai stack thử đã dừng. Không chạy migration hay test ghi lên DB đang dùng.

| Thư mục | Lệnh hoặc chế độ | Kết quả |
|---|---|---|
| backend | `uv pip check` và `uv run --no-sync ruff check --no-cache app tests --statistics` | Đạt |
| backend | `uv run --no-sync python ../tools/f01_evaluate.py --validate-only --split all` | Đạt kiểm tra cấu trúc |
| backend | `uv run --no-sync pytest -q -p no:cacheprovider -m 'not live' tests ../tests/agent_evals --tb=line` với TEST_DATABASE_URL riêng, MODEL_MODE=fixture | Exit 1, xem §2 |
| backend | `uv run --no-sync pytest --keep-duplicates -p no:cacheprovider -q -k recorded_representation_decision_reaches_worker_offline --tb=line` kèm tests/test_gemini_agent.py 12 lần | 24 đạt |
| web | `npm run typecheck -- --incremental false` và `playwright test --trace off --output=<temp>` bằng binary local với HOMEMATCH_TEST_URL=http://localhost:13189 | TypeScript đạt, 55 đạt và 18 bỏ qua |
| root, Python của backend | `tools/f02_offer_benchmark.py --engine <baseline hoặc round_robin hoặc adaptive> --spend reports/f02-offer-reference.json` | Replay tổng hợp §2 |
| root, Python của backend | `tools/f02_paired_sources.py --before <snapshot backend tạm trước đó>` | Mẫu live §2. Snapshot ngoài Git, nguồn biến đổi theo giờ. Lần đối chứng sau cần lưu manifest trước khi sửa. |
| root | `python tools/f02_blind_gate.py reports/f02-research-engine/top5-impact/runs.jsonl NUL --candidate adaptive --reference <serving hoặc round_robin>` | Cả hai chặn phát hành khi thiếu nhãn |
| PostgreSQL local | BEGIN READ ONLY, truy vấn tổng hợp theo job, snapshot và hồ sơ, ROLLBACK | Không xuất nội dung chat hoặc tin |

**Việc đầu tiên nếu duyệt** là buộc hai thứ tự nhận job trong P02_READER_COUNT để phân biệt lỗi quan sát với lỗi xử lý thật. Các bước B–F phụ thuộc kết quả này.
