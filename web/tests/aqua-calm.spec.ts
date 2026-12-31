import { signInFromHome } from "./sign-in";
import { expect, test, type Page } from "@playwright/test";

async function login(page: Page) {
  await signInFromHome(page);
  await expect(page.getByRole("heading", { name: "Tìm nhà của bạn" })).toBeVisible();
}

async function create(page: Page) {
  const posted = page.waitForResponse(response => response.url().endsWith("/api/v1/conversations") &&
    response.request().method() === "POST");
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  const response = await posted;
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  await expect(page.locator("button[data-thread-id=" + JSON.stringify(data.id) + "]")).toHaveAttribute("aria-current", "true");
  return data as { id: string; search_id: string; title: string };
}

test("damaged active request cannot trap the composer or replay into another search", async ({page}) => {
  await login(page);
  const thread = await create(page);
  await page.evaluate(({id}) => {
    sessionStorage.setItem("homematch-active-request:an/" + id, JSON.stringify({
      threadId: id, requestId: null, searchId: crypto.randomUUID(), content: "old",
    }));
  }, thread);
  await page.reload();
  await expect(page.locator("button[data-thread-id=" + JSON.stringify(thread.id) + "]")).toHaveAttribute("aria-current", "true");
  await page.getByRole("textbox", {name:"Nhu cầu thuê nhà"}).fill("Bản mới");
  await expect(page.getByRole("button", {name:"Gửi", exact:true})).toBeEnabled({timeout:3500});
  await expect(page.getByRole("button", {name:"Kết nối lại"})).toHaveCount(0);
});

test("sign out clears uncertain sends even from inactive threads", async ({page}) => {
  await login(page);
  const thread = await create(page);
  const marker = "Nháp mất mạng " + crypto.randomUUID();
  await page.route("**/conversations/" + thread.id + "/messages:stream", route => route.abort());
  await page.getByRole("textbox", {name:"Nhu cầu thuê nhà"}).fill(marker);
  await page.getByRole("button", {name:"Gửi", exact:true}).click();
  await expect(page.getByRole("button", {name:"Kết nối lại"})).toBeVisible();
  await create(page);
  await page.reload();
  expect(await page.evaluate(() => JSON.stringify(sessionStorage))).toContain(marker);
  await page.getByRole("button", {name:"Thoát", exact:true}).click();
  await expect(page.getByRole("button", {name:"Đăng nhập", exact:true})).toBeVisible();
  expect(await page.evaluate(() => JSON.stringify(sessionStorage))).not.toContain(marker);
});

async function openSearches(page: Page) {
  const toggle = page.getByRole("button", { name: "Cuộc trò chuyện", exact: true });
  if (await toggle.getAttribute("aria-expanded") !== "true") await toggle.click();
}

async function editBudget(page: Page, search: string, value: number, scope = "CURRENT_SEARCH") {
  const path = "/api/v1/preferences?search_id=" + search;
  const { versions } = await (await page.request.get(path)).json();
  const response = await page.request.patch(path, { data: {
    operation_id: crypto.randomUUID(), scope, expected_versions: versions,
    operations: [{ op: "SET", field: "budget.max", value }],
  } });
  expect(response.ok()).toBeTruthy();
}

for (const [status, code] of [[409, "RUN_ACTIVE"], [429, "QUEUE_FULL"], [422, "INVALID_INPUT"]] as const) {
  test(`definitive ${code} keeps unsent text editable and never replays it on reload`, async ({page}) => {
    await login(page);
    const thread = await create(page);
    const composer = page.getByRole("textbox", {name: "Nhu cầu thuê nhà"});
    const send = page.getByRole("button", {name: "Gửi", exact: true});
    const path = "**/conversations/" + thread.id + "/messages:stream";
    const sent: string[] = [];
    await page.route(path, async route => {
      sent.push(route.request().postDataJSON().content);
      await route.fulfill({status, json: {status: code}});
    });
    await composer.fill("Tìm giúp mình một căn nhỏ");
    await send.click();
    await expect(composer).toHaveValue("Tìm giúp mình một căn nhỏ", {timeout: 3000});
    await expect(send).toBeEnabled();
    await composer.fill("Bản nháp sửa sau khi bị từ chối");
    await page.reload();
    await expect(composer).toHaveValue("Bản nháp sửa sau khi bị từ chối");
    await expect(send).toBeEnabled();
    await expect(page.getByRole("button", {name:"Kết nối lại"})).toHaveCount(0);
    expect(sent).toEqual(["Tìm giúp mình một căn nhỏ"]);
    expect((await (await page.request.get("/api/v1/conversations/" + thread.id)).json()).messages).toEqual([]);
  });
}

