import { signInFromHome } from "./sign-in";
import type { Thread } from "../app/contracts";
import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";

test.skip(process.env.LIVE_HOME_AUDIT !== "1", "Requires the isolated live audit stack");

async function login(page: Page, account = process.env.HOMEMATCH_LOGIN_USERNAME ?? "an") {
  await signInFromHome(page, account);
  await expect(page.getByRole("button", {name: "Chat mới", exact: true})).toBeVisible();
  const session = await (await page.request.get("/api/v1/auth/session")).json();
  expect(session.model_mode).toBe("live");
}

async function newChat(page: Page) {
  const response = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method() === "POST");
  await page.getByRole("button", {name: "Chat mới", exact: true}).click();
  return (await response).json();
}

async function ask(page: Page, text: string) {
  const response = page.waitForResponse(r => r.url().includes("/messages:stream"));
  await page.getByRole("textbox", {name: "Nhu cầu thuê nhà"}).fill(text);
  await page.getByRole("button", {name: "Gửi", exact: true}).click();
  const events = (await (await response).text()).split("\n").filter(line => line.startsWith("data: "))
    .map(line => JSON.parse(line.slice(6)));
  const run = await (await page.request.get("/api/v1/runs/" + events.at(-1).run_id)).json();
  console.log("live run", run.run_id, run.status, run.counters.model_http_attempts, run.counters.fallback, run.result.error ?? "", run.result.diagnostic_code ?? "");
  expect(run.status).toBe("COMPLETED");
  expect(run.counters.fallback).toBe(false);
  return {run, events};
}

test("two scopes and receipt on live runtime", async ({page}) => {
  test.setTimeout(60000);
  await login(page);
  const {search_id: search} = await newChat(page);
  const profilePath = "/api/v1/preferences?search_id=" + search;
  const read = async (scope: string) => (await (await page.request.get(profilePath + "&scope=" + scope)).json());
  const before = await read("PERSISTENT");
  const baseline = await page.request.patch(profilePath, {data: {
    operation_id: crypto.randomUUID(), expected_versions: before.versions, scope: "PERSISTENT",
    operations: [{op: "SET", field: "amenities.private_bathroom", value: false, strength: "SOFT"}],
  }});
  expect(baseline.ok()).toBeTruthy();
  const {run, events} = await ask(page, "Đợt này tiền phòng không được quá 3,7 triệu một tháng. Còn cho mọi lần thuê về sau, lưu mặc định là mình chỉ ở nơi có nhà vệ sinh riêng. Nếu nâng lên 8 triệu thì thường được thêm gì?");
  expect(run.result.receipts).toHaveLength(2);
  expect(events.filter(event => event.type === "profile.updated").map(event => event.receipt.operation_id).sort())
    .toEqual(run.result.receipts.map((receipt: {operation_id: string}) => receipt.operation_id).sort());
  const current = (await read("CURRENT_SEARCH")).profile;
  const defaults = (await read("PERSISTENT")).profile;
  expect(current.items["budget.max"].value).toBe(3700000);
  expect(current.items["budget.max"].strength).toBe("HARD");
  expect(defaults.items["amenities.private_bathroom"].value).toBe(true);
  expect(defaults.items["budget.max"]).toEqual(before.profile.items["budget.max"]);
  expect(current.items["budget.target"]).toBeUndefined();
  expect(run.result.handoff_requested).toBe(false);
  await expect(page.getByText("3.700.000 đ/tháng", {exact: true})).toBeVisible();
});

