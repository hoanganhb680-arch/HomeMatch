import {test,expect, type Page} from "@playwright/test";

const action = (page:Page, name:string) => page.getByRole("button",{name,exact:true});
test.beforeEach(async ({page}) => {
  await page.goto("/");
  await page.getByLabel("Tài khoản").fill("binh");
  await page.getByLabel("Mật khẩu",{exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await action(page,"Đăng nhập").click();
  await action(page,"Chat mới").click();
  await expect(page.getByRole("textbox",{name:"Nhu cầu thuê nhà"})).toBeEnabled();
});

test("every catalog control opens its own editor and exits without a write", async ({page}) => {
  test.setTimeout(100_000);
  const writes:string[] = [], errors:string[] = [];
  page.on("request",r => {if (r.method() !== "GET") writes.push(r.method())});
  page.on("pageerror",e => errors.push(e.name));
  const {fields} = await (await page.request.get("/api/v1/preferences/catalog")).json();
  await action(page,"Hồ sơ").click();
  const panel = page.locator("#profile-panel");
  const rows = panel.locator(".profile-row");
  await expect(rows).toHaveCount(fields.length);
  const groups = panel.locator(".preference-groups > details");
  for (const group of await groups.all()) {
    if (!(await group.evaluate(node => node.hasAttribute("open")))) await group.locator("summary").click();
  }
  const seen = new Set<string>();
  for (let i = 0; i < fields.length; i++) {
    const row = rows.nth(i);
    const name = await row.locator(".preference-row-copy small").innerText();
    await row.click();
    await expect(page.locator(".preference-field-heading h3")).toHaveText(name);
    seen.add(name);
    const operation = page.getByRole("combobox",{name:"Thao tác"});
    for (const value of await operation.locator("option:enabled").evaluateAll(nodes => nodes.map(n => (n as HTMLOptionElement).value))) {
      await operation.selectOption(value);
      await expect(operation).toHaveValue(value);
    }
    await action(page,"Bỏ bản nháp").click();
    await expect(page.locator("dialog:modal")).toHaveCount(0);
  }
  console.log("catalog controls", fields.length, "distinct labels", seen.size);
  expect([...seen].sort()).toEqual([...new Set(fields.map((f:{label:string})=>f.label))].sort());
  expect(errors).toEqual([]);
  expect(writes).toEqual([]);
});

test("mixed mobile, desktop, keyboard and browser navigation keeps drafts and actions isolated", async ({page}) => {
  const errors:string[] = [], writes:string[] = [];
  page.on("request",r => {if (r.method() !== "GET") writes.push(r.method())});
  page.on("pageerror",e => errors.push(e.name));
  const click = (name:string) => action(page,name).click();
  const box = page.getByRole("textbox",{name:"Nhu cầu thuê nhà"});
  const draft = "Bản nháp ạ 🙂 " + "x".repeat(3900);
  await box.fill(draft);
  await click("Đối chiếu tin thuê");
  await page.getByLabel("Khu vực muốn thuê").fill("Chưa gửi yêu cầu");
  await page.getByLabel("Nội dung tin đăng").fill("Bản đối chiếu chưa gửi");
  await click("Cài đặt bộ nhớ");
  await click("Xóa bộ nhớ dài hạn");
  await click("Hủy");
  await page.goBack();
  await expect(page.getByLabel("Nội dung tin đăng")).toHaveValue("Bản đối chiếu chưa gửi");
  await expect(page.getByLabel("Khu vực muốn thuê")).toHaveValue("Chưa gửi yêu cầu");
  await click("Về hồ sơ");
  for (const [width,height] of [[320,568],[1440,840],[667,360],[1200,680],[390,844]]) {
    await page.setViewportSize({width,height});
    await expect(page.locator("#search-panel")).toBeVisible({visible: width>=1200});
    await page.keyboard.press("Control+k");
    const search = page.getByRole("searchbox");
    await expect(search).toBeFocused();
    await search.fill("🌿 + # & 12/5");
    await search.clear();
    if (width<1200) await page.keyboard.press("Escape");
    await click("Hồ sơ");
    await click("Thêm tiêu chí");
    await page.locator(".preference-choose").first().click();
    await page.keyboard.press("Escape");
    if (width<1200) await page.keyboard.press("Escape");
    else await click("Về trò chuyện");
    await expect(box).toHaveValue(draft);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    await click("Chế độ tối");
  }
  await page.reload();
  await expect(box).toHaveValue(draft);
  expect(errors).toEqual([]);
  expect(writes).toEqual([]);
});
