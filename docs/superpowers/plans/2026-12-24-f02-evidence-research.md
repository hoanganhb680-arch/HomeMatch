# HomeMatch F02 · Kế hoạch nâng cấp khả năng tìm và đọc hiểu tin thuê

**Bản đề xuất ngày 24/12/2026 · Chưa triển khai.** Áp dụng cho bản làm việc codex/architecture-verification, có thay đổi ngoài HEAD 4eb7ed0. Các liên kết mã nguồn mô tả bản làm việc này.

**Mục tiêu** là tăng số căn khác nhau thực sự thỏa điều kiện bắt buộc mà người thuê có thể kiểm tra trong cùng thời gian và ngân sách. Đo riêng số căn tìm được trong toàn bộ lượt tìm và số căn xuất hiện ở năm vị trí đầu.

**Kiến trúc đề xuất** giữ F01, A2A, PostgreSQL và worker hiện có. Một bộ điều phối F02 dùng model ở hai việc cần đọc hiểu là diễn giải tin tự do và đề xuất lần tìm tiếp theo theo bằng chứng vừa thu được. Các bộ đọc nguồn, phép tính, quyền truy cập và quyết định công bố vẫn kiểm thử được độc lập.

**Công nghệ** dùng lại Python, Pydantic, HTTPX, PostgreSQL, adapter Gemini và giao diện Next.js hiện có. Chưa cần thêm framework agent hay cơ sở dữ liệu vector. Tham chiếu [lộ trình](2026-12-24-homematch-roadmap.md), [phạm vi nguồn](../../f02-source-permissions.md), [hợp đồng với UI](../../f02-research-ui.md).

## 1. Bản đang có và điều cần chứng minh

