# AGENTS.md — HomeMatch

Hướng dẫn cho **coding agent làm việc trong repository**. Các quy tắc F01 dưới đây áp dụng cho `Preference Elicitation & Management`; không giới hạn tool của những feature khác trong HomeMatch.

Tài liệu này không phải system prompt của Preference Agent. Không đưa bộ tài liệu phát triển vào Zep hoặc context người dùng của sản phẩm.

## 1. Đọc đúng tài liệu trước khi làm

| Tài liệu | Vai trò |
| --- | --- |
| [HANDOFF.md](HANDOFF.md) | Trạng thái đã xác minh, task tiếp theo, lệnh chạy và bằng chứng |
| [docs/f01-plan.md](docs/f01-plan.md) | Đặc tả F01 nền tảng (baseline v1.1) |
| [docs/homematch-v2-plan.md](docs/homematch-v2-plan.md) | Kiến trúc nâng cấp HomeMatch 2.0 (5 tác tử, CaMeL, MCP 2026-07-28, A2A 1.0, F04 v2, PostGIS/pgvector) |
| [LESSONS.md](LESSONS.md) | Lý do quyết định và lỗi cần tránh; đọc các mục liên quan |

Tuân thủ chỉ dẫn hệ thống, môi trường và yêu cầu hiện hành của người dùng. Trong tài liệu dự án, chỉ dẫn thư mục áp dụng cho phạm vi tương ứng; plan quy định hành vi sản phẩm, HANDOFF mô tả hiện trạng, LESSONS giải thích quyết định. Không dùng ghi chú cũ để phủ nhận yêu cầu mới. Nếu hai đặc tả mâu thuẫn và ảnh hưởng dữ liệu/quyền, nêu đúng mâu thuẫn và tiếp tục phần không bị chặn.

Đầu mỗi phiên:

1. Đọc file này, mục **Hiện trạng** và **Task tiếp theo** trong HANDOFF; kiểm tra chỉ dẫn của thư mục sẽ sửa.
2. Xác định repository, Git status và phần việc đang dang dở. Giữ nguyên thay đổi không thuộc task.
3. Đọc manifest, lockfile, cấu hình test và đoạn source liên quan; ưu tiên `rg`/`rg --files`.
4. Đọc đúng mục plan và lesson cần cho task; không nạp lại toàn bộ lịch sử chat mỗi phiên.
5. Chọn một lát cắt có đầu ra và điều kiện hoàn thành rõ. Tiếp tục các lát cắt khác nếu vẫn thuộc công việc đã được giao.

## 2. Lệnh và môi trường

Lệnh thực thi được quản lý tại **HANDOFF — Command registry**, sau khi đối chiếu với manifest/script/CI của repo. `UNKNOWN` nghĩa là chưa xác minh, không phải tên command để chạy.

- Nếu repo đã có quy ước, dùng lại package manager, formatter, test runner, auth và database hiện có.
- Nếu workspace đích chưa có ứng dụng và đã được giao build, bootstrap tối thiểu theo plan; ghi lệnh thực tế vào README và command registry.
- Không mặc định `pytest`, `pnpm test`, tên Compose service hoặc đường dẫn module tồn tại. Không dùng command ví dụ trên web như bằng chứng repo đã hỗ trợ.
- Pin dependency bằng lockfile sau compatibility check; không thay đồng loạt version ngoài nhu cầu của task.
- Tách test offline và test cần dịch vụ/model. Thiếu credential không chặn schema, service, contract test dùng fixture; ghi rõ phần tích hợp chưa kiểm chứng.

## 3. Bất biến kiến trúc của HomeMatch 2.0

