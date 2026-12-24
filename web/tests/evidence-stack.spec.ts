import {randomUUID} from "node:crypto";
import {expect, test} from "@playwright/test";

test("two scoped receipts yield a single versioned task isolated from a second account", async ({playwright, baseURL}) => {
  test.skip(process.env.ISOLATED_F02_STACK !== "1", "Writes to disposable local demo profiles and reads live sources");
  test.setTimeout(90_000);
  const login = async (account: string) => {
    const client = await playwright.request.newContext({baseURL});
    const signed = await client.post("/api/v1/auth/login", {
      data: {account, password: process.env.DEMO_PASSWORD ?? "homematch-demo"},
    });
    expect(signed.ok()).toBeTruthy();
    expect((await (await client.get("/api/v1/auth/session")).json()).model_mode).toBe("fixture");
    return client;
  };
  const [owner, other] = await Promise.all(["binh", "an"].map(login));
  try {
    const {id, search_id} = await (await owner.post("/api/v1/conversations", {data:{title:"Evidence integration"}})).json();
    const prefs = "/api/v1/preferences?search_id=" + search_id;
    const history = "/api/v1/research/jobs?search_id=" + search_id;
    let versions = (await (await owner.get(prefs + "&scope=EFFECTIVE")).json()).versions;
    for (const [scope, limit] of [["PERSISTENT", 7100000], ["CURRENT_SEARCH", 6100000]] as const) {
      const data = {scope, operation_id:randomUUID(), expected_versions:versions,
        operations: [{op:"SET", field:"budget.max", strength:"HARD", value:limit},
          {op:"SET",field:"budget.cost_scope",value:"RENT_ONLY"},
          ...(scope === "CURRENT_SEARCH" ? [{op:"SET",field:"location.area",value:"Đống Đa, Hà Nội",strength:"HARD"}] : [])]};
      const receipt = await (await owner.patch(prefs, {data})).json();
      expect(scope === "CURRENT_SEARCH" ? ["SUCCESS"] : ["SUCCESS","NO_CHANGE"]).toContain(receipt.status);
      expect((await (await owner.patch(prefs,{data})).json()).versions).toEqual(receipt.versions);
      versions = receipt.versions;
      const saved = await (await owner.get(prefs + "&scope=" + scope)).json();
      expect(saved.profile.items["budget.max"].value).toBe(limit);
    }
    expect((await (await owner.get(history)).json()).jobs).toHaveLength(0);
    const thread = "/api/v1/conversations/" + id;
    const message = {request_id:randomUUID(),content:"Tìm ngay cho tôi"};
    for (let i=0; i<2; i++) {
      expect((await owner.post(thread + "/messages:stream",{data:message})).ok()).toBeTruthy();
    }
    const {run_id} = await (await owner.get(thread+"/runs/by-request/"+message.request_id)).json();
    const {result} = await (await owner.get("/api/v1/runs/"+run_id)).json();
    expect(result.research_job_id).toEqual(run_id);
    expect(result.versions).toEqual(versions);
    const path = "/api/v1/research/jobs/" + run_id;
    expect((await other.get(path)).status()).toBe(403);
    expect((await other.post(path + "/cancel")).status()).toBe(403);
    const getJob = async () => (await owner.get(path)).json();
    await expect.poll(async () => (await getJob()).status,{timeout:65_000}).toBe("COMPLETED");
    const job = await getJob();
    expect(job.versions).toEqual(versions);
    expect(job.report.area).toBe("Đống Đa, Hà Nội");
    expect(job.report.leads.length).toBeLessThanOrEqual(5);
    expect(job.report.leads.length).toBeGreaterThan(0);
    for (const lead of job.report.leads) {
      expect(lead.criteria_findings).toContainEqual(expect.objectContaining({field:"budget.max",value:6100000}));
      expect(lead.match_group).not.toBe("EXCLUDED");
    }
    expect((await (await owner.get(history)).json()).jobs).toHaveLength(1);
  } finally {
    await Promise.all([owner.dispose(),other.dispose()]);
  }
});
