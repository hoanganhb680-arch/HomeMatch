# F02 · Đọc mô tả công khai bằng model local ngày 24/12/2026

**Giữ baseline.** Bộ thử đã tự đối chiếu được nhiều tin hơn. Chưa thấy tăng số tin phù hợp được tìm thấy so với Adaptive. Chưa có định danh cấp căn từ bên quản lý. Chưa đủ bằng chứng để thay thế.

## Phạm vi dữ liệu

Tìm trên danh mục công khai và đọc tin từ [Trọ Hà Nội (trohanoi.com)](https://trohanoi.com/llms-full.txt) và [eno.vn](https://eno.vn/developers/mcp). Model chỉ đọc bản mô tả trên cổng Trọ Hà Nội. Trang có thể ghi xuất xứ Facebook. Không truy cập bài gốc trên Facebook, không gọi API Meta, không dùng Gemini. [Căn cứ, khả năng và giới hạn quyền](../../docs/f02-source-permissions.md). Đọc 0 bài trực tiếp trên Page hay trong nhóm. Số lượt đọc model dưới đây tính riêng cho từng phép đo, chưa cộng thử nghiệm prompt trên ca phát triển và khởi động GPU.

Bộ đọc nhận toàn bộ mô tả và câu chứa giá đã đối chiếu với VND/tháng. LLM phải chỉ ra phạm vi, giá cố định, cụm chỉ căn và kỳ thuê. Kiểm tra nguyên văn, số và đơn vị ở Python, giữ chưa xác minh khi có nhiều số tiền dùng cùng đơn vị và kỳ, có nhiều căn hoặc không ràng buộc được. Phí riêng không chứng minh trần tổng tiền. Không ghi nội dung gốc vào log model. Cờ mới mặc định tắt. Cùng trần ba lượt model của job, cùng journal, kiểm soát hủy và phiên bản. Khi các HARD khác thiếu chứng cứ, bộ đọc giá để dành lượt cho tin có thể hoàn tất đối chiếu. Tin còn thiếu vẫn có thể xuất hiện để xác minh.

Giới hạn của cách này là giảm số tiêu chí có thể xác nhận riêng lẻ. Một tin chưa gắn được với một căn cụ thể có thể mất cả xác nhận địa bàn hoặc diện tích theo tin. Ở tập giữ riêng sau sửa, vị trí được xác nhận có căn cứ ở 5 thẻ so với 15 thẻ của Adaptive. Có thêm các trường hợp model bỏ sót khi có nhiều loại phí hoặc câu chữ bất thường. Bộ lọc số tiền cùng đơn vị còn có thể từ chối hai khoản khác bản chất. Không dùng các số liệu sau để khẳng định đã hiểu mọi điều kiện.

## Sáu vị trí cũ

[Kiểm từng URL](recheck-final.json) gồm 5 tin khác nhau, một tin thuộc hai nhu cầu. Mỗi mô tả đối chiếu băm của lần trước. Khi đọc riêng, cả 6/6 vị trí đạt địa bàn, tiền phòng và diện tích theo tin. [Lần đầu](recheck.json) và [lần sau đánh giá phạm vi](recheck-v2.json) là các mốc phát triển. Đây là test bộ đọc, độc lập ngân sách từng job.

[Chạy trọn lịch cũ](original/score.json) với 26/26 URL và dấu băm khớp, đối chiếu [thứ hạng](original/masked-key.json). Máy tự xác nhận 5/6 vị trí trên, không có trường dương thiếu căn cứ theo nhãn cũ ở nhánh thử. Cầu Giấy có bốn lựa chọn đủ dữ kiện nhưng chỉ ba lượt model, nên [tin 25 m²](https://trohanoi.com/ha-noi/cau-giay/phong-25m2-co-ban-cong-day-du-noi-that-tai-ngo-63-tran-quoc-vuong.80dbd4fbcdcc) vẫn chờ. Ca TP.HCM trước dùng Gemini không được cấp lượt cloud lần này. Không coi kết quả đọc riêng là kết quả job.

## Chấm mù thứ hạng

Đã đóng băng [Adaptive](adaptive.sha256), [ứng viên đầu](candidate.sha256), [ứng viên trước tập giữ riêng](reviewed.sha256) và [sau sửa xung đột](final.sha256) theo mã nguồn thực trong worktree. Dùng cùng phản hồi mỗi HTTP request trong RAM cho ba nhánh mỗi lần. Trần mỗi ca 4 khám phá và 5 chi tiết. Số lần đọc và suy luận thực tế khác nhau. Bộ thử có tối đa ba lần local, hai nhánh còn lại 0. Mỗi lần chạy 66 HTTP nguồn khác nhau cho tập sáu truy vấn mới tương ứng. Không dùng thời gian replay làm latency sản phẩm.

Một AI tham gia phát triển đã chấm khi ẩn nhánh và thứ tự xếp hạng. Chấm theo tin với ba HARD là khu vực, trần tiền thuê riêng và diện tích tối thiểu. P đủ dữ kiện, U chưa rõ, F không đạt. Dùng dữ liệu nguồn, đoạn mô tả và kiểm lại trường hợp cần xem thêm. Chưa có giám khảo thứ hai. Loại URL đã gặp ở tập trước khỏi cả hai nhánh và không lấp lại vị trí trống. Chưa kiểm soát được trùng căn khác URL. Không có căn xác nhận theo ID.

- [Tập thứ nhất](cases.json) có 40 URL, còn 37 sau loại trùng. [Nhãn](fresh/labels.csv) chốt trước khi mở thứ hạng. Ba tiêu chí không đủ căn cứ ở nhánh thử liên quan đến nhiều cơ sở, một diện tích áp cho nhiều phòng và điều khoản chuyển phòng chưa rõ. Tập này chuyển thành tập phát triển.
- [Tập giữ riêng](holdout.json) có 29 URL, còn 27 sau loại trùng. [Nhãn](holdout/labels.csv) chốt trước khi mở thứ hạng. Gặp [tin Cổ Nhuế có hai mức giá](https://trohanoi.com/ha-noi/bac-tu-liem/phong-28m2-tai-co-nhue-gac-xep-rong-ban-cong-thoang-gia-vao-ngay-3tr6.d611cc1a66f5) 3,6 và 3,8 triệu tùy ngày vào ở. Cả hai dưới trần nhưng chưa đủ căn cứ gán một giá cố định. Sau sửa tin này vào nhóm chờ. Tập này cũng đã trở thành hồi quy.

| Đợt | Nhánh | Hiển thị sau loại trùng | Đủ ba HARD theo nhãn | Máy xác nhận đúng / đã xác nhận | Số tiêu chí báo đạt thiếu căn cứ |
|---|---|---:|---:|---:|---:|
| [Tập thứ nhất](fresh/score.json) | Adaptive | 22 | 4 | 0/0 | 1 |
| Ban đầu | Local | 21 | 4 | 3/3 | 3 |
| [Sau sửa](fresh-retest/score.json) | Local | 21 | 4 | 4/4 | 0 |
| [Giữ riêng](holdout/score.json) | Adaptive | 16 | 5 | 1/1 | 1 |
| Lần mở đầu tiên | Local | 13 | 5 | 5/6 | 1 |
| [Sau sửa](holdout-retest/score.json) | Local | 13 | 5 | 5/5 | 0 |

Trên 12 ca hồi quy, mỗi nhánh có 9 vị trí đủ ba HARD theo nhãn. Local xác nhận đúng 9 và Adaptive 1. Không có vi phạm HARD đã biết trong Top 5 theo nhãn. Adaptive đọc 44 chi tiết và 43 trang tìm. Local đọc 60 chi tiết, 43 trang tìm và chạy 13 lượt model dùng 7.435 token. [6 lượt](fresh-retest/calls.json) và [7 lượt](holdout-retest/calls.json) đều trả kết quả hợp lệ. Chi phí tăng, độ phủ chưa tăng. Long Biên, Gia Lâm và Thanh Trì không có đề xuất ở cả hai nhánh. Không kết luận không có phòng ở những khu vực này.

Khi so lại, băm trường nguồn, URL và phân bổ theo ca khớp cả hai tập. Các lượt sau sửa dùng lại nhãn trước, không tính là kiểm chứng độc lập. Chưa đo được ưu thế thống kê. Không thay cấu hình đang chạy hoặc phát hành ra ngoài.

## Tái lập

Chạy từ gốc worktree trên Windows. Bản thử dùng GPU RTX 3050 Laptop, [llama.cpp b13683](https://github.com/ggml-org/llama.cpp/releases/tag/b13683) bản Windows Vulkan, [Qwen3-4B-Instruct-2507 Q4_K_M](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/a06e946bb6b655725eafa393f4a9745d460374c9). Đối chiếu SHA-256 bản nén Vulkan `1ead5466700663b7229ec90b5634e68352a88eb206726462352778610ce95f3a` và trọng số `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`. File model 2.497.281.120 byte, binary và bản sao Adaptive nằm trong thư mục tạm ngoài Git. Máy thử dùng Vulkan1 cho NVIDIA. Rà lại bằng --list-devices nếu đổi máy. Hệ thống có thể cần làm nóng với dữ liệu tổng hợp. Đã thấy timeout khi GPU còn khởi tạo. Không nâng timeout.

Tính lại số liệu đã lưu, không cần mạng hoặc model.

```powershell
$b = 'backend/.venv/Scripts/python.exe'
$root = 'reports/f02-local-portal-1224'
$prior = 'reports/f02-bound-final/packet.json'
& $b tools/f02_masked_score.py "$root/fresh" "$root/fresh-retest" --exclude-packet $prior
& $b tools/f02_masked_score.py "$root/holdout" "$root/holdout-retest" --exclude-packet $prior --exclude-packet "$root/fresh/packet.json"
& $b tools/f02_masked_score.py reports/f02-bound-live "$root/original"
```

Đo mới cần máy chủ loopback trong cùng không gian mạng với tiến trình Python. Không dùng địa chỉ host khác qua cấu hình port. Bản Compose mặc định không có dịch vụ model trên loopback của container. Không đặt port cho API nếu máy chủ chỉ chạy ở Windows host. Với Python local có thể chạy như sau khi thư mục tạm còn đủ dữ liệu.

```powershell
$p = Join-Path $env:TEMP 'hm-f02-proof-1224/local-reader'
$server = Start-Process -WindowStyle Hidden -PassThru -FilePath "$p/vulkan/llama-server.exe" -WorkingDirectory "$p/vulkan" -ArgumentList @('-m',"$p/qwen.gguf",'--offline','--no-webui','--log-disable','--host','127.0.0.1','--port','18196','-np','1','-c','4096','--device','Vulkan1','-ngl','99','--cache-ram','0','-t','5')
# Chờ /health trả HTTP 200, sau đó dùng thư mục đích chưa tồn tại.
& $b tools/f02_paired_sources.py --before $p --verify --local-port 18196 --cases "$root/holdout.json" --masked "$p/new-round"
if (!$server.HasExited) { Stop-Process -Id $server.Id }
```

Lệnh trên tắt Gemini, planner cloud và feed riêng. Cờ --preview chỉ cho người chấm xem tại chỗ, không chuyển output đó vào log. Để thử API trên máy riêng dùng F02_RESEARCH_ENGINE=verified, F02_PORTAL_LOCAL_PORT=18196, F02_MODEL_SOURCES trống, F02_MODEL_PLANNER=0. Mặc định port trống tắt model local. Không mở cổng trên LAN.

## Hồi quy

Chạy từ backend với PostgreSQL riêng cổng 55478, TEST_DATABASE_URL trỏ homematch_test, MODEL_MODE=fixture.

```powershell
uv run --no-sync pytest -q -rs -p no:cacheprovider -m 'not live' tests ../tests/agent_evals --tb=line
uv run --no-sync pytest -p no:cacheprovider --tb=short -q -m 'not live' tests/test_research_local_portal.py tests/test_research_adversarial.py tests/test_research_scheduler.py tests/test_research_recovery.py tests/test_verified_binding.py tests/test_verified_research.py tests/test_single_write_audit.py ../tests/agent_evals/test_f02_masked.py ../tests/agent_evals/test_research_gate.py
```

Lượt đầu lỗi p02_input, 734 đạt. Tái hiện bằng cách cho worker nhận job trước khi stream hoàn tất. Bộ chấm từng cài observer muộn. Đã đưa observer lên trước khi gửi tin và thu theo job ID, giữ so sánh snapshot, số job và dữ liệu thực nhận. Chạy lại 740 đạt, 2 bỏ qua do FalkorDB, 13 loại theo marker, một cảnh báo từ Graphiti, 134,97 giây. Sau kiểm tra trùng đơn vị tiền, nhóm 211 đạt, một ngoài marker, 16,88 giây. Ruff check, format --check trên 13 file Python và docker compose config --quiet đạt. Đã tắt PostgreSQL thử và tiến trình model. Chưa chạy E2E UI trong phiên này.
