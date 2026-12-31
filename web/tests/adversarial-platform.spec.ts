import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { signInFromHome } from "./sign-in";

test("corrupted sessionStorage JSON ('null' and bad objects) never crashes ManualAssessment or HistoryPanel", async ({
  page,
}) => {
  const pageErrors: string[] = [];
  page.on("pageerror", err => pageErrors.push(String(err)));

  await page.setViewportSize({ width: 1366, height: 900 });
  await signInFromHome(page);

  const created = page.waitForResponse(
    r => r.url().endsWith("/conversations") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  const thread = await (await created).json();
  const searchId: string = thread.search_id;
  const session = await (await page.request.get("/api/v1/auth/session")).json();
  const account: string = session.account;

  // Create one preference revision so HistoryPanel renders a "Khôi phục" button.
  const patch = await page.request.patch(`/api/v1/preferences?search_id=${searchId}`, {
    data: {
      operation_id: randomUUID(),
      scope: "CURRENT_SEARCH",
      expected_versions: { current_search: 0, persistent: 0 },
      operations: [{ op: "SET", field: "budget.max", value: 4_500_000, strength: "HARD" }],
    },
  });
  expect(patch.ok()).toBe(true);

  // Poison sessionStorage with valid-JSON wrong-shape values ("null" and malformed RestoreDraft / PendingEdit).
  await page.evaluate(
    ({ acct, sid }) => {
      sessionStorage.setItem(`homematch-assessment:${acct}/${sid}`, "null");
      sessionStorage.setItem(`homematch-restore:${acct}/${sid}`, JSON.stringify({ bad: 1 }));
      sessionStorage.setItem(
        `homematch-preference:${JSON.stringify([acct, sid])}:pending`,
        JSON.stringify({ bad: 1 }),
      );
    },
    { acct: account, sid: searchId },
  );

  await page.reload();

  // 0. Profile panel must discard corrupt PendingEdit & keep "+ Thêm tiêu chí" enabled!
  await expect(page.getByRole("button", { name: /Thêm tiêu chí/ })).toBeEnabled();

  // 1. Opening ManualAssessment ("Đối chiếu tin thuê") with "null" stored must NOT white-screen crash!
  await page.getByRole("button", { name: "Đối chiếu tin thuê" }).click();
  await expect(page.getByRole("heading", { name: "Đối chiếu tin thuê" })).toBeVisible();

  // 2. ManualAssessment adversarial faults: spoofed quote (422), 503 preserves form, 409 refreshes profile.
  const assessSection = page.locator(".manual-assessment");
  await assessSection.getByLabel("Nội dung tin đăng").fill("Phòng trọ Xuân La 3.5 triệu/tháng");
  await assessSection.getByLabel("Dạng giá").selectOption("EXACT");
  await assessSection.getByLabel("Giá (VNĐ)").fill("3500000");
  await assessSection.getByLabel("Trích giá từ tin").fill("đoạn trích bịa đặt");
  await assessSection.getByRole("button", { name: "Đối chiếu", exact: true }).click();
  await expect(assessSection.getByRole("alert")).toContainText("Đoạn trích phải có trong nội dung tin");

  let failAssess = true;
  await page.route("**/api/v1/research/assessments:preview?*", async route => {
    if (failAssess) {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ status: "SERVICE_UNAVAILABLE", detail: "Tạm lỗi đối chiếu." }),
      });
      return;
    }
    await route.continue();
  });
  await assessSection.getByLabel("Trích giá từ tin").fill("3.5 triệu/tháng");
  await assessSection.getByRole("button", { name: "Đối chiếu", exact: true }).click();
  await expect(assessSection.getByRole("alert")).toContainText("Chưa đối chiếu được tin");
  await expect(assessSection.getByLabel("Nội dung tin đăng")).toHaveValue("Phòng trọ Xuân La 3.5 triệu/tháng");
  failAssess = false;

  // 3. Return to chat & open HistoryPanel ("Xem lịch sử thay đổi") -> malformed restore draft discarded & "Khôi phục" enabled!
  await page.getByRole("button", { name: "Mở cuộc trò chuyện hiện tại" }).click();
  await page.getByRole("button", { name: "Xem lịch sử thay đổi" }).click();
  const restoreBtn = page.getByRole("button", { name: "Khôi phục" }).first();
  await expect(restoreBtn).toBeVisible();
  await expect(restoreBtn).toBeEnabled();

  expect(pageErrors).toEqual([]);
});

