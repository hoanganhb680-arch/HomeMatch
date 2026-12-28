import { signInFromHome } from "./sign-in";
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
  test.setTimeout(135_000);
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
  await signInFromHome(page);
  await expect(page.getByRole("button",{name:"Chat mới",exact:true})).toBeVisible();
  const session = await page.evaluate(async () => (await fetch("/api/v1/auth/session")).json());
  expect(session.model_mode).toBe(replay ? "replay" : "live");
  const created = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/api/v1/conversations"));
  await page.getByRole("button",{name:"Chat mới",exact:true}).click();
  const {search_id} = await (await created).json();
  const getProfile = async (scope: string) => (await page.request.get(
    "/api/v1/preferences?search_id=" + search_id + "&scope=" + scope,
  )).json();
  const defaults = !replay && await getProfile("PERSISTENT");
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
  if (!replay) {
    const jobs = await (await page.request.get("/api/v1/research/jobs?search_id=" + search_id)).json();
    expect(jobs.jobs).toHaveLength(scenario.search ? 1 : 0);
    expect((await getProfile("PERSISTENT")).profile).toEqual(defaults.profile);
    expect(status.result.versions.persistent).toEqual(defaults.versions.persistent);
    if (scenario.search) {
      const job = jobs.jobs[0];
      expect(job.origin).toBe("CHAT");
      expect(job.versions).toEqual(status.result.versions);
      expect(job.id).toBe(terminal.run_id);
      const current = await getProfile("CURRENT_SEARCH");
      expect(current.profile.items["budget.max"].value).toBe(4_000_000);
      expect(current.profile.items["location.area"].value).toBe("Tây Hồ");
      expect(current.profile.items["budget.cost_scope"]?.value).toBe("RENT_ONLY");
      expect(status.result.receipts).toHaveLength(1);
      expect(status.result.receipts[0].versions).toEqual(job.versions);
      const choices = page.getByRole("group", { name: "Xác định khu vực tìm trọ" });
      await expect(choices.getByRole("button", {name: "Đà Nẵng"})).toBeVisible();
      await choices.getByRole("button", {name: "Hà Nội"}).click();
      await expect(page.getByLabel("Khu vực muốn thuê")).toHaveValue("Tây Hồ, Hà Nội");
      const history = async () => (await (await page.request.get("/api/v1/research/jobs?search_id=" + search_id)).json()).jobs;
      expect(await history()).toHaveLength(1);
      const submitted = page.waitForResponse(r => r.url().includes("/research/jobs?") && r.request().method()==="POST");
      await page.getByRole("button",{name:"Tìm tin thật",exact:true}).click();
      const launched = await submitted;
      expect(launched.status()).toBe(202);
      const next = await launched.json();
      expect(next.inputs).toEqual({area: "Tây Hồ, Hà Nội"});
      expect(next.versions).toEqual(job.versions);
      const read = async () => (await page.request.get("/api/v1/research/jobs/" + next.id)).json();
      await expect.poll(async () => (await read()).status,{timeout:55000,intervals:[800,1500]}).toBe("COMPLETED");
      const resolved = (await read()).report;
      expect(resolved.area).toBe("Tây Hồ, Hà Nội");
      expect(resolved.max_rent_vnd).toBe(4000000);
      expect(resolved.stop_reason).not.toBe("UNRESOLVED_REGION");
      expect(resolved.region_options ?? []).toEqual([]);
      expect(resolved.sources.some((s: {read?:number}) => (s.read ?? 0) > 0)).toBeTruthy();
      console.log("region follow-up", resolved.stop_reason, resolved.summary);
      expect(await history()).toHaveLength(2);
      expect((await getProfile("CURRENT_SEARCH")).profile).toEqual(current.profile);
      expect((await getProfile("PERSISTENT")).profile).toEqual(defaults.profile);
    } else {
      expect(status.result.receipts).toHaveLength(0);
    }
  }
});