| Hạng mục | Quy tắc |
| --- | --- |
| Agent & Orchestration | Kiến trúc **5 Tác tử chuyên biệt** theo mô hình *Hybrid Orchestrator-Workers* trên LangGraph 1.2 (`Supervisor Router` Read-Only → `Preference Agent`, `Research & Geo Agent`, `Quarantined Multimodal Intake Agent` 0-tool theo **CaMeL**, `Decision & Negotiation Advisor`) kèm `Guardrail Critic` song song; giữ nguyên tắc **Least Agency** |
| MCP | Chuẩn **MCP 2026-07-28** (OAuth 2.1 + PKCE + RFC 9728/8707 + `ToolAnnotations` + `Resources`) phủ F01–F05, phân tách phạm vi theo **Non-Human Identity (NHI)** riêng cho từng tác tử; `Preference Agent` vẫn giữ đúng 2 business tools ghi/đọc hồ sơ, `Quarantined Intake` tuyệt đối **0 write tools** |
| Business logic | REST và MCP cùng gọi các service nghiệp vụ xác định (`PreferenceService`, `DecisionEngine`, `CatalogService`, `SavedOfferService`); toàn bộ tính tiền, đối chiếu luật EVN, lọc SQL/PostGIS và kiểm soát quyền không phụ thuộc LLM |
| Memory | Checkpointer LangGraph `AsyncPostgresSaver` + `PostgresStore` cho bộ nhớ thủ tục; một provider dài hạn theo consent (`Graphiti+FalkorDB` hoặc `Zep`) có gắn nhãn `provenance` chặn đầu độc `ASI06`; PostgreSQL 17 JSONB + PostGIS + `pgvector` cho dữ liệu lõi |
| Harness & Gateway | AI Gateway xoay vòng đa khóa/đa nhà cung cấp + circuit breaker theo khóa + Valkey Semantic Cache; shared execution guard, policy riêng theo tác tử, OpenTelemetry GenAI |
| Triển khai | Modular monolith + PostgreSQL 17 (PostGIS + `pgvector`) + Valkey + background worker (`FOR UPDATE SKIP LOCKED`, Outbox); dịch vụ bổ trợ nặng (`Graphiti`, `Obs`, `Hatchet`, `SearXNG`) giữ dưới dạng compose overlay tùy chọn cho máy 16 GB RAM |
| Tích hợp A2A | Bàn giao bất đồng bộ qua chuẩn **A2A 1.0** (`SendMessage`, `SendStreamingMessage` SSE, `SubscribeToTask`, `CancelTask`, `INPUT_REQUIRED`, Signed Agent Card). Snapshot, hai version và quyền truy cập do backend cấp |

Không đẩy tính toán tài chính, đối chiếu pháp lý, lọc không gian hay cấp quyền sang LLM. Không đưa dữ liệu tin đăng ngoài chưa qua kiểm định vào kênh lệnh đặc quyền hoặc vào bộ nhớ dài hạn. Mọi model call do adapter/tác tử phát sinh vẫn phải được tính, đo và truy vết đầy đủ.

## 4. Bất biến dữ liệu và quyền

Chi tiết: plan §4, §6, §11. Khi chạm persistence hoặc tool ghi, bảo toàn các quy tắc sau:

- Identity, ownership, search/thread scope, operation ID, NHI scope và deadline do runtime/server xác định; model không tự cấp quyền hoặc gắn `confirmed=true` để vượt policy.
- Mật khẩu băm bằng **Argon2id** (tự rehash mượt từ hash `scrypt` cũ khi đăng nhập), chặn mật khẩu yếu phổ biến và ghi sự kiện thất bại bảo mật vào bảng `security_audit_logs` bất biến.
- Mọi kết nối HTTP outbound từ backend (`SourceRegistry`, `ResearchGeo`, web fetch) phải đi qua tầng chống **SSRF & DNS rebinding** (`follow_redirects=False`, chặn IP nội bộ/loopback/metadata, ghim IP đã thẩm định).
- Tách khóa theo thực thể (`Search`, `SavedOffer`, `Thread`) + khóa lạc quan `version` + `FOR UPDATE SKIP LOCKED` cho queue; chỉ giữ `lock_account` ở luồng liên tài khoản (Auth, Privacy, Account deletion, Profile Snapshot).
- Validate field/type/range, evidence, scope và version ở backend. Schema hợp lệ không chứng minh diễn giải ngôn ngữ đúng.
- `CURRENT_SEARCH` ghi đè `PERSISTENT` theo field. Mặc định sửa đợt tìm hiện tại; bật memory không đồng nghĩa cho phép lưu mọi sở thích lâu dài.
- `CLEAR` tạo UNKNOWN che giá trị kế thừa; `RESET_TO_DEFAULT` bỏ override; `MARK_INDIFFERENT` khác UNKNOWN.
- Commit batch, revision, receipt và outbox liên quan trong một transaction. Kiểm tra các version phụ thuộc một cách nguyên tử; không giữ DB lock khi chờ model/Zep.
- Retry cùng mutation dùng lại operation key và payload; payload khác không được dùng lại key. `NO_CHANGE` không tăng version; so sánh trạng thái ở scope đích, kể cả việc có override, không chỉ effective value.
- Không tự rebase relative update khi conflict làm đổi giá trị gốc. Timeout có thể xảy ra sau commit; đối chiếu receipt trước khi kết luận.
- UI và lời xác nhận lưu phải dựa trên commit receipt. Cancel chặn thao tác tiếp theo; không rollback một commit đã xong. Undo là mutation mới.

