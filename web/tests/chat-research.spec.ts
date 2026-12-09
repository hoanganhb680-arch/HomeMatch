import { expect, test } from "@playwright/test";

const cases = [
  { title: "asks for actual options in conversation", search: true,
    text: "Mình thuê ở Tây Hồ, tiền phòng tối đa 4 triệu một tháng. Có căn nào để mình xem thử luôn nhỉ?" },
  { title: "defers a search mentioned in reported speech", search: false,
    text: "Bạn cùng lớp vừa nhắn mình «kiếm phòng luôn đi». Mình chỉ kể lại thôi, hôm nay chưa muốn xem căn nào." },
];

for (const scenario of cases) test(scenario.title, async ({ page }) => {
  const replay = process.env.CHAT_RESEARCH_REPLAY === "1";
  test.skip(replay ? !scenario.search : process.env.LIVE_CHAT_RESEARCH !== "1", "Requires a live model or a replay server, and rental sources.");
  test.setTimeout(80_000);
  if (replay) {
    await page.route("**/api/v1/**", async route => {
      const url = new URL(route.request().url());
      const response = await route.fetch({
        url: "http://127.0.0.1:18036" + url.pathname.slice(4) + url.search,
        headers: {...route.request().headers(), origin:"http://localhost:13036"},
      });
      await route.fulfill({response});
    });
  }
  await page.goto("/");
  await page.getByLabel("Mật khẩu", {exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();
  await expect(page.getByRole("button",{name:"Chat mới",exact:true})).toBeVisible();
  const session = await page.evaluate(async () => (await fetch("/api/v1/auth/session")).json());
  expect(session.model_mode).toBe(replay ? "replay" : "live");
  await page.getByRole("button",{name:"Chat mới",exact:true}).click();
  const box = page.getByRole("textbox",{name:"Nhu cầu thuê nhà"});
  await box.fill(scenario.text);
  const response = page.waitForResponse(r => r.url().includes("/messages:stream"));
  await box.press("Enter");
  const stream = await response;
  const events = (await stream.text()).split("\n").filter(l => l.startsWith("data: ")).map(l => JSON.parse(l.slice(6)));
  const terminal = events.at(-1);
  const status = await page.evaluate(async id => (await fetch("/api/v1/runs/" + id)).json(), terminal.run_id);
  console.log("research smoke", scenario.title, status.status, status.result?.error ?? "", status.counters.model_http_attempts, status.counters.fallback);
  expect(status.status).toBe("COMPLETED");
  expect(status.counters.fallback).toBe(false);
  expect(status.result.handoff_requested).toBe(scenario.search);
  const report = page.getByRole("region",{name:"Kết quả tìm phòng"});
  if (scenario.search) {
    await expect(report).toContainText("Tây Hồ",{timeout:55_000});
    await expect(report).toContainText("4.000.000");
    await expect(report).toContainText("Trọ Hà Nội");
    await page.reload();
    await expect(report).toContainText("Tây Hồ");
  } else {
    expect(status.result.research).toBeUndefined();
    await expect(report).toHaveCount(0);
  }
});

test("reopened chat shows gaps per listing and keeps uncertain rent outside its shortlist", async ({page}) => {
  await page.goto("/");
  await page.getByLabel("Mật khẩu", {exact: true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", {name: "Đăng nhập", exact: true}).click();
  const created = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method() === "POST");
  await page.getByRole("button", {name: "Chat mới", exact: true}).click();
  const {id} = await (await created).json();
  await page.route("**/api/v1/conversations/" + id, async route => {
    const response = await route.fetch();
    const thread = await response.json();
    const lead = {url: "https://example.org/a", source: "Nguồn thử", title: "Phòng A", detail_price_quote: "3 triệu/tháng",
      criteria_gaps: [{field: "living_rules.pets", label: "Thú cưng", value: ["DOG"], strength: "HARD", status: "UNKNOWN"}]};
    thread.messages = [{id: "m", role: "assistant", text: "Đã đọc tin.", created_at: 1, research: {
      status: "COMPLETED", area: "Hà Đông", leads: [lead], uncertain: [
        {...lead, title: "Phòng B", url: "https://example.org/b", price_quote: "2 triệu/tháng", evidence: "CARD_ONLY"}],
      unverified_conditions: ["Có sân hoặc ban công"],
    }}];
    await route.fulfill({json: thread});
  });
  await page.reload();
  const report = page.getByRole("region", {name: "Kết quả tìm phòng"});
  await expect(report.locator("ol > li")).toHaveCount(1);
  await expect(report.locator("ol")).toContainText("Thú cưng · Chó (bắt buộc) — chưa xác minh");
  await expect(report.locator("ol")).toContainText("Có sân hoặc ban công — chưa xác minh");
  await report.getByText("Giá thẻ tin cần kiểm tra (1)").click();
  await expect(report.locator("details")).toContainText("Mới có giá trên thẻ tin");
  await expect(report.locator("details")).toContainText("Thú cưng · Chó (bắt buộc) — chưa xác minh");
});
