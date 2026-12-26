import { signInFromHome } from "./sign-in";
import { expect, test, type Page } from "@playwright/test";
import type { RentalLead, ResearchJob, SourceReport, Versions } from "../app/contracts";

async function mockJobResponse(page: Page, handle: (payload: {request_id: string; expected_versions: Versions; area?: string; max_rent_vnd?: number | null}) => Promise<SourceReport | null>) {
  const jobs = new Map<string, ResearchJob>();
  await page.route("**/research/jobs?*", async route => {
    if (route.request().method() === "GET") {
      return route.fulfill({json: {jobs: Array.from(jobs.values()).reverse(), next: null}});
    }
    const payload = route.request().postDataJSON();
    const report = await handle(payload);
    if (!report) return route.fulfill({status: 409, json: {status: "VERSION_CONFLICT"}});
    const job: ResearchJob = {id: payload.request_id, origin: "FORM", versions: payload.expected_versions,
      search_id: new URL(route.request().url()).searchParams.get("search_id") ?? "",
      status: report.sources.some(source => source.status === "OK") ? "COMPLETED" : "FAILED",
      created_at: Date.now() / 1000, expires_at: null, inputs: {area: payload.area, max_rent_vnd: payload.max_rent_vnd}, report};
    jobs.set(job.id, job);
    return route.fulfill({status: 202, json: job});
  });
  await page.route("**/research/jobs/*", route =>
    route.fulfill({json: jobs.get(new URL(route.request().url()).pathname.split("/").pop()!)}));
}

async function completedReport(page: Page) {
  const submitted = await page.waitForResponse(r => r.url().includes("/research/jobs?") && r.request().method() === "POST");
  const {id} = await submitted.json();
  let report: SourceReport | undefined;
  await expect.poll(async () => {
    const job = await (await page.request.get("/api/v1/research/jobs/" + id)).json();
    report = job.report;
    return job.status;
  }, {timeout: 60000}).toBe("COMPLETED");
  if (!report) throw new Error("Missing completed report");
  return report;
}