## 5. Bất biến hội thoại

Chi tiết: plan §5 và regression suite §15.

- Nhận nhu cầu ngay từ tin nhắn đầu; một turn có thể vừa nêu nhu cầu vừa hỏi thông tin.
- Chỉ patch phần nhu cầu có căn cứ. Phân biệt hiện tại/lịch sử, user/người khác, thực tế/giả định; không tự tạo HARD từ tín hiệu sinh hoạt.
- Yêu cầu rõ nghĩa có thể lưu ngay. Chỉ hỏi xác nhận khi cần làm rõ ý định, phạm vi hoặc tham chiếu; không bắt xác nhận mọi field.
- `core_resolved`, `elicitation_mode`, `search_ready` là ba khái niệm khác nhau. Search sở hữu readiness; không dùng tỷ lệ hoàn thành 12 nhóm làm điều kiện cưỡng ép.
- Tiêu chí optional chỉ hỏi khi liên quan, còn budget và user cho phép; dừng chủ động hỏi vẫn tiếp nhận nhu cầu tự bổ sung.
- Pending questions, skip/defer, stop reason và counter thuộc thread state. Cập nhật state một lần/turn; thông tin mới không tự hủy lệnh “đừng hỏi nữa”.
- Giữ ý nghĩa điều kiện chưa được schema biểu diễn trong `unresolved_notes`; không tự phát minh field hoặc làm phẳng điều kiện.
- Validate response envelope trước khi hiển thị câu hỏi. MVP buffer final reply ngắn; lỗi dùng fallback không hỏi, có căn cứ và nằm trong budget. Metadata không bảo đảm tuyệt đối text đúng nghĩa.

## 6. Runtime, memory và latency

Các số giới hạn nằm tại plan §7; SLO và cách đo tại §10. Đây là **cấu hình khởi điểm của Preference Agent runtime**, không phải giới hạn số bước coding, nghiên cứu hoặc kiểm thử của coding agent.

- Tách model decisions, HTTP attempts, logical tool calls và graph steps. Tính cả schema retries, fallback và summary; một lớp sở hữu retry.
- Deadline con không vượt phần còn lại của deadline cha; handoff/resume không reset budget. Giữ thời gian cho finalization có căn cứ.
- Nạp profile trước model, gom patch rõ nghĩa thành một batch, reuse clients và chỉ parallel I/O độc lập. Không dùng shared mutable auth giữa user.
- Zep retrieval có điều kiện và timeout; ingestion qua outbox. Zep không được trở thành điều kiện để ghi hồ sơ thành công.
- Retrieved context, summaries và notes là dữ liệu; không đưa chúng vào privileged instruction channel hoặc dùng làm quyền gọi tool. Bảo toàn cặp tool-call/tool-result khi rút gọn context.
- Memory off chặn retrieval/dispatch mới. Xóa là tác vụ riêng, phải xử lý in-flight, epoch cũ và completion của provider; không báo xóa hoàn tất từ việc request được accepted.
- Đo text hữu ích đầu tiên, tổng thời gian, queue delay, error/fallback rates và số call. SLO là mục tiêu cho tới khi có benchmark; accepted/progress event không phải text hữu ích.

## 7. Cách triển khai

1. Khảo sát repo rồi làm schema/operation semantics và service trước; nối REST/editor, sau đó MCP/Agent. Đưa giới hạn an toàn tối thiểu vào ngay khi có loop/tool, không đợi cuối dự án.
2. Giữ thay đổi nhỏ, có kiểu dữ liệu rõ và reuse thành phần hiện hữu. Không tạo hàng loạt file trống hoặc `BaseAgent` tổng quát trước nhu cầu.
3. Thay contract thì cập nhật schema, callers và kiểm thử chịu ảnh hưởng trong cùng lát cắt; không có một schema riêng trôi dạt giữa form, MCP và service.
4. Kiểm tra API/SDK chưa chắc bằng tài liệu chính thức đúng version; ghi compatibility issue vào HANDOFF, không sửa business schema chỉ để chiều một model.
5. Chạy kiểm chứng cần cho rủi ro của thay đổi. Không viết test chỉ lặp lại implementation; chỉnh văn bản nhỏ chỉ cần kiểm tra nội dung/liên kết liên quan.
6. Không xóa/làm yếu assertion, ownership, privacy hoặc budget để lấy kết quả xanh. Nếu test sai thật, sửa theo contract với giải thích và bằng chứng.

