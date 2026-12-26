# Kiểm tra liên tính năng HomeMatch ngày 26/12/2026

Bản làm việc trên main, nền v10 `7867f03`, chạy tách khỏi dữ liệu người dùng. PostgreSQL 17, Docker Desktop, Next.js, Playwright. Dùng localhost 13073 và 13079 cho kiểm thử. Bật `F02_DECISION_SUPPORT=1` ở môi trường thử. Không thay đổi cấu hình cổng 3030.

## Kết quả F02

Tám ca Playwright với nguồn thật đều qua. F01 dùng fixture ở nhóm này. Reader dùng máy chủ local, Photon và Valhalla dùng cho tuyến được chọn, ma trận dùng dữ liệu OSM local. Bao gồm đổi chat trong lúc đọc, hủy và mở lại lịch sử, đánh giá lại khi hồ sơ thay đổi, đi ngoài Hà Nội, chuyển tin trên bản đồ và thử phương án mà vẫn giữ nguyên hồ sơ.

| Lượt đã hoàn thành | Vị trí trong danh sách | Đạt HARD theo dữ liệu đã lưu |
| --- | ---: | ---: |
| Đống Đa, 2 lượt | 10 | 10 |
| Đà Nẵng | 1 | 1 |
| Hà Đông, Hà Nội | 3 | 2 |
| Cầu Giấy | 5 | 5 |
| Tìm rộng | 5 | 0 |
| Hai Bà Trưng với trần ban đầu 1 triệu | 0 | 0 |
| Thử trần 3,8 triệu một lần | 1 | 1 |

Số liệu từ JSONB của 8 job hoàn thành. Bốn job hủy được tính riêng. Mỗi lượt kết thúc khi hết ngân sách, không có kết luận đã khảo sát hết nguồn. Không đếm 25 vị trí là 25 căn khác nhau. 19 vị trí được bộ đối chiếu gắn MATCHES_LISTING. Đọc lại từng finding không thấy HARD có trạng thái DIFFERS lọt danh sách hay HARD thiếu PASS trong nhóm MATCHES_LISTING. Đây là kiểm tra nhất quán nội bộ, chưa xác nhận thực địa. 10/25 vị trí có ghim, 20/25 có cận dưới chi phí, 0/25 có bằng chứng tổng chi đầy đủ. Thời gian đi lại chỉ để tham khảo.

