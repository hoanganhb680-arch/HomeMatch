import {test,expect, type Page} from "@playwright/test";

const action = (page:Page, name:string) => page.getByRole("button",{name,exact:true});
async function login(page:Page, user:string) {
  const username = page.getByRole("textbox",{name:"Tài khoản",exact:true});
  await expect(username).toBeVisible();
  await username.fill(user);
  await page.getByLabel("Mật khẩu",{exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await action(page,"Đăng nhập").click();
  await expect(action(page,"Chat mới")).toBeEnabled();
}
test("switch accounts and traverse old browser history without opening the old conversation", async ({page}) => {
  await page.goto("/");
  await login(page,"binh");
  await action(page,"Chat mới").click();
  const box = page.getByRole("textbox",{name:"Nhu cầu thuê nhà"});
  await box.fill("nháp riêng của tài khoản trước");
  const prior = await page.locator(".thread-link[aria-current=true]").getAttribute("data-thread-id");
  await action(page,"Hồ sơ").click();
  await action(page,"Xem lịch sử thay đổi").click();
  await action(page,"Thoát").click();
  await login(page,"an");
  const paths:string[] = [];
  page.on("request",r => paths.push(new URL(r.url()).pathname));
  await page.goBack();
  await expect(page.getByText("nháp riêng của tài khoản trước")).toHaveCount(0);
  await expect(page.locator('[data-thread-id="'+prior+'"]')).toHaveCount(0);
  await page.getByRole("button", { name: "Trợ lý Miu AI", exact: true }).click();
  await expect(box).not.toHaveValue("nháp riêng của tài khoản trước");
  expect(paths.some(path=>path.endsWith("/"+prior))).toBe(false);
  expect((await (await page.request.get("/api/v1/auth/session")).json()).account).toBe("an");
});

test("reproducible mixed actions in an isolated workspace", async ({page}) => {
  test.setTimeout(85_000);
  await page.goto("/");
  await login(page,"binh");
  await action(page,"Chat mới").click();
  await expect(page.getByRole("textbox",{name:"Nhu cầu thuê nhà"})).toBeEnabled();
  const errors:string[] = [], writes:string[] = [];
  page.on("pageerror",e => errors.push(e.name));
  page.on("request",r => {if (r.method()!=="GET") writes.push(r.method())});
  let seed = Number(process.env.UI_STRESS_SEED ?? 78343);
  const pick = (n:number) => ((seed = (Math.imul(seed,1664525)+1013904223)>>>0) % n);
  const seen = new Set<string>();
  let clicks=0;
  // Only observational controls. Destructive and submit actions are covered separately.
  const safe = [
    ".panel-toggle",".appearance-button",".thread-link",".sidebar-tools button",".rail-link",
    ".compose-preferences",".preference-choose",".profile-row",".preference-heading button",
    ".preference-panel-actions button",".preference-back",".profile-back",".scope-tabs button",
    ".aqua-dialog-heading button",".scene-change",".header-actions button",".research-fit",
    ".thread-search button",".preference-groups summary",".settings-card .danger",
    "[data-safe-focus]",".research-map-pin",
  ];
  for(let i=0; i<96; i++) {
    if(i%16===0) {
      const [width,height]=[[1280,800],[320,568],[1440,820],[390,844],[667,355],[1200,680]][i/16];
      await page.setViewportSize({width,height});
    } else if(i%9===0) {
      await page.keyboard.press("Escape");
    } else if(i%13===0) {
      await page.keyboard.press("Control+k");
    } else if(i%11===0 && await page.evaluate(()=>history.state?.homeMatch?.index>0)) {
      await page.goBack();
    } else {
      const modal=page.locator("dialog:modal").last();
      const root=await modal.count()?modal:page.locator(".workspace");
      const choices = await root.locator(safe.join(",")).evaluateAll(nodes => nodes.flatMap(el => {
        if (el.matches(":disabled") || !el.checkVisibility({visibilityProperty:true}) ||
            !el.getClientRects().length || el.closest("[hidden]") ||
            (!el.matches("summary") && el.closest("details:not([open])"))) return [];
        const rect = el.getBoundingClientRect();
        const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
        if (!el.contains(document.elementFromPoint(x,y)) || el.closest("dialog:not([open])")) return [];
        return [{x,y,tag:el.getAttribute("aria-label")??el.className.toString()}];
      }));
      if (!choices.length) { await page.keyboard.press("Escape"); continue; }
      const fresh = choices.filter(c=>!seen.has(c.tag));
      const group = fresh.length?fresh:choices;
      const chosen=group[pick(group.length)];
      await page.mouse.click(chosen.x, chosen.y);
      clicks++;
      seen.add(chosen.tag);
    }
    await page.evaluate(() => new Promise<void>(done => requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
    expect(await page.locator("dialog:modal").count()).toBeLessThanOrEqual(1);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
    expect(errors).toEqual([]);
    expect(writes).toEqual([]);
  }
  console.log("mixed actions",clicks,"clicks",seen.size,"control variants");
  expect(clicks).toBeGreaterThan(44);
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("searchbox")).toBeFocused();
});
