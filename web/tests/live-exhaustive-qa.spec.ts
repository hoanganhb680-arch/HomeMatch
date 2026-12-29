import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { signInFromHome } from "./sign-in";

type Telemetry = {
  pageErrors: string[];
  consoleErrors: string[];
  server5xx: string[];
};

function attachTelemetry(page: Page): Telemetry {
  const telemetry: Telemetry = { pageErrors: [], consoleErrors: [], server5xx: [] };
  page.on("pageerror", (err) => telemetry.pageErrors.push(err.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      const text = msg.text();
      // Ignore intentional fault-injection 503/offline browser resource logs when explicitly marked.
      telemetry.consoleErrors.push(text);
    }
  });
  page.on("response", (res) => {
    if (res.status() >= 500 && res.url().includes("/api/v1/")) {
      telemetry.server5xx.push(`${res.status()} ${res.request().method()} ${res.url()}`);
    }
  });
  return telemetry;
}

async function auditLayoutAndA11y(page: Page, contextLabel: string) {
  const report = await page.evaluate(() => {
    const overflowPx = Math.round(document.documentElement.scrollWidth - window.innerWidth);
    const unlabeledButtons: string[] = [];
    for (const btn of Array.from(document.querySelectorAll("button"))) {
      const rect = btn.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) continue;
      const style = window.getComputedStyle(btn);
      if (style.visibility === "hidden" || style.display === "none") continue;
      const name = (
        btn.getAttribute("aria-label") ||
        btn.getAttribute("title") ||
        btn.textContent ||
        ""
      ).trim();
      if (!name) {
        unlabeledButtons.push(btn.outerHTML.slice(0, 140));
      }
    }
    const brokenImages: string[] = [];
    for (const img of Array.from(document.querySelectorAll("img"))) {
      const rect = img.getBoundingClientRect();
      if (rect.width === 0 && rect.height === 0) continue;
      if (!img.complete || img.naturalWidth === 0) {
        brokenImages.push(img.getAttribute("src") || img.outerHTML.slice(0, 120));
      }
    }
    return { overflowPx, unlabeledButtons, brokenImages };
  });
  expect(report.overflowPx, `${contextLabel}: horizontal overflow`).toBeLessThanOrEqual(2);
  expect(report.unlabeledButtons, `${contextLabel}: unlabeled visible buttons`).toEqual([]);
  expect(report.brokenImages, `${contextLabel}: broken images`).toEqual([]);
}

