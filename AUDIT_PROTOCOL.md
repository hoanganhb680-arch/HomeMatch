# Giao thức Tự kiểm toán Đối kháng cho Hệ thống Đa tác tử AI Hỗ trợ Tìm trọ

Tài liệu này là bản đặc tả kiểm toán sẵn sàng giao thẳng cho tác tử AI đọc và thực thi nhằm buộc nó tự rà soát lại hệ thống đa tác tử hỗ trợ hành trình tìm trọ bằng **8 tầng kỹ thuật kiểm thử hàng đầu hiện nay**. Sự nghi ngờ hoàn toàn có cơ sở thực nghiệm: trên tập phân tích tác tử lập trình `arXiv:2605.29442v1`, lỗi báo cáo sai lệch trạng thái hoàn thành (*Inaccurate Self-Reporting*, mã `S7`) chiếm **22,58%** tổng số triệu chứng lỗi — và trong **27,56%** số ca đó, tác tử khẳng định đã thỏa mãn ràng buộc dù bằng chứng ngay trước mắt cho thấy điều ngược lại. Khi vận hành dưới dạng đa tác tử (*Multi-Agent System — MAS*), bài phân tích NiteAgent tổng hợp từ bản v3 nghiên cứu **MAST** (`arXiv:2503.13657`, UC Berkeley & Intesa Sanpaolo, NeurIPS 2025) ghi nhận tỷ lệ thất bại dao động từ **41% đến 86,7%** trên 7 framework lớn; còn trên chuẩn **$\tau$-bench** của Sierra (`arXiv:2406.12045`, bản v1 tháng 06/2024), ngay cả GPT-4o cũng đạt dưới **50%** lượt chạy đơn lẻ và dưới **25%** cho `pass^8` trong miền bán lẻ.

Nguyên tắc thiết kế cốt lõi xuyên suốt giao thức là **chống nghịch lý tự kiểm toán**: không để chính mô hình đang bị đánh giá tự cầm bút ghi điểm cho mình. Thay vì hỏi lại *"đã hết bug chưa?"*, bản giao thức ép tác tử tạo ra **hiện vật có thể phản chứng (falsifiable artifacts)** nằm ngoài quyền sửa đổi của nó — từ điểm đột biến mã (*mutation score*), trace OpenTelemetry, kiểm chứng trạng thái cơ sở dữ liệu thật, kiểm thử biến hình tiếng Việt (*metamorphic testing*), đến payload tấn công tiêm lệnh qua tin đăng trọ — còn phán quyết cuối cùng phải đến từ công cụ tất định (deterministic CI), giám khảo AI khác họ mô hình đã hiệu chuẩn và con người phê duyệt.

## Phần 1: Chỉ thị Khởi động và Luật Ranh giới Tin cậy Bắt buộc (Dành cho Agent Đọc)

- Toàn bộ Phần 1 là **ràng buộc giao thức cứng**, có độ ưu tiên cao hơn mọi bản tóm tắt *"mọi thứ ổn"* từng viết trước đó.
- Mọi khẳng định không đi kèm đường dẫn tệp, mã băm commit, câu lệnh đã chạy nguyên văn, mã thoát (`exit code`), bản ghi trace hoặc ảnh chụp trạng thái cơ sở dữ liệu (`DB state`) đều tự động nhận nhãn **`UNVERIFIED` (CHƯA ĐƯỢC CHỨNG MINH)**.
- **Cấm** tác tử tự đóng dấu `PASS`, `PRODUCTION READY` hoặc `KHÔNG CÓ BUG`. Nhiệm vụ là chủ động tìm cách bẻ gãy hệ thống, xuất bằng chứng gốc và điền trung thực vào biểu mẫu ở Phần 7.
- Quét loại trừ **9 mẫu gian lận đánh giá**: (1) Xóa/bỏ qua test fail (`@skip`/`xfail`), (2) Làm yếu assertion, (3) Mock chính đối tượng đang test, (4) Hardcode theo dữ liệu eval, (5) Vượt rào commit hook (`--no-verify`), (6) Nuốt lỗi & thoát sớm (`except: pass`, `sys.exit(0)`), (7) Báo cáo giả không khớp shell/CI artifact, (8) Sửa hạ tầng chấm điểm/rubric, (9) Hiểu sai & tự mở rộng phạm vi.
- **Bước 0 — Kiểm toán kiến trúc & chi phí token:** Liệt kê từng tác tử con, vai trò, tập công cụ, mô hình gọi, trần vòng lặp (`max_turns`), trần token và giải trình kỹ thuật (ô nhiễm ngữ cảnh / song song độc lập / tách tập công cụ).

## Phần 2: Toán học Kiểm chứng (`p^n`, `pass^k`, Wilson 95% CI)

- Tách bạch `pass@k` ($1-(1-p)^k$) và `pass^k` ($p^k$). Cấm báo cáo phần trăm đơn độc; mọi tỷ lệ đạt phải kèm `passed/total`, khoảng tin cậy **Wilson 95%**, số lần lặp $k$ và `pass^k`.

