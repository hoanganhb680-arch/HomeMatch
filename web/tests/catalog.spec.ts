import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { signInFromHome } from "./sign-in";

test("F05 Split-Screen Catalog: sync, dynamic facets, live F01 matching, 1-click save to F03/F04, and mobile zero-overflow", async ({
  page,
}) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await page.setViewportSize({ width: 1366, height: 900 });
  await signInFromHome(page);

  // Create a chat search and configure a strict 4.0M total-cost budget cap.
  const created = page.waitForResponse(
    (r) => r.url().endsWith("/conversations") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  const thread = await (await created).json();
  const searchId: string = thread.search_id;

  const patch = await page.request.patch(`/api/v1/preferences?search_id=${searchId}`, {
    data: {
      operation_id: randomUUID(),
      scope: "CURRENT_SEARCH",
      expected_versions: { current_search: 0, persistent: 0 },
      operations: [
        { op: "SET", field: "occupant_count", value: 1, strength: "HARD" },
        { op: "SET", field: "budget.max", value: 4_000_000, strength: "HARD" },
        { op: "SET", field: "budget.cost_scope", value: "TOTAL_COST", strength: "HARD" },
      ],
    },
  });
  expect(patch.ok()).toBe(true);

  // Open F05 Catalog from sidebar.
  await page.getByRole("button", { name: "Kho phòng sẵn có" }).first().click();
  const panel = page.locator(".catalog-panel");
  await expect(panel).toBeVisible();

  // Trigger catalog refresh (fixture corpus) and verify fixture rooms appear (prior F02 jobs may also harvest rooms).
  await panel.getByRole("button", { name: /Cập nhật nguồn/ }).first().click();
  const xuanLaCard = panel.locator(".catalog-card", { hasText: "ngõ 12 Xuân La" });
  const chuaLangCard = panel.locator(".catalog-card", { hasText: "Chùa Láng" });
  const hcmCard = panel.locator(".catalog-card", { hasText: "Điện Biên Phủ" });
  await expect(xuanLaCard).toBeVisible();
  await expect(chuaLangCard).toBeVisible();
  await expect(hcmCard).toBeVisible();
  await expect(panel.locator(".catalog-map-pane")).toBeVisible();
  const initialCount = await panel.locator(".catalog-card").count();
  expect(initialCount).toBeGreaterThanOrEqual(5);

  // Live F01 matching reflects the 4.0M cap directly on catalog cards (3.6M + 100k + 150k = 3.85M -> +150k headroom).
  await expect(xuanLaCard).toContainText("Dư trần +150.000 ₫");
  await expect(chuaLangCard).toContainText("Không đạt");

  // Dynamic region & property-type filters work cleanly.
  await panel.getByLabel("Lọc theo tỉnh thành").selectOption("Hà Nội");
  await expect(xuanLaCard).toBeVisible();
  await expect(hcmCard).toBeHidden();
  await panel.locator(".catalog-chips-row").getByRole("button", { name: "Studio" }).click();
  await expect(xuanLaCard).toBeVisible();
  await expect(chuaLangCard).toBeHidden();
  await panel.getByRole("button", { name: "Xóa bộ lọc" }).click();
  await expect(panel.locator(".catalog-card")).toHaveCount(initialCount);

  // 1-click save two rooms into F03 SavedOffers and jump straight to F04 Decision Workbench.
  await xuanLaCard.getByRole("button", { name: "＋ Lưu để so sánh" }).click();
  await expect(xuanLaCard.getByRole("button", { name: /Đã lưu ✓/ })).toBeVisible();

  const haDongCard = panel.locator(".catalog-card", { hasText: "Nguyễn Trãi" });
  await haDongCard.getByRole("button", { name: "＋ Lưu để so sánh" }).click();
  await expect(haDongCard.getByRole("button", { name: /Đã lưu ✓/ })).toBeVisible();

  // Verify 390px mobile responsive tabs & zero horizontal overflow on Catalog.
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(panel.locator(".catalog-mobile-tabs")).toBeVisible();
  await panel.getByRole("tab", { name: /Bản đồ/ }).click();
  await expect(panel.locator(".catalog-map-pane")).toBeVisible();
  await panel.getByRole("tab", { name: /Danh sách/ }).click();
  const catalogOverflowPx = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(catalogOverflowPx).toBeLessThanOrEqual(2);

  // Switch back to desktop and jump straight from Catalog into F03/F04 Decision Workbench.
  await page.setViewportSize({ width: 1366, height: 900 });
  await expect(panel.locator(".journey-listing-pin .pin-amount").first()).toBeVisible();
  await xuanLaCard.getByRole("button", { name: /Đã lưu ✓/ }).click();
  await expect(page.getByRole("heading", { name: /Kho phòng đã lưu \(2\)/ })).toBeVisible();
  await expect(page.locator(".decision-workbench .cost-stack-card")).toHaveCount(2);
  await expect(page.locator(".decision-workbench")).toContainText("An toàn nhất (Minimax Regret)");
  expect(pageErrors).toEqual([]);
});

test("F05 Catalog adversarial fault injection: 503 outage shows Retry and zero pageerrors", async ({
  page,
}) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await page.setViewportSize({ width: 1280, height: 800 });

  let failCatalog = true;
  await page.route("**/api/v1/catalog/listings*", (route) => {
    if (failCatalog) {
      return route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ status: "SERVICE_UNAVAILABLE", detail: "Kho phòng đang bảo trì." }),
      });
    }
    return route.continue();
  });

  await signInFromHome(page);
  await page.getByRole("button", { name: "Kho phòng sẵn có" }).first().click();
  const panel = page.locator(".catalog-panel");
  await expect(panel.getByRole("alert")).toContainText("Kho phòng đang bảo trì.");
  const retryBtn = panel.getByRole("button", { name: "Thử lại" });
  await expect(retryBtn).toBeVisible();

  failCatalog = false;
  await retryBtn.click();
  await expect(panel.getByRole("alert")).toHaveCount(0);
  expect(pageErrors).toEqual([]);
});
