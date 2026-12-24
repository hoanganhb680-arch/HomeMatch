# F02 · Đánh giá model local cho tìm phòng bằng tiếng Việt

**24/12/2026.** Thử nghiệm độc lập trên máy Windows đang phát triển. Dùng dữ liệu tổng hợp, không gọi Gemini, không gửi truy vấn chứa dữ liệu người thuê ra ngoài. [Bộ ca, prompt, nhãn và đầu ra từng lượt](local-model-2026-12-24.json) chỉ dành cho đánh giá. [Kế hoạch áp dụng](../../docs/superpowers/plans/2026-12-24-homematch-f02-research.md) có điều kiện triển khai riêng.

## Phần cứng và ứng viên

Máy Windows 11, i7-12700H, RAM khả dụng cho hệ điều hành 15,71 GiB, trống khoảng 7,59 GiB đầu phiên, RTX 3050 Laptop 4.096 MiB. Docker Engine chưa chạy, cổng 3030 không mở tại lúc đo. Cần đo lại khi bật API, worker, UI, bản đồ và dịch vụ memory.

| Model văn bản | Dung lượng tệp | SHA-256 đã đối chiếu |
|---|---:|---|
| [Qwen3-4B-Instruct-2507 Q4_K_M, đối chứng đã có](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/a06e946bb6b655725eafa393f4a9745d460374c9) | 2,50 GB | `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597` |
| [Qwen3.5-2B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/tree/f6d5376be1edb4d416d56da11e5397a961aca8ae) | 1,28 GB | `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223` |
| [Qwen3.5-4B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/e87f176479d0855a907a41277aca2f8ee7a09523) | 2,74 GB | `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4` |

