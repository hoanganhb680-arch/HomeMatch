import {test,expect} from "@playwright/test";
import {signInFromHome} from "./sign-in";

for (const width of [390, 1280]) {
  test("decision details keep estimates local and separate from published evidence "+width,async({page})=>{
    await page.setViewportSize({width,height:820});
    await signInFromHome(page);
    const menu=page.getByRole("button",{name:"Cuộc trò chuyện",exact:true});
    if (width===390) await menu.click();
    const created=page.waitForResponse(r=>r.url().endsWith("/api/v1/conversations")&&r.request().method()==="POST");
    await page.getByRole("button",{name:"Chat mới",exact:true}).click();
    const {id}=await (await created).json();
    const writes:string[]=[];
    page.on("request",r=>{if(r.method()==="POST"&&r.url().includes("/research"))writes.push(r.url());});
    await page.route("**/api/v1/conversations/"+id,async route=>{
      const thread=await(await route.fetch()).json();
      const lead={title:"Phòng thử dự toán", source:"Nguồn kiểm tra",url:"https://example.org/test",rent_vnd:4000000,
        evidence:"MONTHLY_MENTION",match_group:"NEEDS_VERIFICATION",monthly_min_vnd:4350000,
        criteria_findings:[],criteria_gaps:[],cost:{rent_vnd:4000000,room_fee_vnd:150000,person_fee_vnd:100000,
          occupants:2,monthly_floor:4350000,high_month_floor:4350000,headroom_vnd:150000,complete:false}};
      thread.messages=[{id:"decision",role:"assistant",text:"Đối chiếu",created_at:1,
        research:{status:"COMPLETED",leads:[lead],decision:{observations:1,reason:"VERIFY",withdrawn:0,
        limited:false,journey:"NO_ROUTE",labels:{"budget.max":"Tổng chi","amenities.elevator":"Thang máy"},missing:{"budget.max":1},violations:{"amenities.elevator":1},alternatives:[{changes:{"property_type":"ROOM","amenities.elevator":null,"location.area":"Quận Ba Đình, Hà Nội"},units:1,offers:0,example:"https://example.org/example"}]}}}];
      await route.fulfill({json:thread});
    });
    await page.reload();
    const summary=page.getByRole("region",{name:"Phạm vi đánh giá"});
    await expect(summary).toContainText("Chưa tìm được tuyến");
    await expect(summary).toContainText("1 tin thiếu dữ liệu — Tổng chi");
    await summary.locator("summary").click();
    await expect(summary).toContainText("Thêm loại nhà Phòng trọ");
    await expect(summary).toContainText("Thang máy chuyển thành ưu tiên");
    await expect(summary).toContainText("Quận Ba Đình, Hà Nội");
    const card=page.locator(".decision-detail");
    await expect(card).toContainText("Thiếu tọa độ");
    await card.locator("summary").click();
    await expect(card).toContainText("Còn tối đa 150.000");
    await card.getByLabel(/Tiền cọc/).fill("4000000");
    await card.getByLabel(/Tiền trả trước/).fill("4000000");
    await expect(card).toContainText("Chưa đủ thông tin");
    await card.getByLabel(/Khoản một lần/).fill("0");
    await card.getByLabel(/Phí tháng/).fill("210000");
    await expect(card.locator("output")).toContainText("8.000.000");
    await expect(card.locator("output")).toContainText("4.560.000");
    await expect(card.locator("output")).toContainText("Vượt trần ít nhất 60.000");
    await expect(card).toContainText("Chưa đủ căn cứ");
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
    expect(writes).toEqual([]);
  });
}
