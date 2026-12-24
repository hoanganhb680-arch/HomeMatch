import {test, expect, type Page} from "@playwright/test";

const button = (p: Page, name: string) => p.getByRole("button", {name, exact:true});
const input = (p: Page) => p.getByRole("textbox", {name:"Nhu cầu thuê nhà"});
const active = (p: Page) => p.locator(".thread-link[aria-current=true]");
async function create(p: Page) {
  const posted = p.waitForResponse(r => r.url().endsWith("/conversations") && r.request().method() === "POST");
  await button(p, "Chat mới").click();
  const {id} = await (await posted).json();
  await expect(active(p)).toHaveAttribute("data-thread-id", id);
  await expect(input(p)).toBeEnabled();
  return id as string;
}
test.beforeEach(async ({page}) => {
  await page.goto("/");
  await page.getByLabel("Mật khẩu", {exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await button(page, "Đăng nhập").click();
  await expect(button(page,"Chat mới")).toBeEnabled();
});
test("browser Back and Forward restore chat, profile and drafts without writes", async ({page}) => {
  const a = await create(page);
  await input(page).fill("Ghi chú nháp A");
  const b = await create(page);
  await input(page).fill("Ghi chú nháp B");
  const writes: string[] = [];
  page.on("request", r => {if (r.method() !== "GET") writes.push(r.method())});
  await button(page,"Hồ sơ").click();
  await button(page,"Xem lịch sử thay đổi").click();
  await expect(button(page,"Về hồ sơ")).toBeVisible();
  await page.goBack();
  await expect(button(page,"Về trò chuyện")).toBeVisible();
  await page.goBack();
  await expect(button(page,"Về trò chuyện")).toBeHidden();
  await expect(input(page)).toHaveValue("Ghi chú nháp B");
  await page.goBack();
  await expect(active(page)).toHaveAttribute("data-thread-id", a);
  await expect(input(page)).toHaveValue("Ghi chú nháp A");
  await page.goForward();
  await expect(active(page)).toHaveAttribute("data-thread-id", b);
  await expect(input(page)).toHaveValue("Ghi chú nháp B");
  expect(writes).toEqual([]);
});
test("mobile close followed by a different scope cannot reuse the prior editor", async ({page}) => {
  await create(page);
  await page.setViewportSize({width:390,height:844});
  await button(page,"Nhu cầu").click();
  await button(page,"Thêm tiêu chí").click();
  await button(page,"Ngân sách tối đa").click();
  const amount = page.getByLabel("Giá trị",{exact:true});
  await amount.fill("3485123");
  await button(page,"Đóng").click();
  await button(page,"Cuộc trò chuyện").click();
  await button(page,"Mặc định lâu dài").click();
  await expect(amount).toBeHidden();
  await expect(page.getByRole("dialog",{name:"Mặc định lâu dài"})).toBeVisible();
});
test("mobile Back exits the editor, then the sheet, then the thread", async ({page}) => {
  await create(page);
  await input(page).fill("bản A");
  await create(page);
  await input(page).fill("bản B");
  await page.setViewportSize({width:390,height:844});
  await button(page,"Nhu cầu").click();
  await button(page,"Thêm tiêu chí").click();
  await page.locator(".preference-choose").first().click();
  const back = page.getByRole("button",{name:/Quay lại hồ sơ/});
  await expect(back).toBeVisible();
  await page.goBack();
  await expect(button(page,"Thêm tiêu chí")).toBeVisible();
  await expect(back).toBeHidden();
  await page.goBack();
  await expect(page.locator("dialog:modal")).toHaveCount(0);
  await expect(input(page)).toHaveValue("bản B");
  await page.goBack();
  await expect(input(page)).toHaveValue("bản A");
});
test("a delayed new conversation cannot take over after the user left and returned", async ({page}) => {
  const id = await create(page);
  let release!: () => void;
  const late = new Promise<void>(resolve => {release = resolve;});
  await page.route("**/api/v1/conversations", async route => {
    if (route.request().method() !== "POST") return route.continue();
    const response = await route.fetch();
    await late;
    await route.fulfill({response});
  });
  const created = page.waitForResponse(r => r.url().endsWith("/conversations") && r.request().method()==="POST");
  try {
    await button(page,"Chat mới").click();
    await button(page,"Cài đặt bộ nhớ").click();
    await button(page,"Về trò chuyện").click();
  } finally { release(); }
  const next = (await (await created).json()).id;
  await expect(page.locator('[data-thread-id="' + next + '"]')).toBeVisible();
  await expect(active(page)).toHaveAttribute("data-thread-id",id);
});

test("dismiss a destructive preview by Back or Escape without replaying a mutation", async ({page}) => {
  await create(page);
  const writes: string[] = [];
  page.on("request", r => {if (r.method() !== "GET") writes.push(r.method())});
  await button(page,"Cài đặt bộ nhớ").click();
  await button(page,"Xóa bộ nhớ dài hạn").click();
  await expect(button(page,"Hủy")).toBeFocused();
  await page.goBack();
  await expect(button(page,"Xác nhận xóa")).toBeHidden();
  await expect(page.getByRole("switch")).toBeVisible();
  await page.goBack();
  await expect(input(page)).toBeVisible();
  await page.goForward();
  await expect(page.getByRole("switch")).toBeVisible();
  await page.goForward();
  await expect(button(page,"Xác nhận xóa")).toBeHidden();
  await button(page,"Xóa bộ nhớ dài hạn").click();
  await page.keyboard.press("Escape");
  await expect(page.locator("dialog:modal")).toHaveCount(0);
  await button(page,"Về trò chuyện").click();
  await expect(input(page)).toBeEnabled();
  expect(writes).toEqual([]);
});

test("rapid duplicate clicks and browser history leave exactly one chat and one stored message", async ({page}) => {
  const errors: string[] = [];
  const posts: string[] = [];
  page.on("pageerror", e => errors.push(e.name));
  page.on("request", r => { if (r.method()==="POST") posts.push(new URL(r.url()).pathname); });
  await button(page,"Chat mới").dblclick();
  await expect(input(page)).toBeEnabled();
  const id = await active(page).getAttribute("data-thread-id");
  await input(page).fill("Xin chào");
  await input(page).press("Enter");
  await input(page).press("Enter");
  await expect(page.getByRole("log").getByText("Xin chào", {exact:true})).toHaveCount(1);
  await button(page,"Hồ sơ").click();
  await button(page,"Xem lịch sử thay đổi").click();
  await page.goBack();
  await page.goBack();
  await expect(input(page)).toBeEnabled();
  await page.reload();
  await expect(page.getByRole("log").getByText("Xin chào", {exact:true})).toHaveCount(1);
  expect(posts.filter(path => path.endsWith("/conversations"))).toHaveLength(1);
  expect(posts.filter(path => path.endsWith("/" + id + "/messages:stream"))).toHaveLength(1);
  expect(errors).toEqual([]);
});

test("chat navigation still works when storage quota is exhausted", async ({page}) => {
  const id = await create(page);
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.name));
  await page.evaluate(() => {
    Storage.prototype.setItem = () => {throw new DOMException("Full", "QuotaExceededError");};
  });
  await input(page).fill("Bản nháp trong tab");
  const second = await create(page);
  expect(second).not.toBe(id);
  await page.locator('[data-thread-id="' + id + '"]').click();
  await expect(input(page)).toHaveValue("Bản nháp trong tab");
  await button(page,"Đối chiếu tin thuê").click();
  await page.getByLabel("Khu vực muốn thuê").fill("Khu dân cư ven sông");
  await expect(page.getByLabel("Khu vực muốn thuê")).toHaveValue("Khu dân cư ven sông");
  expect(errors).toEqual([]);
});

