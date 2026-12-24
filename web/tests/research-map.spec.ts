import { expect, test } from "@playwright/test";

test("shows progressive map pins and links the assessed shortlist to chat", async ({ page }) => {
  const externalRequests: string[] = [];
  await page.route("**/*", async route => {
    const url = new URL(route.request().url());
    if (url.origin !== new URL(page.url()).origin && !["localhost", "127.0.0.1"].includes(url.hostname)) {
      externalRequests.push(url.hostname);
      await route.abort();
    } else await route.continue();
  });
  await page.goto("/");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  const created = page.waitForResponse(response => response.url().endsWith("/api/v1/conversations")
    && response.request().method() === "POST");
  let releaseCreation = () => {};
  const holdCreation = new Promise<void>(resolve => { releaseCreation = resolve; });
  await page.route("**/api/v1/conversations", async route => {
    if (route.request().method() !== "POST") return route.continue();
    await holdCreation;
    await route.continue();
  });
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  try {
    await expect(page.getByRole("button", { name: "Xem thử tìm nhà", exact: true })).toBeDisabled();
  } finally {
    releaseCreation();
  }
  await created;
  await page.getByRole("button", { name: "Xem thử tìm nhà", exact: true }).click();

  const map = page.getByRole("complementary", { name: "Bản đồ tìm nhà" });
  const report = page.getByRole("region", { name: "Kết quả tìm nhà mẫu" });
  await expect(map).toBeVisible();
  await expect(map.getByText("Dữ liệu mô phỏng", { exact: true })).toBeVisible();
  await expect(map.getByRole("button", { name: "Ghim Phòng khép kín Yên Hòa", exact: true })).toBeVisible();
  await expect(report.getByRole("heading", { name: "Nhà phù hợp", exact: true })).toHaveCount(0);
  const progress = report.getByRole("progressbar", { name: "Tiến độ mô phỏng tìm phòng" });
  await expect(progress).toBeVisible();
  expect(await progress.evaluate((element: HTMLProgressElement) => element.value < element.max)).toBe(true);
  const basemap = map.getByRole("group", { name: "Bản đồ Hà Nội" });
  await expect(basemap.locator("path.hanoi-road-primary")).not.toHaveCount(0);
  await expect(basemap.locator("path.hanoi-water").first()).toBeVisible();
  await expect(basemap.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
  expect(externalRequests).toEqual([]);
  await basemap.getByRole("button", { name: "Phóng to" }).click();
  await map.getByRole("button", { name: "Toàn cảnh", exact: true }).click();
  await expect(report.getByRole("heading", { name: "Nhà phù hợp", exact: true })).toBeVisible({ timeout: 12000 });
  await expect(report.getByRole("heading", { name: "Cần xác minh", exact: true })).toBeVisible();
  await expect(progress).toHaveCount(0);
  await expect(report.getByRole("article", { name: "Phòng gần công viên Nghĩa Đô" })
    .getByText("3.800.000 ₫/người/tháng", { exact: true })).toBeVisible();
  await expect(report.getByText("Nhà riêng Ngã Tư Sở", { exact: true })).toHaveCount(0);

  const card = report.getByRole("article", { name: "Phòng khép kín Yên Hòa" });
  await card.getByRole("button", { name: "Xem trên bản đồ" }).click();
  const pin = map.getByRole("button", { name: "Ghim Phòng khép kín Yên Hòa", exact: true });
  await expect(pin).toHaveAttribute("aria-pressed", "true");
  await map.getByRole("button", { name: "Ghim Studio Láng Hạ", exact: true }).click();
  const otherCard = report.getByRole("article", { name: "Studio Láng Hạ" });
  await expect(otherCard).toHaveAttribute("data-selected", "true");
  await map.getByRole("button", { name: "Xem trong chat", exact: true }).click();
  await expect(otherCard).toBeFocused();

  await page.setViewportSize({ width: 390, height: 844 });
  await otherCard.getByRole("button", { name: "Xem trên bản đồ" }).click();
  const sheet = page.getByRole("dialog", { name: "Bản đồ tìm nhà" });
  await expect(sheet).toBeVisible();
  await sheet.getByRole("button", { name: "Xem trong chat", exact: true }).click();
  await expect(sheet).toBeHidden();
  await expect(otherCard).toBeFocused();
});

test("stops the preview without claiming a finished shortlist or writing a message", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  const created = page.waitForResponse(response => response.url().endsWith("/api/v1/conversations")
    && response.request().method() === "POST");
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  const { id } = await (await created).json();
  await page.getByRole("button", { name: "Xem thử tìm nhà", exact: true }).click();
  await page.getByRole("button", { name: "Dừng mô phỏng", exact: true }).click();
  const report = page.getByRole("region", { name: "Kết quả tìm nhà mẫu" });
  await expect(report.getByText("Đã dừng mô phỏng.", { exact: true })).toBeVisible();
  await expect(report.getByRole("heading", { name: "Nhà phù hợp", exact: true })).toHaveCount(0);
  expect((await (await page.request.get("/api/v1/conversations/" + id)).json()).messages).toEqual([]);
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  await expect(report).toHaveCount(0);
});


test("live sessions never show the fixed-location sample as a search action", async ({ page }) => {
  const started: string[] = [];
  page.on("request", request => {
    if (request.method() === "POST" && /messages:stream|research\/(?:hanoi|jobs(?:\?|$))/.test(request.url())) {
      started.push(request.url());
    }
  });
  if (process.env.LIVE_HOME_AUDIT !== "1") {
    await page.route("**/api/v1/auth/{login,session}", async route => {
      const response = await route.fetch();
      if (!response.ok()) return route.fulfill({response});
      const data = await response.json();
      return route.fulfill({response, json: {...data, model_mode: "live"}});
    });
  }
  await page.goto("/");
  await page.getByLabel("Tài khoản").fill(process.env.HOMEMATCH_LOGIN_USERNAME ?? "an");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  if (process.env.LIVE_HOME_AUDIT === "1") {
    await expect(page.getByRole("button", {name: "Chat mới", exact: true})).toBeVisible();
    const session = await (await page.request.get("/api/v1/auth/session")).json();
    expect(session.model_mode).toBe("live");
  }
  await expect(page.getByRole("button", {name: "Chat mới", exact: true})).toBeVisible();
  await expect(page.getByRole("button", {name: /Xem bản đồ mẫu|Xem thử tìm nhà/})).toHaveCount(0);
  await expect(page.getByText("Dữ liệu mô phỏng", {exact: true})).toHaveCount(0);
  // A post-login session refetch may still own the response when the UI is ready.
  await page.unrouteAll({behavior: "wait"});
  expect(started).toEqual([]);
});
