import {test, expect} from "@playwright/test";
import type {ResearchJob} from "../app/contracts";

const cases = [
  ["RENT_ONLY", "Tìm giúp mình vài lựa chọn ở Tây Hồ ngay nhé. Riêng tiền thuê phòng không quá 4,5 triệu mỗi tháng, các phí mình trả riêng."],
  ["TOTAL_COST", "Mình muốn xem ngay các chỗ cho thuê tại Tây Hồ. Tổng cộng cả tiền thuê, điện nước và phí dịch vụ không được quá 4,5 triệu mỗi tháng."],
  ["UNKNOWN", "Mỗi tháng mình có ngân sách 4,5 triệu là tối đa. Tìm ngay giúp mình vài chỗ ở Tây Hồ."],
] as const;

for (const [expected, text] of cases) test("rental cost basis " + expected, async ({page}) => {
  test.skip(process.env.LIVE_COST_SCOPE !== "1", "Use an isolated account and live model with real sources");
  test.setTimeout(85_000);
  await page.goto("/");
  await page.getByLabel("Mật khẩu", {exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", {name:"Đăng nhập",exact:true}).click();
  const created = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method()==="POST");
  await page.getByRole("button", {name:"Chat mới",exact:true}).click();
  const {search_id} = await (await created).json();
  const get = async (path:string) => {
    const response = await page.request.get("/api/v1/"+path);
    expect(response.ok()).toBeTruthy();
    return response.json();
  };
  const profile = (scope:string) => get("preferences?scope="+scope+"&search_id="+search_id);
  const original = await profile("PERSISTENT");
  const stream = page.waitForResponse(r => r.url().includes("/messages:stream"));
  const input = page.getByRole("textbox",{name:"Nhu cầu thuê nhà"});
  await input.fill(text);
  await input.press("Enter");
  const last = (await (await stream).text()).split("\n").filter(l => l.startsWith("data: ")).at(-1)!;
  const {run_id} = JSON.parse(last.slice(6));
  const run = await get("runs/"+run_id);
  const [saved, current, history] = await Promise.all([profile("PERSISTENT"),profile("CURRENT_SEARCH"),get("research/jobs?search_id="+search_id)]);
  const items = current.profile.items;
  console.log(expected,run.status,run.counters.model_http_attempts,run.counters.fallback,
    items["budget.max"]?.value,items["budget.cost_scope"]?.value,run.result.receipts?.length,history.jobs.length);
  expect(saved.profile).toEqual(original.profile);
  expect(saved.versions.persistent).toBe(original.versions.persistent);
  expect(run.status).toBe("COMPLETED");
  expect(run.counters.fallback).toBe(false);
  expect(history.jobs).toHaveLength(1);
  expect(history.jobs[0].id).toBe(run_id);
  let job: ResearchJob = history.jobs[0];
  await expect.poll(async () => {
    job = await get("research/jobs/"+run_id);
    return job.status;
  },{timeout:50000,intervals:[600,1200,2000]}).toBe("COMPLETED");
  const leads = job.report!.leads;
  expect(leads.length).toBeLessThanOrEqual(5);
  console.log("top",leads.map(row => [row.rent_vnd, row.evidence,row.match_group,
    row.criteria_findings?.find(f=>f.field==="budget.max")?.status]));
  expect(run.result.receipts).toHaveLength(1);
  expect(job.versions).toEqual(current.versions);
  expect(run.result.receipts[0].versions).toEqual(job.versions);
  expect(items["budget.max"]?.value).toBe(4500000);
  expect(items["location.area"]?.value).toBe("Tây Hồ");
  expect(items["budget.cost_scope"]?.value ?? "UNKNOWN").toBe(expected);
  for (const lead of leads) {
    const verdict = lead.criteria_findings?.find(f => f.field === "budget.max");
    expect(verdict).toBeDefined();
    if (expected !== "RENT_ONLY" || lead.evidence !== "MONTHLY_MENTION") {
      expect(verdict?.status).not.toBe("PASS");
      expect(lead.criteria_gaps?.some(g=>g.field==="budget.max")).toBe(true);
    } else {
      expect(lead.rent_vnd).toBeLessThanOrEqual(4500000);
      expect(verdict?.status).toBe("PASS");
    }
    expect(lead.criteria_findings?.some(f=>f.strength==="HARD" && f.status==="DIFFERS")).toBe(false);
  }
  await expect(page.getByRole("region",{name:"Kết quả tìm phòng"})).toContainText("Tây Hồ");
});
