import { expect, test } from "@playwright/test";

for (const strength of ["HARD", "SOFT"] as const) test(`retry uses the fresh profile and respects a ${strength} ceiling`, async ({ page }) => {
  const expectedCeiling = strength === "HARD" ? 2_750_000 : null;
  await page.goto("/");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  const created = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  const { search_id } = await (await created).json();
  let first = true;
  await page.route("**/research/hanoi?*", async route => {
    const versions = route.request().postDataJSON().expected_versions;
    if (first) {
      expect(route.request().postDataJSON().area).toBe("");
      first = false;
      const edit = await page.request.patch("/api/v1/preferences?search_id=" + search_id, { data: {
        operation_id: crypto.randomUUID(), scope: "CURRENT_SEARCH", expected_versions: versions,
        operations: [{ op: "SET", field: "budget.max", value: 2_750_000, strength },
          { op: "SET", field: "location.area", value: "Tây Hồ" },
          { op: "SET", field: "floor_area.min", value: 21, strength: "HARD" }],
      } });
      expect(edit.ok()).toBeTruthy();
      await route.fulfill({ status: 409, json: {status: "VERSION_CONFLICT"} });
    } else {
      expect(versions.current_search).toBe(1);
      expect(route.request().postDataJSON().area).toBe("Tây Hồ");
      expect(route.request().postDataJSON().max_rent_vnd).toBe(expectedCeiling);
      const leads = [24, null].map((size, i) => ({
        url: "https://example.org/room/" + i, title: "Phòng thử " + i, source: "test",
        detail_price_quote: "2 triệu/tháng", floor_area_m2: size,
        criteria_gaps: size == null ? [
          {field: "floor_area.min", label: "Diện tích tối thiểu", value: 21, strength: "HARD", status: "UNKNOWN"},
          {field: "living_rules.pets", label: "Thú cưng", value: ["CAT"], strength: "SOFT", status: "UNKNOWN"},
        ] : [],
      }));
      await route.fulfill({ json: {versions, sources: [{name: "test", status: "OK", read: 2}], leads, uncertain: [], unverified_conditions: ["Có ban công hoặc sân chung"], min_floor_area_m2: 21, max_rent_vnd: expectedCeiling} });
    }
  });
  await page.getByRole("button", { name: "Đối chiếu tin thuê", exact: true }).click();
  const search = page.getByRole("button", { name: "Tìm tin thật" });
  await search.click();
  await expect(page.getByRole("complementary", { name: "Đối chiếu tin thuê" }).getByRole("alert")).toContainText("Hồ sơ đã thay đổi");
  await search.click();
  await expect(page.getByText(expectedCeiling ? /Trần áp dụng 2\.750\.000/ : /Chưa đặt trần tiền thuê\./)).toBeVisible();
  await expect(page.getByText("Diện tích theo tin: 24 m².")).toBeVisible();
  const missing = page.getByRole("link", {name: "Phòng thử 1"}).locator("..");
  await expect(missing).toContainText("Diện tích tối thiểu · 21 m² (bắt buộc) — chưa xác minh");
  await expect(missing).toContainText("Thú cưng · Mèo (ưu tiên) — chưa xác minh");
  await expect(missing).toContainText("Có ban công hoặc sân chung — chưa xác minh");
  await expect(page.getByRole("link", {name: "Phòng thử 0"}).locator("..")).not.toContainText("Diện tích tối thiểu");
});

