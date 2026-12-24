import { expect, test } from "@playwright/test";
import type { Field, Profile, ResearchJob, Run, Thread } from "../app/contracts";
import { createDraft, formatValue, prepareEdit } from "../app/preference-model";

const field: Field = {
  key: "property_type", group: "property_type", label: "Loại nhà", description: "",
  options: ["ROOM", "HOUSE", "APARTMENT"], kind: "enum_list", unit: null, minimum: null, maximum: null,
};
const profile: Profile = {
  scope: "EFFECTIVE", versions: { persistent: 1, current_search: 2 },
  profile: {
    items: {
      property_type: {
        state: "KNOWN", value: ["ROOM", "HOUSE", "APARTMENT"], scope: "CURRENT_SEARCH",
        strength: null, option_order: ["APARTMENT", "ROOM"],
      },
    },
    unresolved_notes: [],
  },
};

test("display, edit, reorder and clear an explicit option order without losing alternatives", () => {
  const item = profile.profile.items.property_type;
  expect(formatValue(item)).toBe("Ưu tiên Căn hộ → Phòng trọ · Cũng nhận Nhà nguyên căn");
  const draft = createDraft(field.key, "CURRENT_SEARCH", profile);
  const edit = (optionOrder = draft.optionOrder) =>
    JSON.parse(prepareEdit(field, { ...draft, optionOrder }).body).operations[0];
  expect(edit().option_order).toEqual(item.option_order);
  expect(edit(["ROOM", "APARTMENT"]).option_order).toEqual(["ROOM", "APARTMENT"]);
  expect(edit([]).option_order).toBeUndefined();
  expect(edit([]).value).toEqual(item.value);
});

// Replay a completed single-search chat without spending another model request.
test("saved ranked choices match the receipt, live cards and job after reload", async ({ page }) => {
  const threadId = process.env.HOMEMATCH_REPLAY_THREAD;
  const runId = process.env.HOMEMATCH_REPLAY_RUN;
  test.skip(!threadId || !runId, "Provide a live thread and its completed run for replay");
  const get = async <T>(path: string): Promise<T> => {
    const response = await page.request.get("/api/v1/" + path);
    expect(response.ok()).toBe(true);
    return response.json();
  };
  await page.goto("/");
  await page.getByLabel("Tài khoản").fill(process.env.HOMEMATCH_REPLAY_ACCOUNT!);
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD!);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.locator(`[data-thread-id="${threadId}"]`).click();
  const run = await get<Run>("runs/" + runId);
  const thread = await get<Thread>("conversations/" + threadId);
  const receipt = run.result?.receipts?.find(r => r.committed_changes.some(c => c.field === field.key));
  expect(receipt?.status).toBe("SUCCESS");
  const choice = receipt?.committed_changes.find(c => c.field === field.key)?.new;
  if (!choice || Array.isArray(choice) || !choice.option_order?.length) throw Error("Missing option order");
  const job = await get<ResearchJob>("research/jobs/" + runId);
  expect(job.status).toBe("COMPLETED");
  expect(job.versions).toEqual(receipt?.versions);
  expect(job.search_id).toBe(thread.search_id);
  const leads = job.report?.leads ?? [];
  expect(leads.length).toBeGreaterThan(0);
  expect(leads.length).toBeLessThanOrEqual(5);
  expect(new Set(leads.map(r => r.url)).size).toBe(leads.length);
  const cards = page.locator(".chat-listing");
  await expect(cards).toHaveCount(leads.length);
  await page.reload();
  await expect(cards).toHaveCount(leads.length);
  for (const [index, lead] of leads.entries()) {
    const card = cards.nth(index);
    await expect(card).toContainText(lead.title);
    const type = lead.criteria_findings?.find(f => f.field === field.key && f.status === "PASS");
    if (type) {
      const rank = choice.option_order.indexOf(String(type.observed));
      expect(type.option_rank).toBe((rank < 0 ? choice.option_order.length : rank) + 1);
      await expect(card).toContainText(rank === 0 ? "Lựa chọn ưu tiên" : "Phương án thay thế");
    }
    if (lead.published_monthly_vnd && lead.evidence !== "MONTHLY_MENTION") {
      await expect(card).toContainText("Giá niêm yết");
    }
  }
  const history = await get<{ jobs: ResearchJob[] }>("research/jobs?search_id=" + thread.search_id);
  expect(history.jobs.map(j => j.id)).toEqual([job.id]);
});

test("two offers at one source URL retain independent identities and legacy links", async () => {
  const { offerKey } = await import("../app/contracts");
  const url = "https://publisher.example/one";
  expect(offerKey({url, offer_id: "one"})).not.toBe(offerKey({url, offer_id: "two"}));
  expect(offerKey({url})).toEqual(url);
});
