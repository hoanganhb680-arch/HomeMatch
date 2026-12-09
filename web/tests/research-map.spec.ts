import { expect, test } from "@playwright/test";

test("shows progressive map pins and links the assessed shortlist to chat", async ({ page }) => {
  await page.route("https://tile.openstreetmap.org/**", route => route.abort());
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
  await expect(map.getByText("Nền bản đồ chưa tải được.", { exact: true })).toBeVisible();
  await expect(report.getByRole("heading", { name: "Nhà phù hợp", exact: true })).toBeVisible({ timeout: 12000 });
  await expect(report.getByRole("heading", { name: "Cần xác minh", exact: true })).toBeVisible();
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
  await page.route("https://tile.openstreetmap.org/**", route => route.abort());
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
