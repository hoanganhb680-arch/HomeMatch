import { expect, test, type Page } from "@playwright/test";

async function signIn(page: Page) {
  await page.goto("/");
  await page.getByLabel("Mật khẩu", {exact: true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", {name: "Đăng nhập", exact: true}).click();
  await expect(page.getByRole("heading", {name: "Tìm nhà của bạn"})).toBeVisible();
}

async function newChat(page: Page) {
  const creation = page.waitForResponse(response => response.url().endsWith("/api/v1/conversations")
    && response.request().method() === "POST");
  await page.getByRole("button", {name: "Chat mới", exact: true}).click();
  const response = await creation;
  expect(response.ok()).toBeTruthy();
  const chat = await response.json();
  const row = page.locator(`[data-thread-id="${chat.id}"]`);
  await expect(row).toHaveAttribute("aria-current", "true");
  return row;
}

test("switching chats, drafts, and map previews preserves each workspace", async ({page}) => {
  await page.setViewportSize({width: 1440, height: 900});
  await signIn(page);
  const a = await newChat(page);
  const profile = page.getByRole("complementary", {name: "Nhu cầu", exact: true});
  const assessment = page.getByRole("complementary", {name: "Đối chiếu tin thuê", exact: true});
  const openAssessment = () => profile.getByRole("button", {name: "Đối chiếu tin thuê", exact: true}).click();
  const back = () => assessment.getByRole("button", {name: "Về hồ sơ", exact: true}).click();
  const searchArea = assessment.getByLabel("Khu vực muốn thuê");
  const pasted = assessment.getByLabel("Nội dung tin đăng");
  const price = assessment.getByLabel("Dạng giá");
  const composer = page.getByRole("textbox", {name: "Nhu cầu thuê nhà"});
  const sample = page.getByRole("region", {name: "Kết quả tìm nhà mẫu"});
  const mapButton = page.getByRole("button", {name: /Xem bản đồ mẫu|Xem thử tìm nhà/});

  await composer.fill("Nháp chat A");
  await openAssessment();
  await pasted.fill("Tin chưa gửi ở phố Huế, giá từ 4 triệu.");
  await price.selectOption("FROM");
  await assessment.getByLabel("Giá thấp nhất (VNĐ)").fill("4000000");
  await searchArea.fill("Tây Hồ");
  await back();

  await mapButton.click();
  await expect(sample).toBeVisible();
  const b = await newChat(page);
  await composer.fill("Nháp chat B");
  await openAssessment();
  await expect(pasted).toHaveValue("");
  await expect(searchArea).toHaveValue("");
  await back();
  await mapButton.click();
  await expect(sample).toBeVisible();

  await a.click();
  await expect(sample).toBeVisible();
  await expect(composer).toHaveValue("Nháp chat A");
  await openAssessment();
  await expect(pasted).toHaveValue("Tin chưa gửi ở phố Huế, giá từ 4 triệu.");
  await expect(price).toHaveValue("FROM");
  await expect(assessment.getByLabel("Giá thấp nhất (VNĐ)")).toHaveValue("4000000");
  await expect(searchArea).toHaveValue("Tây Hồ");
  await b.click();
  await expect(composer).toHaveValue("Nháp chat B");
  await expect(sample).toBeVisible();
});

test("typing filters once and mobile back returns to the originating panel", async ({page}) => {
  await page.setViewportSize({width: 1440, height: 900});
  const terms: string[] = [];
  page.on("request", request => {
    const url = new URL(request.url());
    const term = url.searchParams.get("q");
    if (url.pathname === "/api/v1/conversations" && term) terms.push(term);
  });
  await signIn(page);
  await newChat(page);
  const search = page.getByRole("searchbox", {name: "Tìm cuộc trò chuyện"});
  await search.pressSequentially("Tây Hồ", {delay: 45});
  await expect.poll(() => terms).toEqual(["Tây Hồ"]);
  await search.clear();
  await page.setViewportSize({width: 390, height: 844});
  const profile = page.getByRole("dialog", {name: "Nhu cầu", exact: true});
  await page.getByRole("button", {name: "Nhu cầu", exact: true}).click();
  await profile.getByRole("button", {name: "Thêm tiêu chí", exact: true}).click();
  await profile.locator(".preference-choose").first().click();
  const editorBack = profile.getByRole("button", {name: /Quay lại hồ sơ/});
  await expect(editorBack).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(profile).toBeVisible();
  await expect(editorBack).toBeHidden();
  await profile.getByRole("button", {name: "Xem lịch sử thay đổi", exact: true}).click();
  await page.getByRole("button", {name: "Về hồ sơ", exact: true}).click();
  await expect(profile).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", {name: /Xem bản đồ mẫu|Xem thử tìm nhà/}).click();
  await expect(page.getByRole("dialog", {name: "Bản đồ tìm nhà", exact: true})).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", {name: "Nhu cầu", exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Nhu cầu", exact: true}).click();
  await expect(profile).toBeVisible();
  await expect(page.locator("dialog:modal")).toHaveCount(1);
});
