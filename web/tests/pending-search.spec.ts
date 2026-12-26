import { expect, test, type Page } from "@playwright/test";

async function say(page: Page, text: string, browse?: () => Promise<void>) {
  const composer = page.getByRole("textbox", {name:"Nhu cầu thuê nhà"});
  await composer.fill(text);
  const response = page.waitForResponse(r => r.url().includes("/messages:stream"));
  await composer.press("Enter");
  const stream = await response;
  const [body] = await Promise.all([stream.text(), browse?.()]);
  const events = body.split("\n").filter(l => l.startsWith("data: ")).map(l => JSON.parse(l.slice(6)));
  const runId = events.at(-1).run_id;
  const run = await page.evaluate(async id => (await fetch("/api/v1/runs/" + id)).json(), runId);
  console.log("pending search turn", run.status, run.result?.error ?? "", run.counters.model_http_attempts, run.counters.fallback, run.result?.handoff_requested);
  expect(run.status).toBe("COMPLETED");
  expect(run.counters.fallback).toBe(false);
  return { ...run, threadUrl: new URL(stream.url()).pathname.replace("/messages:stream","") };
}

for (const postpone of [false, true]) {
  test(postpone ? "defers the pending rental search" : "answers a budget question and automatically receives one shortlist", async ({page}) => {
    const scripted = process.env.SCRIPTED_PENDING_SEARCH === "1";
    test.skip(!scripted && process.env.LIVE_PENDING_SEARCH !== "1", "Requires Gemini or an isolated scripted backend and rental sources");
    test.setTimeout(105_000);
    if (scripted) {
      await page.route("**/api/v1/**", async route => {
        const url = new URL(route.request().url());
        const response = await route.fetch({url:"http://127.0.0.1:18036" + url.pathname.slice(4) + url.search});
        await route.fulfill({response});
      });
    }
    await page.setViewportSize({width: 1440, height: 900});
    await page.goto("/");
    await page.getByLabel("Tài khoản").fill(process.env.HOMEMATCH_PENDING_ACCOUNT ?? "an");
    await page.getByLabel("Mật khẩu", {exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
    await page.getByRole("button", {name:"Đăng nhập",exact:true}).click();
    const newChat = page.getByRole("button",{name:"Chat mới",exact:true});
    await expect(newChat).toBeVisible();
    expect((await page.evaluate(async () => (await fetch("/api/v1/auth/session")).json())).model_mode).toBe(scripted ? "fixture" : "live");
    const composer = page.getByRole("textbox", {name: "Nhu cầu thuê nhà"});
    let otherChat = "";
    if (!postpone && !scripted) {
      const created = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method() === "POST");
      await newChat.click();
      otherChat = (await (await created).json()).id;
    }
    await newChat.click();
    const first = await say(page, "Nhờ bạn tìm phòng ở Đống Đa. Trước khi tìm, hỏi mình mức tiền thuê tối đa mỗi tháng, vượt mức đó thì mình không lấy. Đợi mình trả lời rồi mới bắt đầu nhé.");
    expect(first.result.handoff_requested).toBe(false);
    expect(first.result.research).toBeUndefined();
    const firstThread = await page.evaluate(async path => (await fetch(path)).json(), first.threadUrl);
    expect(firstThread.state?.pending_search?.request_run_id, "The model should establish an actionable pending request").toBe(first.id);
    const asked = firstThread.state.pending_questions.map((question: {field: string}) => question.field);
    expect(asked).toContain("budget.max");
    await page.reload();
    if (otherChat) {
      await page.locator(`[data-thread-id="${otherChat}"]`).click();
      await composer.fill("Nháp để xem lại ở chat khác");
      await page.locator(`[data-thread-id="${firstThread.id}"]`).click();
    }
    const researchRequests: string[] = [];
    page.on("request", request => {
      if (request.method() === "GET" && /\/api\/v1\/research\/jobs\/[^/?]+$/.test(request.url())) {
        researchRequests.push(request.url().split("/").at(-1)!);
      }
    });
    const second = await say(page, postpone ? "để mai tìm" : "4 triệu nhé", otherChat ? async () => {
      await page.locator(`[data-thread-id="${otherChat}"]`).click();
      await expect(composer).toHaveValue("Nháp để xem lại ở chat khác");
      await page.getByRole("button", {name: "Cài đặt bộ nhớ", exact: true}).first().click();
      await page.getByRole("button", {name: "Về trò chuyện", exact: true}).click();
      await page.locator(`[data-thread-id="${firstThread.id}"]`).click();
    } : undefined);
    expect(second.result.handoff_requested).toBe(!postpone);
    const finalThread = await page.evaluate(async path => (await fetch(path)).json(), second.threadUrl);
    expect(finalThread.state.pending_search).toBeUndefined();
    const history = await (await page.request.get("/api/v1/research/jobs?search_id=" + finalThread.search_id)).json();
    expect(history.jobs.map((job: {id: string}) => job.id)).toEqual(postpone ? [] : [second.result.research_job_id]);
    const report = page.getByRole("region",{name:"Kết quả tìm phòng"});
    if (postpone) {
      expect(second.result.research).toBeUndefined();
      await expect(report).toHaveCount(0);
    } else {
      expect(second.result.search_request_run_id).toBe(first.id);
      const profile = await (await page.request.get("/api/v1/preferences?search_id=" + finalThread.search_id)).json();
      expect(profile.profile.items["location.area"].value).toBe("Đống Đa");
      expect(profile.profile.items["budget.max"].value).toBe(4_000_000);
      expect(profile.profile.items["budget.cost_scope"]).toMatchObject({value:"RENT_ONLY", scope:"CURRENT_SEARCH"});
      await expect(report).toContainText("Đống Đa",{timeout:55_000});
      if (!scripted) {
        expect(researchRequests.every(id => id === second.result.research_job_id)).toBe(true);
        const job = await (await page.request.get("/api/v1/research/jobs/" + second.result.research_job_id)).json();
        expect(job.status).toBe("COMPLETED");
        expect(job.report.max_rent_vnd).toBe(4_000_000);
        expect(profile.profile.items["budget.max"].scope).toBe("CURRENT_SEARCH");
        expect(second.result.receipts.flatMap((receipt: {committed_changes: {field: string}[]}) =>
          receipt.committed_changes.map(change => change.field))).toContain("budget.max");
        const cards = report.locator("ol > li");
        expect(job.report.leads.length).toBeLessThanOrEqual(5);
        await expect(cards).toHaveCount(job.report.leads.length);
        for (const [index, lead] of job.report.leads.entries()) {
          const card = cards.nth(index);
          const link = card.getByRole("link");
          await expect(link).toHaveAttribute("href", lead.url);
          if (lead.criteria_gaps.length) await expect(card).toContainText("Cần kiểm tra theo nhu cầu của bạn");
        }
        console.log("live job polls", researchRequests.length, "sources", job.report.sources, "shortlist", job.report.leads.length);
      }
      await page.reload();
      await expect(report).toHaveCount(1);
      await expect(report).toContainText("4.000.000");
      const reloaded = await (await page.request.get("/api/v1/research/jobs?search_id=" + finalThread.search_id)).json();
      expect(reloaded.jobs.map((job: {id: string}) => job.id)).toEqual([second.result.research_job_id]);
      console.log("shortlist links", await report.getByRole("link").count());
    }
  });
}