Trên lượt bản đồ, có 3/5 tin có ghim. Hai lần đổi phương tiện hoặc điểm đi nhận hai hình học khác nhau. Ma trận cục bộ trả HTTP 200. Tách truy vấn địa chỉ, dữ liệu tuyến và dự toán theo trạng thái hiện tại. Khi đổi job, kể cả cùng URL, khởi tạo lại dự toán theo định danh job. Tham khảo [React về thời điểm khởi tạo lại state](https://react.dev/learn/preserving-and-resetting-state) và [định danh dữ liệu của TanStack Query](https://tanstack.com/query/latest/docs/framework/react/guides/query-keys).

## Đối chứng v10

Chạy lại `reports/f02-decision/replay.py` ở hai tiến trình, với đường dẫn backend tách biệt và bộ chấm `grade.compare()`. Trên 36 kịch bản holdout tổng hợp đã có, số vị trí đúng là 122 ở cả hai. Báo đạt HARD sai giảm 8 xuống 0. Recall cùng 0,9526. nDCG từ 0,9822 lên 1,0. Chênh lệch số vị trí đúng trung bình bằng 0, khoảng tin cậy ghép cặp 95% bằng [0, 0].

Chạy lại `python reports/f02-tradeoffs/score.py paired.jsonl` với nhãn đã khóa. 34 tin thật trong dữ liệu lưu trước đó, cùng 15 lượt reader mỗi bên. Cùng 14 vị trí đúng và 10 cần xác minh. Đây là chấm lại kết quả đã lưu, chưa phải một lần thu thập chấm mù mới. Không đủ bằng chứng thay v10. Xem [phạm vi của mẫu và cách chạy](README.md).

## Các lỗi đã tái hiện

- Dự toán cọc còn nguyên 2.350.000 khi chuyển sang job mới có cùng URL. Đã kiểm tra cả chiều đi và quay lại.
- Tên điểm đến trùng ở nước khác, nhà cung cấp trả số vượt miền biểu diễn, hoặc trạng thái truy vấn chuyển sang lỗi. Không lấy tuyến cũ làm kết quả mới.
- Khi thử nới điều kiện có dữ kiện boolean, dùng kiểu của catalog và bằng chứng theo tin. Không đổi chiều sở thích và không ghi lại mặc định.
- Lỗi trích xuất từ xa từng khiến outbox Graphiti thành UNKNOWN. Khi lỗi phát sinh ngay trong quá trình sinh dữ liệu trước lúc ghi, lưu lại lời gốc của người dùng vào đúng graph đã cấp quyền và đọc kiểm tra. Không tạo quan hệ giả. Kết quả ghi DB chưa xác định vẫn cần đối soát. Kiểm chứng với FalkorDB riêng cả đọc, cách ly và xóa. Xem [cách Graphiti lưu nguồn thông qua episode](https://help.getzep.com/graphiti/core-concepts/adding-episodes).
- Với Gemini, đã quan sát mất phạm vi chi phí khi trả lời qua nhiều lượt, báo sửa dù thiếu receipt, thiếu căn cứ khi phân biệt hai scope, thiếu strength, timeout và nhiều quyết định trong một phản hồi. Tách chứng cứ, đối soát phần còn thiếu với model trong budget và dùng một lượt sửa khi nhận nhiều quyết định trước khi ghi. Không tự nâng thuộc tính lên HARD hoặc tự diễn giải câu tiếng Việt bằng danh sách từ khóa. [Tài liệu về đầu ra có cấu trúc của Gemini](https://ai.google.dev/gemini-api/docs/structured-output) nêu nhu cầu kiểm tra ngữ nghĩa ở ứng dụng.


## Ranh giới kiểm thử P01 và UI

- Bộ Playwright mặc định qua 68 ca, bỏ 21 ca theo cấu hình. Trong đó có 65 thao tác trộn trên 24 loại điều khiển, đổi tài khoản, điều hướng lịch sử trình duyệt, sửa và khôi phục hồ sơ, mất kết nối, dừng, màn hình nhỏ, 27 nhãn tiêu chí và thử lại cùng URL. Không cộng số ca live vào 68 như thể đó là cùng một lần chạy.
- Trong nhóm live-audit riêng, qua 4 ca ngoài ca sửa hai phạm vi. Kiểm tra tài khoản thứ hai không đọc được dữ liệu, dừng chat rồi mở lại, ẩn bản đồ mẫu ở chế độ thật, bật Graphiti, ghi ở chat A, nhớ ở chat B và kiểm tra xóa vật lý bằng GRAPH.LIST đồng thời lịch sử chat còn nguyên. Lần đầu bộ nhớ gặp lỗi trích xuất. Lần chạy lại với Graphiti thật hoàn thành qua nhánh bình thường. Nhánh lưu lời gốc dự phòng được kiểm tra riêng bằng lỗi trích xuất chủ động trên FalkorDB thật.
- Trước các sửa cuối, thử trên UI bằng Gemini với hồ sơ sạch. Một lần trả lời ngân sách tạo đúng 1 job nhưng không rõ phạm vi tiền. Lần khác có RENT_ONLY và một tin 3,3 triệu. Ca hoãn tạo 0 job. Các lần lặp cũng xuất hiện mất trạng thái chờ, thiếu strength, báo đã lưu dù không có receipt, một job khởi động sai khi câu cuối chỉ là giả định, lỗi trả nhiều quyết định và hết hạn chờ provider. Mỗi lỗi được tính riêng, không coi một lượt đạt là bảo đảm ổn định.
- Các test mới kiểm tra khi model đề xuất tìm sai trong câu hỏi giả định thì vẫn ghi hai thay đổi có bằng chứng, chặn khởi chạy và không xếp hàng ngầm. Khi chính người dùng giao tìm và hỏi thêm, vẫn cho phép tìm. Bộ chấm không nhận diện ý định bằng địa danh, số tiền hay chuỗi tiếng Việt. Các ràng buộc về scope, version, quyền và ngân sách thực thi vẫn do server kiểm soát.
- Kết quả replay có chủ đích dùng câu khác dữ liệu kiểm tra trên UI. Các bộ test này đánh giá xử lý đầu ra model, không dùng để ước tính độ chính xác tiếng Việt của Gemini.

### Lệnh chính

Chạy trong môi trường Compose riêng với PostgreSQL test, tài khoản fixture và các cấu hình live tách biệt. Không dùng dữ liệu đang phục vụ trên 3030.

- Backend bằng `python -m pytest -p no:cacheprovider -o faulthandler_timeout=40 -q --tb=short -rs --disable-warnings tests ../tests/agent_evals -m "not live"`. Nhóm Graphiti bằng `HOMEMATCH_TEST_FALKORDB=1` và `python -m pytest tests/test_memory.py -k "original_episode or superseded_claim"` trên một máy chủ FalkorDB tạm.
- Web bằng `npm run typecheck`, `npm run test:e2e`. Nhóm nguồn dùng `LIVE_RENTAL_SOURCES=1`, `LIVE_MAP_PROVIDERS=1`, `LIVE_DECISIONS=1`, `LIVE_LOCAL_MATRIX=1` và năm file tradeoff-live, journey-live, listing-evidence-live, research-adversarial, research. Nhóm hội thoại dùng live-audit, pending-search và research-map với `LIVE_HOME_AUDIT=1`, `LIVE_PENDING_SEARCH=1`, hai tài khoản riêng và tên container FalkorDB thử. Các ca live chạy một worker, không tự chạy lại ca lỗi.


## Kết quả chạy lại và giới hạn

- Trên UI với Gemini, lần kiểm tra lại yêu cầu nhiều vế lưu đúng 3,7 triệu HARD cho đợt hiện tại, nhà vệ sinh riêng ở mặc định, bỏ qua 8 triệu giả định. Đối chiếu receipt và hai phạm vi, không tạo job và không để yêu cầu tìm chờ.
- Đã quan sát hai lần luồng Đống Đa rồi bổ sung 4 triệu tạo đúng một job. Ca hoãn tạo 0 job. Kết quả chưa ổn định qua các lần chạy. Khi model vừa muốn tiếp tục vừa hỏi thêm, phần đối chiếu nay kiểm tra lại yêu cầu ban đầu. Lần live cuối dừng ở tin đầu với một tiêu chí thiếu chứng cứ và lượt đối chiếu hết thời gian chờ header. Không có mã HTTP để kết luận 503. Không ghi, không có job, chưa đến câu bổ sung ngân sách.
- Khi không đối chiếu được ý định, một yêu cầu đã chờ từ trước vẫn có thể tự tiếp tục ở lượt kế. Đã tái hiện cả hai trường hợp có và không có thao tác ghi chưa xác nhận. Bản sửa đánh dấu yêu cầu cũ bị gián đoạn và báo rõ chưa tìm. Kiểm tra phần này bằng hồi quy, chưa gọi lại Gemini sau sửa cuối.
- Tổng các lần chạy nhiều phiên bản P01 trong đợt là 50 lần thử HTTP tới Gemini, bao gồm thử lại và lượt bị hủy. Không phải số tin nhắn. Không bao gồm các lần gọi riêng của Graphiti. Không dùng kết quả trên để ước lượng tỉ lệ thành công hay chi phí trung bình.


### Phạm vi hồi quy

Trước các thay đổi cuối ở P01, bộ backend PostgreSQL qua 1.306, bỏ 3, loại 13 theo marker. Ba ca FalkorDB chạy riêng đều qua. Sau khi thêm cơ chế ngắt yêu cầu cũ, chạy `python -m pytest -q --tb=short tests/test_search_contract.py tests/test_semantic_intent.py tests/test_chat.py` trên Windows qua 81. Lượt PostgreSQL phát hiện một ca thông báo chưa tìm che câu trả lời dù người dùng chỉ hỏi thông tin và đồng thời cập nhật hồ sơ. Tách quyết định có bằng chứng giữ nguyên trạng thái khỏi trường hợp không xác minh được. Chạy lại trên PostgreSQL bằng `python -m pytest tests/test_search_contract.py tests/test_semantic_intent.py tests/test_single_write_audit.py tests/test_gemini_agent.py -k "search_contract or semantic_intent or single_write or pending or spurious or unstaged or multiple_envelopes" -m "not live"` qua 61, loại 75 theo bộ lọc. Ruff check, format --check trên các file thay đổi và git diff --check qua. Chưa chạy lại toàn bộ sau sửa cuối.
