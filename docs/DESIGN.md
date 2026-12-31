# DESIGN.md — HomeMatch Design System (Violet-Amethyst Atelier Hybrid)

Tài liệu khóa chuẩn giao diện cho HomeMatch (`web/`). Mọi thay đổi UI phải giữ nhất quán bảng màu, typography tiếng Việt, rào chắn hiệu năng và nguyên tắc đa tác tử dưới đây.

## 1. Bảng màu chuẩn (Không tự phát minh màu ngoài token)

| Vai trò | Light Workspace (`.workspace`) | Night Workspace (`[data-tone=night]`) | Welcome Login (`.welcome`) |
| --- | --- | --- | --- |
| `--canvas` | `#f7f6fc` | `#171528` | `#1c1627` |
| `--paper` | `#ffffff` | `#252239` | `#fffdff` |
| `--ink` | `#241f3b` | `#faf6ff` | `#28203c` |
| `--muted` | `#666179` | `#c3bbd6` | `#645a73` |
| `--border` | `#e4e0ef` | `#403a57` | `rgb(43 29 57 / .32)` |
| `--primary` | `#6442ce` | `#7953db` | `#4e39c8` |
| `--primary-hover` | `#5232b8` | `#6942cd` | `#3f2bab` |
| `--primary-dark` | `#5037ac` | `#c9b5ff` | `#4933b1` |
| `--soft` | `#eeeafe` | `#3a3059` | `#f0ebff` |
| `--focus` | `#7551d9` | `#b69bff` | `#533bd6` |
| `--price` | `#442a98` | `#dbccff` | — |
| `--important-bg` / `--important-ink` | `#fff5e5` / `#73401a` | `#402f2c` / `#ffdaa5` | — |
| Trust / Safe accent | `#0b6e69` (`#ddf2ef`) | `#34b3a6` (`#1c3c31`) | — |

## 2. Typography tiếng Việt 100%

- Font chính: `Be Vietnam Pro` self-hosted tại `web/app/fonts/` (146/146 dấu tiếng Việt, 0 ms CDN).
- Mọi con số giá tiền, diện tích, khoảng cách, dư trần, thời gian phải đặt `font-variant-numeric: tabular-nums`.
- Thân bài tiếng Việt dùng `line-height: 1.55–1.65` để các dấu kép (`ễ`, `ỗ`, `ặ`) luôn sắc nét.

## 3. Luồng sản phẩm Browse-First & Linh vật “Miu Nhà”

- **Trang mặc định sau đăng nhập:** Kho phòng sẵn có (`catalog` — Kiểu 4 Browse-First Hybrid Studio) để người dùng xem phòng thật, giá thực chi và bản đồ ngay lập tức; chuyển sang **Chatbot Đa Tác Tử (`chat`)** bằng 1 chạm từ thanh điều hướng 3 trụ, dải Miu AI Concierge đầu trang, nút nổi góc dưới-phải hoặc nút `✦ Hỏi Miu AI` trên từng thẻ phòng.
- **Linh vật “Miu Nhà” (`web/app/mascot-miu.tsx`):** SVG phẳng hình học tối giản (4 trạng thái: `idle`, `search`, `warn`, `happy`).
  - **Được dùng tại:** Nút/dải mở Chatbot trên Kho phòng, avatar trợ lý trong Chat, trang Đăng nhập.
  - **Tự thu gọn / ẩn tại:** Bảng kiểm toán chi phí F04, bảng so sánh số liệu và form xác nhận cọc/hợp đồng để bảo toàn độ nghiêm túc tài chính.

## 4. Kính mờ Liquid Glass tiết chế & Khả năng tiếp cận (WCAG)

- `backdrop-filter: blur(12px) saturate(165%)` **CHỈ** áp dụng cho: `.topbar`, `.composer`, thanh công cụ nổi trên bản đồ và hộp nổi có kiểm soát. **Tuyệt đối không** gắn `backdrop-filter` lên thẻ trong danh sách cuộn (`.catalog-card`, `.saved-card`, `.cost-stack-card`).
- Luôn có fallback nền đặc (`var(--paper)`) cho trình duyệt không hỗ trợ hoặc khi người dùng bật **`data-reduced-transparency="true"`** (*Giảm độ trong suốt*).
- Mọi thành phần tự chuyển động quá 5 giây (như quy trình 3 bước trên trang đăng nhập) bắt buộc có **nút Tạm dừng hiển thị rõ (`WCAG 2.2.2`)** và tôn trọng `@media (prefers-reduced-motion: reduce)`.
- Mọi nút tương tác đạt kích thước chạm tối thiểu `44×44px` và tương phản chữ tối thiểu `4.5:1`.

## 5. Rào chắn hiệu năng (Core Web Vitals)

- Không dùng JavaScript animation ẩn phần tử LCP (`initial opacity: 0`) trên màn hình đầu.
- Chỉ chuyển động trên thuộc tính GPU (`transform`, `opacity`, `clip-path`).
- Chuyển cảnh sử dụng CSS thuần và Native `View Transitions API` (0 KB JS phụ trội); không cài chồng chéo nhiều thư viện hiệu ứng.
