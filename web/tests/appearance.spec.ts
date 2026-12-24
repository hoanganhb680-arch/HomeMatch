import {test, expect} from "@playwright/test";

test("theme, keyboard history, modal focus and draft persist together", async ({page}) => {
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.goto("/");
  await page.getByLabel("Mật khẩu", {exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  const button = (name:string) => page.getByRole("button",{name, exact:true});
  await button("Đăng nhập").click();
  await button("Chat mới").click();
  const input = page.getByRole("textbox",{name:"Nhu cầu thuê nhà"});
  await expect(input).toBeFocused();
  await input.fill("Giữ bản nháp qua lần đổi màu");
  await button("Chế độ tối").click();
  await expect(page.locator(".workspace")).toHaveAttribute("data-tone","night");
  await expect(page.locator(".neighborhood")).toBeVisible();
  await expect(page.locator(".neighborhood").evaluate(el => el.getAnimations({subtree:true}).filter(a=>a.playState==="running").length)).resolves.toBe(0);
  await button("Cuộc trò chuyện").click();
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("searchbox")).toBeFocused();
  await page.reload();
  await expect(button("Chế độ tối")).toHaveAttribute("aria-pressed","true");
  await expect(input).toHaveValue("Giữ bản nháp qua lần đổi màu");
  for (const width of [1280,768,390,320]) {
    await page.setViewportSize({width,height:780});
    await expect(input).toBeVisible();
    await button("Hồ sơ").click();
    if (width < 1200) {
      const sheet = page.getByRole("dialog",{name:"Xem lại nhu cầu"});
      await expect(sheet).toBeVisible();
      await page.keyboard.press("Control+k");
      await expect(sheet).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(sheet).toBeHidden();
    } else {
      await button("Về trò chuyện").click();
    }
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(width);
    await expect(input).toHaveValue("Giữ bản nháp qua lần đổi màu");
  }
  await button("Chế độ tối").click();
  await expect(page.locator(".workspace")).toHaveAttribute("data-tone","day");
  await button("Cuộc trò chuyện").click();
  await button("Thoát").click();
  await expect(page.getByLabel("Mật khẩu",{exact:true})).toBeVisible();
  expect(await page.evaluate(()=>Object.keys(sessionStorage).filter(k => k.startsWith("homematch-unsent:")))).toEqual([]);
});

test("theme changes finish cleanly even with repeated clicks while typing", async ({page}) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.emulateMedia({reducedMotion:"no-preference"});
  await page.goto("/");
  await page.getByLabel("Mật khẩu", {exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();
  await page.getByRole("button",{name:"Chat mới",exact:true}).click();
  const draft = page.getByRole("textbox",{name:"Nhu cầu thuê nhà"});
  await draft.fill("Tìm nơi ở");
  const toggle = page.getByRole("button",{name:"Chế độ tối"});
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-pressed","true");
  await expect.poll(() => page.locator(".workspace").evaluate(el =>
    el.getAnimations().filter(a => a.playState === "running").length)).toBe(0);
  await toggle.dblclick();
  await expect.poll(() => page.locator(".workspace").evaluate(el =>
    el.getAnimations().filter(a => a.playState === "running").length)).toBe(0);
  await expect(toggle).toHaveAttribute("aria-pressed","true");
  await expect(draft).toHaveValue("Tìm nơi ở");
  await expect(page.getByRole("button",{name:"Gửi",exact:true})).toBeEnabled();
  expect(errors).toEqual([]);
});

test("changing the welcome scene preserves draft, theme and keyboard access", async ({page}) => {
  await page.goto("/");
  await page.getByLabel("Mật khẩu", {exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  const button = (name:string) => page.getByRole("button",{name,exact:true});
  await button("Đăng nhập").click();
  await button("Chat mới").click();
  await expect(page.locator(".lakeside")).toBeVisible();
  await expect.poll(() => page.evaluate(() => performance.getEntriesByType("resource")
    .some(item => item.name.endsWith("/images/lakeside.webp")))).toBe(true);
  const draft = page.getByRole("textbox",{name:"Nhu cầu thuê nhà"});
  await draft.fill("Căn hộ có nhiều ánh sáng");
  await button("Đổi cảnh").click();
  await expect(page.locator("svg.neighborhood")).toBeVisible();
  await page.reload();
  await expect(page.locator("svg.neighborhood")).toBeVisible();
  await button("Đổi cảnh").focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(".lakeside")).toBeVisible();
  await expect(draft).toHaveValue("Căn hộ có nhiều ánh sáng");
  for (const [width,height] of [[1440,850],[768,1024],[390,844],[320,568],[667,375]]) {
    await page.setViewportSize({width,height});
    await expect(button("Đổi cảnh")).toBeInViewport({ratio:.95});
    await expect(button("Gửi")).toBeInViewport({ratio:.95});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(width);
  }
});
