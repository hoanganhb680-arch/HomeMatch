import { expect, test } from "@playwright/test";
import { signInFromHome } from "./sign-in";

test("adversarial F03/F04 fault injection: 503/500 errors preserve drafts, show retry, and emit zero unhandled rejections", async ({ page }) => {
  const pageErrors: string[] = [];
  page.on("pageerror", err => pageErrors.push(String(err)));

  await page.setViewportSize({ width: 1366, height: 900 });
  await signInFromHome(page);
  await expect(page.getByRole("button", { name: "Chat mới", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  await page.locator("#search-panel").getByRole("button", { name: "Phòng đã lưu" }).click();
  await expect(page.getByRole("heading", { name: /Kho phòng đã lưu/ })).toBeVisible();

  // 1. Inject 503 on GET /saved-offers -> must show error + retry and NOT claim "Chưa có phòng nào".
  let failList = true;
  await page.route("**/api/v1/saved-offers?*", async route => {
    if (route.request().method() === "GET" && failList) {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ status: "SERVICE_UNAVAILABLE", detail: "Mất kết nối kho phòng." }),
      });
      return;
    }
    await route.continue();
  });

  const panel = page.locator(".saved-offers-panel");
  await page.reload();
  await page.locator("#search-panel").getByRole("button", { name: "Phòng đã lưu" }).click();
  await expect(panel.getByRole("alert")).toContainText("Chưa tải được danh sách phòng đã lưu");
  await expect(page.getByText("Chưa có phòng nào được lưu")).toHaveCount(0);

  // Recover on Retry.
  failList = false;
  await page.getByRole("button", { name: "Thử lại" }).click();
  await expect(page.getByText("Chưa có phòng nào được lưu")).toBeVisible();

  // 2. Inject 503 on manual POST -> form stays open with user input intact; retrying succeeds without 409.
  let failCreate = true;
  await page.route("**/api/v1/saved-offers?*", async route => {
    if (route.request().method() === "POST" && failCreate) {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ status: "SERVICE_UNAVAILABLE", detail: "Máy chủ tạm bận." }),
      });
      return;
    }
    await route.continue();
  });

  await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
  const titleInput = page.locator('input[name="title"]');
  await titleInput.fill("Phòng chịu lỗi 503");
  await page.locator('input[name="rent_vnd"]').fill("3600000");
  await page.getByRole("button", { name: "Lưu vào kho phòng" }).click();
  await expect(panel.getByRole("alert")).toContainText("Máy chủ tạm bận");
  await expect(titleInput).toHaveValue("Phòng chịu lỗi 503");

  // Retry succeeds cleanly (same request_id).
  failCreate = false;
  await page.getByRole("button", { name: "Lưu vào kho phòng" }).click();
  await expect(page.getByRole("heading", { name: "Phòng chịu lỗi 503" })).toBeVisible();

  // 3. Inject 500 on PATCH note -> alert shown, unsaved noteDraft preserved, ZERO unhandled rejection!
  let failPatch = true;
  await page.route("**/api/v1/saved-offers/*", async route => {
    const req = route.request();
    if (req.method() === "PATCH" && failPatch) {
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ status: "INTERNAL_ERROR", detail: "Lỗi lưu ghi chú." }),
      });
      return;
    }
    await route.continue();
  });

  const noteBox = page.locator(".saved-card textarea").first();
  await noteBox.fill("Ghi chú quan trọng không được mất");
  await page.getByRole("button", { name: "Lưu ghi chú" }).click();
  await expect(panel.getByRole("alert")).toContainText("Lỗi lưu ghi chú");
  await expect(noteBox).toHaveValue("Ghi chú quan trọng không được mất");

  // Retry PATCH succeeds.
  failPatch = false;
  await page.getByRole("button", { name: "Lưu ghi chú" }).click();
  await expect(page.getByRole("button", { name: "Lưu ghi chú" })).toHaveCount(0);

  // 4. Inject 503 on F04 POST /saved-offers/decision -> DecisionWorkbench shows error + retry button.
  let failDecision = true;
  await page.route("**/api/v1/saved-offers/decision?*", async route => {
    if (failDecision) {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ status: "SERVICE_UNAVAILABLE", detail: "Tạm không tính được dòng tiền." }),
      });
      return;
    }
    await route.continue();
  });

  const workbench = page.locator(".decision-workbench");
  const capInput = workbench.getByLabel("Trần ngân sách (VNĐ/tháng)");
  await capInput.fill("4500000");
  await expect(workbench.getByRole("alert")).toContainText("Tạm không tính được dòng tiền");
  failDecision = false;
  await workbench.getByRole("button", { name: "Thử lại" }).click();
  await expect(workbench.getByRole("table")).toBeVisible();

  // 5. Inject 503 on F04 POST /answers -> answer form MUST stay open with typed amount & quote preserved!
  let failAnswer = true;
  await page.route("**/api/v1/saved-offers/*/answers", async route => {
    if (failAnswer) {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ status: "SERVICE_UNAVAILABLE", detail: "Mất mạng khi lưu phản hồi." }),
      });
      return;
    }
    await route.continue();
  });

  const firstQuestion = workbench.locator(".voi-item").first();
  await firstQuestion.getByRole("button", { name: "Ghi phản hồi" }).click();
  const amountInput = firstQuestion.getByLabel("Mức phí / tháng (VNĐ)");
  const quoteInput = firstQuestion.getByLabel("Trích dẫn / Ghi chú phản hồi (tùy chọn)");
  await amountInput.fill("350000");
  await quoteInput.fill("Chủ nhà báo điện nước 350k");
  await firstQuestion.getByRole("button", { name: "Lưu phản hồi & tính lại hạng" }).click();

  await expect(workbench.getByRole("alert")).toContainText("Mất mạng khi lưu phản hồi");
  await expect(amountInput).toBeVisible();
  await expect(amountInput).toHaveValue("350000");
  await expect(quoteInput).toHaveValue("Chủ nhà báo điện nước 350k");

  // Retry answer succeeds.
  failAnswer = false;
  await firstQuestion.getByRole("button", { name: "Lưu phản hồi & tính lại hạng" }).click();
  await expect(workbench.getByRole("button", { name: "Hoàn tác", exact: true })).toBeVisible();

  // Assert zero uncaught JS errors / unhandled promise rejections across all chaos faults.
  expect(pageErrors).toEqual([]);
});

