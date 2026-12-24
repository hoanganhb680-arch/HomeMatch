# F02 · Bản trước thẩm định, chỉ lưu để đối chiếu

Bản này đã được thay bằng [kế hoạch cuối](2026-12-24-homematch-f02-research.md). Các kết luận dưới đây là lịch sử.

**Mục tiêu** — Tăng tỷ lệ nhu cầu có ít nhất một lựa chọn trong Top 5 đáp ứng mọi điều kiện bắt buộc theo bằng chứng của đúng tin. Khi thiếu dữ kiện, cho người thuê biết cần hỏi gì. Chỉ xác nhận còn trống khi có căn cứ riêng, kèm thời điểm.

**Kiến trúc** — Giữ một job F02 sau A2A. Tìm trực tiếp và truy vấn chỉ mục web theo nhu cầu. Mỗi lượt tiếp theo xử lý một thiếu sót cụ thể có khả năng thay đổi kết quả. Dùng chung một bộ đối chiếu cho dữ liệu có cấu trúc và dữ kiện model đọc được.

**Công nghệ và hợp đồng** — Tận dụng Python, Pydantic, HTTPX, PostgreSQL, worker, Next.js và Playwright hiện có. Bảo toàn [hợp đồng hồ sơ](../../f01-plan.md) và [quyền từng nguồn](../../f02-source-permissions.md). Không cần kho sao chép bài đăng để bắt đầu.

## Quyết định đã chốt về hardcode

**Nguyên tắc kiểm tra một thay đổi** — Mỗi quyết định ảnh hưởng tới tìm, loại hoặc xếp tin phải truy được về nhu cầu đã lưu, bằng chứng của đúng căn, hợp đồng nguồn hoặc giới hạn vận hành. Nếu lý do duy nhất là một câu, địa danh, nguồn hay mã tin từng xuất hiện trong bài test thì thay đổi đó không đạt.

| Ai quyết định | Trách nhiệm | Điều không được làm |
|---|---|---|
| F01 và A2A | Model hiểu hội thoại, ý định tìm, hoãn, phạm vi và ưu tiên. F02 nhận snapshot đã commit cùng hai version. | Thêm điều kiện bắt đủ khu vực và ngân sách, suy HARD từ từ khóa, tự đổi scope hay buộc người thuê bấm xác nhận. |
| Model trong F02 | Hiểu lời văn tự do, xác định điều kiện áp dụng cho căn nào, chỉ ra bằng chứng và đề xuất hướng tìm tiếp khi cần. | Đưa danh sách câu mẫu, tên thành phố, giá hoặc đáp án holdout vào prompt để quyết định kết quả. Phát minh dữ kiện, quyền truy cập hay mức bắt buộc. |
| Adapter nguồn | Đọc trường có nghĩa được công bố, chuẩn hóa đơn vị, phân trang, nhận diện ID và phạm vi hỗ trợ của chính nguồn. | Dùng phạm vi một sàn để giới hạn toàn hệ thống. Dùng regex hoặc từ điển để đoán nghĩa câu tự do, xem ID bài là ID căn. |
| Backend F02 | Kiểm quyền và chứng cứ, tính toán từ dữ kiện đã xác định, so với HARD/SOFT, chọn hành động khả thi theo ngân sách, chống trùng và giữ đúng version. | Cộng điểm theo tên sàn hay khu quen, ép đủ 5, coi thiếu dữ liệu là đạt, lấy số lượt đăng lại làm bằng chứng. |

**Khi thiếu căn cứ** — Phân biệt thiếu, mâu thuẫn và có bằng chứng vi phạm. Nếu model lỗi hoặc nguồn không đọc được, giữ các trường có bằng chứng độc lập. Hiện rõ phần chưa kiểm tra. Không chuyển sang đoán bằng từ khóa, địa bàn mặc định hay dữ liệu demo. Nhu cầu chưa diễn đạt được bằng trường chuẩn vẫn giữ nguyên điều kiện, độ bắt buộc và nguồn gốc. Không thêm trường đặc thù chỉ để xử lý một câu.

### Kiểm thử bắt buộc trước khi nhận từng mốc

- [ ] **M0 · Cách ly bộ chấm.** Khóa bộ chấm, ngân sách, phân tập và mẫu đối chứng trước khi chỉnh runtime. Kiểm tra cả code, prompt, cấu hình, dữ liệu mẫu và UI. Cấm dùng ID ca, URL đặc biệt hoặc nhãn đánh giá để phân nhánh trong sản phẩm.
- [ ] **M1 · Cặp cùng nghĩa và cặp đổi nghĩa.** Diễn đạt lại, đổi thứ tự câu và cách viết số mà giữ nguyên nghĩa thì kết luận theo từng tiêu chí phải nhất quán. Giữ nguyên số tiền nhưng đổi từ cả căn sang mỗi người, tháng đầu, hoặc tổng kèm phí thì căn cứ và kết luận phải phản ánh đúng ý mới. Bỏ đoạn chứng minh duy nhất thì không còn PASS. Đảo thứ tự hai tin mâu thuẫn phải giữ mâu thuẫn.
- [ ] **M2 · Đổi địa bàn và nguồn.** Dùng địa danh chưa có trong dev, khu trùng tên và một nguồn không hỗ trợ khu đó. Kiểm tra truy vấn gửi đi và lý do loại từng tin. Các nguồn phù hợp khác vẫn được xét. Khi không có nguồn đủ quyền, kết quả phải nói rõ giới hạn.
- [ ] **M3 · Thay đổi thứ tự và lượng tin lặp.** Trên cùng dữ kiện, tráo thứ tự phản hồi và nhân bản cùng bài. Số căn đã xác minh và mức tin cậy không được tăng do lặp. Thử lại, hủy hoặc khởi động lại không làm mới hạn mức.
- [ ] **M4 · Đổi trạng thái hội thoại.** Kiểm cả tìm ngay, bổ sung sau nhiều lượt, hoãn, sửa một trong hai scope và nối lại. Đối chiếu receipt, snapshot, job, Top 5 và UI. Một yêu cầu tìm đã bàn giao hợp lệ chỉ tạo một job. Yêu cầu hoãn không tạo job. Kết quả cũ không hiển thị như kết quả của hồ sơ mới.

