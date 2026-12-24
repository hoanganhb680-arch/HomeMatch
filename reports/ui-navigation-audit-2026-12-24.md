# Kiểm thử thao tác và điều hướng HomeMatch · 24/12/2026

Build web `09IlXlK_4vn5gjDLRHczr` tại [localhost:13045](http://localhost:13045). Kiểm tra trên Chromium qua Playwright. API, worker và DB hiện có được giữ nguyên. Tạo, sửa, xóa và thử lỗi trên stack tách riêng với PostgreSQL tạm, backend fixture tại cổng 13189. Không gọi Gemini.

## Lỗi đã tái hiện và sửa

| ID | Thao tác và lỗi ban đầu | Kiểm chứng sau sửa |
| --- | --- | --- |
| N1 | Tạo A, nhập nháp, tạo B, mở hồ sơ rồi lịch sử. Back trình duyệt không trở về màn trước. Mobile Back cũng bỏ qua lớp sửa tiêu chí. | Back qua từng lớp, Forward trở lại chat, giữ nháp A/B, không phát yêu cầu ghi. Không phục hồi lệnh xóa khi Forward. |
| N2 | Mobile mở tiêu chí, nhập tiền, đóng cả panel rồi mở mặc định. Trình sửa trước vẫn hiện. | Đổi panel đặt lại trạng thái mở. Bản nháp vẫn gắn với đúng hồ sơ và phạm vi. |
| N3 | Giữ phản hồi tạo chat, mở cài đặt rồi trở lại. Phản hồi muộn tự đổi chat đang xem. | Chat mới có trong lịch sử và không chiếm vị trí sau khi người dùng đã rời luồng tạo. |
| N4 | Gây lỗi QuotaExceededError ở thao tác lưu. API tạo chat thành công nhưng giao diện vẫn chọn chat cũ. | Chuyển chat, lấy lại nháp và nhập khu vực bình thường. Khi lưu trữ bị chặn, dữ liệu dự phòng trong RAM chỉ dùng được trong phiên trang hiện tại. |
| N5 | Tạo nháp mặc định, đóng, mở lại cùng trường ở tab Hiện tại. Form trả PERSISTENT. | Mở bằng CURRENT_SEARCH, tự chọn lại PERSISTENT mới thấy đúng nháp cũ. Lượt ghi đang chờ đối soát giữ nguyên khóa và phạm vi. |

Các tab hồ sơ lọc dữ liệu hiển thị. Chọn xem mặc định không tự cấp quyền ghi dài hạn. Form giải thích phạm vi khi xem mặc định và sửa hiện tại. History API chỉ mang mã phiên điều hướng ngẫu nhiên và chỉ số. Các màn đang xem được giữ trong bộ nhớ của phiên trang. Reload khôi phục chat và bản nháp đã lưu, không dựng lại chuỗi hộp thoại.

## Bằng chứng và phạm vi

- 51 ca đạt, 18 ca bỏ qua trong lượt chạy bộ Playwright ban đầu. Chạy riêng hai ca tạo và hủy job đã bị bỏ qua, cả hai đạt. Thêm bốn ca khám phá và kiểm thử hỗn hợp đạt. Tổng cộng 57 ca riêng biệt đạt, 16 chưa chạy. Không cộng các lần chạy lặp.
- 27/27 trường trong catalog mở được đúng form, đổi qua các thao tác khả dụng, bỏ nháp không ghi API. Đã thử đổi tab và đổi kích thước khi chuyển hồ sơ, lịch sử, đối chiếu, cài đặt và chat, giữ nháp dài qua reload.
- Bốn lượt 96 bước với seed 78343, 3051, 413857 và 93267. Tổng 260 click bằng tọa độ trên phần tử thực sự nhận được chuột, xen kẽ Escape, Back, Ctrl K và thay viewport. Không có yêu cầu ghi sau chuẩn bị, lỗi JS, tràn ngang toàn trang hay nhiều modal đồng thời trong loạt này. Lần đầu bộ thử chọn theo thứ tự DOM kể cả phần tử bị ẩn hoặc đang đóng. Đổi sang kiểm tra điểm bấm thực tế và chạy lại.
- Chạy được tạo và hủy job thật trong DB tạm, chuyển lịch sử, khôi phục bản nháp, nộp lại và reload. Stack này không chạy worker thu thập tin. Các ca dùng phản hồi trễ, dữ liệu tin mẫu và giới hạn bộ nhớ là kiểm thử có kiểm soát.
- Tại 13045 sau cập nhật đã dùng hai chat sẵn có, nháp riêng, Back/Forward, reload, lịch sử, hồ sơ, đối chiếu, tìm chat, đổi sidebar, Ctrl K, Escape và mở rồi thoát xác nhận xóa memory. Kiểm tra desktop và 390 px. Không xác nhận xóa. 0 lỗi JavaScript và 0 request ghi sau đăng nhập trong hai lượt này.
- Chưa chạy các tích hợp Gemini, nguồn tin bên ngoài, ETA thật, xóa dữ liệu Graphiti thật hay replay cần bản ghi live trong đợt này. Chưa thử Safari, Firefox hay điện thoại vật lý. Không suy rộng sang mọi tổ hợp trạng thái.

## Chạy lại trên stack test tách riêng

Môi trường đã chạy là backend fixture, web trỏ về API thử nghiệm, PostgreSQL tạm trên mạng Docker riêng. Stack đã dừng. Các ca kiểm thử tạo dữ liệu. Từ thư mục web khi stack test hoạt động, dùng PowerShell với tài khoản fixture.

```powershell
$env:HOMEMATCH_TEST_URL = "http://localhost:13189"
npm run typecheck
.\node_modules\.bin\playwright.cmd test --trace off --output=test-results/ui-all
.\node_modules\.bin\playwright.cmd test ui-exploration.spec.ts ui-stress.spec.ts --trace off
foreach ($seed in 3051,413857,93267) {
  $env:UI_STRESS_SEED = "$seed"
  .\node_modules\.bin\playwright.cmd test ui-stress.spec.ts -g mixed --trace off
}
# Hai ca hủy job cần DEMO_PASSWORD của fixture và không cần gọi thêm model.
$env:LIVE_RENTAL_SOURCES = "1"
.\node_modules\.bin\playwright.cmd test research.spec.ts research-adversarial.spec.ts -g "cancel a source job|cancel, switch" --trace off
```

Đã chạy thêm `npm run build` trong Docker staging và `git diff --check`. Next.js cảnh báo nhiều lockfile do thư mục staging nằm trong thư mục web của container.
