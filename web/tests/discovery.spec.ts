import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { signInFromHome } from "./sign-in";

test("guest explores real sources and asks Gemini without changing the listing", async ({ page }) => {
  test.skip(process.env.LIVE_DISCOVERY !== "1", "Requires live publishers and Gemini");
  test.setTimeout(110000);
  await page.goto("/");
  await page.getByText("Tiếp tục với tư cách khách").click();
  await page.getByRole("button", { name: "Khám phá phòng trọ" }).click();
  await page.getByLabel("Khu vực muốn thuê").fill("Đống Đa, Hà Nội");
  await page.getByLabel("Trần tiền thuê cả phòng").fill("5200000");
  await page.getByRole("button", { name: "Tìm tin thật" }).click();
  const launch = page.getByRole("button", { name: "Khám phá trên bản đồ" });
  await expect(launch).toBeVisible({ timeout: 70000 });
  await launch.click();
  const first = page.locator(".discover-item").first();
  const title = await first.locator(":scope > span > strong").innerText();
  await first.click();
  await page.getByText("Hỏi về phòng này").click();
  await page.getByLabel("Hỏi về phòng đang xem").fill("Giá đã gồm điện nước và phí dịch vụ chưa?");
  const req = page.waitForResponse((r) => r.url().endsWith("/question"));
  await page.getByRole("button", { name: "Hỏi AI", exact: true }).click();
  const response = await req;
  expect(response.status()).toBe(200);
  const answer = await response.json();
  expect(answer.lead.title).toBe(title);
  expect(answer.topics).toContain("cost");
  await expect(page.locator(".offer-ask section")).toContainText("Giá và phí");
  await page.goBack();
  await expect(page.getByRole("dialog", { name: "Chi tiết phòng" })).toBeVisible();
  await expect(page.locator(".discover-detail h3")).toHaveText(title);
});