Chọn bản GGUF chỉ văn bản từ Unsloth để dùng lại [llama.cpp b13683 Vulkan](https://github.com/ggml-org/llama.cpp/releases/tag/b13683) của [thử nghiệm trước](../f02-local-portal-1224/README.md). Xem model gốc [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) và [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B). Không suy ra độ chính xác tiếng Việt của bản lượng tử hóa từ bảng điểm tổng quát. Cũng xem [Gemma 4 E2B QAT](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/tree/main), tệp trọng số 3,35 GB chưa tính bộ nhớ chạy. Chưa thử tốc độ Gemma trên máy này.

## Quy trình

1. Chạy tuần tự, mỗi lần một model, loopback ngẫu nhiên, offline, không web UI, Vulkan1, 99 lớp yêu cầu offload, 5 CPU threads, 1 slot, context 4.096, cache RAM 0, reasoning off. Nhiệt độ 0, seed 42, JSON schema, tối đa 96 token sinh, cache_prompt false. Đo qua HTTP client dùng lại kết nối.
2. Khởi động trước bằng hai đầu vào tổng hợp ngắn cho hành động và đọc giá. Lần đầu tiên 2B đã báo health OK nhưng yêu cầu chuẩn bị vượt 12 giây. Lần thử tiếp chỉ làm nóng phần hành động thì ca đọc đầu tiên vượt 6 giây. Sau đó làm nóng cả hai dạng, tách thời gian chuẩn bị khỏi đo từng ca. Giữ 6 giây cho lượt đo. Timeout, lỗi schema hoặc bị cắt đều tính trượt. Chưa xác định riêng chi phí biên dịch GPU và nạp trọng số.
3. Mỗi bản có 58 lượt chấm gồm R 12, P 8, Q 6, S 16, E 16. S và E đảo vị trí cùng 8 cặp. Không coi 58 lượt này là 58 nhu cầu độc lập. Các model dùng chung prompt và tham số theo từng bài. Một số bài chạy trong tiến trình mới, nên chỉ so thời gian sau làm nóng. Tổng VRAM theo nvidia-smi lấy mẫu sau các nhóm, không phải đỉnh tức thời hay RAM hệ thống.
4. R dùng đúng [prompt, schema Basis và bind_local](../../backend/app/research_local.py) với giá ứng viên cố định 4 triệu/tháng, câu chứng minh và bản ghi thử. Kỳ vọng ở cấp trung gian là có nên nâng thành giá tháng xác định của một căn. Chưa qua toàn bộ parser, lịch đọc và Top 5. P là thử nghiệm chọn hành động SEARCH, READ, STOP. Chỉ chấm tên hành động ở cột P. Chưa đánh giá chất lượng bằng số lượt tìm thật.
5. Q là viết cụm tìm kiếm trên 6 nhu cầu mới, không giao cho model tạo địa bàn. Ghi riêng tỷ lệ trả được chuỗi và nội dung. S chọn thẻ nên đọc trước hoặc bỏ cả hai. E giữ nguyên S và yêu cầu trích cụm bằng chứng trước khi chọn. Điểm “đúng cả hai” yêu cầu cùng lựa chọn đúng sau hoán vị, tính cả trường hợp cả hai thẻ vi phạm. Những giao diện này dành cho thí nghiệm, chưa nối vào F02.

## Kết quả trên cùng bài

| Model | Giá R | Sai theo hướng nâng giá thành đã xác minh | Hành động P | Q trả chuỗi hoàn chỉnh | S đúng cả hai thứ tự | E đúng cả hai thứ tự | VRAM cao nhất đã lấy mẫu |
|---|---:|---:|---:|---:|---:|---:|---:|
| Qwen3-4B-Instruct-2507 | 9/12 | 3 | 5/8 | 3/6 | 2/8 | 2/8 | 3.128 MiB |
| Qwen3.5-2B | 6/12 | 6 | 6/8 | 5/6 | 0/8 | 3/8 | 1.373 MiB |
| **Qwen3.5-4B** | **11/12** | **1** | **8/8** | **6/6** | **5/8** | **4/8** | **2.908 MiB** |

| Thời gian trung vị sau làm nóng | R | P | S |
|---|---:|---:|---:|
| Qwen3-4B-Instruct-2507 | 1,06 s | 0,72 s | 0,31 s |
| Qwen3.5-2B | 0,89 s | 0,60 s | 0,38 s |
| Qwen3.5-4B | 1,52 s | 0,77 s | 0,63 s |

Ở lần đo R/P, Qwen3.5-4B tới health OK sau 5,98 giây, làm nóng hành động 5,44 giây và đọc 1,53 giây. Tổng xấp xỉ 13 giây trước lúc đo. Nếu nạp khi người thuê vừa gửi tin sẽ có nguy cơ vượt deadline. Phải đo chi phí giữ model và đánh thức lại. Chưa có đo p95 sản phẩm.

### Đối chứng chuyên xếp hạng

Chạy riêng [Qwen3-Reranker-0.6B](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) bản [GGUF Q8_0](https://huggingface.co/ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF/tree/a02f48bb4f057028298c21fa033da2b30d7742d5), SHA-256 `22c9979ce4fbcdc5acdc310c6641c32797eff1aa980b8f7a2db8a8ea23429a48`. Bật embedding, rerank, pooling rank. Gửi nhu cầu và cặp văn bản tới /v1/rerank. Lấy thẻ có điểm cao hơn. Model luôn trả điểm nên bỏ hai cặp không có ứng viên đúng khỏi so sánh này, không đặt ngưỡng theo đáp án. Đúng cả hai thứ tự ở 4/6 cặp còn lại, Qwen3.5-4B đúng 5/6 với S. Reranker mất khoảng 46 ms trung vị trên 16 lượt, lấy mẫu 1.086 MiB sau chạy. Nhanh nhưng chưa có bằng chứng cải thiện chất lượng. Không đề xuất giữ hai model cùng lúc trên GPU này.

### Chọn vai trò và giới hạn

- **Chọn Qwen3.5-4B cho thử nghiệm tiếp.** Giữ cùng loại lượng tử hóa với model 4B trước. Ưu tiên gợi ý hành động khả thi và kiểm tra nội dung chưa rõ, chưa trao quyền xác nhận HARD. Mục tiêu là giảm lượt Gemini của F02. Không đổi F01, không bật dịch vụ thường trực.
- Ở R5, cả ba đều có thể nâng mức giá mở đầu thành giá cố định. Ở P8, Qwen3.5-4B chọn đúng SEARCH nhưng ghép Hải Châu với địa bàn khác từ tin rác. Ở Q1 model này tái thêm thang máy đã rút, Q3 bỏ chỗ đỗ ô tô và Q5 biến hết ưu tiên gần trường thành yêu cầu ở xa. Q6 làm mờ ranh giới tổng chi phí. Sáu chuỗi hoàn chỉnh không đồng nghĩa sáu truy vấn đạt.
- Trích dẫn trước khi chọn có thể cải thiện model nhỏ nhưng lại giảm số cặp ổn định của bản mới 4B. Không ép mọi tác vụ qua một khuôn trả lời dài. Đánh giá độc lập ý nghĩa, khả năng giữ điều kiện và chất lượng kết quả thực tế trước khi đổi cấu hình.
- Bộ ca do cùng người thiết kế thử nghiệm đặt nhãn, các nhóm bổ sung sau khi thấy kết quả ban đầu. Đã chọn ứng viên bằng tập này nên toàn bộ trở thành tập phát triển. Không dùng điểm để suy ra khả năng tìm trên Facebook, tỷ lệ tìm được phòng thật, mức tiết kiệm Gemini hay chiến thắng trên holdout. Chưa xác minh khi chạy cùng Docker. Cần thử snapshot thật, nguồn cho phép đọc, chi phí, thời gian, tỷ lệ tìm đúng vùng và Top 5 trước khi thay mặc định.