test("reopened chat shows gaps per listing and keeps uncertain rent outside its shortlist", async ({page}) => {
  await signInFromHome(page);
  const created = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method() === "POST");
  await page.getByRole("button", {name: "Chat mới", exact: true}).click();
  const {id} = await (await created).json();
  await page.route("**/api/v1/conversations/" + id, async route => {
    const response = await route.fetch();
    const thread = await response.json();
    const lead = {url: "https://example.org/a", source: "Nguồn thử", title: "Phòng A", detail_price_quote: "3 triệu/tháng",
      rent_vnd: 3_000_000, evidence: "MONTHLY_MENTION", street_address: "Ngõ 18, đường Văn Phú",
      criteria_gaps: [{field: "living_rules.pets", label: "Thú cưng", value: ["DOG"], strength: "HARD", status: "UNKNOWN"}]};
    thread.messages = [{id: "m", role: "assistant", text: "Đã đọc tin.", created_at: 1, research: {
      status: "COMPLETED", area: "Hà Đông", leads: [lead], uncertain: [
        {...lead, title: "Phòng B", url: "https://example.org/b", price_quote: "2 triệu/tháng", evidence: "CARD_ONLY", review_reason: "MULTIPLE"}],
      unverified_conditions: ["Có sân hoặc ban công"],
    }}];
    await route.fulfill({json: thread});
  });
  await page.reload();
  const report = page.getByRole("region", {name: "Kết quả tìm phòng"});
  await expect(report.locator("ol > li")).toHaveCount(1);
  const first = report.locator("ol > li").first();
  const price = first.getByText("3.000.000 ₫/tháng", {exact: true});
  const address = first.getByText("Ngõ 18, đường Văn Phú", {exact: true});
  await expect(first).toContainText("Chưa có tọa độ phòng");
  const title = first.getByRole("link", {name: "Phòng A", exact: true});
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({width, height: 900});
    await expect(price).toBeVisible();
    await expect(address).toBeVisible();
    expect((await price.boundingBox())!.y).toBeLessThan((await title.boundingBox())!.y);
    expect(await price.evaluate(element => parseFloat(getComputedStyle(element).fontSize))).toBeGreaterThanOrEqual(20);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  }
  await expect(report.locator("ol")).toContainText("Thú cưng · Chó (bắt buộc) — chưa xác minh");
  await expect(report.locator("ol")).toContainText("Có sân hoặc ban công — chưa xác minh");
  await report.getByText("Giá thẻ tin cần kiểm tra (1)").click();
  await expect(report.locator("details")).toContainText("Mới có giá trên thẻ tin");
  await expect(report.locator("details")).toContainText("Chưa tách được giá của từng căn");
  await expect(report.locator("details")).toContainText("Thú cưng · Chó (bắt buộc) — chưa xác minh");
});