for (const strength of ["HARD", "SOFT"] as const) test(`retry uses the fresh profile and respects a ${strength} ceiling`, async ({ page }) => {
  const expectedCeiling = strength === "HARD" ? 2_750_000 : null;
  await signInFromHome(page);
  const created = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  const { search_id } = await (await created).json();
  let first = true;
  await mockJobResponse(page, async payload => {
    const versions = payload.expected_versions;
    if (first) {
      expect(payload).not.toHaveProperty("area");
      first = false;
      const edit = await page.request.patch("/api/v1/preferences?search_id=" + search_id, { data: {
        operation_id: crypto.randomUUID(), scope: "CURRENT_SEARCH", expected_versions: versions,
        operations: [{ op: "SET", field: "budget.max", value: 2_750_000, strength },
          { op: "SET", field: "location.area", value: "Tây Hồ" },
          { op: "SET", field: "floor_area.min", value: 21, strength: "HARD" }],
      } });
      expect(edit.ok()).toBeTruthy();
      return null;
    } else {
      expect(versions.current_search).toBe(1);
      expect(payload).not.toHaveProperty("area");
      expect(payload).not.toHaveProperty("max_rent_vnd");
      const leads = [24, null].map((size, i): RentalLead => ({
        url: "https://example.org/room/" + i, title: "Phòng thử " + i, source: "test",
        rent_vnd: 2000000, price_quote: "2 triệu", street_address: null, evidence: "MONTHLY_MENTION",
        detail_price_quote: "2 triệu/tháng", floor_area_m2: size,
        ...(i === 1 ? {occupants_missing: true, reader_notes: [{kind: "person_fee", quote: "Phí theo đầu người 80 nghìn", amount: 80000}]} : {}),
        criteria_gaps: size == null ? [
          {field: "floor_area.min", label: "Diện tích tối thiểu", value: 21, strength: "HARD", status: "UNKNOWN"},
          {field: "living_rules.pets", label: "Thú cưng", value: ["CAT"], strength: "SOFT", status: "UNKNOWN"},
        ] : [],
      }));
      return {area: "Tây Hồ", checked_at: new Date().toISOString(), sources: [{name: "test", status: "OK", read: 2}], leads, uncertain: [], unverified_conditions: ["Có ban công hoặc sân chung"], min_floor_area_m2: 21, max_rent_vnd: expectedCeiling} as SourceReport;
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
  await expect(missing).toContainText("Chưa rõ số người ở");
  await missing.getByText("Dữ kiện đọc từ mô tả", {exact:true}).click();
  await expect(missing).toContainText("Phí theo đầu người 80 nghìn");
  await expect(missing).toContainText("Có ban công hoặc sân chung — chưa xác minh");
  await expect(page.getByRole("link", {name: "Phòng thử 0"}).locator("..")).not.toContainText("Diện tích tối thiểu");
});

test("reads attributed Hanoi leads for a chosen area and maps the renter's own destination", async ({ page }) => {
  test.skip(process.env.LIVE_RENTAL_SOURCES !== "1", "Accesses external rental publishers");
  // Two sequential live jobs have separate 60s assertions, plus UI interactions.
  test.setTimeout(135_000);
  await signInFromHome(page);
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  await page.getByRole("button", { name: "Đối chiếu tin thuê", exact: true }).click();
  const panel = page.getByRole("complementary", { name: "Đối chiếu tin thuê" });
  await panel.getByLabel("Khu vực muốn thuê").fill("Cầu Giấy");
  await panel.getByLabel("Trần tiền thuê cả phòng").fill("4000000");
  const response = completedReport(page);
  await panel.getByRole("button", { name: "Tìm tin thật" }).click();
  const body = await response;
  expect(body.area).toBe("Cầu Giấy");
  expect(body.portal_pages?.length).toBeGreaterThan(0);
  await panel.getByText(/Trang danh sách đã đọc/).click();
  for (const url of body.portal_pages ?? []) {
    await expect(panel.locator("a").and(page.locator(`[href=${JSON.stringify(url)}]`)).first()).toBeVisible();
  }
  expect(body.sources.some((s: { status: string }) => s.status === "OK")).toBe(true);
  expect(body.leads!.length).toBeLessThanOrEqual(5);
  for (const lead of body.leads!) {
    expect(lead.rent_vnd).toBeLessThanOrEqual(body.max_rent_vnd!);
    await expect(panel.getByRole("link", { name: lead.title, exact: true })).toHaveAttribute("href", lead.url);
    const item = panel.getByRole("listitem").filter({ has: page.getByRole("link", { name: lead.title, exact: true }) });
    const rent = lead.criteria_findings?.find(f => f.field === "budget.max");
    expect(rent?.strength).toBe("HARD");
    expect(lead.criteria_findings?.some(f => f.strength === "HARD" && f.status === "DIFFERS")).toBe(false);
    if (lead.evidence === "MONTHLY_MENTION") {
      expect(rent?.status).toBe("PASS");
      expect(lead.detail_price_quote).toBeTruthy();
      await expect(item).toContainText(lead.detail_price_quote!);
    } else {
      expect(lead.match_group).toBe("NEEDS_VERIFICATION");
      expect(["UNKNOWN", "CONFLICT"]).toContain(rent?.status);
      expect(lead.criteria_gaps?.some(g => g.field === "budget.max")).toBe(true);
      await expect(item).toContainText(/Giá niêm yết, chưa rõ|Chưa xác minh giá tháng/);
      await expect(item).toContainText("Cần xác minh điều kiện bắt buộc");
    }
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
  const all = completedReport(page);
  await panel.getByRole("button", { name: "Tìm tin thật" }).click();
  const city = await all;
  expect(city.area).toBe("");
  // Clearing the area must remove the prior filter and the former implicit Hanoi default.
  expect(city.portal_pages).not.toContain("https://trohanoi.com/ha-noi");
  expect(city.sources.some(source => source.name === "eno.vn")).toBe(true);
  await expect(panel.getByText(/Theo phạm vi các nguồn đã đọc/)).toBeVisible();
});

test("compares a pasted Hanoi listing in the current chat and keeps a starting price uncertain", async ({ page }) => {
  await signInFromHome(page);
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
  await signInFromHome(page);
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  await page.getByRole("button", { name: "Đối chiếu tin thuê", exact: true }).click();
  const panel = page.getByRole("complementary", { name: "Đối chiếu tin thuê" });
  const search = panel.getByRole("button", { name: "Tìm tin thật" });
  let attempt = 0;
  await mockJobResponse(page, async payload => {
    expect(payload.area).toBe("Long Biên");
    attempt++;
    return {
      sources: ["Một", "Hai"].map((name, index) => ({
        name, status: attempt > index + 1 ? "OK" : "UNAVAILABLE", read: attempt > index + 1 ? 0 : null,
      })),
      leads: [],
      uncertain: attempt === 3 ? [{
        url: "https://example.org/unknown-price", title: "Phòng chỉ có giá trên thẻ", source: "Một",
        rent_vnd: 3000000, detail_price_quote: null, street_address: null, price_quote: "3 triệu/tháng", evidence: "CARD_ONLY", criteria_gaps: [],
      }] : [],
      area: "Long Biên", checked_at: new Date().toISOString(), max_rent_vnd: null,
    } as SourceReport;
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


test("cancel a source job and reopen its history after reload", async ({ page }) => {
  test.skip(process.env.LIVE_RENTAL_SOURCES !== "1", "Starts a real publisher job");
  await signInFromHome(page);
  const newChat = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method() === "POST");
  await page.getByRole("button", {name:"Chat mới",exact:true}).click();
  const open = page.getByRole("button", {name:"Đối chiếu tin thuê",exact:true});
  await open.click();
  const panel = page.getByRole("complementary", {name:"Đối chiếu tin thuê"});
  const ack = page.waitForResponse(r => r.url().includes("/research/jobs?") && r.request().method() === "POST");
  await panel.getByRole("button", {name:"Tìm tin thật"}).click();
  const {id} = await (await ack).json();
  await panel.getByRole("button", {name:"Dừng tìm tin"}).click();
  await expect(panel.getByText("Đã dừng lượt tìm này.")).toBeVisible();
  const chat = await (await newChat).json();
  await page.reload();
  await expect(page.locator(`[data-thread-id="${chat.id}"]`)).toHaveAttribute("aria-current", "true");
  if (!await panel.isVisible()) await open.click();
  await expect(panel.getByText("Đã dừng lượt tìm này.")).toBeVisible();
  const reopened = await (await page.request.get("/api/v1/research/jobs/" + id)).json();
  expect(reopened.status).toBe("CANCELLED");
  expect(reopened.report).toBeUndefined();
});


test("two completed searches for the same offer isolate private cost assumptions", async ({page}) => {
  await signInFromHome(page);
  await page.getByRole("button", {name: "Chat mới", exact: true}).click();
  const panel = page.locator(".listing-search");
  await mockJobResponse(page, async () => ({
    sources: [{name: "Publisher", status: "OK", read: 1}], uncertain: [],
    leads: [{
      title: "Same listing", url: "https://example.org/room", rent_vnd: 3500000, source: "Publisher",
      evidence: "MONTHLY_MENTION", detail_price_quote: null, price_quote: "", street_address: null, criteria_gaps: [],
      cost: {monthly_floor: 3500000, high_month_floor: 3500000, occupants: null, room_fee_vnd: 0,
        person_fee_vnd: 0, rent_vnd: 3500000, complete: false, headroom_vnd: null},
    }],
  }));
  await page.getByRole("button", {name: "Đối chiếu tin thuê", exact: true}).click();
  const submit = panel.getByRole("button", {name: "Tìm tin thật"});
  await panel.getByLabel("Khu vực muốn thuê").fill("Khu nghiên cứu");
  await submit.click();
  await panel.locator(".decision-detail summary").click();
  const deposit = panel.getByLabel(/Tiền cọc/);
  await deposit.fill("2350000");
  await submit.click();
  await expect(panel.getByText("Lịch sử tìm tin (2)")).toBeVisible();
  await expect(deposit).toHaveValue("");
  await panel.getByText("Lịch sử tìm tin (2)").click();
  await panel.locator(".decision-detail summary").click();
  await deposit.fill("1000000");
  await panel.locator("details ol button").last().click();
  await expect(deposit).toHaveValue("");
});