Với mỗi lỗi, ghi nguyên nhân, thêm ca tái hiện trước khi sửa và một biến thể độc lập sau sửa. Ghi bằng chứng trước/sau và chi phí vào báo cáo mốc. Kiểm thử offline xác minh logic và bất biến. Đánh giá hiểu ngôn ngữ cần dữ liệu mới qua model thật. Mốc thiếu bằng chứng giữ trạng thái chưa xác minh.

## 1. Chấm lại từ kết quả người thuê nhận được

Giữ hướng tìm theo từng căn của bản cũ. Điều cần sửa là thứ tự đầu tư. Thêm nguồn, đọc sâu và lập lại kế hoạch giải quyết ba lỗi khác nhau. Nếu sửa cả ba rồi chỉ so số URL, sẽ không biết phần nào đáng trả tiền.

Tính lại trên [8 ca đầu](../../../reports/f02-multisource/final.json) và [6 ca sau](../../../reports/f02-multisource/fresh.json). Mỗi ca có trần 5 lượt khám phá và 6 lượt chi tiết, 0 lượt model. Mỗi vị trí đạt khi cả địa bàn, giá và diện tích đều được bộ máy cũ gắn PASS.

| Phương pháp | Vị trí hiển thị | Đạt theo máy | Nhu cầu có ≥1 tin đạt | Khám phá + chi tiết |
|---|---:|---:|---:|---:|
| Baseline | 49 | 4 | 2/14 | 33 + 66 |
| Adaptive | 50 | 5 | 3/14 | 33 + 66 |
| Federated | 50 | 5 | 3/14 | 44 + 66 |

