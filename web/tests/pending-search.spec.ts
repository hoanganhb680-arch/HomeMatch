import { expect, test, type Page } from "@playwright/test";

async function say(page: Page, text: string) {
  const composer = page.getByRole("textbox", {name:"Nhu cầu thuê nhà"});
  await composer.fill(text);
  const response = page.waitForResponse(r => r.url().includes("/messages:stream"));
  await composer.press("Enter");
  const stream = await response;
  const events = (await stream.text()).split("\n").filter(l => l.startsWith("data: ")).map(l => JSON.parse(l.slice(6)));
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
    await page.goto("/");
    await page.getByLabel("Mật khẩu", {exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
    await page.getByRole("button", {name:"Đăng nhập",exact:true}).click();
    const newChat = page.getByRole("button",{name:"Chat mới",exact:true});
    await expect(newChat).toBeVisible();
    expect((await page.evaluate(async () => (await fetch("/api/v1/auth/session")).json())).model_mode).toBe(scripted ? "fixture" : "live");
    await newChat.click();
    const first = await say(page, "Tìm giúp mình phòng trọ ở Đống Đa.");
    expect(first.result.handoff_requested).toBe(false);
    expect(first.result.research).toBeUndefined();
    const firstThread = await page.evaluate(async path => (await fetch(path)).json(), first.threadUrl);
    expect(firstThread.state?.pending_search?.request_run_id, "The model should establish an actionable pending request").toBe(first.id);
    await expect(page.getByRole("log")).toContainText(/tiền thuê phòng tối đa/);
    await page.reload();
    const second = await say(page, postpone ? "để mai tìm" : "4 triệu nhé");
    expect(second.result.handoff_requested).toBe(!postpone);
    const finalThread = await page.evaluate(async path => (await fetch(path)).json(), second.threadUrl);
    expect(finalThread.state.pending_search).toBeUndefined();
    const report = page.getByRole("region",{name:"Kết quả tìm phòng"});
    if (postpone) {
      expect(second.result.research).toBeUndefined();
      await expect(report).toHaveCount(0);
    } else {
      expect(second.result.search_request_run_id).toBe(first.id);
      expect(second.result.text).toContain("Đống Đa");
      expect(second.result.text).toContain("4.000.000");
      await expect(report).toContainText("Đống Đa",{timeout:55_000});
      await page.reload();
      await expect(report).toHaveCount(1);
      await expect(report).toContainText("4.000.000");
      console.log("shortlist links", await report.getByRole("link").count());
    }
  });
}
