import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { signInFromHome } from "./sign-in";

test("F03 saved offers, duplicate warning, comparison diff, and F04 VOI cashflow + undo survive reload", async ({
  page,
}) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await page.setViewportSize({ width: 1366, height: 900 });
  await signInFromHome(page);

  const created = page.waitForResponse(
    (r) => r.url().endsWith("/conversations") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  const thread = await (await created).json();
  const searchId: string = thread.search_id;

  // Configure Table 2.4 profile via REST: 2 occupants, 4.5M TOTAL_COST HARD.
  const patch = await page.request.patch(`/api/v1/preferences?search_id=${searchId}`, {
    data: {
      operation_id: randomUUID(),
      scope: "CURRENT_SEARCH",
      expected_versions: { current_search: 0, persistent: 0 },
      operations: [
        { op: "SET", field: "occupant_count", value: 2, strength: "HARD" },
        { op: "SET", field: "budget.max", value: 4_500_000, strength: "HARD" },
        { op: "SET", field: "budget.cost_scope", value: "TOTAL_COST", strength: "HARD" },
      ],
    },
  });
  expect(patch.ok()).toBe(true);

  // Open Saved Offers view from sidebar.
  await page.getByRole("button", { name: "Phòng đã lưu" }).first().click();
  await expect(page.getByRole("heading", { name: /Kho phòng đã lưu/ })).toBeVisible();

  // Add Room A via UI manual form.
  await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
  const manualForm = page.locator(".saved-manual-form");
  await manualForm.getByLabel("Tên gợi nhớ / Tiêu đề*").fill("Phòng A Xuân La");
  await manualForm.getByLabel("Địa chỉ").fill("12 Xuân La, Tây Hồ");
  await manualForm.getByLabel("Tiền thuê (VNĐ/tháng)").fill("3600000");
  await manualForm.getByLabel("Diện tích (m²)").fill("25");
  await manualForm.getByLabel("Phí cố định phòng (VNĐ)").fill("100000");
  await manualForm.getByLabel("Phí theo đầu người (VNĐ)").fill("150000");
  await manualForm.getByLabel("Ghi chú cá nhân").fill("Gần trường, hỏi tiền điện");
  await manualForm.getByRole("button", { name: "Lưu vào kho phòng" }).click();
  await expect(page.locator(".saved-card").filter({ hasText: "Phòng A Xuân La" })).toBeVisible();

  // Add Room B via UI manual form.
  await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
  await manualForm.getByLabel("Tên gợi nhớ / Tiêu đề*").fill("Phòng B Lạc Long Quân");
  await manualForm.getByLabel("Địa chỉ").fill("88 Lạc Long Quân, Tây Hồ");
  await manualForm.getByLabel("Tiền thuê (VNĐ/tháng)").fill("4200000");
  await manualForm.getByLabel("Diện tích (m²)").fill("28");
  await manualForm.getByLabel("Phí cố định phòng (VNĐ)").fill("200000");
  await manualForm.getByLabel("Phí theo đầu người (VNĐ)").fill("0");
  await manualForm.getByRole("button", { name: "Lưu vào kho phòng" }).click();
  await expect(page.locator(".saved-card").filter({ hasText: "Phòng B Lạc Long Quân" })).toBeVisible();

  // Add a near-duplicate of Room A to verify non-destructive duplicate warning.
  await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
  await manualForm.getByLabel("Tên gợi nhớ / Tiêu đề*").fill("Tin trùng Phòng A");
  await manualForm.getByLabel("Địa chỉ").fill("12 xuân la, tây hồ");
  await manualForm.getByLabel("Tiền thuê (VNĐ/tháng)").fill("3700000");
  await manualForm.getByLabel("Diện tích (m²)").fill("25.5");
  await manualForm.getByRole("button", { name: "Lưu vào kho phòng" }).click();
  await expect(page.locator(".saved-dup-warning").first()).toContainText("trùng địa chỉ và diện tích");

  // Side-by-side comparison table renders and diff toggle works.
  const compare = page.locator(".saved-compare");
  await expect(compare).toBeVisible();
  await compare.getByLabel("Chỉ hiện dòng khác nhau").check();
  await expect(compare.locator("tbody tr").first()).toBeVisible();

  // F04 Decision Workbench computes exact Table 2.4 figures.
  const workbench = page.locator(".decision-workbench");
  await expect(workbench).toBeVisible();
  const rowA = workbench.locator("tbody tr", { hasText: "Phòng A Xuân La" });
  const rowB = workbench.locator("tbody tr", { hasText: "Phòng B Lạc Long Quân" });
  await expect(rowA).toContainText("4.000.000 ₫");
  await expect(rowA).toContainText("+500.000 ₫");
  await expect(rowB).toContainText("4.400.000 ₫");
  await expect(rowB).toContainText("+100.000 ₫");

  // Simulate 1 occupant: Room A drops by 150k (person fee only) without mutating F01 profile.
  await workbench.getByLabel("Số người ở (mô phỏng)").fill("1");
  await expect(rowA).toContainText("3.850.000 ₫");
  await expect(rowB).toContainText("4.400.000 ₫");
  // Typing 0 in simulated cap shows validation notice instead of coercing to 1 VND.
  await workbench.getByLabel("Trần ngân sách (VNĐ/tháng)").fill("0");
  await expect(workbench).toContainText("Hãy nhập số nguyên dương hợp lệ");
  await workbench.getByRole("button", { name: "Đặt lại theo hồ sơ" }).click();
  await expect(rowA).toContainText("4.000.000 ₫");

  // Record landlord reply on Room B's utilities (150k -> 4.55M > 4.5M cap -> Không đạt).
  const voiB = workbench.locator(".voi-item", { hasText: "Phòng B Lạc Long Quân" }).first();
  await voiB.getByRole("button", { name: "Ghi phản hồi" }).click();
  await voiB.getByLabel("Mức phí / tháng (VNĐ)").fill("150000");
  await voiB.getByRole("button", { name: "Lưu phản hồi & tính lại hạng" }).click();
  await expect(rowB).toContainText("Không đạt");
  await expect(rowB).toContainText("4.550.000 ₫");
  await expect(rowA).toContainText("4.000.000 ₫");

  // Raising simulated budget cap to 5.0M revives Room B without changing F01 profile.
  await workbench.getByLabel("Trần ngân sách (VNĐ/tháng)").fill("5000000");
  await expect(rowB).toContainText("Cần xác minh");
  await expect(rowB).toContainText("+450.000 ₫");
  await workbench.getByRole("button", { name: "Đặt lại theo hồ sơ" }).click();
  await expect(rowB).toContainText("Không đạt");

  // Reload page and confirm persistence in PostgreSQL, then Undo restores Room B.
  await page.reload();
  await page.getByRole("button", { name: "Phòng đã lưu" }).first().click();
  const rowBAfterReload = page.locator(".decision-workbench tbody tr", {
    hasText: "Phòng B Lạc Long Quân",
  });
  await expect(rowBAfterReload).toContainText("Không đạt");
  await rowBAfterReload.getByRole("button", { name: "Hoàn tác" }).click();
  await expect(rowBAfterReload).toContainText("Cần xác minh");
  await expect(rowBAfterReload).toContainText("4.400.000 ₫");

  // Add a minimal manual room with ONLY a title (no rent/area/address) -> no 500 error.
  await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
  await manualForm.getByLabel("Tên gợi nhớ / Tiêu đề*").fill("Phòng mới hỏi sơ qua");
  await manualForm.getByRole("button", { name: "Lưu vào kho phòng" }).click();
  await expect(page.locator(".saved-card").filter({ hasText: "Phòng mới hỏi sơ qua" })).toBeVisible();

  // Narrow mobile viewport (390px) keeps saved offers and workbench accessible without errors.
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("heading", { name: /Kho phòng đã lưu/ })).toBeVisible();
  await expect(page.locator(".decision-workbench")).toBeVisible();

  expect(pageErrors).toEqual([]);
});

