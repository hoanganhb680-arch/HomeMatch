import { expect, test } from "@playwright/test";
import { signInFromHome } from "./sign-in";

test("Browse-First Kiểu 4 + Miu Nhà mascot + WCAG login pause + Reduced Transparency + Isochrone + HITL", async ({
  page,
}) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");

  // 1. Dynamic Login: WCAG 2.2.2 Pause button + Miu Nhà mascot + prominent Guest entry.
  const pauseBtn = page.locator(".welcome-pause");
  await expect(pauseBtn).toBeVisible();
  await expect(page.locator(".welcome-scene .mascot-miu")).toBeVisible();
  const initialPaused = await pauseBtn.getAttribute("aria-pressed");
  await pauseBtn.click();
  await expect(pauseBtn).toHaveAttribute("aria-pressed", initialPaused === "true" ? "false" : "true");

  // 2. Guest entry lands DIRECTLY on Browse-First Catalog (F05), NOT empty chat!
  await page.getByRole("button", { name: "Tiếp tục với tư cách khách" }).click();
  const catalog = page.locator(".catalog-panel");
  await expect(catalog).toBeVisible();
  await expect(page.locator(".topbar-pillars .pillar-ai")).toBeVisible();
  await expect(catalog.locator(".miu-concierge-strip .mascot-miu")).toBeVisible();
  await expect(catalog.locator(".miu-floating-fab")).toBeVisible();

  // 3. Reduced Transparency toggle updates attribute & persists across reload.
  const transparencyBtn = page.getByRole("button", { name: "Giảm độ trong suốt", exact: true });
  await expect(transparencyBtn).toHaveAttribute("aria-pressed", "false");
  await transparencyBtn.click();
  await expect(transparencyBtn).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".workspace")).toHaveAttribute("data-reduced-transparency", "true");
  await page.reload();
  await expect(page.locator(".workspace")).toHaveAttribute("data-reduced-transparency", "true");
  await transparencyBtn.click();
  await expect(transparencyBtn).toHaveAttribute("aria-pressed", "false");

  // 4. Sync catalog, verify Grid <-> Split toggle, and Valhalla Isochrone overlay (mocked + 503 fallback).
  await catalog.getByRole("button", { name: /Cập nhật nguồn/ }).first().click();
  const firstCard = catalog.locator(".catalog-card").first();
  await expect(firstCard).toBeVisible();

  await catalog.getByRole("button", { name: "Lưới rộng", exact: true }).click();
  await expect(catalog.locator(".catalog-split.view-grid")).toBeVisible();
  await expect(catalog.locator(".catalog-map-pane")).toHaveCount(0);

  await catalog.getByRole("button", { name: "Danh sách + Bản đồ", exact: true }).click();
  await expect(catalog.locator(".catalog-map-pane")).toBeVisible();

  let isoCalls = 0;
  let failIso = false;
  await page.route("**/api/v1/research/map/isochrone", async (route) => {
    isoCalls += 1;
    if (failIso) {
      await route.fulfill({ status: 503, json: { detail: "Valhalla busy" } });
      return;
    }
    const ring = [[105.78, 21.03], [105.82, 21.03], [105.82, 21.06], [105.78, 21.03]];
    await route.fulfill({
      status: 200,
      json: {
        mode: "MOTORBIKE",
        origin: { lat: 21.04, lon: 105.80 },
        contours_minutes: [10],
        features: [
          { type: "Feature", properties: { contour: 10 }, geometry: { type: "Polygon", coordinates: [ring] } },
        ],
      },
    });
  });

  const iso10 = catalog.locator(".isochrone-toolbar").getByRole("button", { name: "10p", exact: true });
  await expect(iso10).toBeVisible();
  await iso10.click();
  await expect(iso10).toHaveAttribute("aria-pressed", "true");
  await expect.poll(() => isoCalls).toBeGreaterThanOrEqual(1);

  failIso = true;
  await catalog.locator(".isochrone-toolbar").getByRole("button", { name: "15p", exact: true }).click();
  await expect(catalog.locator(".catalog-map-pane")).toContainText("Chưa dựng được vùng Valhalla lúc này.");
  await expect(firstCard).toBeVisible();

  // 5. Saving a listing directly from Catalog WITHOUT creating a chat first auto-creates a search!
  await firstCard.getByRole("button", { name: "＋ Lưu để so sánh" }).click();
  await expect(firstCard.getByRole("button", { name: /Đã lưu ✓/ })).toBeVisible();

  // 6. Clicking "✦ Hỏi Miu AI" attaches the room on a safe reference pill (NO raw title stuffed into prompt!).
  const secondCard = catalog.locator(".catalog-card").nth(1);
  const secondTitle = ((await secondCard.locator("h3").textContent()) ?? "").replace(/\s*↗\s*$/, "").trim();
  await secondCard.getByRole("button", { name: /Hỏi Miu AI/ }).click();
  const composer = page.getByRole("textbox", { name: "Nhu cầu thuê nhà" });
  await expect(composer).toBeVisible();
  await expect(composer).toHaveValue(/Nhờ Miu AI phân tích rủi ro phí ẩn/);
  if (secondTitle) {
    await expect(composer).not.toHaveValue(new RegExp(secondTitle.slice(0, 12).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  }
  const attachedPill = page.locator(".attached-listing-pill");
  await expect(attachedPill).toBeVisible();
  await expect(attachedPill).toContainText(secondTitle);

  // 7. Open F03/F04 Saved Offers: verify Start-Anywhere bar, HITL preview & Mascot retracted in F04!
  await page.locator(".topbar-pillars").getByRole("button", { name: /Đã lưu & F04/ }).click();
  await expect(page.locator(".start-anywhere-bar")).toBeVisible();
  const workbench = page.locator(".decision-workbench");
  await expect(workbench).toBeVisible();
  await expect(workbench.locator(".mascot-miu")).toHaveCount(0);

  const hitlToggle = workbench.getByRole("button", { name: "Duyệt & sửa tin" }).first();
  if (await hitlToggle.isVisible()) {
    await hitlToggle.click();
    await expect(workbench.locator(".hitl-preview-card")).toBeVisible();
    await expect(workbench.locator(".hitl-safety-note")).toContainText("Không chuyển khoản cọc trước khi xem phòng thực tế");
  }

  // 8. Check 390px mobile zero horizontal overflow on Browse-First Catalog.
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Cuộc trò chuyện", exact: true }).click();
  await page.getByRole("button", { name: "Kho phòng sẵn có" }).click();
  await expect(catalog).toBeVisible();
  const overflowPx = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflowPx).toBeLessThanOrEqual(2);

  expect(pageErrors).toEqual([]);
});

test("Signed-in user also lands on Browse-First Catalog and switches cleanly to Miu AI", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 860 });
  await signInFromHome(page);
  await expect(page.locator(".catalog-panel")).toBeVisible();
  await page.locator(".miu-concierge-strip").getByRole("button", { name: /Sang Chatbot tư vấn/ }).click();
  await expect(page.getByRole("textbox", { name: "Nhu cầu thuê nhà" })).toBeVisible();
});
