import {test,expect} from "@playwright/test";
import {signInFromHome} from "./sign-in";

for (const value of [null, {area:{},destination:0,budget:"-35",edited:true}]) {
  test("broken draft cannot crash, override profile or submit after Back "+JSON.stringify(value), async({page})=>{
    await signInFromHome(page);
    const created=page.waitForResponse(r=>r.url().endsWith("/api/v1/conversations")&&r.request().method()==="POST");
    await page.getByRole("button",{name:"Chat mới",exact:true}).click();
    const {search_id}=await (await created).json();
    const open=page.getByRole("button",{name:"Đối chiếu tin thuê",exact:true});
    await open.click();
    const area=page.getByLabel("Khu vực muốn thuê");
    await area.fill("Draft");
    await page.evaluate(({search_id,value})=>{
      const k=Object.keys(sessionStorage).find(s=>s.startsWith("homematch-rental-search:")&&s.endsWith("/"+search_id));
      if(!k) throw Error("Draft missing");
      sessionStorage.setItem(k,JSON.stringify(value));
    },{search_id,value});
    const errors:string[]=[],writes:string[]=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("request",r=>{if(r.method()==="POST"&&r.url().includes("/research")) writes.push(r.url());});
    await page.reload();
    if(!await area.isVisible()) await open.click();
    await expect(area).toHaveValue("", {timeout:4500});
    await expect(page.getByLabel(/Trần tiền thuê cả phòng/)).toHaveValue("");
    await area.fill("Khu vực mới");
    await page.getByRole("button",{name:"Về hồ sơ",exact:true}).click();
    await open.click();
    await expect(area).toHaveValue("Khu vực mới");
    expect(errors).toEqual([]);
    expect(writes).toEqual([]);
  });
}