test("rejected send never overwrites the next draft typed during transport", async ({page}) => {
  await login(page);
  const thread = await create(page);
  const composer = page.getByRole("textbox", {name:"Nhu cầu thuê nhà"});
  const send = page.getByRole("button", {name:"Gửi", exact:true});
  let release!: () => void;
  const wait = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/conversations/" + thread.id + "/messages:stream", async route => {
    await wait;
    await route.fulfill({status:409, json:{status:"RUN_ACTIVE"}});
  });
  await composer.fill("Bản nháp thứ nhất");
  await send.click();
  await composer.fill("Ý định mới");
  release();
  await expect(send).toBeEnabled({timeout:3000});
  await expect(composer).toHaveValue("Ý định mới");
  await expect(page.locator(".composer .retry").getByText("Bản nháp thứ nhất", {exact:true})).toBeVisible();
  await page.reload();
  await expect(composer).toHaveValue("Ý định mới");
  await expect(page.locator(".composer .retry").getByText("Bản nháp thứ nhất", {exact:true})).toBeVisible();
  await composer.clear();
  await expect(composer).toHaveValue("Bản nháp thứ nhất");
  await expect(page.locator(".composer .retry").getByText("Bản nháp thứ nhất", {exact:true})).toHaveCount(0);
  await page.getByRole("button", {name:"Thoát", exact:true}).click();
  await expect(page.getByRole("button", {name:"Đăng nhập", exact:true})).toBeVisible();
  expect(await page.evaluate(() => Object.keys(sessionStorage).filter(
    key => key.startsWith("homematch-rejected:") || key.startsWith("homematch-unsent:")
  ))).toHaveLength(0);
});

test("a delayed Stop receipt never blocks stopping the next run", async ({page}) => {
  await login(page);
  const thread = await create(page);
  const input = page.getByRole("textbox", {name:"Nhu cầu thuê nhà"});
  const send = page.getByRole("button", {name:"Gửi", exact:true});
  const stop = page.getByRole("button", {name:"Dừng", exact:true});
  let resumeFirst!: () => void, resumeSecond!: () => void, finishStop!: () => void;
  const streams = [
    new Promise<void>(r => { resumeFirst = r; }),
    new Promise<void>(r => { resumeSecond = r; }),
  ];
  const pause = new Promise<void>(r => { finishStop = r; });
  const ids: string[] = [];
  const cancelled: string[] = [];
  await page.route("**/conversations/" + thread.id + "/messages:stream", async route => {
    const response = await route.fetch();
    const frame = (await response.text()).split("\n").find(line => line.startsWith("data:"));
    ids.push(JSON.parse(frame!.slice(5)).run_id);
    await streams[ids.length - 1];
    await route.fulfill({response}).catch(() => undefined);
  });
  await page.route("**/runs/*:cancel", async route => {
    const response = await route.fetch();
    cancelled.push((await response.json()).run_id);
    if (cancelled.length === 1) await pause;
    await route.fulfill({response});
  });
  try {
    for (let turn = 1; turn <= 2; turn++) {
      await input.fill("Chào lần " + turn);
      await send.click();
      await expect.poll(() => ids.length).toBe(turn);
      await stop.click();
      await expect.poll(() => cancelled.length, {timeout:3000}).toBe(turn);
      if (turn === 1) resumeFirst();
    }
    expect(cancelled).toEqual(ids);
    expect(new Set(ids).size).toBe(2);
  } finally {
    resumeFirst();
    resumeSecond();
    finishStop();
  }
});

