# M2 và M4 · Kiểm thử ngoài luồng ngày 26/12/2026

**Quyết định giữ v10 trên cổng 3030.** Bản thử decision-4 sửa lỗi xử lý dữ liệu, giảm báo đạt sai trên mô phỏng. Chưa chứng minh tìm thêm phòng thật. Không gọi Gemini. Không đổi hạn mức.

## M2 · Địa lý và hành trình

- Tái hiện dữ liệu nhà cung cấp sai kiểu, chỉ số ô ma trận bị trùng hoặc giả số, ô thiếu một nửa, quãng đường bằng 0 giữa hai điểm khác nhau, tuyến ngược chiều, địa điểm trùng tên và dữ liệu tin ẩn. Xem [test](../../backend/tests/test_geo_boundaries.py). Ngừng dùng kết quả không đáng tin, chỉ gửi điểm của tin được hiển thị. Phân biệt địa phương theo vùng có căn cứ. Tách phần tỉnh thành đã xác minh trước khi so phường.
- Dựng đồ thị từ [Geofabrik Việt Nam](https://download.geofabrik.de/asia/vietnam.html), © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), tệp [261224](https://download.geofabrik.de/asia/vietnam/vietnam-261224.osm.pbf), SHA-256 `0B1722D519A0465ABFB262A28DD83F5D09F503F1B77BE021B3BF1C1379671893`. Cắt theo [6 điểm và đích](points.json) với biên 0,035 độ. Dùng 62.506 đường. Trong venv đo riêng có Python 3.13, pyvalhalla 3.9.3, osmium 4.4.0 và các thư viện ứng dụng. Chạy với PYTHONPATH trỏ đến backend.

```sh
python reports/f02-boundaries/build_graph.py vn.pbf reports/f02-boundaries/points.json graph 0.035
python reports/f02-boundaries/compare_routes.py reports/f02-boundaries/points.json graph/valhalla.json routes-repeat.json
```

- [Kết quả](routes.json) từ Valhalla native. HTTPX chuyển yêu cầu trực tiếp đến Actor trong tiến trình. 48 tuyến hai chiều và 8 ma trận. Đảo thứ tự và lặp một ghim vẫn khớp từng ô ở cả 4 phương tiện. Độ lệch lớn nhất giữa ma trận và tuyến tới đích lần lượt là 0,95 giây ô tô, 0,93 xe máy, 12,37 đi bộ và 128,85 xe đạp. Ghim đầu lệch đường tối đa 32 m.
- Cả 6 ETA ô tô đều thấp hơn cận dưới dự báo lúc 18 giờ trong [đối chiếu cũ](../f02-commute-hanoi-2026-12-10.md). Hai lần đo khác ngày. Đồ thị bị cắt, thiếu giao thông động và chưa đo tại cửa nhà. Giữ ETA để tham khảo, không dùng để xét HARD hoặc xếp hạng.
- Trên UI với tin thật, 3/5 thẻ có ghim do nguồn công bố. Photon và Valhalla trả 605 m đi bộ và 1.355 m xe máy giữa hai điểm đã chọn. Chuyển sang một ghim tin cho tuyến 3.687 m. Kiểm tra đổi tin và xóa đích không giữ tuyến cũ.

## M4 · Độ tin cậy của phép chấm

Đối chứng Git `7867f034dce5fc6cfccf3cf2af51e46a3c35efa8`. [Replay](../f02-decision/replay.py) cũ cấp thêm trạng thái WITHDRAWN cho riêng bản thử trên 108 dòng đóng giả lập. Đã bỏ nhánh đó và kiểm tra hai bên nhận cùng dữ liệu. Cả hai chạy riêng, chấm sau khi đảo nhãn bằng [grade.py](../f02-decision/grade.py). [v10](baseline-pool.json) và [decision-4](candidate-pool.json) là kết quả mới. Số liệu cũ trong thư mục f02-decision chỉ để truy vết.

| 36 kịch bản mô phỏng dùng lại | v10 | decision-4 |
|---|---:|---:|
| Vị trí xác nhận đúng | 122 | 122 |
| Xác nhận HARD sai | 8 | 0 |
| Vị trí có vi phạm | 8 | 0 |
| Recall trung bình Top 5 | 95,26% | 95,26% |
| nDCG@5 | 0,9822 | 1,0000 |

Chênh lệch số xác nhận đúng trung bình bằng 0, khoảng bootstrap ghép cặp 95% [0, 0]. Trên 12 ca dev, cùng 39 xác nhận đúng, báo HARD sai từ 2 xuống 0 và vi phạm từ 3 xuống 0. Đây là hồi quy trên dữ liệu đã biết, chỉ đo bước sau đọc. Chưa có holdout mới với mã căn và người phân xử độc lập. [Đo tin thật trước đó](../f02-independent/README.md) còn một ca tranh chấp.

Để lặp lại, xuất backend/app của Git trên vào thư mục riêng bằng git archive. Theo [hướng dẫn](../f02-decision/README.md), đặt TRIAL_BASELINE_BACKEND trỏ đến backend vừa xuất và chạy hai lần với RESULT_NAME trỏ tới các tiền tố baseline và candidate trong thư mục kết quả rỗng. Thêm reports/f02-decision vào PYTHONPATH, đặt grade.ROOT bằng Path của thư mục kết quả rồi gọi grade.compare(). Đã lặp lại với đường dẫn ngẫu nhiên, SHA-256 hai tệp kết quả khớp lần đầu.

[Bộ chấm phát hành](../../tools/f02_blind_gate.py) kiểm chứng bằng chứng với mọi tên nhánh trên CLI. [16 test](../../tests/agent_evals/test_research_gate.py) gồm cụm căn rò qua họ nhu cầu, lượt đọc thập phân, hai tin cùng phòng trong Top 5, căn cứ trống, người phân xử trùng sau chuẩn hóa, lượt model thiếu HTTP, và thắng giả chỉ nhờ thêm kết luận thiếu căn cứ. Kiểm tra thêm nạp sai module và sai tên nhánh.

## Từ chat đến worker và UI

- Sửa cách dùng phạm vi chi phí khi ngân sách trần và mục tiêu thuộc hai scope khác nhau. Nếu trần chưa rõ phạm vi thì vẫn báo thiếu. Worker lưu phiên bản chính sách đọc ngay khi nhận việc. Khi nhận lại job dang dở với chính sách khác, dừng thay vì ghép dữ liệu, giữ phần ngân sách đã tiêu. Khôi phục an toàn khi bản nháp trong sessionStorage bị hỏng.
- Docker riêng hm-decisions-7867, cổng 13073. PostgreSQL, worker, frontend thật. F01 dùng fixture. [Nhật ký đã lọc](e2e.jsonl) theo [truy vấn](../f02-independent/jobs.sql) có 4 job hủy, 6 hoàn thành, mỗi job hoàn thành chạy một lần và dừng ở ngân sách. 18/18 lượt local trả OK. 24 vị trí hiển thị, 18 được hệ thống gắn đạt theo tin, 19 có thẻ chi phí, 0 đủ bằng chứng tổng phí. Một kết quả một phần có 5 tin cần xác minh. Đây là trạng thái phần mềm, chưa chấm độc lập từng tin.
- Quét các đường đi chính F01/F02 và các điểm dễ lệch giữa lớp. Không thêm danh sách từ khóa, tên khu vực hoặc mã tin để quyết định kết quả. Từng nguồn còn bị giới hạn phạm vi và mã địa bàn riêng. Kiểm thử chưa bao phủ mọi tổ hợp hội thoại, model và nhà cung cấp.
