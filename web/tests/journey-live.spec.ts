import { signInFromHome } from "./sign-in";
import {test, expect} from "@playwright/test";

test("routes between selected Hanoi places on a real listing and discards a previous journey", async ({page}) => {
  test.skip(process.env.LIVE_MAP_PROVIDERS !== "1", "Uses real publishers, Photon, tiles and Valhalla");
  test.setTimeout(140_000);
  const errors: string[] = [];
  let leads: {url: string; published_point?: {lat: number; lon: number}}[] = [];
  page.on("response", async response => {
    if (response.ok() && response.request().method() === "GET" && response.url().includes("/research/jobs/")) {
      const job = await response.json().catch(() => null);
      if (job?.report?.leads) leads = job.report.leads;
    }
  });
  page.on("pageerror", error => errors.push(error.message));
  await page.setViewportSize({width: 1440, height: 930});
  await signInFromHome(page);
  await page.getByRole("button", {name: "Chat mới", exact: true}).click();
  await page.getByRole("button", {name: "Đối chiếu tin thuê", exact: true}).click();
  const panel = page.getByRole("complementary", {name: "Đối chiếu tin thuê"});
  await panel.getByLabel("Khu vực muốn thuê").fill("Đống Đa");
  await panel.getByLabel("Trần tiền thuê cả phòng").fill("6000000");
  await panel.getByRole("button", {name: "Tìm tin thật"}).click();
  const button = panel.getByRole("button", {name: "Bản đồ và đường đi"}).first();
  await button.waitFor({timeout: 65000});
  expect(leads.length).toBeGreaterThan(0);
  for (const lead of leads) {
    const card = panel.locator("ol li").filter({has: page.locator("a").and(page.locator(`[href=${JSON.stringify(lead.url)}]`))});
    await expect(card).toContainText(lead.published_point ? "Chưa xác minh cửa vào phòng" : "Chưa có tọa độ phòng");
  }
  await button.click();
  const dialog = page.getByRole("dialog", {name: "Bản đồ và đường đi"});
  const from = dialog.getByRole("group", {name: "Điểm đi", exact: true});
  const to = dialog.getByRole("group", {name: "Điểm đến", exact: true});
  if (await from.getByRole("button", {name: "Đổi", exact: true}).count()) {
    await from.getByRole("button", {name: "Đổi", exact: true}).click();
  }
  // Two public landmarks make this an independent provider check regardless of the day's inventory.
  await from.getByRole("textbox").fill("Chùa Bộc");
  await from.getByRole("button", {name: "Tra địa chỉ"}).click();
  await from.getByRole("button", {name: /^Phố Chùa Bộc/}).first().click();
  await to.getByRole("textbox").fill("Học viện Ngân hàng");
  await to.getByRole("button", {name: "Tra địa chỉ"}).click();
  const campus = to.getByRole("button", {name: /^Học viện Ngân hàng,/}).first();
  await campus.click();
  const requestRoute = () => page.waitForResponse(r => r.url().endsWith("/research/map/route"));
  const walk = requestRoute();
  await dialog.getByLabel("Phương tiện").selectOption("WALK");
  const walking = await (await walk).json();
  expect(walking.path.length).toBeGreaterThan(2);
  await expect(dialog.locator(".journey-route")).toBeVisible();
  await expect(dialog.locator(".journey-estimate")).toContainText("Đi bộ");
  await expect(dialog.locator(".journey-frame")).toHaveAttribute("data-basemap", "detail", {timeout: 30000});
  if (process.env.LIVE_LOCAL_MATRIX === "1") {
    const pins = leads.filter(item => item.published_point);
    expect(pins.length).toBeGreaterThan(1);
    const compare=dialog.getByLabel("So thời gian tới cùng điểm đến");
    await expect(compare).toBeVisible({timeout:15000});
    const choices=compare.getByRole("button");
    expect(await choices.count()).toBeGreaterThanOrEqual(pins.length);
    expect(await choices.allTextContents()).toEqual(expect.arrayContaining([expect.stringMatching(/phút/)]));
    console.log("Travel estimates",await choices.allTextContents());
  }
  const extra=dialog.getByLabel("Thời gian dự phòng (phút)");
  await extra.fill("12");
  await expect(dialog.getByRole("status").filter({hasText:"Theo giả định"})).toContainText(String(Math.ceil(walking.seconds/60)+12)+" phút");
  const screenshot = process.env.HOMEMATCH_MAP_SCREENSHOTS;
  if (screenshot) await dialog.screenshot({path: screenshot + "/desktop.png"});
  await page.setViewportSize({width: 390, height: 844});
  const motor = requestRoute();
  await dialog.getByLabel("Phương tiện").selectOption("MOTORBIKE");
  const bikeResponse = await motor;
  const bike = await bikeResponse.json();
  const exchange = bikeResponse.request().postDataJSON();
  await expect(dialog.getByText(/Theo giả định/)).toContainText(String(Math.ceil(bike.seconds/60)+12)+" phút");
  const external = new URL((await dialog.getByRole("link", {name: /Đối chiếu hai ghim/}).getAttribute("href"))!);
  expect(external.searchParams.get("travelmode")).toBe("two-wheeler");
  for (const end of ["origin", "destination"]) {
    expect(external.searchParams.get(end)).toBe([exchange[end].lat, exchange[end].lon].join(","));
  }
  await expect(dialog.locator(".journey-estimate")).toContainText("Chưa tính giao thông theo giờ khởi hành");
  expect(bike.path.length).toBeGreaterThan(2);
  await expect(dialog.getByRole("button", {name: "Đóng", exact: true})).toBeInViewport();
  await dialog.getByRole("button", {name: "Đóng", exact: true}).click({trial: true, timeout: 5000});
  await expect(dialog.locator(".journey-estimate")).toContainText("Xe máy");
  console.log("Provider journey (km, seconds, shape points)", [walking.km, walking.seconds, walking.path.length], [bike.km, bike.seconds, bike.path.length]);
  if (screenshot) await dialog.screenshot({path: screenshot + "/mobile.png"});
  const selector = dialog.getByLabel("So đường đi từ các tin");
  const other = leads.find((lead, i) => i > 0 && lead.published_point);
  if (other) {
    await dialog.getByRole("button", {name: /Xem .* tin có ghim/}).click();
    const measured = requestRoute();
    await selector.selectOption(other.url);
    const response = await measured;
    const result = await response.json();
    expect(response.request().postDataJSON().origin).toEqual(other.published_point);
    await expect(from).toContainText("Ghim gần đúng từ tin");
    if (response.ok()) {
      expect(result.path.length).toBeGreaterThan(2);
      await expect(dialog.locator(".journey-estimate")).toContainText("Xe máy");
      console.log("Published pin to same destination", result.km, result.seconds, result.origin_offset_m, result.destination_offset_m);
    } else {
      expect(response.status()).toBe(422);
      await expect(dialog.locator(".journey-estimate")).toHaveCount(0);
    }
  }
  console.log("Publisher pins / real shortlist", leads.filter(item => item.published_point).length, leads.length);
  await to.getByRole("button", {name: "Đổi", exact: true}).click();
  await expect(dialog.locator(".journey-route")).toHaveCount(0);
  await expect(dialog.locator(".journey-estimate")).toHaveCount(0);
  expect(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  await dialog.getByRole("button", {name: "Đóng", exact: true}).click();
  await expect(dialog).toBeHidden();
  expect(errors).toEqual([]);
});