for (const following of [true, false]) test(`search result respects chat scroll (following=${following})`, async ({page}) => {
  await signInFromHome(page);
  const created = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method() === "POST");
  await page.getByRole("button", {name: "Chat mới", exact: true}).click();
  const {id, search_id} = await (await created).json();
  const jobId = "63d3341b-0f47-4336-bd6c-9ae4f10df6a1";
  const leads = Array.from({length: 5}, (_, index) => ({
    url: "https://example.org/room/" + index, source: "Nguồn thử", title: "Phòng " + index,
    detail_price_quote: "3 triệu/tháng",
    criteria_gaps: [{field: "floor_area.min", label: "Diện tích tối thiểu", value: 22, strength: "HARD", status: "UNKNOWN"}],
  }));
  let finished = false;
  let transcriptReads = 0;
  const report = {area: "Long Biên", leads};
  const progress = [{name: "Nguồn thử", status: "OK", read: 42}];
  await page.route("**/api/v1/conversations/" + id, async route => {
    transcriptReads++;
    const response = await route.fetch();
    const thread = await response.json();
    thread.messages = Array.from({length: 24}, (_, index) => ({
      id: "message-" + index, role: "assistant", text: "Nội dung cuộc trò chuyện " + index, created_at: index,
    }));
    thread.messages.at(-1).research_job_id = jobId;
    thread.messages.at(-1).research = finished ? {status: "COMPLETED", ...report} : {status: "READING"};
    await route.fulfill({json: thread});
  });
  await page.route("**/api/v1/research/jobs/" + jobId, route => route.fulfill({json: finished
    ? {id: jobId, search_id, status: "COMPLETED", expires_at: null, report: {...report, sources: progress, uncertain: []}}
    : {id: jobId, search_id, status: "READING", expires_at: null, progress},
  }));
  await page.reload();
  const feed = page.getByRole("region", {name: "Tin nhắn"});
  await expect(feed.getByText(/Đang tìm và đọc tin thuê/)).toBeVisible();
  await expect(feed.getByText(/đã xét 42 thẻ tin/)).toBeVisible({timeout: 4_000});
  expect(transcriptReads).toBe(1);
  const distanceFromEnd = () => feed.evaluate(element => element.scrollHeight - element.clientHeight - element.scrollTop);
  await expect.poll(distanceFromEnd).toBeLessThan(64);
  if (!following) {
    await feed.evaluate(element => { element.scrollTop = 0; });
    await expect.poll(() => page.evaluate(threadId => JSON.parse(
      sessionStorage.getItem("homematch-chat-scroll:an/" + threadId) ?? "null",
    )?.following, id)).toBe(false);
  }
  finished = true;
  await expect(feed.getByRole("link", {name: "Phòng 4", exact: true})).toBeAttached();
  await expect(feed.getByRole("heading", {name: "Top 5 tin thuê", exact: true})).toBeAttached();
  const update = page.getByRole("button", {name: "Kết quả tìm đã cập nhật"});
  if (!following) {
    expect(await feed.evaluate(element => element.scrollTop)).toBeLessThan(64);
    await update.click();
  }
  await expect.poll(distanceFromEnd).toBeLessThan(64);
  await expect(update).toHaveCount(0);
});

for (const stale of [false, true]) test(`region choice checks the original job before reusing it (stale=${stale})`, async ({page}) => {
  await signInFromHome(page);
  const created = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method() === "POST");
  await page.getByRole("button", {name: "Chat mới", exact: true}).click();
  const {id, search_id} = await (await created).json();
  const {versions} = await (await page.request.get("/api/v1/preferences?search_id=" + search_id + "&scope=CURRENT_SEARCH")).json();
  const jobId = crypto.randomUUID();
  const report = {area: "Tây Hồ", region_options: ["Hà Nội", "Đà Nẵng"], leads: [], uncertain: [], sources: []};
  await page.route("**/api/v1/conversations/" + id, async route => {
    const thread = await (await route.fetch()).json();
    thread.messages = [{id: "location", role: "assistant", text: "Cần xác định khu vực.", created_at: 1,
      research_job_id: jobId, research_versions: versions, research: {status: "COMPLETED", ...report}}];
    await route.fulfill({json: thread});
  });
  const job = {id: jobId, search_id, status: stale ? "STALE" : "COMPLETED", versions,
    inputs: {}, created_at: 1, expires_at: null, report: stale ? undefined : report};
  let submitted = 0;
  await page.route("**/api/v1/research/jobs?**", async route => {
    if (route.request().method() === "POST") submitted++;
    await route.fulfill({json: {jobs: [job]}});
  });
  await page.route("**/api/v1/research/jobs/" + jobId, route => route.fulfill({json: job}));
  await page.reload();
  const choices = page.getByRole("group", {name: "Xác định khu vực tìm trọ"});
  await choices.getByRole("button", {name: "Đà Nẵng"}).click();
  const submit = page.getByRole("button", {name: "Tìm tin thật", exact: true});
  if (stale) {
    await expect(page.getByText("Lượt tìm đã thay đổi. Hãy chọn lại khu vực.")).toBeVisible();
    await expect(submit).toBeDisabled();
  } else {
    await expect(page.getByLabel("Khu vực muốn thuê")).toHaveValue("Tây Hồ, Đà Nẵng");
    await expect(submit).toBeEnabled();
  }
  expect(submitted).toBe(0);
});