Adaptive và Federated cùng đưa ra 5 URL đạt cho cùng 3 nhu cầu. Federated dùng thêm 11 lượt, tăng 11,1% tổng lượt đọc. Tám URL Hausto thế chỗ các URL cũ, bổ sung thông tin diện tích nhưng đều thiếu căn cứ giá. Hai tập có chung ít nhất [một tin](https://helprentdanang.com/danang/rentals/apartment/room-hai-chau-bd35ed76/). Dùng cả 14 ca làm hồi quy. Chưa có chấm độc lập, chưa chứng minh 5 căn phân biệt hay còn trống.

| Trên 50 vị trí Federated | Số vị trí | Cần kiểm tra |
|---|---:|---|
| Đủ ba trường theo máy | 5 | Kiểm lại nguy cơ kết luận sai |
| Chỉ thiếu giá | 15 | Giá này áp dụng cho ai, căn nào, bao lâu, gồm phí nào? |
| Chỉ thiếu diện tích | 7 | Diện tích thuộc đúng phòng hay toàn nhà? |
| Thiếu cả hai | 23 | Có bằng chứng trong chi tiết hay phải tìm nguồn khác? |

**Ước lượng trần trên danh sách cố định.** Giả sử mọi giá còn thiếu đều hợp lệ, số nhu cầu đạt có thể tăng từ 3 lên tối đa 8/14. Chỉ bổ sung diện tích thì tối đa 6/14. Bổ sung cả hai vẫn chỉ tới 11/14. Long Biên, Hải Phòng và Khánh Hòa đều không có tin hiển thị ở cả ba nhánh. Những con số này là giả định lạc quan, chưa phải lợi ích đo được của Gemini. Cần kiểm tra cả ứng viên từng bị loại trước Top 5.

<details>
<summary>Tái tính bảng thiếu dữ kiện và giới hạn trên từ thư mục gốc repo</summary>

```python
from collections import Counter
from pathlib import Path
import json
root = Path("reports/f02-multisource")
a,b = [json.loads((root/f"{f}.json").read_text("utf-8"))["cases"] for f in ("final","fresh")]
for arm in zip(*(a+b)):
    top = [t for r in arm for t in r["top"]]
    def missing(t):
        return frozenset(k for k,v in t["findings"].items() if v!="PASS")
    def served(ignore):
        return sum(any(missing(t)<=ignore for t in r["top"]) for r in arm)
    print(arm[0]["engine"],len(top), Counter(tuple(sorted(missing(t))) for t in top),
          [served(fields) for fields in (set(),{"budget.max"},{"floor_area.min"},{"budget.max","floor_area.min"})])
```

</details>

## 2. Nghiên cứu và khả năng áp dụng

**Bản rà soát bổ sung ngày 24/12/2026.** Ưu tiên khả năng mở được bản đăng và kiểm chứng đúng căn. [Thử 12 truy vấn web và 9 lượt tìm eno.vn](../../../reports/f02-multisource/web-probe-2026-12-24.md) cho thấy 6 truy vấn mở tìm được 66 URL, trong đó 25 URL chỉ xuất hiện với cách hỏi thứ hai. Không URL nào qua bộ đọc web của Federated. Ba truy vấn Facebook bị công cụ chặn đường dẫn nhóm. Đây là phép thử khả năng tiếp nhận URL, chưa đo hiệu quả của model hay nhà cung cấp tìm kiếm nào.

[Benchmark cũ](../../../tools/f02_federated_trial.py#L67) xóa cấu hình F02 và khóa Gemini, chạy [không có model](../../../tools/f02_federated_trial.py#L36). Hạn chế kết luận của bảng trên trong phạm vi các adapter được bật khi đó. Tách hai câu hỏi khi làm lại. Nguồn nào có thêm ứng viên đọc được? Với cùng đầu vào đọc được, model và lịch nào giúp chọn đúng hơn?

### Cơ chế học từ ChatGPT và Gemini

| Căn cứ công khai | Ứng dụng cụ thể | Điều cần chứng minh |
|---|---|---|
| [ChatGPT Shopping tích hợp danh mục nhà cung cấp](https://openai.com/index/powering-product-discovery-in-chatgpt/) | Ưu tiên kết nối API hoặc feed được phép theo nhu cầu. Tách ID nhà cung cấp, tòa, căn và bản đăng. Kiểm thời điểm cập nhật, hiệu lực giá và tình trạng còn trống riêng. | Có thêm lựa chọn được kiểm chứng sau khi loại đăng lại. Một feed thiếu giá theo căn vẫn có thể không giải quyết được vấn đề. |
| [ChatGPT Shopping cho so sánh và phản hồi trong khi tìm](https://openai.com/index/chatgpt-shopping-research/) | Trả sớm thẻ có bằng chứng, so cạnh nhau theo chi phí, địa bàn và điều còn thiếu. Nhận chỉnh sửa qua chat. Loại một tin chỉ ảnh hưởng lựa chọn đó trong lượt tìm, trừ khi người dùng nêu thay đổi nhu cầu rõ ràng. | Thời gian tới thẻ hữu ích đầu tiên giảm, thay đổi không tự ghi mặc định hay tạo job trùng. |
| [OpenAI Web Search tách danh sách nguồn đã tham khảo và trích dẫn](https://developers.openai.com/api/docs/guides/tools-web-search) | Nhật ký tách tìm thấy, đã mở, đọc thành công và dùng làm chứng cứ. Mỗi kết luận có tham chiếu đúng trường, đúng căn và thời điểm. | Kiểm riêng trích dẫn có thực sự hỗ trợ kết luận và tỷ lệ kết luận có đủ chứng cứ, theo [nghiên cứu về khả năng kiểm chứng](https://arxiv.org/abs/2304.09848). |
| [Gemini Deep Research tìm lại khi phát hiện thiếu thông tin](https://blog.google/innovation-and-ai/technology/developers-tools/deep-research-agent-gemini-api/) | Sau lần đọc đầu, model có thể đề xuất truy vấn bổ sung dựa vào điều còn thiếu, phản chứng hoặc cơ hội đổi Top 5. Có thể dừng. Dùng dữ kiện đã chuẩn hóa và khử thông tin cá nhân. | So với một truy vấn khác cùng chi phí nhưng không nhận kết quả vòng đầu. Đo lợi ích của phản hồi, tránh nhầm với lợi ích được tìm nhiều hơn. |
| [Gemini URL Context ưu tiên bản đã lập chỉ mục rồi mới tải nếu cần](https://ai.google.dev/gemini-api/docs/url-context) | Tách phát hiện khỏi đọc sâu. Tái sử dụng quan sát còn hạn khi được phép. Nếu giá hoặc trạng thái có thể đã thay đổi, ưu tiên xác minh lại tại nguồn trước khi khẳng định. | Lưu riêng ngày đăng, ngày cập nhật do nguồn cung cấp và thời điểm đọc. Mở trang hôm nay không chứng minh hôm nay còn phòng. |

**Giới hạn tích hợp.** Học cơ chế từ tài liệu công khai, không suy đoán prompt hay quyền truy cập nội bộ. [Điều khoản Gemini API về Google Search Grounding](https://ai.google.dev/gemini-api/terms#grounding-with-google-search) hạn chế tách link tự động để lập chỉ mục hoặc xác định trang cần thu thập. Không dùng Grounding làm đầu vào URL cho crawler F02. Không mặc định quyền gửi nội dung tới LLM khi chỉ được đọc tại nguồn. [Tavily cũng không cấp quyền đối với nội dung bên thứ ba](https://help.tavily.com/articles/4716869118-attribution-third-party-content-rights). Dùng model hiện có để lập truy vấn và đọc dữ liệu đủ quyền. Chưa cần mua dịch vụ hoặc chạy nguyên một phiên Deep Research cho từng người thuê.

### Model local ưu tiên cho F02

**Chọn thử [Qwen3.5-4B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/e87f176479d0855a907a41277aca2f8ee7a09523) trên llama.cpp Vulkan.** [Báo cáo và dữ liệu đối chứng](../../../reports/f02-multisource/local-model-2026-12-24.md) ghi nhận 8/8 hành động đúng nhưng có truy vấn sai vùng, 11/12 quyết định phạm vi giá đúng và 5/8 cặp chọn thẻ đúng cả hai thứ tự. Chưa đủ điều kiện thay Gemini toàn bộ. Phạm vi này chỉ xét F02, giữ F01, Zep và cơ chế hoãn hiện có.

- [ ] **M0.** Giữ ca tổng hợp đã xem làm hồi quy. Khóa tập mới có bản đăng thật đủ quyền và ca chưa từng thử. Chấm riêng ý nghĩa truy vấn, không dùng việc trả JSON hợp lệ hoặc chọn đúng hành động làm bằng chứng đã tìm đúng. Đối chiếu không model, model cũ, model mới, và chỉ dùng Gemini trong hạn mức đã chốt.
- [ ] **M1.** Mở rộng [adapter nội bộ](../../../backend/app/research_local.py) và [cách chọn model theo tác vụ](../../../backend/app/research_intelligence.py#L91). Cấu hình model và endpoint thuộc hạ tầng. Không cài tên model, ví dụ test hay từ khóa vào logic nghiệp vụ. Bổ sung kiểm thử timeout, đầu ra thiếu, khả năng gắn bằng chứng và tính độc lập của provider. Không nâng giá “từ” thành giá cố định chỉ vì model đồng ý. Khi chưa đủ chứng cứ giữ trạng thái thiếu.
- [ ] **M2–M3.** Ưu tiên local để đề xuất hướng tra cứu trong tập hành động còn quyền và ngân sách. Cung cấp snapshot hiệu lực và tham chiếu ứng viên, loại lịch sử đã bị thay thế khỏi đầu vào của planner. Model đề xuất tiêu chí nào cần khai thác, adapter dựng bộ lọc từ giá trị đã lưu và địa bàn đã đối chiếu. Không cho văn bản model tự đổi địa bàn, thêm HARD hay khôi phục yêu cầu đã rút. Giữ một nhánh tìm trực tiếp khi model hỏng. Chỉ dùng gợi ý thứ tự đọc sau đối chứng, không dùng điểm model để loại căn.
- [ ] **M4.** Thử với cả stack trên máy 4 GB VRAM. Một model trong bộ nhớ, một lượt đồng thời, context 4.096 cho thử nghiệm F02 ngắn. Đo riêng nạp lạnh và warm-up bằng dữ liệu tổng hợp cho mỗi loại tác vụ trước khi báo sẵn sàng. Không chờ khởi động model trong đường phản hồi chat. Nếu văn bản dài phải chia theo căn có ngữ cảnh hoặc từ chối kết luận, không cắt mất đính chính. Không công khai cổng model. Loopback trong container khác Windows host, kiểm đường mạng thực tế trước khi bật. Đo RAM, VRAM, lỗi thiếu bộ nhớ, p95, hàng đợi, tác động đến UI và số lần phải gọi cloud.
- [ ] **Chính sách quota.** Mặc định thí nghiệm local dùng 0 Gemini. Nhánh so sánh hoặc xử lý ca khó mới được gọi cloud khi có quyền gửi dữ liệu và chi phí còn lại, tối đa một lần chuyển sang cloud mỗi job thử. Tất cả lần gọi kể cả retry trừ cùng ngân sách trước I/O. Không tự chuyển lên cloud khi local lỗi. Khi hết quota hoặc nhận 429, tiếp tục bằng dữ kiện đủ chứng cứ, không xoay key. Chỉ chọn cấu hình giảm lượt Gemini khi chất lượng và an toàn qua điều kiện phát hành bên dưới.

### Lựa chọn công cụ

| Phương án | Kết luận và phép thử quyết định |
|---|---|
| Tìm theo yêu cầu, không tự lập kho tin | Khả thi khi có chỉ mục bên ngoài hoặc API nhà đăng. [ChatGPT Search](https://help.openai.com/en/articles/9237897-searching-the-web-with-chatgpt) và [Shopping Research](https://openai.com/index/chatgpt-shopping-research/) gợi ý tìm nhiều hướng, so sản phẩm rồi kiểm chứng. Đo số nhu cầu được giải quyết thêm sau khi mở được tin gốc. Chưa có căn cứ suy ra độ phủ nhóm Facebook tại Việt Nam. |
| Tìm trực tiếp | Dùng [eno.vn](https://eno.vn/developers/mcp), [HelpRent](https://helprentdanang.com/for-agents/), [Hausto](https://www.hausto.com/llms.txt) và [Trọ Hà Nội](https://trohanoi.com/llms-full.txt) trong phạm vi được phép. ID bài, slug hay UUID chỉ đại diện bản đăng cho đến khi nhà cung cấp chứng minh định danh từng căn. Đo giá trị riêng của từng nguồn khi bỏ nó ra. |
| Bổ sung chỉ mục web | Cấu hình [SearXNG local](../../../ops/searxng/settings.yml) hiện chỉ có Mwmbl. Thử một đối chứng Tavily Basic nếu đủ quyền, có khóa và dùng được gói miễn phí. [Đơn giá](https://docs.tavily.com/documentation/api-credits) là 1 credit mỗi lượt Basic, 12 nhu cầu × tối đa 2 truy vấn = 24 credit, tính cả thử lại trong trần. Chỉ lấy đầu mối, tắt đọc toàn văn tự động. Hiệu quả tiếng Việt chưa biết. |
| Đọc sâu có chọn lọc | [Adaptive-RAG](https://aclanthology.org/2024.naacl-long.389/) gợi ý phân bổ chi phí theo độ khó. Thử một lượt đọc gộp phần văn bản có thể đổi quyết định, giữ ranh giới từng tin. So với cùng tập tin chưa dùng LLM. Không suy rộng kết quả hỏi đáp sang nhà thuê. |
| Nhiều agent hay tự xây kho | Tạm hoãn. [Anthropic](https://www.anthropic.com/engineering/building-effective-agents) phân tích chi phí và độ trễ khi tăng độ phức tạp. Chưa có bằng chứng thêm agent giải quyết thiếu giá hoặc quyền đọc. Chỉ xét chỉ mục riêng khi có feed được phép lưu và đo được lợi ích về độ mới, độ phủ và chi phí. |

### Facebook có cần chọn nhóm trước không?

Không cần bắt người thuê chọn nhóm. Truy vấn web có thể tìm liên kết công khai trên nhiều nhóm nếu được lập chỉ mục. [Tác giả Homigo](https://viblo.asia/p/crawl-100000-tin-phong-tro-moi-tuan-va-phan-tich-bang-gemini-ai-K9Vy8Yd5LQR) mô tả thu thập trước và lưu vào MongoDB. Con số [500+ nhóm do sản phẩm công bố](https://home.homigo.life/) chưa cho biết bao nhiêu tin còn hiệu lực, bao nhiêu căn khác nhau hay HomeMatch được phép đọc gì.

[Meta Content Library](https://developers.facebook.com/documentation/meta-content-library/content-library-api/guides/fb-posts) có khả năng tìm bài theo truy vấn trong phạm vi [nghiên cứu có xét duyệt](https://about.fb.com/news/2023/11/new-tools-to-support-independent-research/). Chưa có quyền dùng nó làm nguồn cho HomeMatch. [Meta giới hạn thu thập tự động](https://about.fb.com/news/2021/04/how-we-combat-scraping/). Với điều kiện hiện tại, phân biệt bốn mức sau.

1. Thấy URL nhóm hoặc đoạn trích trên web. Chỉ tính lượt phát hiện. Không đưa vào Top 5 dựa trên snippet.
2. Sàn được phép đọc ghi xuất xứ Facebook. Chấm dữ kiện trên sàn, dẫn nguồn sàn, không tính đã mở bài gốc.
3. Có feed hợp lệ, nội dung được phép chia sẻ hoặc Page cấp quyền phù hợp. Chỉ đọc trong phạm vi được cấp, kiểm riêng quyền gửi model, lưu và hiển thị.
4. Có xác nhận tình trạng còn trống kèm thời điểm. Tách khỏi trạng thái URL còn truy cập được.

Đo riêng số liên kết, số bài gốc thực đọc, số nhóm có bài đọc được và số nhu cầu có thêm kết quả đạt. Nếu chỉ có đầu mối, công bố đúng mức đó. Không lấy tài khoản cá nhân làm kênh thu thập tự động.

## 3. Thiết kế đề xuất và điểm cần kiểm tra

`Hồ sơ đã commit → A2A → lập danh sách nguồn khả thi → tìm song song có giới hạn → đọc chi tiết → đối chiếu từng căn → chọn việc tiếp theo hoặc trả Top 5`

**Ràng buộc chung.** Một job có một chủ sở hữu, hai version, một ngân sách và sổ lượt đọc. Không tạo job mới vì đổi câu truy vấn. Không bổ sung bước bắt chọn khu, nhóm, ngân sách hoặc nút tìm. Tránh gửi tên, liên hệ, lịch sử chat hay địa chỉ riêng vào công cụ tìm web. Trang ngoài là dữ liệu không tin cậy. Quyền nguồn, đích HTTP, deadline, hủy và chi phí do backend kiểm soát. Chỉ lưu dữ kiện cần thiết trong thời hạn được phép.

| Rủi ro cần rà | Quyết định |
|---|---|
| Hai cách chấm giá khác nhau | [Đường tự động](../../../backend/app/research_matching.py#L153) có thể cho đạt với `MONTHLY_MENTION`, [đường đánh giá](../../../backend/app/research_assessment.py#L131) yêu cầu cả căn và đúng phạm vi. Hợp nhất cách đánh giá trong sản phẩm, giữ người chấm chuẩn độc lập. Kiểm ở M0–M1. |
| Bỏ sót tỉnh hoặc trộn vùng | [seed_sources](../../../backend/app/research_scheduler.py#L361) có thể xếp nguồn Hà Nội khi chưa xác định được thành phố. Tách “không rõ” khỏi “nguồn hỗ trợ”. Danh sách địa bàn do từng nguồn công bố chỉ giới hạn chính nguồn đó. Kiểm ở M2. |
| Tìm web rộng nhưng không mở được | [research_web](../../../backend/app/research_web.py#L69) chỉ nhận vài mẫu URL. Ghi riêng số đầu mối bị từ chối theo lý do, dùng danh mục quyền chung. Giữ kiểm địa chỉ mạng và chuyển hướng. Kiểm ở M2. |
| Nhiều lượt đọc không giúp người thuê | Dùng [sổ lượt đọc hiện có](../../../backend/app/research_runtime.py) để so với luân phiên. Giữ một bộ điều phối. Thử ở M3 khi M1 hoặc M2 có tín hiệu. |
| Gợi ý chấm lại nhưng thao tác thất bại | [Nút trong chat](../../../backend/app/chat_research.py#L236) xét cả báo cáo, [bộ lọc bản đăng](../../../backend/app/research_reassessment.py#L29) còn giới hạn nguồn. Dùng chung kiểm tra có ít nhất một bản đăng đủ điều kiện. Kiểm ở M4. |

Giữ adapter đang chạy, đường quay lại baseline, bài kiểm thử cũ, demo tách biệt và toàn bộ lịch sử. Chưa đề xuất xóa file. Không thêm danh sách từ khóa Việt, địa bàn hoặc nhóm để ép kết quả. Kiểm định dạng số, đơn vị, schema và năng lực nguồn vẫn cần thiết. Model xử lý nghĩa câu, điều kiện và tham chiếu. Model không tự cấp quyền, thay đổi HARD/SOFT hay tự chấm mình đúng.

## 4. Kế hoạch thực hiện M0–M4

### M0 · Khóa phép đo và kiểm lại tin đang báo đạt

- [ ] Giữ nguyên báo cáo đã có. Ghi manifest mã và cấu hình gồm cả file chưa commit, quyền, thời điểm, hạn mức, phiên bản model và prompt. Mở rộng `tools/f02_federated_trial.py` để xuất lý do rơi ở từng bước. Trong `tools/f02_federated_score.py` tách thống kê máy và nhãn người chấm.
- [ ] Trước khi sửa, thêm ca trong `backend/tests/test_federated.py` chứng minh hai URL cùng căn không tăng số căn, một nhu cầu có năm kết quả chỉ tính một lần, nhu cầu rỗng nằm trong mẫu số. Xác nhận số liệu cũ bằng đoạn mã mục 1.
- [ ] Đóng băng hai phép đo độc lập. Dùng tập phản hồi cố định được phép lưu hoặc phát lại trong RAM cho kiểm thử bộ đọc và xếp hạng, tham khảo [BrowseComp-Plus](https://arxiv.org/abs/2508.06600). Với tìm nguồn, đo live xen kẽ trên cùng cửa sổ thời gian. Không loại các URL không mở được khỏi thống kê độ phủ. Nếu thiếu quyền giữ phản hồi thì chỉ lưu tổng hợp và đánh dấu giới hạn tái lập.
- [ ] Che tên thuật toán và thứ hạng. Trộn ứng viên các nhánh, cả mẫu bị loại và ngoài Top 5. Rà trước 5 tin đạt và 15 vị trí chỉ thiếu giá. Tách thiếu do nguồn, do không mở được, do trích xuất, do gắn sai căn và do xếp hạng. Nếu bản gốc đã hết hạn và thiếu bằng chứng lưu hợp lệ, đánh dấu không chấm được. Lần đọc mới là một quan sát mới.
- [ ] Khóa nhãn từng HARD và ghi rõ truy xuất bằng chứng. Cần người thứ hai xử lý ca mâu thuẫn hoặc nghi gộp nhầm. Nếu chưa có, chỉ công bố số liệu thăm dò. Giữ nhãn ngoài prompt và dữ liệu runtime theo nguyên tắc [đánh giá kết quả của agent](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents).

**Điều kiện qua mốc** — Tái tạo được thống kê cũ, có danh sách lỗi kèm mẫu và tách được nguồn thiếu thông tin khỏi bộ đọc bỏ sót. M1 và M2 có thể thử độc lập trên cùng bản khóa.

### M1 · Sửa đúng nghĩa của bằng chứng trước khi tăng lượt gọi model

- [ ] Kiểm chứng cả bằng chứng bác bỏ. Mỗi lựa chọn giữ riêng nguồn gốc, căn áp dụng, điều kiện giá, bằng chứng ủng hộ và mâu thuẫn. So cả nội dung đính chính, các bản đăng lại và các biến thể trong cùng bài khi đủ quyền. Nếu xóa hoặc đổi một câu đính chính làm thay đổi nghĩa thì kết luận phải đổi tương ứng. Một trích đoạn đúng chữ nhưng sai đối tượng không đạt.

- [ ] Viết ca đỏ trong `test_research_assessment.py`, `test_research_adversarial.py` và `test_verified_research.py` ở `backend/tests`. Giữ nguyên số tiền, thay người trả, kỳ thuê, tháng ưu đãi, phụ phí, diện tích chung, căn đã hết. Đảo thứ tự hai căn có giá và diện tích khác nhau. Thử tin có chỉ thị giả cho model.
- [ ] Qua `backend/app/research_reader.py` và `research_intelligence.py`, chuyển dữ liệu có cấu trúc hoặc lời văn được phép xử lý thành quan sát có ID tin, tham chiếu căn, trường, giá trị, đơn vị, phạm vi, thời hạn, nguồn, đoạn chứng minh và thời điểm. Kiểm đoạn trích thuộc đúng bản đọc. Chỉ gửi Gemini đoạn đủ ngữ cảnh khi có khoảng trống có thể giải quyết. Từ chối gán chéo giữa các tin trong lô.
- [ ] Dùng chung phép đối chiếu tại `research_assessment.py` và `research_matching.py`. Ví dụ trần tổng 5 triệu, tiền thuê 4,8 triệu và phí bắt buộc 400 nghìn cùng kỳ thì vi phạm. Phí chưa rõ thì giữ thiếu. Giá theo người không tự nhân thành giá cả căn. Dữ kiện xung đột không được nâng thành đạt bằng biểu quyết. Giữ nguyên điều kiện phức hợp và thứ tự ưu tiên từ snapshot.
- [ ] So hai nhánh cùng dữ liệu với và không có LLM. Đo số nhu cầu được giải quyết thêm, số nhận sai, số từ chối đúng và chi phí. Nếu nguồn không có dữ kiện thì dừng đọc sâu, chuyển sang thử nguồn khác. Không dùng Gemini để điền thông tin vắng mặt.

### M2 · Đo độ phủ thực của nguồn và địa lý

- [ ] Làm trước phép thử không tốn model. Ghi số đếm theo nguồn và lý do rơi tại từng bước. Dùng các trạng thái riêng cho kết quả rỗng, bị chặn, thiếu quyền, không có adapter, lỗi đọc, sai địa bàn và tin vi phạm. Nếu chưa có đường từ kết quả web tới chi tiết hợp lệ, ưu tiên xác minh quyền và kết nối nguồn có khả năng bổ sung nhiều nhu cầu nhất. Chưa tăng ngân sách tìm web.
- [ ] Với từng nguồn, kiểm hợp đồng truy vấn, đọc, gửi model, lưu, hiển thị và cách nhận diện căn. Nếu được phép, dùng đầu mối để tìm lại qua API nhà đăng rồi đối chiếu ID và thuộc tính. Không tự suy ID từ URL. Thử ít nhất một đường đọc đầu cuối trước khi mở rộng. Khi chưa có đường hợp lệ, ghi rõ phần đó bị chặn và tiếp tục thử các kênh độc lập.
- [ ] Phân biệt bộ lọc tìm ứng viên với điều kiện chấm bắt buộc. Chỉ đẩy điều kiện xuống nguồn khi toán tử, đơn vị, phạm vi và giá trị biên tương thích. Nếu bộ lọc có nguy cơ bỏ sót, thử bỏ riêng bộ lọc đó trong ngân sách, rồi chấm lại theo đúng snapshot. Đo cả sai vùng từ tìm toàn văn, giá đúng bằng trần, giá theo người và ca mọi tin đều vượt trần. Không tự tăng giá hoặc đổi vùng khi trả kết quả.

- [ ] Tạo ca thất bại trong `test_research_geo.py`, `test_research_discovery.py`, `test_research_scheduler.py` và `test_federated.py` cho địa danh trùng tên, địa điểm chưa định vị, khu vực SOFT, lỗi 429, kết quả rỗng, URL trùng và trang ngoài quyền.
- [ ] Tách chọn nguồn trong `research_scheduler.py`, `research_discovery.py` và `research_web.py`. Dùng địa danh gốc, kết quả định vị có độ tin cậy và phạm vi nguồn. Khi chưa định vị, thử truy vấn địa danh gốc trên nguồn rộng. Báo chưa xác định nếu vẫn mơ hồ. Không lấy một thành phố mặc định. Giữ ETA ngoài quyết định HARD khi ghim hoặc lộ trình chưa đủ căn cứ.
- [ ] Thử trên 12 nhu cầu dev mới, gồm cả khu trước đây ít tin. So nguồn trực tiếp với trực tiếp cộng chỉ mục web trong cùng trần, dành tối đa 2 trong 5 lượt khám phá cho web. Đo số URL mới → mở hợp lệ → đúng vùng → có bằng chứng → thay đổi Top 5. Ghi riêng nhánh Facebook. Không có dịch vụ đủ quyền thì ghi chưa thử.
- [ ] Giữ nguồn nào thực sự bổ sung lựa chọn hoặc giải quyết thiếu sót với chi phí hợp lý. Nếu chỉ tăng URL, không bật mặc định. Nếu không có tin được phép đọc, báo hạn chế độ phủ, tránh kết luận khu vực không có phòng.

### M3 · Chọn lượt đọc tiếp theo theo kết quả thực tế

- [ ] Kiểm lại đường [lập truy vấn](../../../backend/app/research_scheduler.py#L430). Hiện model nhận chủ yếu tên tiêu chí và thống kê, trả [một cụm từ](../../../backend/app/research_intelligence.py#L18) rồi backend ghép địa bàn. Hai nhu cầu cùng tên trường nhưng khác giá trị có thể mất khác biệt. Thêm test cho hai hồ sơ như vậy trước khi sửa. Tách dữ kiện được phép dùng để suy luận khỏi dữ liệu được phép gửi lên web. Backend gắn tham chiếu vùng công khai, áp bộ lọc nguồn và kiểm dữ liệu riêng tư.
- [ ] Cho model thấy những giá trị và điều kiện liên quan đã lọc, các hướng đã thử, nguồn còn khả dụng, giới hạn còn lại và lý do thất bại. Phân biệt hết ứng viên, còn mô tả chưa đọc, bản đăng mâu thuẫn và nguồn không thể truy cập. Một đề xuất phải nêu điểm còn thiếu và bằng chứng nào có thể thay đổi quyết định. Nếu còn văn bản phù hợp, có thể đọc sâu thay vì sinh thêm truy vấn. Kiểm tra cả trường hợp đã có năm tin nhưng một tin có dấu hiệu sai hoặc lỗi thời.
- [ ] So các cách dùng lượt khám phá thứ hai trên cùng tập nguồn và ngân sách. Đối chứng dùng hướng tìm khác đã lập từ hồ sơ. Nhánh thử có thêm kết quả lượt đầu. Không cấp thêm lượt chỉ cho nhánh thử. Có thể dùng cùng model và số lượt ở đợt đối chứng riêng. Không dùng thử nghiệm 12 request khả thi để tuyên bố thắng.

- [ ] Khóa kiểm thử `test_research_scheduler.py` và `test_research_recovery.py`. Dùng cùng phản hồi, tráo thứ tự nguồn, mô phỏng một nguồn lặp tin, lỗi giữa chừng và worker nhận lại job.
- [ ] Trong `research_scheduler.py`, lập các hành động hợp lệ. Khi đã có ứng viên sát Top 5, xét việc xác minh điều kiện còn thiếu có thể đưa tin vào danh sách hoặc loại một tin sai. Khi thiếu lựa chọn, thử nhánh chưa khảo sát. Khi chỉ còn tin lặp, cho model đề xuất truy vấn khác nếu có cơ sở. Mỗi bước ghi lý do, chi phí và kết quả thực.
- [ ] So với luân phiên và Adaptive trên cùng nguồn, cùng bộ chấm, cùng lượt model. Tắt riêng từng thay đổi để đo đóng góp. Khi chưa đủ dữ liệu ước lượng xác suất thành công, giữ lịch đơn giản. Dừng nếu hết ngân sách, hủy, snapshot cũ hoặc không còn hành động hữu ích. Không tự sinh thêm lượt khi retry.

### M4 · Kiểm từ chat tới Top 5 và quyết định phát hành

- [ ] Trả từng phần từ cùng job, đánh dấu kết quả tạm thời và chỉ thay khi có bằng chứng mới. Duy trì định danh thẻ để giữ lựa chọn đang xem. Cho so sánh theo các tiêu chí thực có, hiển thị lý do thay đổi và thời điểm đọc. Phản hồi về một tin không tự tạo HARD. Nếu nhu cầu thực sự đổi, F01 commit trước, sau đó ngừng công bố phiên bản cũ. Kiểm việc đổi chat, hoãn, hủy và đọc lại khi đang có kết quả tạm.

- [ ] Trong `chat_research.py` và `research_reassessment.py` dùng cùng điều kiện chấm lại. Kiểm báo cáo chỉ có Hausto, báo cáo trộn, hết TTL, hồ sơ đổi giữa lúc đọc, hai tài khoản, dừng và reconnect. Đối chiếu `test_research_jobs.py`, `test_research_a2a.py` với PostgreSQL thật trên DB test.
- [ ] Kiểm `web/app/hanoi-search.tsx` qua `web/tests/chat-research.spec.ts`, `research-progress.spec.ts` và `research-adversarial.spec.ts`. Từ chat tự nhiên tạo đúng một job, hoãn thì không chạy. Đổi chat rồi quay lại không tạo thêm job. Hiện nguồn thực đọc, nguồn lỗi và phần chưa khảo sát. Mỗi thẻ có giá theo phạm vi, địa bàn, chứng cứ, điều còn thiếu và câu hỏi có ích nhất. Tin vi phạm HARD hoặc đã hết có căn cứ ra khỏi đề xuất. Tin thiếu tọa độ vẫn được xét.
- [ ] Thử chấm mù trên ít nhất 24 nhu cầu giữ riêng làm đợt đầu. Tách theo họ yêu cầu và cụm tin đăng lại, kiểm trùng sau thu thập trước khi mở nhãn. Nếu thiếu mẫu độc lập thì thu đợt mới. Không sửa thuật toán bằng chính tập này rồi dùng lại để tuyên bố thắng.

## 5. Ngân sách, kiểm thử và điều kiện thay thế

| Điều muốn biết | Đối chứng | Thay đổi duy nhất cần đo | Khi nào dừng đầu tư |
|---|---|---|---|
| Thêm nguồn có ích không? | Nguồn trực tiếp | Phân bổ một phần lượt khám phá cho web hoặc feed mới, giữ cùng bộ đọc | Chỉ thêm URL, không thêm bằng chứng hoặc lựa chọn hữu ích sau loại trùng |
| Model đọc có ích không? | Cùng các bản đọc, tắt model | Bật đọc hiểu có trích dẫn, giữ nguyên danh sách và thứ tự đầu vào | Nguồn thực sự thiếu dữ kiện, hoặc có thêm kết luận HARD sai |
| Model lập lại truy vấn có ích không? | Đề xuất truy vấn từ hồ sơ | Thêm quan sát vòng đầu vào cùng một lần đề xuất, giữ cùng hạn mức | Chỉ đổi câu chữ, không bổ sung chứng cứ hay cải thiện lựa chọn |
| Điều phối có ích không? | Luân phiên và Adaptive | Thay cách chọn hành động, giữ bộ nguồn, model, giá, deadline và hạn mức | Lợi ích không rõ hoặc chất lượng giảm ở cùng ngân sách |

Đây là các phép thử tách biệt. Chọn phép thử có đủ điều kiện trước. Không chạy chúng thành một tích mọi cấu hình. Giữ baseline sản phẩm làm đối chứng chính. Khi đo riêng điều phối, mọi nhánh đều dùng cùng chính sách chứng cứ đã sửa. So sánh sản phẩm bên ngoài dùng cùng nhu cầu và cửa sổ thu thập, chấm lại từng tin từ căn cứ, tách URL không kiểm tra được và công bố chi phí không quan sát được.

**Thử rẻ trước.** Chạy offline trước, sau đó thử tối đa 6 nhu cầu dev với tổng cộng 12 request Gemini cho toàn bộ thí nghiệm ban đầu, gồm retry. Mỗi nhu cầu tối đa một lượt đọc gộp và một lượt đề xuất truy vấn. Dừng sớm nếu nội dung thiếu hoặc không có quyền. Tập nhỏ dùng kiểm tính khả thi. Không lấy kết quả của 6 ca thay cho holdout. Đợt chấm lớn cần chốt riêng dự toán theo chi phí đo được.

**So sánh công bằng.** Đo cả sản phẩm hiện hành với phương án mới và riêng tác động lịch đọc. Báo rõ khi baseline dùng 0 model. Với từng đối chứng giữ cùng hạn mức theo loại, deadline, trần chi phí, quyền nguồn và cửa sổ thời gian. Trừ vào quỹ trước mỗi lần gọi. Đo chi phí thực, số lượt, thời gian tới thẻ hữu ích đầu tiên, p50/p95 và số lỗi. Replay chỉ so quyết định. Chạy live xen kẽ để đo độ trễ, độ mới. Không dùng thời gian cache làm số liệu live.

**Lệnh dự kiến khi triển khai**, chạy trong môi trường test tách riêng theo [HANDOFF](../../../HANDOFF.md). Đây là kế hoạch kiểm thử, chưa chạy các suite này trong lần lập kế hoạch.

```powershell
# backend, sau từng thay đổi
uv run --no-sync pytest -q -m "not postgres and not live" tests/test_federated.py tests/test_verified_research.py tests/test_research_adversarial.py tests/test_research_assessment.py tests/test_research_geo.py tests/test_research_discovery.py tests/test_research_scheduler.py tests/test_research_recovery.py
uv run --no-sync pytest -q -m "not postgres and not live"
# backend, sau khi cấu hình PostgreSQL test
uv run --no-sync pytest -q -m "postgres and not live"
# web, trỏ HOMEMATCH_TEST_URL đến stack test
npm run typecheck
npm run test:e2e -- chat-research.spec.ts research-progress.spec.ts research-adversarial.spec.ts
```

**Quyết định phát hành**

- Khóa trước cách xử lý tin chưa chấm được. Không cho điểm đạt khi thiếu nhãn hoặc nguồn không mở được. Báo riêng tỷ lệ chưa chấm ở mỗi nhánh và thử hai biên bất lợi, thuận lợi cho chênh lệch. Nếu kết luận thắng đảo chiều vì phần chưa chấm thì chưa thay mặc định.
- Kiểm cả số lựa chọn đủ chứng cứ trong Top 5, tỷ lệ thẻ khẳng định sai, tỷ lệ trùng, độ chính xác của trích dẫn và thời gian tới thẻ đủ chứng cứ đầu tiên. Tách người dùng có kết quả khỏi người dùng chỉ có đầu mối. Không cải thiện chỉ số chính bằng cách hy sinh bốn vị trí còn lại.

- Chỉ số chính là số nhu cầu có ít nhất một tin được người chấm xác nhận đủ bằng chứng cho mọi HARD trong Top 5, chia cho toàn bộ nhu cầu, kể cả ca rỗng. Báo tách nhóm có tin hữu ích còn thiếu thông tin, số ứng viên chưa chấm, tin trùng, số căn có ID thẩm quyền và độ phủ địa lý. Không cộng các bản đăng mơ hồ thành nhiều căn.
- Chốt trước đối chứng chính, độ cải thiện đáng đầu tư và cỡ mẫu bằng độ phân tán ở dev. So theo cặp nhu cầu, lấy khoảng tin cậy 95% theo cụm độc lập. Nếu cận dưới chênh lệch so với mặc định chưa vượt 0 hoặc chất lượng Top 5 giảm thì giữ mặc định. Kiểm thêm với Adaptive để tránh thay bằng phương án đắt hơn mà không có lợi ích.
- Bộ ca bắt buộc phải không có lỗi báo đạt sai HARD, lẫn căn đã biết khác nhau, lẫn người dùng, lộ dữ liệu, xuất hồ sơ cũ, job trùng hoặc vượt hạn mức. Sửa lỗi đúng sai có thể phát hành độc lập sau hồi quy, không chờ lịch đọc mới thắng.
- Thử local qua cờ cấu hình, lưu phiên bản chính sách bằng chứng theo job. Khi có lỗi, dừng chọn lịch mới cho job mới và quay về lịch cũ với bộ kiểm chứng đã sửa. Không phát lại kết quả cũ theo chính sách mới. So với ChatGPT hoặc Gemini Deep Research chỉ khi chạy sản phẩm thật cùng thời điểm và công bố khác biệt quyền nguồn.

**Việc đầu tiên khi triển khai** — Dựng bảng kiểm mù cho 5 tin đang báo đạt và 15 vị trí chỉ thiếu giá. Từ đó xác định bao nhiêu ca thực sự có bằng chứng trong nguồn trước khi dành ngân sách cho model.