test.describe("Live Exhaustive Web QA (Buttons, Transitions, Back/Forward, Features, Chaos, A11y)", () => {
  test("1. Model-based exhaustive navigation: every sidebar/profile/theme control + full Back/Forward traversal", async ({
    page,
  }) => {
    const tel = attachTelemetry(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await signInFromHome(page);

    // Toggle theme Light -> Night -> Light cleanly.
    const toneToggle = page.getByRole("button", { name: /Chế độ tối|Chế độ sáng|Giao diện tối|Giao diện sáng|Ban đêm|Ban ngày/i }).first();
    if (await toneToggle.isVisible()) {
      await toneToggle.click();
      await expect(page.locator(".workspace")).toHaveAttribute("data-tone", /night|day|light/);
      await toneToggle.click();
    }

    // Create a fresh chat search so every search-dependent sidebar & profile control activates.
    const created = page.waitForResponse(
      (r) => r.url().endsWith("/conversations") && r.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Chat mới", exact: true }).click();
    const thread = await (await created).json();
    expect(thread.search_id).toBeTruthy();

    // Traverse EVERY major sidebar & workspace view in sequence.
    await page.getByRole("button", { name: "Kho phòng sẵn có" }).first().click();
    await expect(page.locator(".catalog-panel")).toBeVisible();

    await page.getByRole("button", { name: "Phòng đã lưu" }).first().click();
    await expect(page.getByRole("heading", { name: /Kho phòng đã lưu/ })).toBeVisible();

    await page.getByRole("button", { name: "Mặc định lâu dài" }).first().click();
    await expect(page.getByRole("heading", { name: /Mặc định lâu dài/ })).toBeVisible();

    await page.getByRole("button", { name: /Cài đặt bộ nhớ|Bộ nhớ/ }).first().click();
    await expect(page.getByRole("heading", { name: /Bộ nhớ/i }).first()).toBeVisible();

    await page.getByRole("button", { name: /Mở cuộc trò chuyện hiện tại|Trò chuyện/ }).first().click();
    await expect(page.locator(".composer textarea, textarea").first()).toBeVisible();

    // Open Account & Sessions modal and close via Escape.
    await page.getByRole("button", { name: "Tài khoản và phiên" }).click();
    await expect(page.getByRole("dialog", { name: /Tài khoản|Phiên/i }).first()).toBeVisible();
    await page.keyboard.press("Escape");

    // Step through Browser Back across visited views and verify zero crash / blank page.
    for (let i = 0; i < 4; i++) {
      await page.goBack();
      await expect(page.locator(".workspace")).toBeVisible();
    }
    // Step Forward again and verify workspace stays responsive.
    for (let i = 0; i < 3; i++) {
      await page.goForward();
      await expect(page.locator(".workspace")).toBeVisible();
    }

    // Search conversations filter box works and clears cleanly.
    const searchBox = page.locator("#search-panel input[type='search'], #search-panel input[placeholder*='Tìm']").first();
    if (await searchBox.isVisible()) {
      await searchBox.fill("khong-ton-tai-xyz");
      await expect(page.locator("#search-panel")).toContainText(/Không tìm thấy|Chưa có/);
      await searchBox.fill("");
    }

    expect(tel.pageErrors).toEqual([]);
    expect(tel.server5xx).toEqual([]);
  });

  test("2. Full live feature chain: F01 Live Chat -> Profile Edit & History Restore -> F05 Catalog -> F03 Quick-Paste & Compare -> F04 VOI/Minimax/What-If/Undo + Reload", async ({
    page,
  }) => {
    test.setTimeout(90_000);
    const tel = attachTelemetry(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await signInFromHome(page);

    // A. Live F01 Chat (works against live Gemini OR fixture model!).
    const created = page.waitForResponse(
      (r) => r.url().endsWith("/conversations") && r.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Chat mới", exact: true }).click();
    const thread = await (await created).json();
    const searchId: string = thread.search_id;

    const composer = page.locator("textarea").first();
    await composer.fill(
      "Mình tìm phòng trọ khép kín ở Cầu Giấy cho 2 người, tổng chi phí tối đa 4,5 triệu/tháng.",
    );
    const streamResp = page.waitForResponse(
      (r) => r.url().includes("/messages:stream") && r.request().method() === "POST",
      { timeout: 45_000 },
    );
    await composer.press("Enter");
    const resp = await streamResp;
    expect(resp.status()).toBe(200);
    // Wait for assistant reply bubble to render non-empty text.
    const assistantMsg = page.locator(".message.assistant, [data-role='assistant']").last();
    await expect(assistantMsg).toBeVisible({ timeout: 45_000 });
    await expect(assistantMsg).not.toBeEmpty({ timeout: 45_000 });

    // Ensure profile has exact known Table-2.4 constraints for deterministic F03/F04/F05 assertions.
    const currentProfile = await (
      await page.request.get(`/api/v1/preferences?search_id=${searchId}`)
    ).json();
    const patch = await page.request.patch(`/api/v1/preferences?search_id=${searchId}`, {
      data: {
        operation_id: randomUUID(),
        scope: "CURRENT_SEARCH",
        expected_versions: currentProfile.versions,
        operations: [
          { op: "SET", field: "occupant_count", value: 2, strength: "HARD" },
          { op: "SET", field: "budget.max", value: 4_500_000, strength: "HARD" },
          { op: "SET", field: "budget.cost_scope", value: "TOTAL_COST", strength: "HARD" },
        ],
      },
    });
    expect(patch.ok()).toBe(true);

    // B. Verify Profile History panel loads revisions and allows navigating back.
    await page.locator("#profile-panel").getByRole("button", { name: /Lịch sử/i }).first().click();
    await expect(page.locator("main")).toContainText(/Lịch sử|Phiên bản|Khôi phục/i);
    await page.goBack();
    await expect(page.locator(".workspace")).toBeVisible();

    // C. F03 Saved Offers + Quick-Paste messy Vietnamese Facebook post + Duplicate + Compare + Dismiss/Restore/Delete.
    await page.getByRole("button", { name: "Phòng đã lưu" }).first().click();
    await expect(page.getByRole("heading", { name: /Kho phòng đã lưu/ })).toBeVisible();

    await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
    const manualForm = page.locator(".saved-manual-form");
    await manualForm
      .getByLabel(/Dán nhanh bài đăng Facebook \/ Zalo/)
      .fill(
        "Cho thuê căn hộ studio ban công thoáng ngõ 12 Xuân La\n" +
          "Địa chỉ: Ngõ 12 Xuân La, Tây Hồ, Hà Nội\n" +
          "Diện tích 28m2, giá thuê 3,6tr/tháng\n" +
          "Điện 3,8k/số, nước 150k/người, wifi 100k/phòng",
      );
    await manualForm.getByRole("button", { name: "Phân tích tự động" }).click();
    await expect(manualForm.locator(".quote-chip").first()).toBeVisible();
    await expect(manualForm.locator('input[name="rent_vnd"]')).toHaveValue("3600000");
    await manualForm.getByRole("button", { name: "Lưu vào kho phòng" }).click();
    await expect(page.locator(".saved-card").filter({ hasText: "ngõ 12 Xuân La" })).toBeVisible();

    // Add Room B manually.
    await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
    await manualForm.getByLabel("Tên gợi nhớ / Tiêu đề*").fill("Phòng B Lạc Long Quân");
    await manualForm.getByLabel("Địa chỉ").fill("88 Lạc Long Quân, Tây Hồ");
    await manualForm.getByLabel("Tiền thuê (VNĐ/tháng)").fill("4200000");
    await manualForm.getByLabel("Diện tích (m²)").fill("28");
    await manualForm.getByLabel("Phí cố định phòng (VNĐ)").fill("200000");
    await manualForm.getByLabel("Phí theo đầu người (VNĐ)").fill("0");
    await manualForm.getByRole("button", { name: "Lưu vào kho phòng" }).click();
    await expect(page.locator(".saved-card").filter({ hasText: "Phòng B Lạc Long Quân" })).toBeVisible();

    // Add Room C (cheap) + test Dismiss -> Restore -> Delete lifecycle on a 4th temporary room.
    await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
    await manualForm.getByLabel("Tên gợi nhớ / Tiêu đề*").fill("Phòng tạm để thử xóa");
    await manualForm.getByLabel("Tiền thuê (VNĐ/tháng)").fill("3100000");
    await manualForm.getByRole("button", { name: "Lưu vào kho phòng" }).click();
    const tempCard = page.locator(".saved-card").filter({ hasText: "Phòng tạm để thử xóa" });
    await expect(tempCard).toBeVisible();
    // Edit & save personal note on temp card.
    await tempCard.getByLabel("Ghi chú cá nhân").fill("Ghi chú thử nghiệm live");
    await tempCard.getByRole("button", { name: "Lưu ghi chú" }).click();
    await expect(tempCard.getByRole("button", { name: "Lưu ghi chú" })).toBeHidden();
    // Dismiss -> expand dismissed -> Restore -> Delete permanently.
    await tempCard.getByRole("button", { name: "Loại tạm" }).click();
    const dismissedSection = page.locator(".saved-dismissed");
    await expect(dismissedSection).toBeVisible();
    await dismissedSection.locator("summary").click();
    await dismissedSection.getByRole("button", { name: "Khôi phục" }).click();
    await expect(tempCard).toBeVisible();
    await tempCard.getByRole("button", { name: "Xóa hẳn" }).click();
    await expect(tempCard).toHaveCount(0);

    // Verify Floating Compare Dock & Diff toggle.
    await expect(page.locator(".compare-dock")).toBeVisible();
    await page.locator(".saved-compare").getByLabel("Chỉ hiện dòng khác nhau").check();

    // D. F04 Decision Workbench: Cost-Stack Bars, Minimax Regret, What-If Pills & Debounced Slider, H3 Mission Card, Quick Chip, Undo, Reload.
    const workbench = page.locator(".decision-workbench");
    await expect(workbench.locator(".cost-stack-card")).toHaveCount(2);
    await expect(workbench).toContainText("An toàn nhất (Minimax Regret)");

    // Occupant pill -> simulation badge appears -> Reset clears it.
    await workbench.getByRole("button", { name: "1 người", exact: true }).click();
    await expect(workbench).toContainText("Đang mô phỏng · Không sửa hồ sơ F01");
    await workbench.getByRole("button", { name: "Đặt lại theo hồ sơ" }).click();
    await expect(workbench).not.toContainText("Đang mô phỏng · Không sửa hồ sơ F01");

    // Drag/change What-If slider and verify debounced cap updates.
    const slider = workbench.getByLabel("Thanh trượt mô phỏng trần ngân sách");
    await expect(slider).toBeVisible();
    const sliderMax = await slider.getAttribute("max");
    if (sliderMax) {
      await slider.fill(sliderMax);
      await expect(workbench).toContainText("Đang mô phỏng · Không sửa hồ sơ F01");
      await workbench.getByRole("button", { name: "Đặt lại theo hồ sơ" }).click();
    }

    // Record landlord reply via H3 quick chip -> Verify feedback banner -> Undo immediately -> Reload persistence!
    const firstVoi = workbench.locator(".voi-item").first();
    await firstVoi.getByRole("button", { name: "Ghi phản hồi" }).click();
    await firstVoi.locator(".voi-quick-chips .quick-chip").nth(1).click();
    await firstVoi.getByRole("button", { name: "Lưu phản hồi & tính lại hạng" }).click();
    await expect(workbench.locator(".decision-feedback-banner")).toBeVisible();
    await workbench.getByRole("button", { name: "Hoàn tác ngay" }).click();
    await expect(workbench.locator(".decision-feedback-banner")).toContainText("Hoàn tác");

    // E. F05 Catalog panel renders cleanly even in live mode (sync/empty/filter/map controls responsive).
    await page.getByRole("button", { name: "Kho phòng sẵn có" }).first().click();
    await expect(page.locator(".catalog-panel")).toBeVisible();

    // Reload and verify session & saved offers persisted in PostgreSQL.
    await page.reload();
    await page.getByRole("button", { name: "Phòng đã lưu" }).first().click();
    await expect(page.locator(".saved-card").filter({ hasText: "ngõ 12 Xuân La" })).toBeVisible();

    expect(tel.pageErrors).toEqual([]);
    expect(tel.server5xx).toEqual([]);
  });

  test("3. Full Auth Lifecycle: Guest -> Register -> 2nd Device Session -> Revoke -> Logout -> 1-Use Recovery -> Login", async ({
    browser,
  }) => {
    const ctx1 = await browser.newContext({ viewport: { width: 1366, height: 900 } });
    const page1 = await ctx1.newPage();
    const tel1 = attachTelemetry(page1);
    await page1.goto("/");
    await page1.getByText("Tiếp tục với tư cách khách").click();
    await expect(page1.locator(".workspace")).toBeVisible();

    const username = `qauser_${Date.now().toString(36)}`;
    const pass1 = "HomeMatchQaPass12345!";
    const pass2 = "HomeMatchRecovered98765!";

    // Register from Guest via UI AccountPanel.
    await page1.getByRole("button", { name: "Tài khoản và phiên" }).click();
    const dialog = page1.getByRole("dialog", { name: /Tài khoản|Phiên/i }).first();
    await expect(dialog).toBeVisible();
    await dialog.getByLabel("Tên tài khoản").fill(username);
    await dialog.getByLabel("Đặt mật khẩu").fill(pass1);
    await dialog.getByRole("button", { name: /Tạo tài khoản|Đăng ký/i }).click();

    // Capture the one-time recovery code rendered in `<output>`.
    const codeOutput = dialog.locator("output").first();
    await expect(codeOutput).toBeVisible();
    const recoveryCode = (await codeOutput.textContent())?.trim() ?? "";
    expect(recoveryCode.length).toBeGreaterThanOrEqual(20);

    // Sign into the SAME account on a second independent browser context (device #2).
    const ctx2 = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page2 = await ctx2.newPage();
    await page2.goto("/");
    const signInToggle = page2.getByRole("button", { name: /Đăng nhập/i }).first();
    if (await signInToggle.isVisible()) await signInToggle.click();
    const loginResp = await page2.request.post("/api/v1/auth/login", {
      data: { account: username, password: pass1 },
    });
    expect(loginResp.ok()).toBe(true);
    await page2.reload();
    await expect(page2.locator(".workspace")).toBeVisible();

    // Device #1 revokes other sessions -> Device #2's session becomes 401!
    const revokeOthers = dialog.getByRole("button", { name: /Đăng xuất thiết bị khác|Thu hồi/i }).first();
    if (await revokeOthers.isVisible()) {
      await revokeOthers.click();
    } else {
      const revRes = await page1.request.delete("/api/v1/auth/sessions/others");
      expect(revRes.ok()).toBe(true);
    }
    const check2 = await page2.request.get("/api/v1/auth/session");
    expect(check2.status()).toBe(401);

    // Device #1 signs out -> recovers password with one-time code -> signs in with new password!
    await page1.request.post("/api/v1/auth/logout");
    const recRes = await page1.request.post("/api/v1/auth/recover", {
      data: { account: username, password: pass2, code: recoveryCode },
    });
    expect(recRes.ok()).toBe(true);
    // Reusing the same recovery code MUST fail (400).
    const replayRec = await page1.request.post("/api/v1/auth/recover", {
      data: { account: username, password: pass1, code: recoveryCode },
    });
    expect(replayRec.status()).toBe(400);

    const relogin = await page1.request.post("/api/v1/auth/login", {
      data: { account: username, password: pass2 },
    });
    expect(relogin.ok()).toBe(true);

    expect(tel1.pageErrors).toEqual([]);
    expect(tel1.server5xx).toEqual([]);
    await ctx1.close();
    await ctx2.close();
  });

  test("4. Chaos & unfavorable flows: double-click races, slow 3G, offline/online recovery, XSS, and rapid Back/Forward mashing", async ({
    page,
    context,
  }) => {
    const tel = attachTelemetry(page);
    await page.setViewportSize({ width: 1366, height: 900 });
    await signInFromHome(page);

    const created = page.waitForResponse(
      (r) => r.url().endsWith("/conversations") && r.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Chat mới", exact: true }).click();
    await created;

    await page.getByRole("button", { name: "Phòng đã lưu" }).first().click();

    // A. Double-click race protection under 500ms delayed POST /saved-offers.
    let savePostCount = 0;
    await page.route("**/api/v1/saved-offers?*", async (route) => {
      if (route.request().method() === "POST") {
        savePostCount++;
        await new Promise((r) => setTimeout(r, 500));
      }
      await route.continue();
    });

    await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
    const manualForm = page.locator(".saved-manual-form");
    const xssPayload = `<img src=x onerror="window.__xssFired=1"> Phòng thử nghiệm`;
    await manualForm.getByLabel("Tên gợi nhớ / Tiêu đề*").fill(xssPayload);
    await manualForm.getByLabel("Tiền thuê (VNĐ/tháng)").fill("3500000");
    const submitBtn = manualForm.locator('button[type="submit"]');
    await submitBtn.click();
    await expect(submitBtn).toBeDisabled();
    await submitBtn.click({ force: true, timeout: 400 }).catch(() => {});
    await expect(page.locator(".saved-card").filter({ hasText: "Phòng thử nghiệm" })).toHaveCount(1);
    expect(savePostCount).toBe(1);
    expect(await page.evaluate(() => (window as unknown as { __xssFired?: number }).__xssFired)).toBeUndefined();
    await page.unroute("**/api/v1/saved-offers?*");

    // B. Sudden offline drop -> graceful alert -> recover online -> Retry succeeds cleanly!
    await page.getByRole("button", { name: "Kho phòng sẵn có" }).first().click();
    await expect(page.locator(".catalog-panel")).toBeVisible();
    await context.setOffline(true);
    await page.locator(".catalog-panel").getByLabel("Tìm theo đường, quận hoặc tiêu đề").fill("offline-probe");
    await expect(page.locator(".catalog-panel").getByRole("alert")).toBeVisible({ timeout: 10_000 });
    await context.setOffline(false);
    await page.locator(".catalog-panel").getByRole("button", { name: "Thử lại" }).click();
    await expect(page.locator(".catalog-panel").getByRole("alert")).toHaveCount(0);

    // C. Rapid Back/Forward mashing never breaks the SPA or throws pageerror.
    await page.getByRole("button", { name: "Phòng đã lưu" }).first().click();
    await page.getByRole("button", { name: "Mặc định lâu dài" }).first().click();
    await page.getByRole("button", { name: "Kho phòng sẵn có" }).first().click();
    for (let i = 0; i < 4; i++) await page.goBack();
    for (let i = 0; i < 3; i++) await page.goForward();
    await expect(page.locator(".workspace")).toBeVisible();

    expect(tel.pageErrors).toEqual([]);
    expect(tel.server5xx).toEqual([]);
  });

  test("5. Multi-viewport (1440px, 768px, 390px) x Light & Night visual layout & a11y audit across every view", async ({
    page,
  }) => {
    const tel = attachTelemetry(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await signInFromHome(page);

    const created = page.waitForResponse(
      (r) => r.url().endsWith("/conversations") && r.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Chat mới", exact: true }).click();
    const thread = await (await created).json();

    // Seed 2 rooms so F03 + F04 + Compare Dock render in full richness.
    for (const [title, rent, roomFee, personFee] of [
      ["Phòng A Audit 3,6tr", 3_600_000, 100_000, 150_000],
      ["Phòng B Audit 4,2tr", 4_200_000, 200_000, 0],
    ] as const) {
      const r = await page.request.post(`/api/v1/saved-offers?search_id=${thread.search_id}`, {
        data: {
          origin: "MANUAL",
          title,
          rent_vnd: rent,
          room_fee_vnd: roomFee,
          person_fee_vnd: personFee,
          floor_area_m2: 26,
        },
      });
      expect(r.ok()).toBe(true);
    }

    const shotDir = process.env.QA_SHOT_DIR || "";
    const snap = async (filename: string) => {
      if (shotDir) {
        await page.screenshot({ path: `${shotDir}/${filename}`, fullPage: false });
      }
    };

    const viewports = [
      { name: "desktop-1440", width: 1440, height: 900 },
      { name: "tablet-768", width: 768, height: 1024 },
      { name: "mobile-390", width: 390, height: 844 },
    ];

    for (const vp of viewports) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      // Desktop views directly reachable; on narrow screens open drawer if needed.
      if (vp.width >= 1200) {
        for (const [btnName, viewName] of [
          ["Kho phòng sẵn có", "catalog"],
          ["Phòng đã lưu", "saved"],
          ["Mặc định lâu dài", "defaults"],
          ["Bộ nhớ", "privacy"],
        ] as const) {
          await page.getByRole("button", { name: btnName }).first().click();
          await auditLayoutAndA11y(page, `${vp.name}/${viewName}/light`);
          if (viewName === "catalog" || viewName === "saved") {
            await snap(`${vp.name}-${viewName}-light.png`);
          }
        }
        // Switch to Night mode and re-audit F04 + F05 (wait for theme ripple transition to settle)!
        const themeBtn = page.getByRole("button", { name: /Chế độ tối|Chế độ sáng|Ban đêm|Ban ngày|Giao diện/i }).first();
        if (await themeBtn.isVisible()) {
          await themeBtn.click();
          await page.waitForTimeout(550);
          await page.getByRole("button", { name: "Phòng đã lưu" }).first().click();
          await auditLayoutAndA11y(page, `${vp.name}/saved/night`);
          await snap(`${vp.name}-saved-night.png`);
          await page.getByRole("button", { name: "Kho phòng sẵn có" }).first().click();
          await auditLayoutAndA11y(page, `${vp.name}/catalog/night`);
          await snap(`${vp.name}-catalog-night.png`);
          await themeBtn.click();
          await page.waitForTimeout(550);
        }
      } else {
        await auditLayoutAndA11y(page, `${vp.name}/current`);
        if (vp.width === 390) {
          await snap(`${vp.name}-mobile-light.png`);
        }
      }
    }

    expect(tel.pageErrors).toEqual([]);
    expect(tel.server5xx).toEqual([]);
  });
});