test("reads attributed Hanoi leads for a chosen area and maps the renter's own destination", async ({ page }) => {
  test.skip(process.env.LIVE_RENTAL_SOURCES !== "1", "Accesses external rental publishers");
  await page.goto("/");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  await page.getByRole("button", { name: "Đối chiếu tin thuê", exact: true }).click();
  const panel = page.getByRole("complementary", { name: "Đối chiếu tin thuê" });
  await panel.getByLabel("Khu vực muốn thuê").fill("Cầu Giấy");
  await panel.getByLabel("Trần tiền thuê cả phòng").fill("4000000");
  const response = page.waitForResponse(r => r.url().includes("/research/hanoi"));
  await panel.getByRole("button", { name: "Tìm tin thật" }).click();
  const body = await (await response).json();
  expect(body.area).toBe("Cầu Giấy");
  expect(body.sources.some((s: { status: string }) => s.status === "OK")).toBe(true);
  expect(body.leads.length).toBeLessThanOrEqual(5);
  for (const lead of body.leads) {
    expect(lead.rent_vnd).toBeLessThanOrEqual(body.max_rent_vnd);
    await expect(panel.getByRole("link", { name: lead.title, exact: true })).toHaveAttribute("href", lead.url);
    expect(lead.evidence).toBe("MONTHLY_MENTION");
    expect(lead.detail_price_quote).toBeTruthy();
    const item = panel.getByRole("listitem").filter({ has: page.getByRole("link", { name: lead.title, exact: true }) });
    await expect(item.locator("q")).toHaveText(lead.detail_price_quote);
    if (lead.posted_on) await expect(item.locator("time")).toHaveAttribute("datetime", lead.posted_on);
    if (lead.street_address) {
      await panel.getByLabel("Điểm đến để xem đường").fill("Công viên Cầu Giấy");
      const route = new URL((await item.getByRole("link", { name: "Xem đường đi" }).getAttribute("href"))!);
      expect(route.searchParams.get("origin")).toContain(lead.street_address);
      expect(route.searchParams.get("destination")).toContain("Công viên Cầu Giấy");
    }
  }
  await expect(panel.getByText(/Trần áp dụng/)).toBeVisible();
  await panel.getByLabel("Khu vực muốn thuê").fill("");
  const all = page.waitForResponse(r => r.url().includes("/research/hanoi"));
  await panel.getByRole("button", { name: "Tìm tin thật" }).click();
  const city = await (await all).json();
  expect(city.area).toBe("");
  expect(city.portal_pages).toContain("https://trohanoi.com/ha-noi");
  await panel.getByText(/Trang danh sách đã đọc/).click();
  await expect(panel.getByRole("link", { name: "/ha-noi", exact: true })).toBeVisible();
});

test("compares a pasted Hanoi listing in the current chat and keeps a starting price uncertain", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  const created = page.waitForResponse(response => response.url().endsWith("/api/v1/conversations")
    && response.request().method() === "POST");
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  const { search_id } = await (await created).json();
  const preference = "/api/v1/preferences?search_id=" + search_id;
  const { versions } = await (await page.request.get(preference)).json();
  const edited = await page.request.patch(preference, { data: {
    scope: "CURRENT_SEARCH", expected_versions: versions, operation_id: crypto.randomUUID(),
    operations: [
      { op: "SET", field: "budget.max", value: 4_350_000, strength: "HARD" },
      { op: "SET", field: "budget.cost_scope", value: "RENT_ONLY" },
    ],
  } });
  expect(edited.ok()).toBeTruthy();
  await page.reload();
  await page.getByRole("button", { name: "Đối chiếu tin thuê", exact: true }).click({ timeout: 5000 });
  const panel = page.getByRole("complementary", { name: "Đối chiếu tin thuê", exact: true });
  await expect(page.getByRole("textbox", { name: "Nhu cầu thuê nhà" })).toBeVisible();
  await panel.getByLabel("Nội dung tin đăng").fill("Phòng gần Cầu Giấy. Giá thuê từ 3.900.000 đồng/tháng cho cả căn.");
  await panel.getByLabel("Dạng giá").selectOption("FROM");
  await panel.getByLabel("Giá thấp nhất (VNĐ)").fill("3900000");
  await panel.getByLabel("Kỳ tính giá").selectOption("MONTH");
  await panel.getByLabel("Giá tính cho").selectOption("WHOLE_UNIT");
  await panel.getByLabel("Khoản chi phí").selectOption("RENT_ONLY");
  await panel.getByLabel("Trích giá từ tin").fill("từ 3.900.000 đồng/tháng cho cả căn");
  await panel.getByRole("button", { name: "Đối chiếu", exact: true }).click();
  await expect(panel.getByRole("heading", { name: "Cần xác minh", exact: true })).toBeVisible();
  await expect(panel.getByText("Tin chỉ nêu giá từ, chưa biết mức giá cao nhất.")).toBeVisible();
  expect((await (await page.request.get(preference)).json()).versions.current_search).toBe(1);

  await panel.getByLabel("Nội dung tin đăng").fill("Giá thuê 8.750.000 đồng/tháng cho cả phòng.");
  await panel.getByLabel("Dạng giá").selectOption("EXACT");
  await panel.getByLabel("Giá (VNĐ)").fill("3900000");
  await panel.getByLabel("Trích giá từ tin").fill("8.750.000 đồng/tháng");
  await panel.getByRole("button", { name: "Đối chiếu", exact: true }).click();
  await expect(panel.getByRole("heading", { name: "Cần xác minh", exact: true })).toBeVisible();
  await expect(panel.getByText("Mức giá đã nhập chưa được chứng minh bằng số tiền trong tin.").first()).toBeVisible();
  await expect(panel.getByRole("link", { name: "Tìm bài đăng trên Facebook" })).toHaveAttribute("href", /facebook\.com\/search\/posts/);

  await panel.getByLabel("Nội dung tin đăng").fill("Giá thuê 3.900.000 đồng/tháng. Ngày hết hạn: 02/12/2026.");
  await panel.getByLabel("Dạng giá").selectOption("EXACT");
  await panel.getByLabel("Giá (VNĐ)").fill("3900000");
  await panel.getByLabel("Trích giá từ tin").fill("3.900.000 đồng/tháng");
  await panel.getByLabel("Tình trạng theo tin").selectOption("EXPIRED");
  await panel.getByLabel("Trích tình trạng từ tin").fill("Ngày hết hạn: 02/12/2026.");
  await panel.getByRole("button", { name: "Đối chiếu", exact: true }).click();
  await expect(panel.getByRole("heading", { name: "Tin đã hết hạn hoặc đã cho thuê" })).toBeVisible();
  await expect(panel.getByText("Ngày hết hạn: 02/12/2026.", { exact: true })).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  const sheet = page.getByRole("dialog", { name: "Đối chiếu tin thuê", exact: true });
  await expect(sheet).toBeVisible();
  expect(await sheet.evaluate(element => element.scrollWidth - element.clientWidth)).toBe(0);
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
});