test("a long-term draft never redirects a new edit from the current profile tab", async ({page}) => {
  await create(page);
  await button(page, "Hồ sơ").click();
  const scope = page.getByRole("combobox",{name:"Phạm vi",exact:true});
  await button(page, "Mặc định").click();
  await button(page, "Thêm tiêu chí").click();
  await page.getByRole("dialog").getByRole("button",{name:"Ngân sách tối đa",exact:true}).click();
  // Tabs filter the display. Writing a default still requires an explicit choice.
  await expect(scope).toHaveValue("CURRENT_SEARCH");
  await expect(page.getByText(/Lần sửa này chỉ áp dụng/)).toBeVisible();
  await scope.selectOption("PERSISTENT");
  await page.getByLabel("Giá trị",{exact:true}).fill("3710000");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button(page, "Hiện tại").click();
  await button(page, "Thêm tiêu chí").click();
  await page.getByRole("dialog").getByRole("button",{name:"Ngân sách tối đa",exact:true}).click();
  await expect(scope).toHaveValue("CURRENT_SEARCH");
  await expect(page.getByLabel("Giá trị",{exact:true})).toHaveValue("");
  await scope.selectOption("PERSISTENT");
  await expect(page.getByLabel("Giá trị",{exact:true})).toHaveValue("3710000");
});