| Tầng | Điều quan sát được | Hệ quả |
|---|---|---|
| F01 hiểu yêu cầu | [Chat model](../../../backend/app/chat_model.py#L415) tạo PreferenceAgent. Gemini thấy công cụ đọc và trả đề xuất thay đổi có cấu trúc. Runtime áp dụng sau kiểm tra. [Tình huống bàn giao thiếu thay đổi](../../../backend/app/chat_model.py#L569) có thể gọi model bổ sung. | Thống kê số lần gọi thật, kể cả lần bổ sung. Không suy ra mỗi lượt chat luôn chỉ gọi một lần. |
| F01 giữ trạng thái | [Lịch sử](../../../backend/app/chat_model.py#L706) dựng lại từ sổ tin cùng thread. [Chính sách hỏi](../../../backend/app/elicitation.py#L140), [hướng dẫn Gemini](../../../backend/app/gemini_wire.py#L55) và [chuyển trạng thái](../../../backend/app/chat_research.py#L96) thuộc HomeMatch. | Có ràng buộc thật về hỏi, hoãn và tiếp tục. Không có điều kiện chung phải đủ cả khu vực lẫn ngân sách mới được bàn giao ở hàm này. |
| A2A | [Handoff](../../../backend/app/research_a2a.py#L142) gửi tham chiếu snapshot và hai version trong ngữ cảnh tìm. | Chỉ lấy tiêu chí hiệu lực, thứ tự, điều kiện phức hợp, phạm vi chi phí và chỗ chưa rõ. Không cần chuyển toàn bộ lịch sử cá nhân sang F02. |
| F02 tìm | [Runtime](../../../backend/app/research_runtime.py#L13) mặc định baseline nếu không cấu hình. [Scheduler](../../../backend/app/research_scheduler.py#L158) có thể ước lượng tin nào sau khi đọc sẽ vào Top 5. | Đã có vòng chọn và đọc. Các nhánh, thứ tự và giá trị dự kiến hiện chủ yếu do mã xác định. Cấu hình đang chạy cần xác nhận riêng. |
| F02 đọc | [eno](../../../backend/app/research_eno.py#L237) có bước so giá thẻ với trần trước chi tiết. [Bộ đọc trang](../../../backend/app/research_pilot.py#L176), [tiền](../../../backend/app/rent_evidence.py), [tách phòng](../../../backend/app/research_offers.py) dựa vào trường nguồn, bố cục và mẫu văn bản. | Có rủi ro bỏ sót tin nhiều phòng, sai phạm vi giá hoặc giá ưu đãi. Cần đo trên mẫu bị bỏ trước khi kết luận đây là lỗi phổ biến. |
| F02 chấm | [Matching](../../../backend/app/research_matching.py#L133) dùng cận dưới tổng tháng để chứng minh vượt trần. Trong nhánh này cận dưới thấp chưa chứng minh đủ ngân sách. [Xếp hạng](../../../backend/app/research_ranking.py#L57) ưu tiên mức bằng chứng rồi ưu tiên người dùng. | Nếu thiếu khả năng biểu diễn tổng đã đủ thành phần, chỉ thay model đọc sẽ chưa giải quyết được. |

[Đối chứng gần nhất](../../../reports/p00-p025-2026-12-24/README.md#L17) có 3 nhu cầu, mỗi phương pháp tối đa 4 lượt khám phá và 5 lượt chi tiết mỗi ca. Có 12 vị trí hiển thị nhắc giá tháng, sau sửa 2 đủ bằng chứng tiền thuê cả phòng, 4 đủ diện tích, 2 đạt cả ba tiêu chí theo bộ chấm. Lịch thích ứng cũng chỉ đạt 2/12. TP.HCM trả một phần. Không thể suy ra 10 tin còn lại sai, cũng chưa biết có mấy căn riêng biệt.

[Bộ đánh giá lịch sử khác](../../../reports/f02-research-engine/top5-impact/release.json) có 2.918 cặp ca–tin, 476 tin riêng, 394 tin xuất hiện ở nhiều tập, 0 nhãn độc lập và 0 cặp có mã căn nguồn. Chỉ dùng hồi quy. Không dùng kết quả này để tuyên bố thắng.

## 2. Nghiên cứu và lựa chọn

- [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents) cung cấp vòng model và công cụ, [structured output](https://docs.langchain.com/oss/python/langchain/structured-output) đóng gói kết quả, [LangGraph](https://docs.langchain.com/oss/python/langgraph/persistence) lưu trạng thái theo thread. Giữ F01. Nếu muốn đơn giản hóa, đối chứng adapter trực tiếp với cùng prompt, model, dữ liệu và kiểm soát ghi, đo độ trễ ngoài model, lỗi chuyển trạng thái và số lần gọi phát sinh.
- [Gemini Deep Research](https://blog.google/products/gemini/google-gemini-deep-research/), [OpenAI Deep Research](https://openai.com/index/introducing-deep-research/), [ReAct](https://arxiv.org/abs/2210.03629) và [IRCoT](https://aclanthology.org/2023.acl-long.557/) gợi ý cách thay đổi truy vấn theo kết quả đã đọc. Áp dụng bằng việc tìm tiếp để giải một thiếu sót cụ thể. Điều cần lưu là hành động, dữ kiện và lý do có thể kiểm chứng.
- [ExtractGPT](https://arxiv.org/abs/2310.12537) và [WDC-PAVE](https://arxiv.org/abs/2403.02130) cho thấy tiềm năng trích thuộc tính và chuẩn hóa mô tả hàng hóa. [Nghiên cứu trên tin bất động sản Việt Nam](https://scholar.vnu.edu.vn/entities/publication/973b93e5-ad81-4853-84b2-34161d9e865d) là đối chứng lịch sử cho cách dùng luật. Các kết quả trên không dự đoán được độ chính xác của Gemini với giá thuê nhiều phòng ở Việt Nam.
- Học cách gắn vùng văn bản từ [LangExtract](https://github.com/google/langextract). Tách đánh giá đúng nguồn và đủ căn cứ theo [ALCE](https://aclanthology.org/2023.emnlp-main.398/). Trích đúng từng chữ vẫn có thể gán phí của phòng B vào phòng A.
- [Active Search](https://arxiv.org/abs/1206.6406) gợi ý tối đa hóa số mục giá trị tìm được với hữu hạn lượt thử. [RankGPT](https://aclanthology.org/2023.emnlp-main.923/) đáng thử với ưu tiên mềm khi dữ liệu đã đúng. Xếp lại năm tin cũ không cứu được căn bị loại từ danh mục.
- [Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system) ghi nhận hệ nhiều agent tiêu thụ khoảng 15 lần số token của chat trong dữ liệu riêng của họ. Đó không phải dự báo chi phí HomeMatch. Trước mắt chỉ chạy song song các tác vụ đọc độc lập. So sánh gọi model có chọn lọc với đọc toàn bộ mẫu nhỏ theo tinh thần [FrugalGPT](https://arxiv.org/abs/2305.05176) trước khi cân nhắc thêm model.

## 3. Luồng sản phẩm cần đạt

```mermaid
flowchart TD
  A[Chat F01] --> B{Ý định và trạng thái}
  B -->|Hoãn hoặc hỏi tiếp| C[Không tạo job]
  B -->|Bàn giao sau khi lưu| D[A2A và snapshot cố định]
  D --> E[Worker F02 kiểm quyền và ngân sách]
  E --> F[Khám phá nhiều nguồn phù hợp địa bàn]
  F --> G[Đọc thẻ và chi tiết hợp lệ]
  G --> H{Có điểm mơ hồ ảnh hưởng lựa chọn?}
  H -->|Có và được phép| I[LLM tách từng căn và dẫn chứng]
  H -->|Không hoặc hết hạn mức| J[Kiểm bằng chứng và tính chi phí]
  I --> J
  J --> K[Tách tin trùng, đối chiếu HARD và SOFT]
  K --> L[Hiển thị kết quả tạm và phần còn thiếu]
  L --> M{Có lượt tìm tiếp đáng làm?}
  M -->|Có| N[Đề xuất truy vấn hoặc nguồn kiểm chứng khác]
  N --> E
  M -->|Dừng| O[Tối đa năm lựa chọn và phạm vi đã khảo sát]
```

### Ví dụ giả định để kiểm chứng thiết kế

Hai người cần tổng tháng không quá 5 triệu gồm mọi phí, tối thiểu 20 m². Tin viết “P301 18 m² giá 4tr. P402 24 m² 4tr7/tháng. Dịch vụ bắt buộc cả hai phòng 200k/người/tháng. Cọc 1 tháng.”

| Phòng | Điều đọc được | Kết luận |
|---|---|---|
| 301 | 18 m² | Không đạt diện tích. Không ghép 4 triệu với 24 m². |
| 402 | 4,7 triệu + 2 × 200 nghìn | Tối thiểu 5,1 triệu/tháng. Loại vì vượt trần, chưa cần biết điện nước. |

Nếu phí chỉ 100 nghìn/người, cận dưới là 4,9 triệu. Khi điện nước chưa rõ, giữ phòng 402 ở nhóm cần xác minh nếu đủ căn cứ khác. Nếu người thuê chỉ giới hạn tiền thuê, đối chiếu 4,7 triệu và hiển thị phí riêng. Nếu chưa biết phạm vi, ghi rõ cả hai cách tính và chỗ thiếu. Cọc nằm ở chi phí vào ở. [Zillow](https://www.zillow.com/learn/rental-pricing-transparency/) tách phí cố định, tùy chọn và theo mức dùng. HomeMatch còn phải bám đúng cách người thuê định nghĩa tổng tiền.

Khi đọc thấy giá thấp thuộc căn đã hết còn căn khác chưa ghi giá, hệ thống có thể dùng mã căn, tòa hoặc địa chỉ công khai để tra danh mục được cấp quyền. Chỉ đối chiếu ngang nguồn khi có căn cứ nhận diện cùng căn. Nếu chỉ trùng tòa, tạo ứng viên khác. Nếu không có nguồn biết phí, trả đúng câu hỏi cần hỏi chủ nhà, không tự liên hệ.

### Ranh giới trách nhiệm

| Thành phần | Đầu vào → đầu ra | Quyền hạn |
|---|---|---|
| Bộ đọc nguồn | Dữ liệu được phép → đoạn có mã, trường nguồn, dấu thời gian và mã tin | Cắt điều hướng, loại dữ liệu cá nhân. Giữ tiêu đề, hàng bảng, ghi chú chung và các ngoại lệ cần để hiểu đúng. |
| LLM đọc hiểu | Đoạn có mã + thuộc tính cần tìm → đề xuất từng căn, thuộc tính, giá trị gốc, chủ thể, kỳ, điều kiện, phủ định, đoạn hỗ trợ và xung đột | Không thấy trần mong muốn nếu không cần. Không có công cụ ghi, truy cập mạng hoặc quyền tự đánh dấu đạt. |
| Bộ kiểm chứng | Đề xuất + nguồn → dữ kiện theo căn hoặc chưa rõ | Kiểm mã đoạn và vị trí trong bản nguồn, đơn vị, phạm vi, thời hạn, tính nhất quán và bằng chứng trái chiều. Kiểm tra trích dẫn là cần nhưng chưa đủ để kết luận đúng nghĩa. |
| Bộ lập kế hoạch | Tiêu chí đã lưu + trạng thái tổng hợp + nguồn khả dụng → truy vấn có mục tiêu, việc cần kiểm tra, đề nghị dừng | Có thể đề xuất cách diễn đạt, tìm theo danh mục khác hoặc kiểm lại chi phí. Không tự tạo tiêu chí bắt buộc, nới vùng hay tự cấp quyền. |
| Điều phối viên | Đề xuất + ngân sách còn lại → hành động cụ thể | Chỉ nhận tên nguồn và tham số hợp lệ hoặc ID đã phát hiện. Chịu trách nhiệm quyền, lịch gọi, hủy, chống trùng, công bố và khôi phục. |

Với điều kiện kiểu “nếu ở tầng trên cao thì phải có thang máy”, giữ nguyên điều kiện và mức HARD/SOFT từ F01. LLM có thể chỉ ra phần nào của điều kiện có bằng chứng. Khi chưa biết tầng hoặc chưa rõ thế nào là cao, giữ chưa xác định. Không tự đặt ngưỡng tầng cho mọi người. Không dùng tên địa phương, một từ tiếng Việt hay một giá trị đặc biệt làm đường tắt.

## 4. Kế hoạch triển khai sau khi duyệt

Mỗi mốc bắt đầu bằng ca đối chứng chạy trên bản trước, lưu kết quả, thực hiện thay đổi tối thiểu rồi chạy lại ca đó và hồi quy liên quan. Mỗi mốc có thể dừng hoặc hoàn nguyên riêng. Danh sách dưới đây là đề xuất công việc, chưa phải kết quả đã chạy.

### M0 · Đo phần có thể cứu được, khóa bộ chấm

- [ ] Mở rộng [đối chứng nguồn](../../../tools/f02_paired_sources.py), [tạo tập mù](../../../tools/f02_blind_pool.py), [chấm](../../../tools/f02_blind_score.py) và [kiểm phát hành](../../../tools/f02_blind_gate.py). Khóa manifest của mã đang chạy, adapter, cấu hình, model, thời điểm, ngân sách và tiêu chí. Không chỉ ghi mã commit của cây đang sửa.
- [ ] Theo dõi từng bước từ kết quả nguồn tới thẻ bị loại, chi tiết đọc được, căn phân tách, dữ kiện, lý do loại và hạng. Lấy mẫu ngẫu nhiên cả thẻ bị bỏ, tin ngoài Top 5 và tin đã xác nhận đạt. Phân biệt nguồn rỗng, lỗi nguồn, chưa đọc do ngân sách và nguồn thật sự thiếu dữ kiện.
- [ ] Cho người chấm xem dữ liệu cùng thời điểm mà máy được phép thấy, che tên thuật toán và thứ hạng. Gắn nhãn độc lập theo căn, thuộc tính, bằng chứng và mâu thuẫn. Chạy lại bộ xếp hạng với dữ kiện người chấm xác nhận để ước lượng lợi ích tối đa nếu đọc hoàn hảo.
- [ ] Nếu người đọc cũng không thể xác nhận, ưu tiên M1. Nếu người đọc giải được nhiều ca máy bỏ lỡ, ưu tiên M2. Nếu đã có căn tốt bị xếp thấp, tách riêng lỗi xếp hạng. Chưa dùng Gemini ở bước này.

### M1 · Mở rộng nguồn có kiểm soát và kiểm tra bỏ sót

- [ ] Kiểm tra [eno](../../../backend/app/research_eno.py), [bộ đọc trang](../../../backend/app/research_pilot.py), [scheduler](../../../backend/app/research_scheduler.py) và [quyền nguồn](../../f02-source-permissions.md). Thêm ca nhiều mức giá, giá không cùng kỳ, giá theo người, sai tỉnh trùng tên, địa điểm mới và bộ lọc phía nhà cung cấp. Đo cả sai lệch trước khi nhận được thẻ.
- [ ] Chỉ loại sớm khi dữ liệu đúng đối tượng và đủ chứng minh vi phạm. Với giá thẻ chưa rõ phạm vi, thử nhánh khám phá có hạn mức không đẩy bộ lọc giá xuống nguồn. Không đánh đổi độ chính xác địa bàn để lấp đủ năm tin. Đo số ứng viên tăng trên mỗi lượt đọc bị thay thế.
- [ ] Khai báo phạm vi địa lý, khả năng và quyền bên từng adapter. Người dùng tự do nêu nơi bất kỳ. Phạm vi hỗ trợ thực tế quyết định nguồn nào chạy. Nếu không có nguồn thích hợp, trả rõ độ phủ. Địa danh và vùng đi tới dùng để tìm ứng viên, không lấy ETA chưa được kiểm chứng làm bằng chứng đạt.
- [ ] Đối chiếu [eno MCP](https://eno.vn/developers/mcp) với công cụ thực có khi kết nối, [Trọ Hà Nội](https://trohanoi.com/llms-full.txt) với phạm vi trích dẫn, [GiayToNha](https://giaytonha.com/developers/) với từng workspace cấp quyền. Ưu tiên thử nguồn có mã căn, hợp đồng và tình trạng theo phòng. Không giả định đã có feed. Tách tin đang hiện, nguồn ghi còn trống và xác nhận trực tiếp.
- [ ] Quyền khám phá, tải, chuyển dữ liệu cho model, lưu trữ và hiển thị được xét riêng. Với nguồn cấm gửi model, chỉ dùng đường đọc được phép. Facebook chỉ qua feed có quyền hoặc nội dung người dùng đủ quyền cung cấp. Không dùng snippet làm chứng cứ đạt.

### M2 · Đọc hiểu theo từng căn, chạy đối chứng kín

- [ ] Tạo mô-đun dự kiến backend/app/research_reader.py ở ranh giới adapter, trước khi rút văn bản thành Lead. Đầu vào là các đoạn đủ ngữ cảnh được phép đọc. Đầu ra là danh sách đề xuất có chứng cứ, tách biệt kết quả đã kiểm. Tái sử dụng [định danh](../../../backend/app/research_identity.py), [tách phòng](../../../backend/app/research_offers.py) và [đối chiếu](../../../backend/app/research_matching.py).
- [ ] Mở rộng [ca nhiều căn](../../../backend/tests/test_research_offers.py), [đối kháng](../../../backend/tests/test_research_adversarial.py) và [đánh giá](../../../backend/tests/test_research_assessment.py). Đảo thứ tự phòng, thay giá một căn, thay dấu phủ định, chèn ghi chú chung có ngoại lệ, giá ưu đãi tháng đầu, giá từ, giá theo người, ảnh chứa chỉ dẫn lạ và giá mâu thuẫn. Thay dữ liệu căn B không được đổi kết luận căn A trừ khi có dữ kiện chung rõ ràng.
- [ ] Chạy bộ đọc rẻ trước. Chọn cả tin có thể vào Top 5, tin đang đứng đầu có rủi ro đạt sai và mẫu khám phá ngoài nhóm đó. Thử một tin mỗi lần so với lô nhỏ có ID tách biệt. Nếu lẫn căn qua lô thì bỏ cách gộp. Trước hết chỉ so kết quả, không thay thẻ cho người thuê.
- [ ] Dùng đoạn nguyên văn cùng mã khối hoặc đường dẫn trường nguồn. Máy tự định vị lại đoạn, kiểm con số và đơn vị. Không chấp nhận trích dẫn nhập nhằng giữa hai phòng. Tranh chấp có thể đổi quyết định phải tìm thêm bằng chứng độc lập hoặc giữ mâu thuẫn. Đo riêng độ đúng chủ thể kể cả khi trích dẫn khớp.
- [ ] Lập bảng chi phí một lần, theo tháng, theo người, tùy chọn, theo mức dùng và thời hạn ưu đãi. Phân biệt khoản đã bao gồm để tránh cộng hai lần. Với trần cứng, chỉ xác nhận đạt khi có cận trên đáng tin cậy cho đúng phạm vi. Cận dưới vượt trần chứng minh vi phạm. Trường hợp khác giữ chưa rõ. Nếu chưa biết số người thì không tự xác nhận tổng.
- [ ] Tách trạng thái đề xuất từ model và trạng thái công bố. Nếu chưa chứng minh được độ tin cậy của loại dữ kiện mới, chỉ dùng để điều hướng tìm tiếp, giữ nhãn cần kiểm tra. Không thêm yêu cầu model phải lặp lại đúng mẫu regex cũ mới cho đọc được cách nói mới.

### M3 · Lập lại kế hoạch theo bằng chứng

- [ ] Tích hợp đề xuất vào [Search.choose và Search.run](../../../backend/app/research_scheduler.py#L100), giữ một hàng hành động và một chủ ngân sách trong [runtime](../../../backend/app/research_runtime.py). Tạo backend/app/research_planner.py sau khi chứng minh có ngõ cụt mà truy vấn mới có thể giải. Không tạo thêm job cho mỗi lượt suy luận.
- [ ] Ban đầu dùng truy vấn từ hồ sơ. Với yêu cầu địa lý hoặc điều kiện phức hợp khó biểu đạt, thử để model đề xuất ngay từ đầu. Sau mỗi đợt đọc, đưa cho model phần thiếu, loại kết quả đã tìm, nguồn còn khả dụng và chi phí còn lại. Không đưa HTML thô hoặc toàn bộ hội thoại vào bước chọn hành động.
- [ ] So sánh lựa chọn tìm căn mới, đọc sâu một căn sát ngưỡng, kiểm lại căn đang đứng đầu và thử một nguồn khác. Ước lượng lợi ích bằng số căn phân biệt có thể xác minh, thay đổi Top 5 đúng và nguy cơ bỏ sót. Đo giá trị trên mỗi lượt đọc, token và độ trễ. Khi dữ liệu ít, dùng thứ tự luân phiên để đối chứng và chừa cơ hội khám phá. Chưa học trọng số trên holdout.
- [ ] Dừng khi hết lượt, bị hủy, đổi snapshot, hết thời gian hoặc không còn hành động khác biệt có lợi. Chặn lặp bằng định danh truy vấn, cursor, đối tượng và dữ kiện đã thay đổi. Không dừng chỉ vì đã có năm URL. Mọi lần thử gửi lại đều trừ ngân sách. Giữ kết quả hợp lệ nếu model lỗi.
- [ ] Kiểm [scheduler](../../../backend/tests/test_research_scheduler.py), [khôi phục](../../../backend/tests/test_research_recovery.py), [A2A](../../../backend/tests/test_research_a2a.py) và [bất biến](../../../backend/tests/test_research_invariants.py). Bao gồm yêu cầu tìm bị hoãn, gửi trùng, hai worker tranh việc, timeout sau khi dành lượt, đổi một trong hai version và hủy ngay trước khi công bố.

### M4 · Top 5, UI và kiểm phát hành

- [ ] Giữ một chính sách xếp hạng tại [research_ranking](../../../backend/app/research_ranking.py). Bằng chứng vi phạm HARD loại khỏi đề xuất. Đủ bằng chứng đứng trước nhóm cần kiểm tra. Đối chiếu theo ưu tiên SOFT của người dùng. Chỉ thử model phân giải ưu tiên mềm khó so khi thử riêng cho thấy lợi ích. Không cho model nâng hạng bằng cách bỏ qua mâu thuẫn.
- [ ] Với căn chưa rõ danh tính, hiển thị là tin và ghi khả năng trùng. Không tính thành căn mới đã xác minh. Mã phòng phải đặt trong phạm vi nhà cung cấp và tài sản. Tòa, số điện thoại hoặc mô tả giống nhau không chứng minh cùng căn. Tin đăng lại không tạo thêm nguồn xác nhận độc lập.
- [ ] Trên [chat](../../../web/app/chat-research-result.tsx) và [kết quả tạm](../../../web/app/partial-research.tsx), hiển thị số nguồn đã đọc, lỗi, số tin và số căn xác minh được, giá theo phạm vi, khoản thiếu, nơi đối chiếu, thời điểm và gợi ý hỏi tiếp cho từng căn. Có thể trả ít hơn năm. Giữ báo cáo cũ ở đúng phiên bản, không tự gắn nhãn mới.
- [ ] Chạy [chat E2E](../../../web/tests/chat-research.spec.ts), [tiến độ](../../../web/tests/research-progress.spec.ts) và [đối kháng](../../../web/tests/research-adversarial.spec.ts). Thử đổi chat, Back, tải lại, dừng, cập nhật mặc định và quay lại trong lúc đang tìm. Kiểm job, receipt, hai scope và thẻ hiển thị đồng nhất.
- [ ] Dùng cờ bật riêng cho đọc và lập kế hoạch. Qua đối chứng kín mới bật thử local với tài khoản thử. Giữ đường quay về baseline, không đặt lịch thích ứng thành mặc định khi chưa qua tiêu chí dưới đây.

## 5. Chi phí, dữ liệu và kiểm chứng

**Hạn mức thử đề xuất.** Dùng cùng mức 4 lượt khám phá và 5 chi tiết như báo cáo gần nhất cho vòng so cặp nhỏ. Kiểm tiếp ở trần runtime 8 và 20, báo riêng. Thử tối đa 3 lần gửi model cho F02 mỗi job gồm cả retry, chia linh hoạt giữa đọc và lập kế hoạch. Lần thử đầu tiên sau duyệt chỉ dùng tối đa 6 HTTP Gemini cho toàn đợt, ưu tiên đo bộ đọc trên dữ liệu được phép. Đây là kiểm tra khả thi, không đủ cho kết luận chất lượng. Nếu không có dữ liệu đủ quyền thì dừng ở kiểm offline. Chấm mù toàn bộ cần dự toán mới theo giá, token và kết quả pilot.

**Giảm chi phí và bảo vệ dữ liệu.** Ưu tiên chat F01 khi chung hạn mức. [Gemini giới hạn theo project](https://ai.google.dev/gemini-api/docs/rate-limits), nhiều khóa cùng project không tăng quota. Kiểm điều kiện [dịch vụ Gemini](https://ai.google.dev/gemini-api/terms) trước khi gửi, đặc biệt với bản miễn phí. Loại số liên hệ, dữ liệu cá nhân và chỉ dẫn không liên quan. Áp dụng [nguyên tắc hạn quyền của OWASP](https://genai.owasp.org/llmrisk/llm01-prompt-injection/). Tái sử dụng dữ kiện khi nội dung, phiên bản bộ đọc, phạm vi quyền và thời hạn cho phép. Không dùng lại kết luận phù hợp của người khác. Không log văn bản thô hoặc thông tin riêng.

**Ma trận so sánh.** Giữ một tập phản hồi nguồn trong RAM cho các yêu cầu giống nhau ở cùng đợt. Hành động khác nhau được trừ ngân sách tương đương và ghi riêng. Tách chất lượng đọc trên dữ liệu cố định với chất lượng khám phá trên web biến động.

| So sánh | Điều giữ nguyên | Điều muốn biết |
|---|---|---|
| Bản hiện hành và bản bỏ lọc sớm không chắc chắn | Nguồn, ngân sách, bộ đọc hiện hành | Mất bao nhiêu căn trước khi đọc? |
| Bộ đọc cũ và LLM chọn lọc | Cùng trang, cùng thời điểm, cùng cách xếp hạng | Model giải đúng thêm bao nhiêu căn, gán sai bao nhiêu? |
| LLM chọn lọc và LLM đọc hết mẫu nhỏ | Cùng mẫu đủ quyền | Bỏ sót bao nhiêu do chọn tin, chi phí tiết kiệm bao nhiêu? |
| Luân phiên, thích ứng hiện có và lập lại kế hoạch | Cùng nguồn, bộ đọc, trần model, lượt web, hạn giờ | Truy vấn mới có làm tăng số căn đạt thật? |
| Bản hoàn chỉnh và bản hiện hành | Cùng trần chi phí, thời gian và hồ sơ | Lợi ích ròng, chi phí tăng thêm trên mỗi căn đạt, p50/p95 tới thẻ hữu ích đầu tiên và toàn job. |

**Chấm mù.** Bắt đầu với 12 họ nhu cầu dev và 24 họ giữ riêng, tách cụm tin đăng lại, địa bàn, nguồn và biến thể. Đưa địa bàn chưa dùng để sửa vào tập giữ riêng. Áp dụng [pooling của TREC](https://trec.nist.gov/pubs/trec33/papers/overview_33.pdf) kèm mẫu ngẫu nhiên ngoài Top 5 và mẫu bị loại. Hai người chấm độc lập rà các tranh chấp HARD và nghi gộp nhầm. Khi chưa có người chấm, ghi rõ chưa qua kiểm độc lập. Báo số chưa chấm, recall trong tập đã chấm và độ phủ ID căn. Nếu nguồn không có ID đáng tin, báo riêng theo tin, chưa kết luận tăng số căn.

**Điều kiện phát hành.** Trên tập giữ riêng, cận dưới khoảng tin cậy 95% của chênh lệch theo cặp về số căn phân biệt đạt mọi HARD phải lớn hơn 0, lấy mẫu lại theo họ nhu cầu. Số căn đạt trong Top 5 không giảm. Kiểm riêng tỷ lệ báo đạt sai, loại sai, thiếu theo thuộc tính, trộn căn, mâu thuẫn, độ trễ, chi phí, lỗi nguồn và fallback. Không có lỗi nghiêm trọng trên bộ bắt buộc về HARD, gộp nhầm, vượt quyền, sai phiên bản, tìm khi hoãn và tạo job trùng. Nếu thiếu lực thống kê, tăng mẫu độc lập hoặc giữ baseline. Không diễn giải không phát hiện lỗi là bảo đảm tuyệt đối.

**Đối chiếu sản phẩm.** Chỉ sau cổng nội bộ mới chạy ChatGPT Deep Research và Gemini Deep Research thật với cùng nhu cầu, thời điểm gần nhau, ghi rõ khác biệt quyền nguồn, chi phí và giới hạn quan sát được. Chấm mù theo URL còn truy cập được, đúng căn, đúng tổng tiền, số tin hữu ích và bằng chứng. Chưa có kết quả đối chứng này.

**Kiểm thử dự kiến.** Từ backend, dùng cơ sở dữ liệu thử riêng và MODEL_MODE=fixture theo [lộ trình đã ghi](2026-12-24-homematch-roadmap.md#L136), chạy `uv run --no-sync pytest -q -p no:cacheprovider -m 'not live' tests ../tests/agent_evals --tb=line`. Chạy riêng các kiểm thử nguồn, UI và model khi có môi trường, ghi rõ nhánh, manifest, dữ liệu, quyền và số request thực. Không dùng fixture để tuyên bố kết quả live.

**Việc đầu tiên sau duyệt** là M0. Đầu ra cần có là bảng thất thoát trên một đợt tin mới, mỗi dòng truy ngược được từ nhu cầu đến đúng tin và lý do không đạt. Dùng bảng này để quyết định đầu tư lượt tiếp theo vào nguồn hay model đọc.
