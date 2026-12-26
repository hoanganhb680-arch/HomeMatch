import { test, expect, type Response } from "@playwright/test";
import type { RentalLead, SearchDecision } from "../app/contracts";
import { signInFromHome } from "./sign-in";

test("real evidence supports a one-off search without changing the original constraints", async ({page}) => {
  test.skip(process.env.LIVE_RENTAL_SOURCES !== "1" || process.env.LIVE_DECISIONS !== "1",
    "Requires decision support and authorized sources on an isolated account");
  test.setTimeout(165000);
  await signInFromHome(page);
  await page.getByRole("button", {name:"Chat mới", exact:true}).click();
  await page.getByRole("button", {name:"Đối chiếu tin thuê", exact:true}).click();
  const panel = page.getByRole("complementary", {name:"Đối chiếu tin thuê"});
  const ceiling = 1000000;
  await panel.getByLabel("Khu vực muốn thuê").fill("Hai Bà Trưng, Hà Nội");
  await panel.getByLabel("Trần tiền thuê cả phòng").fill(String(ceiling));
  const terminal = async (r: Response) => r.ok() && r.request().method()==="GET"
    && /\/research\/jobs\/[^/]+$/.test(new URL(r.url()).pathname)
    && (await r.json()).status === "COMPLETED";
  const completed = page.waitForResponse(terminal, {timeout:70000});
  await panel.getByRole("button",{name:"Tìm tin thật"}).click();
  const original = await (await completed).json();
  const d: SearchDecision = original.report.decision;
  console.log("Initial", d.reason,d.observations,d.violations, d.alternatives.map(a=>a.changes));
  expect(original.report.max_rent_vnd).toBe(ceiling);
  expect(original.report.summary.matched).toBe(0);
  const choice = d.alternatives.findIndex(a=>Number(a.changes["budget.max"]) > ceiling);
  expect(choice).toBeGreaterThanOrEqual(0);
  await panel.getByText("Xem thử nếu đổi điều kiện").click();
  const trialRequests:string[]=[];
  page.on("request", r=>{if(r.method()==="POST" && r.url().includes("/research/jobs"))trialRequests.push(r.url());});
  const receipt = page.waitForResponse(r=>r.url().endsWith("/alternatives/"+choice+"/try"));
  const second = page.waitForResponse(async r=>await terminal(r) && (await r.json()).id!==original.id,{timeout:70000});
  await panel.getByRole("button",{name:"Tìm thử một lần"}).nth(choice).click();
  const result = await receipt;
  expect(result.status()).toBe(202);
  const trial = await (await second).json();
  const selected = d.alternatives[choice].changes;
  expect(trial.inputs.trial_changes).toEqual(selected);
  expect(trial.id).toBe((await result.json()).id);
  expect(trial.report.max_rent_vnd).toBe(selected["budget.max"]);
  expect(trial.versions).toEqual(original.versions);
  await expect(panel.getByText(/Đang thử riêng/)).toBeVisible();
  await expect(panel.getByLabel("Trần tiền thuê cả phòng")).toHaveValue(String(selected["budget.max"]));
  const leads: RentalLead[] = trial.report.leads;
  const matched = leads.filter(item=>item.match_group==="MATCHES_LISTING");
  expect(matched.length).toBeGreaterThan(0);
  for (const item of matched) {
    expect(item.rent_vnd).toBeLessThanOrEqual(Number(selected["budget.max"]));
    expect(item.criteria_findings?.filter(f=>f.strength==="HARD").every(f=>f.status==="PASS")).toBe(true);
  }
  const listing = matched.find(item=>item.cost);
  expect(listing?.cost).toBeTruthy();
  const cost=listing!.cost!;
  const card=panel.locator(".listing-search-results ol > li").filter({
    has:page.locator("a").and(page.locator("[href="+JSON.stringify(listing!.url)+"]"))
  }).first().locator(".decision-detail");
  await card.locator("summary").click();
  const variable=card.getByLabel(/Phí tháng/);
  await variable.fill("173000");
  await expect(card.locator("output")).toContainText((cost.monthly_floor+173000).toLocaleString("vi-VN"));
  await variable.fill("-1");
  await expect(card.locator("output")).not.toContainText("Tháng thường");
  await card.getByLabel(/Tiền cọc/).fill(String(cost.rent_vnd));
  await card.getByLabel(/Tiền trả trước/).fill(String(cost.rent_vnd));
  await expect(card.locator("output")).toContainText("Chưa đủ thông tin");
  await card.getByLabel(/Khoản một lần/).fill("0");
  await expect(card.locator("output")).toContainText((cost.rent_vnd*2).toLocaleString("vi-VN"));
  if(!cost.complete) await expect(card).toContainText("Chưa đủ căn cứ");
  console.log("Cost",cost.monthly_floor,cost.complete);
  expect(trialRequests).toHaveLength(1);
  const saved = await (await page.request.get("/api/v1/research/jobs/"+original.id)).json();
  expect(saved.report.max_rent_vnd).toBe(ceiling);
  console.log("Trial", trial.report.summary, "initial preserved", saved.report.max_rent_vnd);
});
