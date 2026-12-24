import {expect, test} from "@playwright/test";

test("compare monthly evidence without combining units or restarting search", async ({page}) => {
  await page.context().grantPermissions(["clipboard-read","clipboard-write"]);
  await page.goto("/");
  await page.getByLabel("Mật khẩu", {exact:true}).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", {name:"Đăng nhập", exact:true}).click();
  const created = page.waitForResponse(r => r.url().endsWith("/api/v1/conversations") && r.request().method() === "POST");
  await page.getByRole("button", {name:"Chat mới", exact:true}).click();
  const {id} = await (await created).json();
  let writes = 0;
  page.on("request", r => { if (r.method()==="POST" && r.url().includes("/research")) writes++; });
  await page.route("**/api/v1/conversations/" + id, async route => {
    const thread = await (await route.fetch()).json();
    const gaps = [
      {field:"budget.max", label:"Ngân sách", value:5000000, status:"UNKNOWN", reason:"TOTAL_COST", strength:"HARD"},
      {field:"budget.cost_scope", label:"Phạm vi", value:"TOTAL_COST", status:"UNKNOWN", reason:"TOTAL_COST", strength:"HARD"},
    ];
    const lead = {source:"Nguồn thử",url:"https://example.org/building",match_group:"NEEDS_VERIFICATION",
      evidence:"UNCERTAIN_DETAIL", published_monthly_vnd:3100000, rent_vnd:0, criteria_gaps:gaps,criteria_findings:gaps};
    const published_point = {lat: 21.048, lon: 105.805};
    const leads = [{...lead, published_point, offer_id:"a", title:"Căn A", street_address:"Đường số 8", floor_area_m2:23},
      {...lead, published_point, offer_id:"c", title:"Căn C", street_address:"Đường số 12", floor_area_m2:29},
      {...lead, offer_id:"b", title:"Căn B", criteria_gaps:[...gaps,{field:"amenities.elevator", label:"Thang máy", value:true, strength:"HARD", status:"UNKNOWN"}], evidence:"MONTHLY_MENTION", rent_vnd:3250000, monthly_min_vnd:3470000}];
    thread.messages = [{id:"m",role:"assistant",text:"Kết quả",created_at:1,research:{
      status:"COMPLETED", max_rent_vnd:5000000, leads,
    }}];
    await route.fulfill({json:thread});
  });
  await page.reload();
  const results = page.getByRole("region", {name:"Kết quả tìm phòng"});
  await expect(results).toContainText("Tổng cả phí");
  await expect(results.locator("ol > li").first().getByText(/chưa xác minh tổng tiền thuê và phí/i)).toHaveCount(1);
  const first = results.locator("ol > li").first();
  await first.getByText("Chi tiết tin", {exact:true}).click();
  await first.getByText("Câu hỏi cho người đăng", {exact:true}).click();
  const question = await first.locator(".inquiry p").first().innerText();
  await first.getByRole("button",{name:"Sao chép câu hỏi"}).click();
  await expect(first.getByText("Đã sao chép")).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(question);
  await page.getByRole("button",{name:"Chế độ tối"}).click();
  for (const width of [1360,390,320]) {
    await page.setViewportSize({width,height:844});
    await results.getByRole("button",{name:"So sánh"}).click();
    const table = results.getByRole("table");
    await expect(table.getByRole("link")).toHaveCount(3);
    await results.getByRole("button",{name:"Tin 2",exact:true}).click();
    await expect(table.getByRole("link")).toHaveCount(2);
    await expect(table).toContainText("3. Căn B");
    await expect(table).not.toContainText("Đường số 12");
    await expect(results.getByRole("button",{name:"Tin 3",exact:true})).toBeDisabled();
    await expect(table).toContainText("Giá niêm yết");
    await expect(table).toContainText("23 m²");
    await expect(table).toContainText("3.470.000");
    await expect(table).toContainText("chưa xác minh tổng tiền thuê và phí");
    await expect(table.getByText(/chưa xác minh tổng tiền thuê và phí/)).toHaveCount(1);
    await expect(table.locator("tbody tr").first()).not.toContainText("Thang máy");
    await expect(table.locator("tbody tr").last()).toContainText("Thang máy");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    await results.getByRole("button",{name:"Chọn tất cả"}).click();
    await expect(table.getByRole("link")).toHaveCount(3);
    await results.getByRole("button",{name:"Danh sách"}).click();
    await expect(results.locator("ol > li")).toHaveCount(3);
  }
  // Two offers share a pin. The third is still selectable without geography.
  await page.route("https://**/*", route => route.abort());
  await page.setViewportSize({width:1360,height:850});
  const switchView = async (name:string) => results.getByRole("button",{name,exact:true}).click();
  await switchView("So sánh");
  await switchView("Tin 2");
  await switchView("Bản đồ");
  const map = results.getByRole("group",{name:"Vị trí các tin thuê"});
  await expect(map.locator(".journey-listing-pin")).toHaveCount(1);
  await map.locator(".journey-listing-pin span").click();
  await map.getByRole("button",{name:/Tin 2 .*Đường số 12/}).click();
  await expect(results.locator(".chat-listing")).toContainText("Căn C");
  const scale = map.locator(".leaflet-control-scale-line");
  const before = await scale.innerText();
  const height = await map.evaluate(node => node.clientHeight);
  await switchView("Xem quanh ghim");
  await expect(scale).not.toHaveText(before);
  await expect(map).toHaveClass(/map-closeup/);
  await switchView("Mở rộng");
  await expect.poll(() => map.evaluate(node => node.clientHeight)).toBeGreaterThan(height);
  await switchView("Thu gọn");
  await expect.poll(() => map.evaluate(node => node.clientHeight)).toBe(height);
  await switchView("Xem 2 tin có ghim");
  await expect(scale).toHaveText(before);
  await expect(map).not.toHaveClass(/map-closeup/);
  await page.setViewportSize({width:320,height:760});
  await results.getByRole("button",{name:/Tin 3.*Thiếu ghim/}).click();
  await expect(results.locator(".chat-listing")).toContainText("Căn B");
  await expect(results.locator(".chat-listing")).toContainText("Thang máy");
  await expect(map.locator(".selected-pin")).toHaveCount(0);
  await expect(results.getByRole("button",{name:"Xem quanh ghim"})).toHaveCount(0);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(320);
  await switchView("So sánh");
  await expect(results.getByRole("table").getByRole("link")).toHaveCount(2);
  await expect(results.getByRole("table")).not.toContainText("Đường số 12");
  expect(writes).toBe(0);
});
