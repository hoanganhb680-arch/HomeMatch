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

test("lost form response reconciles the committed job without a second POST", async ({page})=>{
  await signInFromHome(page);
  const created=page.waitForResponse(r=>r.url().endsWith("/api/v1/conversations")&&r.request().method()==="POST");
  await page.getByRole("button",{name:"Chat mới",exact:true}).click();
  const {search_id}=await (await created).json();
  let writes=0;
  let taskId="";
  await page.route("**/api/v1/research/jobs?*",async route=>{
    if(route.request().method()!=="POST")return route.continue();
    writes++;
    const accepted=await route.fetch();
    expect(accepted.status()).toBe(202);
    taskId=(await accepted.json()).id;
    await route.abort("connectionreset");
  });
  await page.getByRole("button",{name:"Đối chiếu tin thuê",exact:true}).click();
  const recovered=page.waitForResponse(r=>r.url().includes("/research/jobs/by-request/"),{timeout:7000});
  await page.getByRole("button",{name:"Tìm tin thật"}).click();
  const receipt=await (await recovered).json();
  expect(receipt.id).toEqual(taskId);
  expect(receipt.search_id).toEqual(search_id);
  await expect(page.getByText("Chưa nhận được kết quả.",{exact:false})).toHaveCount(0);
  const history=await (await page.request.get("/api/v1/research/jobs?search_id="+search_id)).json();
  expect(history.jobs.map((j:{id:string})=>j.id)).toEqual([taskId]);
  expect(writes).toBe(1);
});


test("ambiguous locality offers explicit choices without submitting a job", async ({page}) => {
  await signInFromHome(page);
  await page.getByRole("button",{name:"Chat mới",exact:true}).click();
  await page.getByRole("button",{name:"Đối chiếu tin thuê",exact:true}).click();
  let writes=0;
  page.on("request",r=>{if(r.method()==="POST" && r.url().includes("/research/jobs")) writes++});
  const area=page.getByLabel("Khu vực muốn thuê");
  await area.fill("Tây Hồ");
  const choices=page.getByRole("group",{name:"Chọn tỉnh hoặc thành phố"});
  await choices.getByRole("button",{name:"Hà Nội",exact:true}).click({timeout:5000});
  await expect(area).toHaveValue("Tây Hồ, Hà Nội");
  await expect(choices).toHaveCount(0);
  expect(writes).toBe(0);
});


test("an interrupted search requires an explicit new request and preserves the draft",async ({page})=>{
  await signInFromHome(page);
  const created=page.waitForResponse(r=>r.url().endsWith("/api/v1/conversations")&&r.request().method()==="POST");
  await page.getByRole("button",{name:"Chat mới",exact:true}).click();
  const {id}=await (await created).json();
  await page.route("**/api/v1/conversations/"+id,async route=>{
    const thread=await (await route.fetch()).json();
    thread.state={...thread.state,pending_search:{request_run_id:"old",interrupted:true}};
    thread.messages=[{id:"m",role:"assistant",text:"Đã lưu.",created_at:1}];
    await route.fulfill({json:thread});
  });
  await page.reload();
  const box=page.getByRole("textbox",{name:"Nhu cầu thuê nhà"});
  const act=page.getByRole("button",{name:"Tìm với hồ sơ hiện tại"});
  await expect(act).toBeVisible();
  await box.fill("nội dung chưa gửi");
  await expect(act).toBeDisabled();
  await expect(box).toHaveValue("nội dung chưa gửi");
  await box.fill("");
  const sent=page.waitForRequest(r=>r.url().includes("/messages:stream"));
  await act.click();
  expect((await sent).postData()).toContain("hồ sơ hiện tại");
});