test("adversarial XSS, invalid bounds, corrupt storage, mobile overflow, CSRF/traversal, and session expiry", async ({ page }) => {
  const pageErrors: string[] = [];
  page.on("pageerror", err => pageErrors.push(String(err)));

  await page.setViewportSize({ width: 1366, height: 900 });
  await signInFromHome(page);
  await expect(page.getByRole("button", { name: "Chat mới", exact: true })).toBeVisible();

  // 1. Proxy path traversal & forged Origin CSRF checks.
  const traversal = await page.request.get("/api/v1/..%2Fhealthz");
  expect(traversal.status()).toBe(400);
  const csrf = await page.request.post("/api/v1/conversations", {
    headers: { Origin: "https://evil.example", "Content-Type": "application/json" },
    data: { title: "CSRF attempt" },
  });
  expect(csrf.status()).toBe(403);

  // 2. Corrupt localStorage & sessionStorage before reloading.
  await page.evaluate(() => {
    window.localStorage.setItem("homematch.corrupt.1", "{not valid json");
    window.sessionStorage.setItem("homematch:corrupt:2", "[[broken");
  });
  await page.reload();
  const createdConv = page.waitForResponse(
    r => r.url().endsWith("/conversations") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  await createdConv;
  await page.locator("#search-panel").getByRole("button", { name: "Phòng đã lưu" }).click();

  // 3. Whitespace-only manual title must fail cleanly without creating a room.
  await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
  await page.locator('input[name="title"]').fill("     ");
  await page.getByRole("button", { name: "Lưu vào kho phòng" }).click();
  await expect(page.locator(".saved-offers-panel").getByRole("alert")).toContainText("tiêu đề");
  await expect(page.locator(".saved-card")).toHaveCount(0);

  // 4. XSS payload + extreme 180-char unbroken title in manual offer.
  const xssTitle = '<img src=x onerror="window.__homematch_xss=1">Phong_' + "A".repeat(160);
  await page.locator('input[name="title"]').fill(xssTitle);
  await page.locator('input[name="address"]').fill('<script>window.__homematch_xss=2</script>Ngõ_' + "B".repeat(160));
  await page.locator('input[name="rent_vnd"]').fill("3700000");
  await page.locator('textarea[name="note"]').fill('"><svg onload="window.__homematch_xss=3">');
  await page.getByRole("button", { name: "Lưu vào kho phòng" }).click();
  await expect(page.locator(".saved-card")).toHaveCount(1);

  const xssTriggered = await page.evaluate(() => (window as unknown as { __homematch_xss?: number }).__homematch_xss);
  expect(xssTriggered).toBeUndefined();

  // 4. Out-of-bounds F04 simulation input: occupants = 25 (> max 20) MUST warn, never silently clamp!
  const workbench = page.locator(".decision-workbench");
  const occInput = workbench.getByLabel("Số người ở (mô phỏng)");
  await occInput.fill("25");
  await expect(workbench.getByText(/số nguyên dương hợp lệ/i)).toBeVisible();
  await occInput.fill("");

  // 5. Extreme unbroken text on 390px mobile viewport must not blow out document horizontal scroll.
  await page.setViewportSize({ width: 390, height: 844 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(4);

  // 6. Session cookie cleared mid-flow -> attempting a write cleanly returns to sign-in screen without crashing.
  await page.context().clearCookies();
  await page.getByRole("button", { name: "Loại tạm" }).click();
  await expect(page.getByRole("button", { name: /Vào thử ngay|Đăng nhập/ })).toBeVisible({ timeout: 10_000 });

  expect(pageErrors).toEqual([]);
});