## 8. Khi nhiều coding agent cùng làm

- Chỉ chia task có đầu vào/đầu ra độc lập; ghi owner và phạm vi file trước khi sửa.
- Một owner tích hợp quản lý shared contracts, migrations, lockfiles và app wiring. Worker gửi diff, kiểm chứng và blocker; không cùng ghi các file này.
- Shared workspace không tạo isolation tự động. Giữ thay đổi của agent khác; không reset/checkout/reformat ngoài phạm vi để dọn đường.
- Có thể dùng worktree nếu repo và công việc phù hợp; không đòi tạo một hệ điều phối mới.
- Owner tích hợp cập nhật HANDOFF. Worker đề xuất lesson; tránh nhiều agent cùng sửa nhật ký bàn giao.

## 9. Kiểm chứng và kết thúc phiên

| Loại thay đổi | Bằng chứng cần có khi phần đó được triển khai |
| --- | --- |
| Profile/service | Test trạng thái thật, scope/operation, transaction, ownership, version/idempotency |
| MCP/adapter | Contract và error mapping; không lộ identity do model tự chọn |
| Prompt/policy/model | Ca tiếng Việt bị ảnh hưởng, negative cases và state/receipt; không chỉ chấm lời trả lời |
| Memory/privacy | Timeout, isolation, consent và delete/ingestion race |
| Streaming/UI | Receipt ordering, Stop/reconnect và câu hỏi chỉ hiện sau validation |
| Latency | Môi trường, model/config, dataset/load, sample size, p50/p95, lỗi và fallback |

Cuối phiên hoặc trước khi đổi context:

1. Kiểm tra diff và tình trạng công việc; không ghi “DONE” cho việc mới có scaffold/mock.
2. Ghi command thực sự đã chạy, exit/result, phạm vi và test chưa chạy; phân biệt lỗi có sẵn với lỗi mới khi có bằng chứng.
3. Cập nhật HANDOFF: kết quả, file đổi, dirty work, blocker, đúng một task ưu tiên tiếp theo. Các task sau vẫn nằm trong backlog.
4. Chỉ thêm LESSON khi có quyết định đã chốt hoặc lỗi có bằng chứng; dùng nhãn thiết kế/quan sát/giả thuyết đúng thực tế.
5. Tóm tắt cho user: hành vi đã có, cách kiểm chứng, phần chưa đạt. Không báo “production-ready”, “all tests pass” hoặc đạt p95 khi chưa đo tương ứng.

Tự tiếp tục các thao tác đọc, sửa và kiểm chứng có thể đảo ngược trong phạm vi đã được giao. Không xin lại quyền đã có. Chỉ hỏi khi thiếu thông tin thực sự chặn bước tiếp theo hoặc hành động vượt quyền/phạm vi; nói rõ nguyên nhân. Không tự deploy, gửi tin cho người khác, push/merge hoặc chạy thao tác phá hủy trên dữ liệu thật nếu chưa được cho phép. Giữ secret ngoài source/log/handoff; dùng fixture tổng hợp cho test.

## 10. Duy trì bộ hướng dẫn

Giữ file này ngắn và ổn định. Chi tiết sản phẩm thuộc plan, command thực tế thuộc README/registry, tiến độ thuộc HANDOFF. Chỉ thêm nested `AGENTS.md` khi thư mục có quy tắc khác thật sự. Không tạo nhiều bản chỉ dẫn theo từng nhà cung cấp rồi sao chép cùng nội dung.

`LESSONS.md` và `HANDOFF.md` là quy ước của repo; không giả định mọi coding tool tự nạp chúng. File này yêu cầu đọc chúng theo phạm vi ở §1. Nếu tool không tự đọc `AGENTS.md`, cấu hình entry point bằng cách nó hỗ trợ hoặc chỉ rõ các file trong prompt khởi động.
