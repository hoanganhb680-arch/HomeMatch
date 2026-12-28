import { expect, test, type Page } from "@playwright/test";

async function login(page: Page, account = "an") {
  await page.goto("/");
  await page.getByLabel("Tài khoản").fill(account);
  await page.getByLabel("Mật khẩu").fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page.getByRole("heading", { name: "Tìm nhà của bạn" })).toBeVisible();
}

test("chat commits a profile, form edits persist and a second account stays isolated", async ({ page, browser }) => {
  await login(page);
  const created = page.waitForResponse(response => response.url().endsWith("/api/v1/conversations")
    && response.request().method() === "POST");
  await page.getByRole("button", { name: "Chat mới" }).click();
  const { id, search_id } = await (await created).json();
  await page.getByRole("textbox", { name: "Nhu cầu thuê nhà" }).fill("Ngân sách tối đa 4 triệu");
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
  await expect(page.getByText("4.000.000 đ/tháng", { exact: true })).toBeVisible();
  await expect(page.getByText("Đã lưu thay đổi vào hồ sơ", { exact: true })).toBeVisible();
  const effective = await page.request.get("/api/v1/preferences?scope=effective&search_id=" + search_id);
  expect(effective.ok()).toBeTruthy();
  await expect(page.locator(".profile-row").filter({ hasText: "4.000.000 đ/tháng" }))
    .not.toContainText("Bắt buộc");
  await expect(page.getByRole("status").filter({ hasText: "Đã cập nhật hồ sơ" })).toBeVisible();

  await page.getByRole("button", { name: /Ngân sách tối đa.*Sửa/ }).click();
  const dialog = page.getByRole("dialog", { name: "Sửa hồ sơ" });
  await dialog.getByLabel("Giá trị", { exact: true }).fill("4500000");
  await expect(dialog.getByLabel("Mức cần thiết")).toHaveValue("");
  await dialog.getByLabel("Mức cần thiết").selectOption("HARD");
  await dialog.getByRole("button", { name: "Lưu thay đổi" }).click();
  await expect(page.getByText("4.500.000 đ/tháng", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("4.500.000 đ/tháng", { exact: true })).toBeVisible();

  await expect(page.getByRole("button", { name: "Xem nhu cầu", exact: true })).toBeVisible();
  const isolated = await browser.newContext();
  const second = await isolated.newPage();
  try {
    await login(second, "binh");
    const thread = await second.request.get("/api/v1/conversations/" + id);
    const profile = await second.request.get("/api/v1/preferences?search_id=" + search_id);
    expect([403, 404]).toContain(thread.status());
    expect(profile.status()).toBe(403);
  } finally {
    await isolated.close();
  }

  await page.getByRole("button", { name: "Xem lịch sử thay đổi" }).click();
  await expect(page.getByRole("heading", { name: "Lịch sử thay đổi" })).toBeVisible();
  await page.getByRole("button", { name: "Khôi phục", exact: true }).first().click();
  await page.getByRole("button", { name: "Xác nhận khôi phục", exact: true }).click();
  await expect(page.getByText("Đã khôi phục nhu cầu.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Về hồ sơ" }).click();
  await expect(page.getByText("4.000.000 đ/tháng", { exact: true })).toBeVisible();
});

test("memory settings show the deletion result on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 845 });
  await login(page, "binh");
  expect((await page.request.patch("/api/v1/privacy", { data: { memory_enabled: false } })).ok()).toBeTruthy();
  await page.getByRole("button", { name: "Cuộc trò chuyện", exact: true }).click();
  await page.getByRole("button", { name: "Cài đặt bộ nhớ" }).click();
  await expect(page.getByRole("heading", { name: "Bộ nhớ dài hạn", exact: true })).toBeVisible();
  await page.getByLabel("Bật bộ nhớ dài hạn").click();
  await expect(page.getByLabel("Bật bộ nhớ dài hạn")).toBeChecked();
  await page.getByRole("button", { name: "Xóa bộ nhớ dài hạn" }).click();
  await page.getByRole("button", { name: "Xác nhận xóa" }).click();
  await expect(page.getByText("Đã xóa bộ nhớ dài hạn", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Bật bộ nhớ dài hạn")).not.toBeChecked();
});

test("a previous memory deletion cannot confirm a new pending request", async ({page}) => {
  await login(page, "binh");
  let active = false;
  let current = false;
  await page.route("**/api/v1/privacy", route => route.fulfill({json: {
    memory_enabled: !active, provider: "graphiti",
    deletion: {id: current ? "new" : "old", status: "COMPLETED"},
  }}));
  await page.route("**/api/v1/memory/long-term", route => {
    active = true;
    return route.fulfill({status: 202, json: {id: "new", status: "WAITING"}});
  });
  await page.getByRole("button", {name: "Cài đặt bộ nhớ", exact: true}).first().click();
  await expect(page.getByLabel("Bật bộ nhớ dài hạn")).toBeChecked();
  const completed = page.getByText("Đã xóa bộ nhớ dài hạn", {exact: true});
  await expect(completed).toHaveCount(0);
  await page.getByRole("button", {name: "Xóa bộ nhớ dài hạn", exact: true}).click();
  await page.getByRole("button", {name: "Xác nhận xóa"}).click();
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(completed).toHaveCount(0);
  await expect(page.getByLabel("Bật bộ nhớ dài hạn")).toBeDisabled();
  await expect(page.getByText("Đang chờ các lượt gửi hoàn tất")).toBeVisible();
  current = true;
  await expect(completed).toBeVisible();
  await expect(page.getByLabel("Bật bộ nhớ dài hạn")).toBeEnabled();
});

test("Stop before the first SSE event addresses the new request", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Chat mới" }).click();
  const input = page.getByRole("textbox", { name: "Nhu cầu thuê nhà" });
  await input.fill("Xin chào");
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
  await expect(page.getByRole("button", { name: "Gửi", exact: true })).toBeVisible();

  await expect(page.getByText("Lượt này chưa thay đổi hồ sơ", { exact: true })).toBeVisible();
  let release!: () => void;
  let observed!: (id: string) => void;
  const unblock = new Promise<void>(resolve => { release = resolve; });
  const newId = new Promise<string>(resolve => { observed = resolve; });
  await page.route("**/api/v1/conversations/*/messages:stream", async route => {
    const response = await route.fetch();
    const wire = await response.text();
    const event = wire.split("\n").find(line => line.startsWith("data:"));
    observed(JSON.parse(event?.slice(5) ?? "{}").run_id);
    await unblock;
    await route.fulfill({ response, body: wire }).catch(() => undefined);
  }, { times: 1 });

  try {
    await input.fill("Ngân sách tối đa 4 triệu");
    await page.getByRole("button", { name: "Gửi", exact: true }).click();
    const expected = await newId;
    expect(expected).toBeTruthy();
    const cancelling = page.waitForRequest(request => request.url().endsWith(":cancel"));
    await page.getByRole("button", { name: "Dừng", exact: true }).click();
    expect((await cancelling).url()).toContain("/runs/" + expected + ":cancel");
    await expect(page.getByText("Lượt chat đã hoàn tất.", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Gửi", exact: true })).toBeVisible();
  } finally {
    release();
  }
});

test("restore replay reconciles the first receipt and preserves an intervening edit", async ({ page }) => {
  await login(page);
  const creation = page.waitForResponse(response => response.url().endsWith("/api/v1/conversations")
    && response.request().method() === "POST");
  await page.getByRole("button", { name: "Chat mới" }).click();
  const search = (await (await creation).json()).search_id;
  const query = "?search_id=" + search;
  const profilePath = "/api/v1/preferences" + query;
  async function edit(value: number) {
    const { versions } = await (await page.request.get(profilePath)).json();
    const response = await page.request.patch(profilePath, { data: {
      operation_id: globalThis.crypto.randomUUID(), expected_versions: versions, scope: "CURRENT_SEARCH",
      operations: [{ op: "SET", field: "budget.max", value, strength: "HARD" }],
    } });
    expect(response.ok()).toBeTruthy();
  }
  await edit(4_000_000);
  await edit(5_000_000);
  await page.reload();
  await expect(page.getByText("5.000.000 đ/tháng", { exact: true })).toBeVisible();

  let record!: (body: unknown) => void;
  const lost = new Promise<unknown>(resolve => { record = resolve; });
  await page.route(url => url.pathname === "/api/v1/preferences:restore", async route => {
    const reply = await route.fetch();
    expect(reply.ok()).toBeTruthy();
    record(route.request().postDataJSON());
    await route.abort();
  }, { times: 1 });
  await page.getByRole("button", { name: "Xem lịch sử thay đổi" }).click();
  await page.getByRole("button", { name: "Khôi phục", exact: true }).first().click();
  await page.getByRole("button", { name: "Xác nhận khôi phục", exact: true }).click();
  const originalBody = await lost;
  await expect(page.getByText("Chưa xác nhận được lượt khôi phục.", { exact: true })).toBeVisible();
  await edit(6_000_000);
  const replay = page.waitForRequest(request => request.url().includes("preferences:restore"));
  await page.getByRole("button", { name: "Xác nhận lại khôi phục" }).click();
  expect((await replay).postDataJSON()).toEqual(originalBody);
  await expect(page.getByRole("dialog", { name: "Xem trước khôi phục" })).toBeHidden();
  await page.getByRole("button", { name: "Về hồ sơ" }).click();
  await expect(page.getByText("6.000.000 đ/tháng", { exact: true })).toBeVisible();
  const snapshot = await (await page.request.get(profilePath)).json();
  expect(snapshot.versions.current_search).toBe(4);
});