test("flat conversation history and keyboard drafts", async ({ page }) => {
  await page.route("**/api/v1/conversations", async route => {
    if (route.request().method() === "GET") await route.fulfill({ json: { conversations: [] } });
    else await route.continue();
  }, { times: 1 });
  await login(page);
  await page.getByRole("button", { name: "Trợ lý Miu AI", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Nhu cầu thuê nhà" })).toBeEditable();
  await expect(page.getByRole("button", { name: "Mặc định lâu dài" })).toBeHidden();

  const first = await create(page);
  const box = page.getByRole("textbox", { name: "Nhu cầu thuê nhà" });
  await expect(box).toBeFocused();
  await box.fill("Tôi muốn ở gần trường");
  await box.press("Shift+Enter");
  await expect(box).toHaveValue("Tôi muốn ở gần trường\n");
  await box.dispatchEvent("compositionstart");
  await box.press("Enter");
  await box.dispatchEvent("compositionend");
  await expect(box).toHaveValue("Tôi muốn ở gần trường\n\n");
  await expect(page.getByRole("log").locator("article")).toHaveCount(0);

  const second = await create(page);
  expect(second.search_id).not.toBe(first.search_id);
  await openSearches(page);
  await page.locator("button[data-thread-id=" + JSON.stringify(first.id) + "]").click();
  await expect(box).toHaveValue("Tôi muốn ở gần trường\n\n");
  await box.fill("Xin chào");
  await box.press("Enter");
  await expect(page.getByRole("log").getByText("Xin chào", { exact: true })).toBeVisible();

  const otherSearch = await create(page);
  expect(otherSearch.search_id).not.toBe(first.search_id);
  await expect(box).toHaveValue("");
});

test("lost SSE before its first event recovers the receipt for the right search", async ({ page }) => {
  await login(page);
  const first = await create(page);
  const other = await create(page);
  let resolveStream!: () => void;
  let streamAccepted!: () => void;
  const release = new Promise<void>(resolve => { resolveStream = resolve; });
  const accepted = new Promise<void>(resolve => { streamAccepted = resolve; });
  let sent = 0;
  await page.route("**/api/v1/conversations/" + other.id + "/messages:stream", async route => {
    const response = await route.fetch();
    expect(response.ok()).toBeTruthy();
    sent++;
    streamAccepted();
    await release;
    await route.abort();
  });
  await page.getByRole("textbox", { name: "Nhu cầu thuê nhà" }).fill("Ngân sách tối đa 4 triệu");
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
  try {
    await accepted;
    await openSearches(page);
    await page.locator("button[data-thread-id=" + JSON.stringify(first.id) + "]").click();
    const recovered = page.waitForResponse(response => response.url().includes(other.id + "/runs/by-request/"));
    resolveStream();
    expect((await recovered).ok()).toBeTruthy();
    await expect(page.getByText("Đã cập nhật hồ sơ.", { exact: true })).toBeHidden();
    await expect(page.getByText("4.000.000 đ/tháng", { exact: true })).toBeHidden();
    await openSearches(page);
    await page.locator("button[data-thread-id=" + JSON.stringify(other.id) + "]").click();
    await expect(page.getByText("Đã cập nhật hồ sơ.", { exact: true })).toBeVisible();
    await expect(page.getByText("4.000.000 đ/tháng", { exact: true })).toBeVisible();
    await expect(page.getByRole("log").getByText("Ngân sách tối đa 4 triệu", { exact: true })).toHaveCount(1);
    const { versions } = await (await page.request.get("/api/v1/preferences?search_id=" + other.search_id)).json();
    expect(versions.current_search).toBe(1);
    expect(sent).toBe(1);
  } finally {
    resolveStream();
  }
});

test("stale restore requires a new preview and explicit confirmation", async ({ page }) => {
  await login(page);
  const { search_id } = await create(page);
  await editBudget(page, search_id, 4_000_000);
  await editBudget(page, search_id, 4_500_000);
  await page.getByRole("button", { name: "Xem lịch sử thay đổi" }).click();
  await page.getByRole("button", { name: "Khôi phục", exact: true }).first().click();
  const modal = page.getByRole("dialog", { name: "Xem trước khôi phục" });
  await expect(modal.getByRole("button", { name: "Đóng", exact: true }).last()).toBeFocused();
  const confirm = modal.getByRole("button", { name: "Xác nhận khôi phục", exact: true });
  await expect(confirm).toBeEnabled();
  await editBudget(page, search_id, 5_000_000);
  await confirm.click();
  await expect(modal.getByRole("alert")).toContainText("Hồ sơ vừa thay đổi");
  await expect(confirm).toBeEnabled();
  await expect(modal.getByText("5.000.000 đ/tháng", { exact: true }).first()).toBeVisible();
  expect((await (await page.request.get("/api/v1/preferences?search_id=" + search_id)).json()).versions.current_search).toBe(3);
  await confirm.click();
  await expect(page.getByText("Đã khôi phục nhu cầu.", { exact: true })).toBeVisible();
  expect((await (await page.request.get("/api/v1/preferences?search_id=" + search_id)).json()).versions.current_search).toBe(4);
});

test("mobile sheet keeps editing inside one dialog and restores focus", async ({ page }) => {
  await login(page);
  const { search_id } = await create(page);
  await editBudget(page, search_id, 4_000_000);
  await page.reload();
  for (const size of [{ width: 1440, height: 960 }, { width: 1280, height: 800 }, { width: 768, height: 1024 },
    { width: 390, height: 844 }, { width: 360, height: 800 }, { width: 320, height: 800 }]) {
    await page.setViewportSize(size);
    const heading = page.getByRole("heading", { name: "Tìm nhà của bạn" });
    await expect(heading).toBeVisible();
    const width = await page.evaluate(() => ({ page: document.documentElement.scrollWidth, view: innerWidth }));
    expect(width.page).toBeLessThanOrEqual(width.view);
    const trigger = page.getByRole("button", { name: "Nhu cầu", exact: true });
    if (size.width < 1200) {
      await trigger.click();
      const sheet = page.getByRole("dialog", { name: "Nhu cầu", exact: true });
      await expect(sheet.getByText("4.000.000 đ/tháng", { exact: true })).toBeVisible();
      const row = sheet.getByRole("button", { name: /Ngân sách tối đa.*Sửa/ });
      await expect.poll(() => row.evaluate(element => Math.round(
        element.getBoundingClientRect().left - element.closest("dialog")!.getBoundingClientRect().left,
      ))).toBeGreaterThanOrEqual(12);
      await sheet.getByRole("button", { name: /Ngân sách tối đa.*Sửa/ }).click();
      await expect(sheet.getByLabel("Giá trị", { exact: true })).toBeVisible();
      await expect(page.locator("dialog:modal")).toHaveCount(1);
      await sheet.getByRole("button", { name: /Quay lại hồ sơ/ }).click();
      await page.keyboard.press("Escape");
      await expect(sheet).toBeHidden();
      await expect(trigger).toBeFocused();
    } else {
      await expect(page.getByText("4.000.000 đ/tháng", { exact: true })).toBeVisible();
    }
  }
  const box = page.getByRole("textbox", { name: "Nhu cầu thuê nhà" });
  await box.fill("Xin chào");
  await box.press("Enter");
  await expect(box).toHaveValue("Xin chào\n");
  await expect(page.getByRole("log").locator("article")).toHaveCount(0);
});


test("a stale dashboard cannot create a search under the cookie of another account", async ({ page }) => {
  await login(page);
  await expect(page.getByRole("button", { name: "Chat mới", exact: true })).toBeEnabled();
  const response = await page.request.post("/api/v1/auth/login", { data: {
    account: "binh", password: process.env.DEMO_PASSWORD ?? "homematch-demo",
  } });
  expect(response.ok()).toBeTruthy();
  const path = "/api/v1/conversations";
  const previous = (await (await page.request.get(path)).json()).conversations.length;
  const mismatch = page.waitForResponse(reply => reply.url().endsWith(path) && reply.request().method() === "POST");
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  expect((await mismatch).status()).toBe(409);
  const actual = await (await page.request.get(path)).json();
  expect(actual.conversations.length).toBe(previous);
  await expect(page.getByRole("complementary", { name: "Cuộc trò chuyện", exact: true })
    .getByText("Bình", { exact: false })).toBeVisible();

  // Complete the second account's initial thread load before invalidating its
  // cookie. Otherwise a pending GET can redirect to login before the click.
  await page.getByRole("button", { name: "Trợ lý Miu AI", exact: true }).click();
  await expect(page.getByRole("textbox", {name: "Nhu cầu thuê nhà"})).toBeEnabled();
  await page.request.post("/api/v1/auth/logout");
  await page.getByRole("button", { name: "Chat mới", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Đăng nhập" })).toBeVisible();
});


test("returning to a thread preserves the reading position and offers the new message", async ({ page }) => {
  await login(page);
  const original = await create(page);
  await page.route("**/api/v1/conversations/" + original.id, async route => {
    const reply = await route.fetch();
    const thread = await reply.json();
    const older = Array.from({ length: 18 }, (_, index) => ({
      id: "older-" + index, role: index % 2 ? "assistant" : "user",
      text: "Nội dung đã đọc " + index, created_at: index,
    }));
    await route.fulfill({ response: reply, json: { ...thread, messages: [...older, ...thread.messages] } });
  });
  await page.reload();
  const feed = page.getByRole("region", { name: "Tin nhắn" });
  await expect(feed.getByText("Nội dung đã đọc 17", { exact: true })).toBeVisible();
  await expect.poll(() => feed.evaluate(div => div.scrollTop)).toBeGreaterThan(0);
  await feed.evaluate(div => { div.scrollTop = 0; });
  await expect.poll(() => page.evaluate(({ id }) => JSON.parse(
    sessionStorage.getItem("homematch-chat-scroll:an/" + id) ?? "null",
  )?.following, original)).toBe(false);

  await create(page);
  const response = await page.request.post("/api/v1/conversations/" + original.id + "/messages:stream", {
    data: { request_id: crypto.randomUUID(), content: "Xin chào" },
  });
  expect(response.ok()).toBeTruthy();
  await openSearches(page);
  await page.locator("button[data-thread-id=" + JSON.stringify(original.id) + "]").click();
  await expect(page.getByRole("button", { name: "Tin nhắn mới", exact: true })).toBeVisible();
  expect(await feed.evaluate(div => div.scrollTop)).toBeLessThan(64);
  await page.getByRole("button", { name: "Tin nhắn mới", exact: true }).click();
  await expect.poll(() => feed.evaluate(div => div.scrollHeight - div.clientHeight - div.scrollTop)).toBeLessThan(64);
});

test("the first free-form message creates its own conversation", async ({ page }) => {
  await page.route("**/api/v1/conversations", route => route.request().method() === "GET"
    ? route.fulfill({ json: { conversations: [] } }) : route.continue(), { times: 1 });
  await login(page);
  await page.getByRole("button", { name: "Trợ lý Miu AI", exact: true }).click();
  const box = page.getByRole("textbox", { name: "Nhu cầu thuê nhà" });
  const content = "Mình làm ca đêm, muốn xem một căn nhỏ quanh cầu Thị Nghè.";
  await expect(box).toBeEditable();
  await box.fill(content);
  const stream = page.waitForRequest(request => request.url().endsWith("/messages:stream"));
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
  expect((await stream).postDataJSON().content).toBe(content);
  await expect(page.getByRole("log").getByText(content, { exact: true })).toBeVisible();
});

test("an unconfirmed request in another chat does not disable sending", async ({ page }) => {
  await login(page);
  const first = await create(page);
  const streamPath = "**/api/v1/conversations/" + first.id + "/messages:stream";
  await page.route(streamPath, route => route.abort());
  const composer = page.getByRole("textbox", { name: "Nhu cầu thuê nhà" });
  await composer.fill("Chào HomeMatch");
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
  await expect(page.getByRole("button", { name: "Kết nối lại" })).toBeVisible();
  const second = await create(page);
  await composer.fill("Mình muốn căn có chỗ học gần Phú Nhuận.");
  await expect(page.getByRole("button", { name: "Gửi", exact: true })).toBeEnabled();
  await composer.press("Enter");
  await expect(page.getByRole("log").getByText("Mình muốn căn có chỗ học gần Phú Nhuận.", { exact: true })).toBeVisible();
  const transcript = await page.request.get("/api/v1/conversations/" + second.id);
  expect((await transcript.json()).messages.filter((message: { role: string }) => message.role === "user")).toHaveLength(1);
});

test("desktop can search and collapse either panel while keeping the chat draft", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  const searchToggle = page.getByRole("button", { name: "Cuộc trò chuyện", exact: true });
  const profileToggle = page.getByRole("button", { name: "Nhu cầu", exact: true });
  const searchPanel = page.getByRole("complementary", { name: "Cuộc trò chuyện", exact: true });
  await expect(searchPanel).toBeVisible({ timeout: 3500 });
  await expect(searchPanel.getByRole("button", { name: "Mở cuộc trò chuyện hiện tại" })).toBeVisible();
  const created = await create(page);
  const thread = searchPanel.locator("button[data-thread-id=" + JSON.stringify(created.id) + "]");
  const label = "Căn gần ga Mây Lam";
  const composer = page.getByRole("textbox", { name: "Nhu cầu thuê nhà" });
  await composer.fill(label);
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
  await expect(thread).toContainText(label);
  const profile = page.getByRole("complementary", { name: "Nhu cầu", exact: true });
  await expect(profile).toBeVisible();
  await composer.fill("Mình muốn ở gần trường");
  const filter = page.getByRole("searchbox", { name: "Tìm cuộc trò chuyện" });
  await filter.fill("Không có cuộc trò chuyện này");
  await expect(searchPanel.getByText("Không tìm thấy cuộc trò chuyện.")).toBeVisible();
  await filter.fill("Mây Lam");
  await expect(thread).toBeVisible();
  await thread.click();
  await expect(thread).toHaveAttribute("aria-current", "true");
  await filter.clear();
  await expect(searchPanel.getByRole("heading", { name: "Lịch sử trò chuyện" })).toBeVisible();

  await profile.getByRole("button", { name: "Xem lại nhu cầu" }).click();
  await expect(page.getByRole("complementary", { name: "Xem lại nhu cầu" })).toBeVisible();
  await expect(composer).toBeVisible();
  await expect(composer).toHaveValue("Mình muốn ở gần trường");
  await profileToggle.click();
  await searchToggle.click();
  await expect(profileToggle).toHaveAttribute("aria-expanded", "false");
  await expect(searchPanel).toBeHidden();
  await expect(composer).toHaveValue("Mình muốn ở gần trường");
  await page.reload();
  await expect(searchToggle).toHaveAttribute("aria-expanded", "false");
  await expect(profileToggle).toHaveAttribute("aria-expanded", "false");
  await searchToggle.click();
  await profileToggle.click();
  await expect(searchPanel).toBeVisible();
  await expect(profile).toBeVisible();
});


for (const reducedMotion of ["no-preference", "reduce"] as const) {
  test(`mobile drawer restores keyboard focus with ${reducedMotion} motion`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.emulateMedia({ reducedMotion });
    await login(page);
    const trigger = page.getByRole("button", {name: "Cuộc trò chuyện", exact: true});
    await trigger.focus();
    await page.keyboard.press("Enter");
    const drawer = page.getByRole("dialog", {name: "Cuộc trò chuyện", exact: true});
    await expect(drawer).toBeVisible();
    expect(await drawer.evaluate(element => element.matches(":modal"))).toBe(true);
    const duration = await drawer.evaluate(element =>
      Math.max(...getComputedStyle(element).transitionDuration.split(",").map(parseFloat)),
    );
    if (reducedMotion === "reduce") expect(duration).toBeLessThan(.01);
    else expect(duration).toBeGreaterThanOrEqual(.18);
    await page.keyboard.press("Escape");
    await expect(trigger).toBeFocused();
    await expect(drawer).toBeHidden();
    await expect(trigger).toHaveAttribute("aria-expanded", "false");
  });
}

test("the rent input only inherits an explicit rental ceiling, never an all-in amount", async ({page}) => {
  await login(page);
  for (const basis of ["TOTAL_COST", "RENT_ONLY"] as const) {
    const {search_id} = await create(page);
    const path = "/api/v1/preferences?search_id=" + search_id;
    const {versions} = await (await page.request.get(path)).json();
    const receipt = await page.request.patch(path, {data:{
      operation_id: crypto.randomUUID(), scope:"CURRENT_SEARCH", expected_versions:versions,
      operations:[{op:"SET", field:"budget.max", value:3780000},
        {op:"SET", field:"budget.cost_scope", value:basis}],
    }});
    expect(receipt.ok()).toBeTruthy();
    await page.reload();
    await page.getByRole("button", {name:"Đối chiếu tin thuê", exact:true}).click();
    const input = page.getByLabel("Trần tiền thuê cả phòng");
    await expect(input).toHaveValue(basis === "TOTAL_COST" ? "" : "3780000");
    if (basis === "TOTAL_COST") {
      await input.fill("3120000");
      await expect(page.locator(".budget-context")).toContainText("3.780.000");
    }
    await page.getByRole("button",{name:"Mở cuộc trò chuyện hiện tại"}).click();
  }
});


test("resetting a bundled ceiling also restores its basis after a numeric edit", async ({page}) => {
  await login(page);
  const {search_id} = await create(page);
  const path = "/api/v1/preferences?search_id=" + search_id;
  const read = async () => (await page.request.get(path)).json();
  const initial = await read();
  const seed = await page.request.patch(path, {data:{
    operation_id:crypto.randomUUID(),scope:"CURRENT_SEARCH",expected_versions:initial.versions,
    operations:[{op:"SET",field:"budget.max",value:4280000,strength:"HARD"},
      {op:"SET",field:"budget.cost_scope",value:"RENT_ONLY"}],
  }});
  expect(seed.ok()).toBeTruthy();
  await page.reload();
  const row = page.getByRole("button", {name:/Ngân sách tối đa.*Sửa/});
  await row.click();
  const form = page.getByRole("dialog", {name:"Sửa hồ sơ"});
  await form.getByLabel("Giá trị", {exact:true}).fill("4370000");
  await form.getByRole("button", {name:"Lưu thay đổi"}).click();
  await expect(form).toBeHidden();
  const edited = await read();
  expect(edited.profile.items["budget.cost_scope"].value).toBe("RENT_ONLY");
  expect(edited.profile.items["budget.max"].value).toBe(4370000);
  await row.click();
  await form.getByLabel("Thao tác").selectOption("RESET_TO_DEFAULT");
  await expect(form.getByText(/Phạm vi chi phí đã lưu cùng mức này/)).toBeVisible();
  await form.getByRole("button", {name:"Lưu thay đổi"}).click();
  await expect(form).toBeHidden();
  await page.reload();
  const reset = await read();
  expect(reset.versions.persistent).toBe(initial.versions.persistent);
  expect(reset.profile.items).toEqual(initial.profile.items);
});