test("profile form, restore and account isolation on live runtime", async ({page, browser}) => {
  await login(page);
  const {id, search_id: search} = await newChat(page);
  const path = "/api/v1/preferences?search_id=" + search;
  const {versions} = await (await page.request.get(path)).json();
  const seed = await page.request.patch(path, {data: {
    operation_id: crypto.randomUUID(), expected_versions: versions, scope: "CURRENT_SEARCH",
    operations: [{op: "SET", field: "budget.max", value: 3_700_000, strength: "HARD"}],
  }});
  expect(seed.ok()).toBeTruthy();
  await page.reload();
  await expect(page.getByText("3.700.000 đ/tháng", {exact: true})).toBeVisible();
  await page.getByRole("button", {name: /Ngân sách tối đa.*Sửa/}).click();
  const form = page.getByRole("dialog", {name: "Sửa hồ sơ"});
  await form.getByLabel("Giá trị", {exact: true}).fill("3850000");
  await form.getByRole("button", {name: "Lưu thay đổi"}).click();
  await expect(page.getByText("3.850.000 đ/tháng", {exact: true})).toBeVisible();
  await page.reload();
  await expect(page.getByText("3.850.000 đ/tháng", {exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Xem lịch sử thay đổi"}).click();
  await page.getByRole("button", {name: "Khôi phục", exact: true}).first().click();
  await page.getByRole("button", {name: "Xác nhận khôi phục", exact: true}).click();
  await expect(page.getByText("Đã khôi phục nhu cầu.", {exact: true})).toBeVisible();
  expect((await (await page.request.get(path)).json()).profile.items["budget.max"].value).toBe(3700000);
  await page.getByRole("button", {name: "Về hồ sơ"}).click();
  await page.getByRole("button", {name: "Mặc định lâu dài", exact: true}).click();
  const defaults = page.getByRole("complementary", {name: "Mặc định lâu dài"});
  await expect(defaults.locator(".profile-version")).toBeVisible();
  const currentDefault = defaults.getByRole("button", {name: /Ngân sách tối đa.*Sửa/});
  if (await currentDefault.isVisible()) {
    await currentDefault.click();
  } else {
    await defaults.getByRole("button", {name: "Thêm tiêu chí", exact: true}).click();
    await page.getByRole("dialog").getByRole("button", {name: "Ngân sách tối đa", exact: true}).click();
  }
  await form.getByLabel("Giá trị", {exact: true}).fill("4100000");
  await form.getByRole("button", {name: "Lưu thay đổi"}).click();
  await expect(defaults.getByText("4.100.000 đ/tháng", {exact: true})).toBeVisible();
  const fresh = await newChat(page);
  const effective = async () => (await (await page.request.get("/api/v1/preferences?search_id=" + fresh.search_id)).json())
    .profile.items["budget.max"];
  expect(await effective()).toMatchObject({scope: "PERSISTENT", value: 4100000});
  await page.getByRole("button", {name: "Xem lại nhu cầu", exact: true}).click();
  const review = page.getByRole("complementary", {name: "Xem lại nhu cầu"});
  const row = review.getByRole("button", {name: /Ngân sách tối đa.*Sửa/});
  for (const [operation, scope, state] of [
    ["CLEAR", "CURRENT_SEARCH", "UNKNOWN"],
    ["MARK_INDIFFERENT", "CURRENT_SEARCH", "INDIFFERENT"],
    ["RESET_TO_DEFAULT", "PERSISTENT", "KNOWN"],
  ]) {
    await row.click();
    await form.getByLabel("Thao tác").selectOption(operation);
    await form.getByRole("button", {name: "Lưu thay đổi"}).click();
    await expect(form).toBeHidden();
    expect(await effective()).toMatchObject({scope, state});
  }
  expect(await effective()).toMatchObject({value: 4100000});
  const context = await browser.newContext();
  try {
    const other = await context.newPage();
    await login(other, "binh");
    expect((await other.request.get("/api/v1/preferences?search_id=" + search)).status()).toBe(403);
    expect([403, 404]).toContain((await other.request.get("/api/v1/conversations/" + id)).status());
  } finally {
    await context.close();
  }
});

function graphNames() {
  const container = process.env.HOMEMATCH_AUDIT_FALKORDB;
  if (!container) throw new Error("Set HOMEMATCH_AUDIT_FALKORDB to the isolated audit container");
  return execFileSync("docker", ["exec", container, "redis-cli", "--raw", "GRAPH.LIST"],
    {encoding: "utf8", timeout: 5000}).trim().split(/\r?\n/).filter(Boolean);
}

test("Graphiti ingestion, recall from another conversation, and physical delete", async ({page}) => {
  test.skip(!process.env.HOMEMATCH_AUDIT_FALKORDB, "Requires the isolated FalkorDB");
  test.setTimeout(150000);
  await login(page, process.env.HOMEMATCH_AUDIT_MEMORY_ACCOUNT ?? "binh");
  const resumeThread = process.env.HOMEMATCH_AUDIT_MEMORY_THREAD;
  await page.getByRole("button", {name: "Cài đặt bộ nhớ", exact: true}).first().click();
  const consent = page.getByLabel("Bật bộ nhớ dài hạn");
  if (!(await consent.isChecked())) await consent.click();
  await expect(page.getByLabel("Bật bộ nhớ dài hạn")).toBeChecked();
  expect((await (await page.request.get("/api/v1/privacy")).json()).provider).toBe("graphiti");
  await page.getByRole("button", {name: "Về trò chuyện"}).click();
  const first = resumeThread ? {id: resumeThread} : await newChat(page);
  if (!resumeThread) {
    const {run} = await ask(page, "Khi chọn chỗ thuê mình hay mang laptop ra làm việc ở quán cà phê Mây Hổ Phách. Nhớ tên quán giúp mình nhé.");
    expect(run.result.receipts).toEqual([]);
  }
  // An earlier interrupted audit may already have written identical text.
  // Graphiti uses the originating user message ID as the episode name.
  const response = await page.request.get("/api/v1/conversations/" + first.id);
  expect(response.ok()).toBeTruthy();
  const thread: Thread = await response.json();
  const message = thread.messages.find(m => m.role === "user" && /Mây Hổ Phách/iu.test(m.text));
  if (!message || !/^[a-f0-9-]{36}$/i.test(message.id)) throw new Error("Missing memory episode key");
  const redis = (command: string, ...args: string[]) =>
    execFileSync("docker", ["exec", process.env.HOMEMATCH_AUDIT_FALKORDB!, "redis-cli", "--raw", command, ...args],
      {encoding: "utf8", timeout: 5000});
  const findGraph = () => graphNames().find(name =>
    /Mây Hổ Phách/u.test(redis("GRAPH.RO_QUERY", name,
      `MATCH (e:Episodic {name:'${message.id}'}) RETURN e.content`)));
  await expect.poll(() => !!findGraph(), {timeout: 65000, intervals: [2000, 3000, 5000]}).toBe(true);
  const graph = findGraph()!;
  const second = await newChat(page);
  expect(second.id).not.toBe(first.id);
  const {run} = await ask(page, "Trong cuộc trò chuyện khác mình đã nói về một quán cà phê hay mang laptop ra làm việc. Tìm trong bộ nhớ xem quán đó tên gì?");
  expect(run.counters.get_preferences).toBe(1);
  expect(run.result.text).toMatch(/Mây Hổ Phách/iu);
  await page.getByRole("button", {name: "Cài đặt bộ nhớ", exact: true}).first().click();
  await page.getByRole("button", {name: "Xóa bộ nhớ dài hạn"}).click();
  await page.getByRole("button", {name: "Xác nhận xóa"}).click();
  await expect(page.getByText("Đã xóa bộ nhớ dài hạn", {exact: true})).toBeVisible({timeout: 65000});
  expect(graphNames()).not.toContain(graph);
  await expect(page.getByLabel("Bật bộ nhớ dài hạn")).not.toBeChecked();
  expect((await page.request.get("/api/v1/conversations/" + first.id)).ok()).toBeTruthy();
});

test("stops a live chat and reloads its saved transcript", async ({page}) => {
  await login(page);
  const {id, search_id: search} = await newChat(page);
  const input = page.getByRole("textbox", {name: "Nhu cầu thuê nhà"});
  const content = "Mình chỉ hỏi cách kiểm tra tiền đặt cọc trước khi thuê phòng.";
  await input.fill(content);
  await page.getByRole("button", {name: "Gửi", exact: true}).click();
  const cancelled = page.waitForResponse(r => r.url().endsWith(":cancel") && r.request().method() === "POST");
  await page.getByRole("button", {name: "Dừng", exact: true}).click();
  const run = await (await cancelled).json();
  expect(run.status).toBe("CANCELLED");
  expect(run.result.receipts).toEqual([]);
  await page.reload();
  await expect(page.getByRole("log").getByText(content, {exact: true})).toBeVisible();
  const {jobs} = await (await page.request.get("/api/v1/research/jobs?search_id=" + search)).json();
  expect(jobs).toEqual([]);
  const transcript = await (await page.request.get("/api/v1/conversations/" + id)).json();
  expect(transcript.active_run_id).toBeFalsy();
});