test("distinguishes unavailable sources, partial coverage and no matching ads", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  await page.getByRole("button", { name: "Đối chiếu tin thuê", exact: true }).click();
  const panel = page.getByRole("complementary", { name: "Đối chiếu tin thuê" });
  const search = panel.getByRole("button", { name: "Tìm tin thật" });
  let attempt = 0;
  await page.route("**/research/hanoi?*", async route => {
    attempt++;
    const {expected_versions} = route.request().postDataJSON();
    await route.fulfill({json: {
      versions: expected_versions, sources: ["Một", "Hai"].map((name, index) => ({
        name, status: attempt > index + 1 ? "OK" : "UNAVAILABLE", read: attempt > index + 1 ? 0 : null,
      })),
      leads: [],
      uncertain: attempt === 3 ? [{
        url: "https://example.org/unknown-price", title: "Phòng chỉ có giá trên thẻ", source: "Một",
        price_quote: "3 triệu/tháng", evidence: "CARD_ONLY", criteria_gaps: [],
      }] : [],
      area: "Long Biên",
    }});
  });
  const area = panel.getByLabel("Khu vực muốn thuê");
  await area.fill("Long Biên");
  await search.click();
  await expect(panel.getByRole("alert")).toContainText("Các nguồn tin chưa phản hồi");
  await expect(panel.getByText("Chưa thu được tin", {exact: false})).toHaveCount(0);
  await expect(area).toHaveValue("Long Biên");
  await search.click();
  await expect(panel.getByText("Đã đọc được 1/2 nguồn.", {exact: false})).toBeVisible();
  await expect(panel.getByText("Chưa thu được tin", {exact: false})).toBeVisible();
  await search.click();
  await expect(panel.getByRole("link", { name: "Phòng chỉ có giá trên thẻ" })).toBeVisible();
  await expect(panel.getByText("Đã đọc được 1/2 nguồn.", {exact: false})).toHaveCount(0);
  await expect(panel.getByText("Chưa thu được tin", {exact: false})).toHaveCount(0);
});