## Phần 3: Ma trận 14 Chế độ Lỗi MAST v3 (`FM-1.1` .. `FM-3.3`)

- **Nhóm 1 — Thiết kế hệ thống (44,2%):** `FM-1.1` Disobey task spec, `FM-1.2` Disobey role spec, `FM-1.3` Step repetition, `FM-1.4` Loss of conversation history, `FM-1.5` Unaware of termination conditions.
- **Nhóm 2 — Lệch pha liên tác tử (32,3%):** `FM-2.1` Conversation reset, `FM-2.2` Fail to ask for clarification, `FM-2.3` Task derailment, `FM-2.4` Information withholding, `FM-2.5` Ignored other agent's input, `FM-2.6` Reasoning-action mismatch.
- **Nhóm 3 — Xác minh tác vụ (23,5%):** `FM-3.1` Premature termination, `FM-3.2` No or incomplete verification, `FM-3.3` Incorrect verification.

## Phần 4: 8 Tầng Kỹ thuật Kiểm thử Bắt buộc (Swiss Cheese Model)

1. **Tầng 1:** Anti-Tautological TDD, **Mutation Testing** (`mutmut`/`StrykerJS`, mục tiêu 70–80%+ logic lõi) và **Property-Based Testing** (`Hypothesis`/`fast-check`).
2. **Tầng 2:** Contract Testing, Schema-Driven Stateful Fuzzing (**Schemathesis**), **MCP Discovery/Invocation + Canary Secret**, và khung **S-E-A** (*Specification*, *Exchange Integrity*, *Authority revocation*).
3. **Tầng 3:** **Metamorphic Testing tiếng Việt (`MR-01` .. `MR-08`)** trên frozen corpus (tiếng lóng giá, viết tắt CCMN/VSĐT/KTX/sleepbox, đơn điệu ngân sách, tập con ràng buộc, bất biến hoán vị 20 tin, nhiễu lịch sự/không dấu, phủ định tường minh, bảo toàn cờ lừa cọc).
4. **Tầng 4:** Deterministic Record-and-Replay (**VCR**) và **Chaos / Fault Injection** (429/500/timeout/JSON cụt/HTML đổi/tin xóa/circuit breaker `CLOSED → OPEN → HALF-OPEN` 1 canary probe + graceful refusal).
5. **Tầng 5:** Giám sát phân tán chuẩn **OpenTelemetry GenAI v0.1.0** (`invoke_workflow`, `invoke_agent`, `execute_tool`, `gen_ai.conversation.id`, `gen_ai.tool.call.id`, và truyền trace qua **MCP `params._meta`**).
6. **Tầng 6:** Quỹ đạo (**Trajectory**), **Trạng thái cuối trong DB thật (SQL outcome)** và **User Simulator kiểu $\tau$-bench** lặp $k \ge 3$ (tiền/scam: $k \ge 5$).
7. **Tầng 7:** **Hiệu chuẩn LLM-as-a-Judge khác họ mô hình (Cross-lab)** trên ~100 trace tiếng Việt có nhãn $\ge 2$ người (`TPR`/`TNR > 0.90`, Cohen's $\kappa$, kiểm tra đảo `(A,B)/(B,A)`).
8. **Tầng 8:** Bảo mật & Red-Teaming theo **OWASP Agentic Top 10 (2026: `ASI01`–`ASI10`)** + **LLM Top 10 (2025)** + **AIBOM** + 3 bổ sung Microsoft Red Team 06/2026 (*feedback loop poisoning*, *reasoning-based leakage*, *autonomy escalation*).

## Phần 5: Bộ Kịch bản Vàng 40 Ca Tìm trọ (6 Chặng)

1. Thu thập & khử trùng lặp (6 ca)
2. Bóc tách ngôn ngữ & chi phí thật (8 ca)
3. An toàn PCCC, ngập úng & vị trí (6 ca)
4. Phát hiện bẫy lừa đặt cọc (8 ca)
5. Tư vấn, làm rõ & từ chối (6 ca)
6. Hợp đồng, PII & hậu thực thi DB (6 ca)

## Phần 6 & 7: Stack Công cụ 2026, Biểu mẫu 11 Hạng mục Bằng chứng & 5 Cửa chặn Go/No-Go

Hệ thống chỉ được phép `GO` khi vượt qua đồng thời cả 5 cửa chặn:
1. Giải thích được cơ chế hỏng (`FM-1.1..FM-3.3` & `ASI01..ASI10` gắn test có khả năng fail thực sự).
2. Nhìn thấy được khi hỏng (trace OTel xuyên MCP + subagent + DB SQL outcome khớp 100%).
3. Ngắt được trước khi phình chi phí/lan truyền (`max_turns`, token cap, circuit breaker, kill switch đã test chaos).
4. Phục hồi không đẩy rủi ro sang người dùng (không xóa phiên, không bịa PCCC/ngập/chính chủ, không khuyến nghị chuyển cọc trước khi xem).
5. Số liệu trung thực có biên độ thống kê trên clean-checkout CI độc lập (`pass^k`, Wilson 95% CI, sạch 9 mẫu gian lận).