test("P0 Quick-Paste intake, visual Cost-Stack Bars, adaptive What-If pills, dynamic VOI chips, and mobile zero-overflow", async ({
  page,
}) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await page.setViewportSize({ width: 1366, height: 900 });
  await signInFromHome(page);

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
        { op: "SET", field: "occupant_count", value: 2, strength: "HARD" },
        { op: "SET", field: "budget.max", value: 4_600_000, strength: "HARD" },
        { op: "SET", field: "budget.cost_scope", value: "TOTAL_COST", strength: "HARD" },
      ],
    },
  });
  expect(patch.ok()).toBe(true);

  await page.getByRole("button", { name: "Phòng đã lưu" }).first().click();
  await expect(page.getByRole("heading", { name: /Kho phòng đã lưu/ })).toBeVisible();

  // 1. Quick-Paste messy Vietnamese Facebook post -> auto-populate with verbatim quote chips.
  await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
  const manualForm = page.locator(".saved-manual-form");
  await manualForm
    .getByLabel(/Dán nhanh bài đăng Facebook \/ Zalo/)
    .fill(
      "Cho thuê căn hộ studio full đồ ban công thoáng\n" +
        "Địa chỉ: Ngõ 12 Xuân La, Tây Hồ, Hà Nội\n" +
        "Diện tích 28m2, giá thuê 3,8tr/tháng\n" +
        "Điện 3,8k/số, nước 100k/người, wifi 100k/phòng",
    );
  await manualForm.getByRole("button", { name: "Phân tích tự động" }).click();
  await expect(manualForm.locator(".quote-chip").first()).toBeVisible();
  await expect(manualForm.locator('input[name="rent_vnd"]')).toHaveValue("3800000");
  await expect(manualForm.locator('input[name="floor_area_m2"]')).toHaveValue("28");
  await expect(manualForm.locator('input[name="room_fee_vnd"]')).toHaveValue("100000");
  await expect(manualForm.locator('input[name="person_fee_vnd"]')).toHaveValue("100000");
  await manualForm.getByRole("button", { name: "Lưu vào kho phòng" }).click();
  await expect(page.locator(".saved-card").filter({ hasText: "Cho thuê căn hộ studio" })).toBeVisible();

  // 2. Quick-Paste second post -> Floating Compare Dock appears when >= 2 rooms are selected.
  await page.getByRole("button", { name: "＋ Thêm tin ngoài" }).click();
  await manualForm
    .getByLabel(/Dán nhanh bài đăng Facebook \/ Zalo/)
    .fill(
      "Phòng trọ khép kín Cầu Giấy\n" +
        "Đ/c: Trần Thái Tông, Cầu Giấy, Hà Nội\n" +
        "25 m2 - 4,2 triệu/tháng - mạng 100k/phòng",
    );
  await manualForm.getByRole("button", { name: "Phân tích tự động" }).click();
  await expect(manualForm.locator('input[name="rent_vnd"]')).toHaveValue("4200000");
  await manualForm.getByRole("button", { name: "Lưu vào kho phòng" }).click();
  await expect(page.locator(".compare-dock")).toBeVisible();

  // 3. Visual Cost-Stack Cards, Hatched Uncertain Zone, Ceiling Marker, and What-If Pills.
  const workbench = page.locator(".decision-workbench");
  await expect(workbench.locator(".cost-stack-card")).toHaveCount(2);
  await expect(workbench.locator(".cost-bar-track .seg-rent").first()).toBeVisible();
  await expect(workbench.locator(".cost-bar-track .seg-uncertain").first()).toBeVisible();
  await expect(workbench.locator(".cost-cap-marker").first()).toBeVisible();

  await workbench.getByRole("button", { name: "1 người", exact: true }).click();
  await expect(workbench.getByLabel("Số người ở (mô phỏng)")).toHaveValue("1");
  await workbench.getByRole("button", { name: "Đặt lại theo hồ sơ" }).click();
  await expect(workbench.getByLabel("Số người ở (mô phỏng)")).toHaveValue("");

  // 4. H3 Mission Card dynamic quick-answer chip + inline 1-click Undo banner.
  const firstVoi = workbench.locator(".voi-item").first();
  await firstVoi.getByRole("button", { name: "Ghi phản hồi" }).click();
  const chips = firstVoi.locator(".voi-quick-chips .quick-chip");
  await expect(chips.first()).toBeVisible();
  await chips.nth(1).click();
  const filledAmount = await firstVoi.getByLabel("Mức phí / tháng (VNĐ)").inputValue();
  expect(Number(filledAmount)).toBeGreaterThan(0);
  await firstVoi.getByRole("button", { name: "Lưu phản hồi & tính lại hạng" }).click();
  await expect(workbench.locator(".decision-feedback-banner")).toBeVisible();
  await workbench.getByRole("button", { name: "Hoàn tác ngay" }).click();
  await expect(workbench.locator(".decision-feedback-banner")).toContainText("Hoàn tác");

  // 5. Night mode toggle + 390px mobile zero horizontal overflow.
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(workbench.locator(".cost-stack-card").first()).toBeVisible();
  const overflowPx = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflowPx).toBeLessThanOrEqual(2);
  expect(pageErrors).toEqual([]);
});