test("guest keeps the same search through registration, revocation and one-use recovery", async ({
  page,
  browser,
}) => {
  test.skip(!!process.env.DEMO_USERNAME, "Private demo");
  await page.setViewportSize({ width: 390, height: 850 });
  await page.goto("/");
  await page.getByRole("button", { name: "Tiếp tục với tư cách khách" }).click();
  await expect(page.locator(".catalog-panel")).toBeVisible();
  await page.getByRole("button", { name: /Sang Chatbot tư vấn/ }).click();
  const explore = page.getByRole("button", { name: "Khám phá phòng trọ" });
  await expect(explore).toBeVisible();
  const creating = page.waitForResponse(
    (r) => r.url().endsWith("/conversations") && r.request().method() === "POST",
  );
  await explore.click();
  const { id } = await (await creating).json();
  await expect(page.getByLabel("Khu vực muốn thuê")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Cuộc trò chuyện", exact: true }).click();
  await page.getByRole("button", { name: "Tài khoản và phiên" }).click();
  const dialog = page.getByRole("dialog", { name: "Tài khoản và phiên" });
  const username = "user-" + randomUUID();
  const password = randomUUID();
  await dialog.getByLabel("Tên tài khoản").fill(username);
  await dialog.getByLabel("Đặt mật khẩu").fill(password);
  await dialog.getByRole("button", { name: "Tạo tài khoản" }).click();
  const code = dialog.locator("output");
  await expect(code).toBeVisible();
  const secret = await code.innerText();
  await dialog.getByRole("button", { name: "Tôi đã lưu mã" }).click();
  const peer = await browser.newContext();
  try {
    const login = { account: username, password };
    await expect((await peer.request.post("/api/v1/auth/login", { data: login })).ok()).toBeTruthy();
    const path = "/api/v1/conversations/" + id;
    expect((await peer.request.get(path)).ok()).toBe(true);
    await dialog.getByRole("button", { name: "Đóng", exact: true }).click();
    await page.getByRole("button", { name: "Tài khoản và phiên" }).click();
    await dialog.getByText("Đăng xuất các phiên khác").click();
    await expect(dialog.getByText("Phiên khác", { exact: true })).toHaveCount(0);
    await expect.poll(async () => (await peer.request.get(path)).status()).toBe(401);
    const reset = await peer.newPage();
    await reset.goto("/");
    await reset.getByText("Quên mật khẩu?").click();
    const form = reset.getByRole("dialog");
    await form.getByLabel("Tên tài khoản").fill(username);
    await form.getByLabel("Mã khôi phục").fill(secret);
    const replacement = randomUUID();
    await form.getByLabel("Mật khẩu mới").fill(replacement);
    await form.getByRole("button", { name: "Đặt lại mật khẩu" }).click();
    await expect(form.getByText("Về đăng nhập")).toBeVisible();
    expect((await page.request.get(path)).status()).toBe(401);
    expect(
      (await peer.request.post("/api/v1/auth/recover", { data: { ...login, code: secret } })).status(),
    ).toBe(400);
    expect(
      (
        await peer.request.post("/api/v1/auth/login", { data: { account: username, password: replacement } })
      ).ok(),
    ).toBe(true);
    expect((await peer.request.get(path)).ok()).toBe(true);
  } finally {
    await peer.close();
  }
});

for (const width of [320, 1440])
  test(
    "map, room details and questions stay on one offer across sort and Back " + width,
    async ({ page }) => {
      await page.setViewportSize({ width, height: 820 });
      await signInFromHome(page);
      if (width < 1200) await page.getByRole("button", { name: "Cuộc trò chuyện", exact: true }).click();
      const created = page.waitForResponse(
        (r) => r.url().endsWith("/conversations") && r.request().method() === "POST",
      );
      await page.getByRole("button", { name: "Chat mới", exact: true }).click();
      const { id } = await (await created).json();
      const job = randomUUID();
      const common = {
        url: "https://example.org/units",
        street_address: "18 cùng địa chỉ",
        source: "Nguồn thử",
        evidence: "MONTHLY_MENTION",
        price_quote: "giá theo tháng",
        match_group: "NEEDS_VERIFICATION",
      };
      const leads = [
        {
          ...common,
          offer_id: "large",
          title: "Phòng có ban công",
          rent_vnd: 4000000,
          published_point: { lat: 21.02, lon: 105.82 },
        },
        { ...common, offer_id: "small", title: "Phòng có gác", rent_vnd: 3000000 },
      ];
      await page.route("**/api/v1/conversations/" + id, async (route) => {
        const thread = await (await route.fetch()).json();
        thread.messages = [
          {
            id: "synthetic",
            role: "assistant",
            text: "Tìm xong",
            created_at: 1,
            research_job_id: job,
            research: { status: "COMPLETED", leads, sources: [] },
          },
        ];
        await route.fulfill({ json: thread });
      });
      let questionStatus = 503;
      await page.route("**/api/v1/research/jobs/" + job + "/question", async (route) => {
        expect(route.request().postDataJSON().offer_id).toBe("small");
        await route.fulfill({ status: questionStatus, json: { detail: "unavailable" } });
      });
      await page.reload();
      await page.getByRole("button", { name: "Khám phá trên bản đồ" }).click();
      const d = page.getByRole("dialog", { name: "Khám phá phòng trọ" });
      await expect(d.getByRole("group", { name: "Vị trí các tin thuê" })).toBeVisible();
      await d.getByLabel("Lọc tin").selectOption("pin");
      await expect(d.locator(".discover-item")).toHaveCount(1);
      await d.locator(".journey-listing-pin").click();
      const pinned = d.locator(".discover-item[aria-pressed=true]");
      await expect(pinned).toContainText("Phòng có ban công");
      await pinned.click();
      const pinnedDetail = page.getByRole("dialog", { name: "Chi tiết phòng" });
      await pinnedDetail.getByText("Hỏi về phòng này").click();
      await page.getByRole("button", { name: "Giá và phí", exact: true }).click();
      await expect(page.locator(".offer-ask section")).toContainText("4.000.000");
      await page.goBack();
      await expect(pinnedDetail.getByRole("article")).toContainText("Phòng có ban công");
      await page.goBack();
      await expect(pinned).toContainText("Phòng có ban công");
      await d.getByLabel("Lọc tin").selectOption("all");
      await d.getByText("Thiếu ghim", { exact: false }).click();
      const detail = page.getByRole("dialog", { name: "Chi tiết phòng" });
      await detail.getByLabel("Sắp xếp tin").selectOption("price");
      await expect(detail.getByRole("heading", { name: "Phòng có gác" })).toBeVisible();
      await detail.getByText("Hỏi về phòng này").click();
      const question = page.getByRole("dialog", { name: "Hỏi về tin đăng" });
      await question.getByLabel("Hỏi về phòng đang xem").fill("Tiền phòng?");
      await question.getByRole("button", { name: "Hỏi AI" }).click();
      await expect(question.getByRole("alert")).toContainText("Chưa kết nối");
      await question.getByText("Giá và phí").click();
      await expect(question.getByRole("article")).toContainText("3.000.000");
      await expect(question.getByRole("article")).not.toContainText("4.000.000");
      questionStatus = 409;
      await question.getByRole("button", { name: "Hỏi AI" }).click();
      await expect(question.getByRole("alert")).toContainText("Lượt tìm đã thay đổi");
      await expect(question.getByRole("button", { name: "Giá và phí" })).toBeDisabled();
      await expect(question.getByRole("button", { name: "Hỏi AI" })).toBeDisabled();
      await expect(question.locator(".offer-ask section")).toHaveCount(0);
      await page.goBack();
      await expect(detail).toContainText("Phòng có gác");
      await page.goBack();
      await expect(d.locator(".discover-item").first()).toHaveAttribute("aria-pressed", "true");
      expect(await d.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
      await page.goBack();
      await expect(d).not.toBeVisible();
    },
  );
