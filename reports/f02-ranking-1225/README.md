# F02 · Kiểm chứng khả năng tìm đủ và chọn đúng, 25/12/2026

**Quyết định giữ bản thử sau cờ `F02_READER_POLICY=coverage`.** Dùng với engine normalized và reader Qwen local. Chưa thay mặc định. Bản thử tăng độ phủ nhưng có thể mất cơ hội xác minh sâu giá thuê. Không có phép so trực tiếp với ChatGPT hay Gemini Deep Research.

## Nguyên nhân và cách sửa

- Nhóm sàng lọc có sáu chỗ. Trước đây nếu còn 14 tin, hai lượt model còn lại vẫn có thể dành cho một tin trong nhóm đầu. Ca dev có ba tin đúng ở cuối, lần đầu bị ReadTimeout. Recovery tiêu cả hai lượt trên nhóm đầu và bỏ sót cả ba. Thử đọc liên tiếp tăng độ phủ nhưng lọt cả mặt bằng kinh doanh và căn đã cho thuê.
- [Hàng đợi](../../backend/app/research_queue.py) chia theo chứng cứ và độ dài, giữ mã tin ổn định. Với hơn sáu ứng viên đủ điều kiện, hai lượt đầu kiểm tra theo nhóm dùng kết luận ngắn. Lượt cuối đảo thứ tự, đọc lại nguyên mô tả mà không kèm tiêu đề, giá trên thẻ hay kết luận lượt trước. Loại trường hợp sai đối tượng thuê, đã rút và thiếu đối chiếu. Mỗi lần gọi vẫn tối đa 3.000 ký tự nội dung trong gói sàng lọc và 240 token đầu ra, tối đa ba lần gọi. Số tin trong gói kết luận ngắn có thể lớn hơn sáu, gói kiểm tra lại vẫn tối đa sáu. Chưa chứng minh chi phí token thực tế bằng nhau.
- Các trường hợp không đủ dữ liệu để đọc theo nhóm vẫn cần xem xét. Danh sách chưa kiểm tra hết được ghi nhận riêng. Không nhập nhằng tin đăng với căn vật lý.
- [Xếp hạng](../../backend/app/research_ranking.py) từng bỏ cả tin đã kiểm tra đối tượng thuê nếu người dùng chỉ đặt trần tiền phòng mà chưa có tiêu chí nào PASS. Cho phép gợi ý với giá niêm yết trong trần, đã đọc chi tiết, có bằng chứng về phạm vi thuê, không mâu thuẫn và còn khoảng trống RENT_BASIS. Giữ NEEDS_VERIFICATION, không khẳng định giá cả phòng hay còn trống.
- [Đọc chi tiết](../../backend/app/research_intelligence.py) gỡ kết luận tạm khi lượt sau cho biết cơ sở giá không rõ hoặc mâu thuẫn. Test gián đoạn xác nhận sau khi mất lượt đầu, worker tiếp tục đúng nhóm còn lại, không đổi mã tin hay làm mới ngân sách. [14 ca hồi quy](../../backend/tests/test_screen_coverage.py).
- Phương pháp tham khảo gồm [đọc và tìm lặp của Gemini](https://ai.google.dev/gemini-api/docs/deep-research), [BrowseComp của OpenAI](https://openai.com/index/browsecomp/) và [nghiên cứu hiệu ứng vị trí trong ngữ cảnh dài](https://arxiv.org/abs/2307.03172). Các nguồn này gợi ý phép thử. Kết luận cho HomeMatch dựa trên đo tại chỗ.

## Chấm theo tin trong nhóm có nhãn

Các mẫu dùng cùng giá thẻ 3,5 triệu và căn hộ mẫu, tối đa 4 triệu, qua scheduler và model local thật. Người chấm ở đây là script với nhãn tổng hợp do tác giả bộ thử đặt trước. Model không thấy nhãn. Chưa có người chấm độc lập. Mỗi ID trong nhóm là một tin riêng. Precision là số tin đúng chia số hiển thị, recall là số tin đúng hiển thị chia số đúng trong đầu vào. Tính gộp các nhóm, không tính thiếu chỗ trong Top 5 là sai. Không suy rộng thành recall thị trường hay precision của HARD.

| Giai đoạn | Trước | Bản thử | Cách dùng |
|---|---|---|---|
| [34 tin](cohorts.py) | 2 đúng, 3 sai, 7 sót | Đọc nối tiếp 6 đúng, 4 sai. Có kiểm tra lại 9 đúng, 0 sai | Đã dùng để phát triển |
| [37 tin](fresh.py) | 4 đúng, 3 sai, 6 sót | 10 đúng, 1 sai, 0 sót. Sau sửa 10 đúng, 0 sai | Lộ lỗi giá khởi điểm. Lần chạy lại là regression |
| [19 tin mới](followup.py) | 3 đúng, 3 sai, 3 sót | 5 đúng, 0 sai, 1 sót | Hai nhóm mới, sáu lần gọi mỗi bản. Bỏ sót nhà gác xép có lối đi chung, lượt kiểm giá trả REJECT. Chưa xác định vì sao model từ chối |
| [Mất lượt đầu](lost-first.jsonl) | 11/11 ở lần chạy bình thường | 11/11 khi cưỡng bức mất phản hồi đầu và dùng Qwen cho phần còn lại | Lỗi tức thời có kiểm soát, không mô phỏng độ trễ mạng |

Trên 19 tin mới, **precision 50% → 100%, recall 50% → 83,3%**. Chỉ có năm tin được trả về ở nhánh thử. Cả năm vẫn cần xác minh giá. Không có cơ sở thống kê để khẳng định ưu thế tổng quát. Bộ cũ từng xác nhận nhầm tin tính theo người trong nhóm phát triển.

## Nguồn thật

[Đo ghép cặp](public-paired.jsonl) với cùng giới hạn 8 lượt khám phá, 20 lượt chi tiết, 3 lượt model, 45 giây. Trần 4 triệu. Dùng chung phản hồi HTTP trong RAM cho cùng yêu cầu trong từng ca, đổi thứ tự giữa các ca. Lượt thứ hai có lợi về cache, không lấy thời gian để kết luận nhanh hơn. Nguồn trả thành công gồm eno.vn, Hausto và Trọ Hà Nội. Không lưu mô tả, tên riêng hoặc thông tin liên lạc vào báo cáo.

| Phạm vi | Lượt đọc mỗi bản | Số tin trước → thử | Đủ HARD theo hệ thống trước → thử |
|---|---:|---:|---:|
| Bỏ lọc vùng | 23 | 0 → 5 | 0 → 0 |
| Cầu Giấy, Hà Nội | 27 | 4 → 5 | 1 → 0 |
| Đống Đa, Hà Nội | 19 | 4 → 5 | 1 → 0 |

15 là lượt hiển thị qua ba truy vấn. Chưa xác nhận chúng là 15 phòng riêng biệt. Cả 15 thiếu bằng chứng giá thuê cả căn. Số đủ HARD là kết luận của hệ thống, chưa được phúc kiểm. Thử nghiệm đo độ phủ, không dùng kết quả này làm nhãn đúng. Các phép đo ghép cặp và E2E ban đầu diễn ra trước chỉnh hướng dẫn về mức tiền tối thiểu và trước khi tách cờ coverage. Giữ nguyên đầu ra gốc.

## E2E và các nhánh lỗi

Chạy trên hm-final25 cổng 13482 và hm-rclive25 cổng 13483 với PostgreSQL và FalkorDB tách biệt. Seed 792557, 65 thao tác hỗn hợp, 26 biến thể điều khiển và 27 nhãn catalog. Playwright mặc định 61 qua, 20 bỏ qua. Bật riêng tám ca nguồn thật, hai scope, cách ly, A2A, thay hồ sơ, hủy, bản đồ, mở lại, cả tám qua. Chạy thêm 11 ca live với Gemini 3.1 Flash Lite. Ba ca qua gồm hoãn yêu cầu kể lại, khôi phục hồ sơ và Stop. Tám ca quá hạn gồm yêu cầu tìm ngay, ba phạm vi chi phí, ghi hai scope, memory xuyên hội thoại và hai nhánh chờ tìm.

Ca thứ 81 cần một run đã lưu thứ tự loại nhà. Thử tạo run thật từ UI, cũng quá hạn trước khi có receipt nên chưa đủ đầu vào chạy kiểm tra replay. Tổng 72 qua, 8 lỗi, 1 chưa chạy. Bộ 61 ca và lượt Gemini chạy trước khi tối ưu P02, 8 ca nguồn thật được chạy lại. Tổng cộng 11 HTTP attempt cho model chat theo agent_runs, gồm 9 FAILED MODEL_DEADLINE, 1 COMPLETED, 1 CANCELLED. Chín lượt lỗi có một lần gửi mỗi lượt, chưa có HTTP status trong trace, chưa tới P02. Không suy diễn 429 hay 503. Chưa phân biệt được dịch vụ, mạng và độ trễ của yêu cầu thực tế. Không tăng timeout hay xoay key.

## Kiểm chứng và chạy lại

- Nhánh main tại a1b8ea3 có thay đổi chưa commit từ trước. Bản vá ngược (tệp `before.patch` ở mốc Git local `fc9948de`) và [hash sau chuẩn hóa LF](comparison.json) cho bốn file ứng dụng đổi ở lượt này. Để dựng lại mốc trước, sao chép thư mục backend/app thành e0backend/app vào thư mục tạm **ngoài repo**, dùng git apply với đường dẫn tuyệt đối tới before.patch khi đang ở e0backend. Kiểm tra bản vá bằng `git apply --check --directory=backend reports/f02-ranking-1225/before.patch` tại gốc repo, exit 0. Tránh áp dụng trực tiếp vào mã đang làm việc.
- Trong backend với PostgreSQL 17 tạm, `python -m pytest -v --tb=short -p no:cacheprovider -o faulthandler_timeout=40 tests ../tests/agent_evals -m "not live" -rs` qua 952, loại 13 live, 2 cần FalkorDB. Bật riêng HOMEMATCH_TEST_FALKORDB=1 và GRAPHITI_HOST trỏ DB tạm. `python -m pytest -q -p no:cacheprovider --tb=short tests/test_memory.py -k "local_graphiti_retrieval or recall_distinguishes"` qua 2, có cảnh báo Pydantic từ Graphiti. Ruff check và format --check qua 110 file gồm app, tests và thư mục báo cáo này.
- Trong web, `npm.cmd run test:e2e` mặc định. Với LIVE_RENTAL_SOURCES, ISOLATED_F02_STACK và LIVE_MAP_PROVIDERS bật riêng, chạy `npm.cmd run test:e2e -- -g "reads attributed Hanoi leads|two scoped receipts|routes between selected Hanoi|cancel, switch history|cancel a source job|actual publisher observations|a live search outside Hanoi|a changed profile reassesses"`. Với LIVE_CHAT_RESEARCH, LIVE_COST_SCOPE, LIVE_PENDING_SEARCH, LIVE_HOME_AUDIT và FalkorDB cô lập, chạy nhóm chat-research, cost-scope-live, pending-search, live-audit với tên 11 ca ở trên, exit 1.
- Trong gốc repo, dùng Python của backend với PYTHONPATH gồm backend, backend/tests và tools. Dùng `F02_READER_POLICY=coverage` cho ứng viên, `compact` và đường dẫn e0backend thay cho backend ở mốc trước. Các lệnh local đã chạy gồm `python reports/f02-ranking-1225/cohorts.py --port 17827 --split holdout`, `python reports/f02-ranking-1225/fresh.py --port 17827`, `python reports/f02-ranking-1225/followup.py --port 17827`, `python reports/f02-harness-1225/challenge.py --port 17827 --mode timeout`. Đọc nhãn trong script, không gửi nhãn cho model. Phép đo followup chạy trước thay đổi cuối về hạ kết luận khi lượt đọc chi tiết bất đồng. Các nhóm coverage trong phép đo đó đi qua nhánh nhiều trang, không gọi bước đọc chi tiết này.
- Phép đo có truy cập nguồn công khai dùng `python reports/f02-ranking-1225/paired.py --live --before <e0backend> --port 17827 --ceiling 4000000 --area "-" --area "Cầu Giấy, Hà Nội" --area "Đống Đa, Hà Nội"`. Mỗi cặp chỉ dùng chung phản hồi trong bộ nhớ. Tại thư mục báo cáo chạy `python score.py followup-before.jsonl followup-coverage.jsonl` để chấm lại không gọi model. Dùng cùng lệnh với fresh-before và fresh-audit để xem phép đo chưa sửa giá khởi điểm.
