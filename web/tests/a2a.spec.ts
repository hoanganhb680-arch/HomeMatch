import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("the published A2A address reopens the task created in chat", async ({ request, baseURL }) => {
  const card = await (await request.get("/.well-known/agent-card.json")).json();
  const binding = card.supportedInterfaces.find((entry: {protocolBinding: string}) =>
    entry.protocolBinding === "JSONRPC");
  expect(new URL(binding.url).origin).toBe(new URL(baseURL!).origin);
  const rpc = (method: string, params: object) => request.post(binding.url, {
    headers: { "A2A-Version": binding.protocolVersion },
    data: { jsonrpc: "2.0", id: 1, method, params },
  });
  expect((await rpc("GetTask", { id: randomUUID() })).status()).toBe(401);
  const login = await request.post("/api/v1/auth/login", {
    data: { account: process.env.HOMEMATCH_LOGIN_USERNAME ?? "an", password: process.env.DEMO_PASSWORD ?? "homematch-demo" },
  });
  expect(login.ok()).toBeTruthy();
  const session = await (await request.get("/api/v1/auth/session")).json();
  test.skip(session.model_mode !== "fixture", "Fixture handoff must not call a paid model");
  const chat = await (await request.post("/api/v1/conversations", {
    data: { title: "A2A integration" },
  })).json();
  const key = randomUUID();
  const thread = "/api/v1/conversations/" + chat.id;
  // Overlapping reconnects can arrive before the first accepted event.
  const resend = (content: string) => request.post(thread + "/messages:stream", {
    data: { request_id: key, content },
  });
  const streams = await Promise.all(Array.from({length: 5}, () => resend("Tìm ngay cho tôi")));
  const refused = await resend("Mình thay đổi ý định");
  expect(refused.status()).toBe(409);
  expect((await refused.json()).status).toBe("REQUEST_MISMATCH");
  const { run_id } = await (await request.get(thread + "/runs/by-request/" + key)).json();
  for (const stream of streams) {
    expect(stream.ok()).toBeTruthy();
    const events = (await stream.text()).split("\n").filter(line => line.startsWith("data:"))
      .map(line => JSON.parse(line.slice(5)));
    expect([...new Set(events.map(event => event.run_id))]).toEqual([run_id]);
    expect(events.filter(event => event.type === "message.completed")).toHaveLength(1);
  }
  const {messages} = await (await request.get(thread)).json();
  expect(messages.map((message: {role:string}) => message.role)).toEqual(["user", "assistant"]);
  const { result } = await (await request.get("/api/v1/runs/" + run_id)).json();
  expect(result.research_job_id).toBe(run_id);
  const resubmitted = await (await rpc("SendMessage", {
    message: { messageId: run_id, contextId: chat.search_id, role: "ROLE_USER", parts: [
      { data: { profile_snapshot_ref: result.profile_snapshot_ref, versions: result.versions } },
    ] },
    configuration: { returnImmediately: true },
  })).json();
  expect(resubmitted.result.task.id).toBe(run_id);
  const lookup = await (await rpc("GetTask", { id: run_id })).json();
  expect(lookup.result.contextId).toBe(chat.search_id);
  const history = await (await request.get("/api/v1/research/jobs?search_id=" + chat.search_id)).json();
  expect(history.jobs.map((job: {id: string}) => job.id)).toEqual([run_id]);
});
