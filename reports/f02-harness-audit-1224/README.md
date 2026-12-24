# Kiểm toán harness F02, 24/12/2026

Phạm vi là nhánh thử `normalized` trên worktree codex/architecture-verification, bộ điều phối, reader, checkpoint và cách chấm. Không thay đổi đường chạy của ứng dụng. Không suy rộng sang F01 hay cấu hình mặc định. Không gọi Gemini hay tải tin mới. Chỉ số liệu trong hai lô đã ghi là từ nguồn thật.

## Phát hiện theo ưu tiên

| Ưu tiên | Hiện tượng | Căn cứ và giải thích | Kiểm tra cần qua sau sửa |
|---|---|---|---|
| P0 | Khôi phục làm mất lượt xác minh | [run](../../backend/app/research_scheduler.py#L840) checkpoint kết quả adapter trước khi xử lý hàng đợi. Khi chạy lại, cache bỏ qua execute nên không tái lập tài liệu trong [EvidenceQueue](../../backend/app/research_queue.py#L46). Trên cùng tin, chạy liền mạch có 2 lượt HTTP, 2 lượt local và 1 khớp. Hết lease sau lưu partial, claim lại có replay, 0 HTTP, 0 local, 0 khớp và audit trống. | Cùng dữ liệu hợp lệ phải cho kết quả như chạy liên tục. Ghi công việc còn chờ cùng quan sát, lưu chứng cứ tối thiểu có TTL theo quyền nguồn. Nếu cấm lưu nội dung thì cho biết cần đọc lại, trừ lượt cũ và tôn trọng deadline. Giữ quyền, phiên bản và kiểm tra lease. |
| P0 | Có thể nhận kỳ thuê không có trong nguồn | [bind_statement](../../backend/app/research_normalize.py#L70) kiểm được số tiền, chia hết và khớp tháng nhưng chưa gắn kỳ với vai trò khoản tiền. Khi chủ động tiêm hai đầu ra sai đồng thuận, số cọc 10,5 triệu và kỳ 3 tháng do model tự điền được nhận là MONTHLY_MENTION 3,5 triệu. **Qwen thật đã để UNKNOWN**. Đây là lỗ hổng kiểm chứng, chưa phải lỗi đã quan sát ở Qwen với tin này. | Tách đoạn nêu khoản thuê, kỳ tính, đơn vị thuê và khoản ngoài tiền thuê. Đòi bằng chứng phép chia theo kỳ, khi thiếu chỉ cho kiểm tra lại. Đổi câu cọc mà giữ câu thuê phải không đổi giá. |
| P1 | Ban công làm mất căn hợp lệ | [suspect_measurement](../../backend/app/research_queue.py#L32) lấy kích thước đơn lẻ rồi [đưa sang xác minh trước khi model đọc](../../backend/app/research_scheduler.py#L477). Căn 30 m², tối thiểu 25 m². Không nêu ban công có 1 khớp. Thêm ban công 7 m² còn 0, không gọi model. Thêm cả bếp 8 m² lại có 1. Tín hiệu chỉ đổi vị trí, không xóa bản ghi. | Chỉ so sánh các phép đo cùng đối tượng. Diện tích phụ, đất, sàn và diện tích phòng phải có định danh riêng. Thêm số liệu không liên quan không được đổi quyết định. |
| P1 | Lãng phí lượt đọc khi còn tin khác | [normalize](../../backend/app/research_intelligence.py#L165) cần hai lượt để bắt đầu. Sau khi lần đầu từ chối, nó có thể dùng gần hết ngân sách cho một lần đọc khác mà [đường trả kết quả](../../backend/app/research_intelligence.py#L208) vẫn cấm nâng lên đạt nếu có ứng viên số ban đầu. Phép đọc này có thể tìm bằng chứng vượt trần. Trên hai tin, đường mặc định dùng 2/3 lượt, bỏ qua tin đúng. Giữ cặp lượt để xác minh tin tiếp theo cho 1 khớp, dùng 3/3. | Định giá từng lựa chọn theo khả năng đổi quyết định và số lượt cần để hoàn tất. Tách quyết định chống báo sai khỏi cứu tin. Đối chứng thêm với ca cần ưu tiên tìm giá tăng, đính chính, phí bắt buộc. Không bật chính sách thử chỉ từ một cặp tin. |
| P1 | Kết quả đọc tới quá muộn | [Vòng scheduler](../../backend/app/research_scheduler.py#L923) cộng điểm, lưu partial và replan trước khi giải hàng đợi cuối. Bằng chứng giá có sau đó không đổi được việc chọn nguồn hoặc cập nhật công lao nhánh trong lượt đó. [Route](../../backend/app/research_routing.py#L19) chỉ chọn tối đa một lần sau eno và cần tùy chọn loại nhà hoặc tiện ích đã hỗ trợ. | Cho phép đọc xen kẽ theo đợt. Mỗi lần xác minh xong phải cập nhật trạng thái, khoảng thiếu và các hành động còn khả thi. Đo tỷ lệ truy vấn thay đổi nhờ phát hiện mới. |
| P1 | Mất thống kê chi phí khi ngắt | [finish_interrupted](../../backend/app/chat_research.py#L380) dựng lại báo cáo từ partial và các lượt nguồn. Sau khi ghi xong một lượt model, ép hết hạn đọc và claim lại cho DEADLINE nhưng không còn model_actions. Đây là mất trace cuối, không chứng minh vượt ngân sách. | So đối tượng đã reserve, đã hoàn tất và tổng chi khi thành công, timeout, hủy, mất lease. Chỉ giữ metadata đã lọc. |

## Kiểm tra chéo số liệu

Tính từ [24 ca](../f02-norm-1224/key.json) và [12 ca sau](../f02-norm-1224/followup/key.json), lọc arm normalized. Hai bản khác nhau nên không gộp để chấm hiệu quả.

| Lô | BUDGET ở job dùng 2/3 lượt | BUDGET ở job dùng 3/3 lượt | Lượt local_route |
|---|---:|---:|---:|
| Đầu | 48 | 23 | 0 |
| Sau | 9 | 25 | 0 |

57/105 lần gắn BUDGET thuộc job kết thúc với 2 lượt. Đơn vị đếm là trạng thái theo mã tin trong job, không phải 57 căn hợp lệ. Hai tập chỉ yêu cầu địa bàn, ngân sách và đôi khi diện tích. Bài chấm chưa kiểm được khả năng lập truy vấn bổ sung bằng model. Ngoài ra, 79/178 gói chấm đầu bị cắt và 32 thiếu mô tả. Cần tách thiếu dữ liệu chấm khỏi lỗi xác nhận sai. Không thay nhãn sau khi biết phương pháp.

## Hướng thiết kế nên thử

[OpenAI Deep Research](https://openai.com/index/introducing-deep-research/) mô tả việc điều chỉnh hướng tìm theo dữ liệu thu được. [Anthropic về hệ thống research](https://www.anthropic.com/research/multi-agent-research-system) nhấn mạnh phát hiện khoảng thiếu và thay đổi cách tìm. [Hướng dẫn đánh giá](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) phân biệt hành trình và kết quả. [Tài liệu persistence](https://docs.langchain.com/oss/python/langgraph/persistence) cung cấp cơ sở tham khảo cho việc lưu trạng thái từng bước. Không cần thay framework để thử các ý này.

1. Lưu trạng thái từng tin theo nguồn và phiên bản, điều kiện cần kiểm, đoạn bằng chứng được phép giữ, lý do còn thiếu, công việc chưa xong và chi phí đã tiêu.
2. Tại mỗi mốc, so sánh đọc tiếp nguồn, xác minh ứng viên, hoặc tìm bằng chứng phản bác. Dùng model khi phải hiểu nghĩa. Dùng code cho quyền, phép tính, ràng buộc định danh, chống trùng, deadline, kiểm soát ngân sách và hủy.
3. Sau mỗi đợt, tính lại Top 5 và cập nhật partial trước khi chọn bước tiếp. Không bỏ tin chỉ vì thiếu thông tin, không tự xác nhận đạt khi chỉ có số tiền rời rạc.
4. So với hai nhánh cũ trong cùng ngân sách trên lô không trùng mã và họ nhu cầu. Tách ca có loại nhà, tiện ích, câu hỏi về giá, điều kiện phức hợp, thay đổi giá và khôi phục. Đo tính đúng của từng kết luận, số ca được phục vụ, lỗi phục hồi, lượt model và chi phí trên ca xác nhận đúng.

## Cách tái hiện

[probes.py](probes.py) là chẩn đoán quan sát, dòng pytest passed chỉ cho biết phép đo đã chạy. Dùng API fixture, SQLite tạm, nguồn HTTP tổng hợp và hàm scheduler thật. Cắt sau partial rồi làm hết lease có kiểm soát, không kill tiến trình hệ thống. Mặc định dùng trả lời giả lập để cô lập harness. Khi đặt HM_AUDIT_LOCAL, các phép đọc dùng Qwen qua loopback, ngoại trừ phép cố ý tiêm hai kết quả sai và kiểm tra sổ chi phí. Phép A/B chỉ đổi chiến lược của đối tượng test trong RAM, giữ giới hạn ba lượt và hai tin. Kết quả Qwen3.5-4B Q4_K_M, llama.cpp Vulkan1, 4096 token, reasoning off, nhiệt độ 0, một lần cho mỗi cấu hình. Không phải benchmark thị trường. Không gọi Gemini.

```powershell
$env:PYTHONPATH=(Resolve-Path backend/tests).Path
Set-Location backend
& ./.venv/Scripts/python.exe -m pytest -c pyproject.toml -s -q ../reports/f02-harness-audit-1224/probes.py --tb=short
# Khi đã có llama.cpp loopback, đặt đúng cổng trước khi chạy lại
$env:HM_AUDIT_LOCAL='17826'
& ./.venv/Scripts/python.exe -m pytest -c pyproject.toml -s -q ../reports/f02-harness-audit-1224/probes.py --tb=short
```

66 test hiện có về recovery, scheduler, jobs, evidence và normalized đều qua. Các test đó chưa phát hiện những khác biệt nêu trên. Chưa kiểm chứng PostgreSQL, UI, tin nguồn thật mới hay nhiều lần lấy mẫu trong đợt audit này.