test("F01 chat stream 503 outage & 409 RUN_ACTIVE recovery + multi-device session revocation", async ({
  browser,
  baseURL,
}) => {
  const ctx1 = await browser.newContext({ baseURL });
  const page1 = await ctx1.newPage();
  const pageErrors: string[] = [];
  page1.on("pageerror", err => pageErrors.push(String(err)));

  await page1.setViewportSize({ width: 1366, height: 900 });
  await page1.goto("/");
  await page1.getByRole("button", { name: "Tiếp tục với tư cách khách" }).click();
  await expect(page1.locator(".catalog-panel")).toBeVisible();

  // Create thread first so we can inject stream faults on it.
  await page1.getByRole("button", { name: "Chat mới", exact: true }).click();
  const composer = page1.getByLabel("Nhu cầu thuê nhà");
  await expect(composer).toBeVisible();

  // 1. Inject 409 RUN_ACTIVE on messages:stream -> draft is preserved & clear notice shown!
  let injectConflict = true;
  await page1.route("**/api/v1/conversations/*/messages:stream", async route => {
    if (injectConflict) {
      await route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({ status: "RUN_ACTIVE", detail: "Hội thoại đang xử lý một lượt khác." }),
      });
      return;
    }
    await route.continue();
  });
  await composer.fill("Tôi cần phòng ở Cầu Giấy dưới 4 triệu");
  await page1.getByRole("button", { name: "Gửi" }).click();
  await expect(page1.getByText("Chưa gửi. Hội thoại đang xử lý một lượt khác.")).toBeVisible();
  await expect(composer).toHaveValue("Tôi cần phòng ở Cầu Giấy dưới 4 triệu");
  injectConflict = false;

  // 2. Inject 503 on both messages:stream AND by-request -> shows "Kết nối lại", then recovers!
  let outage = true;
  await page1.route("**/api/v1/conversations/*/messages:stream", async route => {
    if (outage) {
      await route.fulfill({ status: 503, contentType: "application/json", body: "{}" });
      return;
    }
    await route.continue();
  });
  await page1.route("**/api/v1/conversations/*/runs/by-request/*", async route => {
    if (outage) {
      await route.fulfill({ status: 503, contentType: "application/json", body: "{}" });
      return;
    }
    await route.continue();
  });
  await page1.getByRole("button", { name: "Gửi" }).click();
  await expect(page1.getByRole("button", { name: "Kết nối lại" })).toBeVisible();
  outage = false;
  await page1.getByRole("button", { name: "Kết nối lại" }).click();
  await expect(page1.locator("article.message.assistant").last()).toBeVisible({ timeout: 10_000 });

  // 3. Register guest -> sign in on second device context -> revoke other devices -> device 2 kicked cleanly!
  const username = "chaos" + randomUUID().slice(0, 8);
  const password = "strong-chaos-password-12345";
  await page1.getByRole("button", { name: "Tài khoản và phiên" }).click();
  await page1.getByLabel("Tên tài khoản").fill(username);
  await page1.getByLabel("Đặt mật khẩu").fill(password);
  await page1.getByRole("button", { name: "Tạo tài khoản" }).click();
  await expect(page1.getByLabel("Mã khôi phục")).toBeVisible();
  await page1.getByRole("button", { name: "Tôi đã lưu mã" }).click();

  const ctx2 = await browser.newContext({ baseURL });
  const page2 = await ctx2.newPage();
  page2.on("pageerror", err => pageErrors.push(String(err)));
  await page2.setViewportSize({ width: 1366, height: 900 });
  await page2.goto("/");
  await page2.getByLabel("Tài khoản").fill(username);
  await page2.getByLabel("Mật khẩu", { exact: true }).fill(password);
  await page2.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page2.locator(".catalog-panel")).toBeVisible();

  // Context 1 refreshes dialog and revokes other sessions.
  await page1.getByRole("button", { name: "Đóng", exact: true }).click();
  await page1.getByRole("button", { name: "Tài khoản và phiên" }).click();
  await page1.getByRole("button", { name: "Đăng xuất các phiên khác" }).click();
  await expect(page1.getByRole("button", { name: "Đăng xuất các phiên khác" })).toHaveCount(0);

  // Context 2 triggers a write -> receives 401 and returns cleanly to sign-in screen!
  await page2.getByRole("button", { name: "Chat mới", exact: true }).click();
  await expect(page2.getByRole("button", { name: "Đăng nhập", exact: true })).toBeVisible({
    timeout: 10_000,
  });

  await ctx2.close();
  await ctx1.close();
  expect(pageErrors).toEqual([]);
});
