import { expect, test } from "@playwright/test";

test("a live search outside Hanoi uses the location entered by the renter", async ({ page }) => {
  test.skip(process.env.LIVE_RENTAL_SOURCES !== "1", "Reads the live rental publishers");
  test.setTimeout(90000);
  await page.goto("/");
  await page.getByLabel("Tài khoản").fill(process.env.HOMEMATCH_LOGIN_USERNAME ?? "an");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  await page.getByRole("button", { name: "Đối chiếu tin thuê", exact: true }).click();
  const panel = page.getByRole("complementary", { name: "Đối chiếu tin thuê" });
  const area = "Đà Nẵng";
  await panel.getByLabel("Khu vực muốn thuê").fill(area);
  const completed = page.waitForResponse(async response => {
    if (!response.ok() || !/\/research\/jobs\/[^/]+$/.test(new URL(response.url()).pathname)) return false;
    return (await response.json()).status === "COMPLETED";
  }, { timeout: 65000 });
  await panel.getByRole("button", { name: "Tìm tin thật" }).click();
  const { report } = await (await completed).json();
  expect(report.area).toBe(area);
  expect(report.sources).toEqual(expect.arrayContaining([expect.objectContaining({ name: "eno.vn", status: "OK" })]));
  expect(report.portal_pages).not.toContain("https://trohanoi.com/ha-noi");
  expect([...report.leads, ...report.uncertain].every(row => row.source !== "Trọ Hà Nội")).toBe(true);
  await expect(panel.getByText(/Đà Nẵng ·/)).toBeVisible();
});

test("actual publisher observations survive closing and reopening a listing", async ({ page }) => {
  test.skip(process.env.LIVE_RENTAL_SOURCES !== "1", "Reads the live Hanoi publishers");
  test.setTimeout(90000);
  await page.goto("/");
  await page.getByLabel("Tài khoản").fill(process.env.HOMEMATCH_LOGIN_USERNAME ?? "an");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  await page.getByRole("button", { name: "Đối chiếu tin thuê", exact: true }).click();
  const panel = page.getByRole("complementary", { name: "Đối chiếu tin thuê" });
  await panel.getByLabel("Khu vực muốn thuê").fill("Đống Đa");
  await panel.getByLabel("Trần tiền thuê cả phòng").fill("4500000");
  await panel.getByRole("button", { name: "Tìm tin thật" }).click();
  const disclosure = panel.locator("details").filter({
    has: page.locator("summary", {hasText: "Bằng chứng theo tin đăng"})
  }).filter({has: page.getByText(/Đọc lúc/)}).first();
  const toggle = disclosure.locator(":scope > summary");
  await expect(toggle).toBeVisible({timeout: 60000});
  await toggle.click();
  await expect(disclosure.getByRole("link").first()).toHaveAttribute("href", /^https:\/\//);
  await expect(disclosure.getByRole("listitem").first()).toBeVisible();
  await toggle.click();
  await toggle.click();
  await expect(disclosure.getByRole("listitem").first()).toBeVisible();
});



test("a changed profile reassesses current observations without publishing stale rankings or launching a second job", async ({page}) => {
  test.skip(process.env.LIVE_RENTAL_SOURCES !== "1", "Reads public sources on an isolated test account");
  test.setTimeout(90000);
  await page.goto("/");
  await page.getByLabel("Tài khoản").fill(process.env.HOMEMATCH_LOGIN_USERNAME ?? "an");
  await page.getByLabel("Mật khẩu", {exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", {name:"Đăng nhập", exact:true}).click();
  const created = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/conversations"));
  await page.getByRole("button", {name:"Chat mới", exact:true}).click();
  const {search_id} = await (await created).json();
  const open = page.getByRole("button", {name:"Đối chiếu tin thuê", exact:true});
  await open.click();
  const panel = page.getByRole("complementary", {name:"Đối chiếu tin thuê"});
  await panel.getByLabel("Khu vực muốn thuê").fill("Hà Đông");
  const completed = page.waitForResponse(async r => r.ok() && r.request().method() === "GET"
    && /\/research\/jobs\/[^/]+$/.test(new URL(r.url()).pathname)
    && (await r.json()).status === "COMPLETED", {timeout:60000});
  await panel.getByRole("button", {name:"Tìm tin thật"}).click();
  const job = await (await completed).json();
  expect(job.report.leads.length).toBeGreaterThan(0);
  const path = "/api/v1/preferences?search_id=" + search_id;
  const receipt = await page.request.patch(path, {data:{
    operation_id: crypto.randomUUID(), scope:"CURRENT_SEARCH", expected_versions:job.versions,
    operations:[{op:"SET",field:"floor_area.min",value:27,strength:"HARD"}],
  }});
  expect(receipt.ok()).toBeTruthy();
  const checked = page.waitForResponse(r => r.url().endsWith("/research/jobs/"+job.id+"/reassess"));
  await page.reload();
  if (!await panel.isVisible()) await open.click();
  const response = await checked;
  expect(response.ok()).toBeTruthy();
  const result = await response.json();
  expect(result.versions).toEqual((await receipt.json()).versions);
  expect(result.source_versions).toEqual(job.versions);
  expect(result.assessments.length).toBeGreaterThan(0);
  for (const row of result.assessments) {
    const finding = row.criteria_findings.find((f: {field:string}) => f.field === "floor_area.min");
    expect(finding.value).toBe(27);
    if (row.floor_area_m2 != null && row.floor_area_m2 < 27) expect(row.match_group).toBe("EXCLUDED");
  }
  const review = panel.getByRole("region", {name:"Đối chiếu lại từng tin"});
  await expect(review).toBeVisible();
  await review.locator("summary").first().click();
  await expect(review.getByRole("link").first()).toBeVisible();
  const history = await (await page.request.get("/api/v1/research/jobs?search_id="+search_id)).json();
  expect(history.jobs.map((j: {status:string}) => j.status)).toEqual(["STALE"]);
});
