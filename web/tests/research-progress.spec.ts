import { expect, test } from "@playwright/test";
import type { ResearchJob, SourceReport } from "../app/contracts";

const profile = {scope: "EFFECTIVE", versions: {current_search: 1, persistent: 0},
  profile: {items: {}, unresolved_notes: []}};
const thread = {id: "thread", search_id: "search", title: "Tìm phòng", created_at: 1, search_title: "Hà Nội", search_created_at: 1};
const progress = [{name: "Nguồn thử", status: "OK", read: 4}];
const partial: SourceReport = {sources: progress, uncertain: [], condition_details: [
  {text: "Cần lối riêng nếu dùng chung sân", strength: "HARD", scope: "CURRENT_SEARCH"},
  {text: "Ưu tiên ban công nếu hướng đông", strength: "SOFT", scope: "PERSISTENT"}
], leads: [{
  title: "Phòng có sân", url: "https://example.org/listing", source: "Nguồn thử", price_quote: "3 triệu",
  evidence: "MONTHLY_MENTION", rent_vnd: 3000000, street_address: null, detail_price_quote: "3 triệu/tháng",
  match_group: "NEEDS_VERIFICATION", monthly_min_vnd: 3200000, person_fee_vnd: 100000,
  fee_coverage_quote: "Phí duy nhất tính theo người",
  criteria_gaps: [{field: "living_rules.pets", label: "Thú cưng", value: ["CAT"], strength: "HARD", status: "UNKNOWN"}],
}]};

for (const ending of ["CANCELLED", "STALE", "EXPIRED", "COMPLETED"] as const) {
  test(`chat and panel update provisional listings through ${ending}`, async ({page}) => {
    await page.setViewportSize({width: 1440, height: 900});
    const job: ResearchJob = {id: "job", origin: "CHAT", status: "READING", search_id: thread.search_id,
      inputs: {}, versions: profile.versions, created_at: 1, expires_at: null, progress};
    await page.route("**/api/v1/**", route => {
      const path = new URL(route.request().url()).pathname.slice("/api/v1".length);
      switch (path) {
        case "/auth/session": return route.fulfill({json: {account: "an"}});
        case "/preferences/catalog": return route.fulfill({json: {fields: []}});
        case "/preferences": return route.fulfill({json: profile});
        case "/conversations": return route.fulfill({json: {conversations: [thread]}});
        case "/conversations/thread": return route.fulfill({json: {...thread, active_run_id: null,
          messages: [{id: "message", role: "assistant", text: "Đang tìm tin.", created_at: 1,
            research_job_id: job.id, research: {status: "READING", progress}}]}});
        case "/research/jobs": return route.fulfill({json: {jobs: [job], next: null}});
        case "/research/jobs/job/cancel": job.status = "CANCELLED";
        case "/research/jobs/job": return route.fulfill({json: job});
        default: return route.fulfill({status: 404, json: {}});
      }
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Trợ lý Miu AI", exact: true }).click();
    const chat = page.getByRole("log", {name: "Cuộc trò chuyện"});
    await expect(chat).toContainText("đã xét 4 thẻ tin");
    await expect(chat.getByRole("link", {name: "Phòng có sân"})).toHaveCount(0);
    Object.assign(job, {partial, activity: {attempted: 5, completed: 3, discovery: 2, detail: 3}});
    await chat.getByRole("button", {name: "Mở lượt tìm"}).click();
    const panel = page.getByRole("complementary", {name: "Đối chiếu tin thuê"});
    for (const surface of [chat, panel]) {
      await expect(surface).toContainText("3/5 lượt đọc");
      const preview = surface.getByRole("region", {name: "Kết quả tạm thời"});
      await expect(preview.getByRole("link", {name: "Phòng có sân"})).toHaveAttribute("href", partial.leads[0].url);
      await expect(preview).toContainText("Thú cưng · Mèo (bắt buộc) — chưa xác minh");
      await expect(preview).toContainText("Tổng cố định theo tin 3.200.000 ₫/tháng");
      await expect(preview).toContainText("100.000 ₫/người");
      await expect(preview).not.toContainText("Chưa chốt tổng phí");
      await expect(preview).toContainText("Cần lối riêng nếu dùng chung sân (bắt buộc) — chưa xác minh");
      await expect(preview).toContainText("Ưu tiên ban công nếu hướng đông (ưu tiên) — chưa xác minh");
      await expect(surface.getByText("Tìm xong.", {exact: false})).toHaveCount(0);
    }
    if (ending === "CANCELLED") {
      await panel.getByRole("button", {name: "Dừng tìm tin"}).click();
    } else if (ending === "STALE") {
      job.versions = {...job.versions, current_search: 0};
    } else if (ending === "EXPIRED") {
      job.expires_at = Date.now() / 1000 - 1;
    } else {
      job.status = "COMPLETED";
      job.report = {...partial, leads: [{...partial.leads[0], url: "https://example.org/final", title: "Phòng cuối cùng"}]};
    }
    for (const surface of [chat, panel]) {
      await expect(surface.getByRole("link", {name: "Phòng có sân"})).toHaveCount(0);
      await expect(surface.getByRole("region", {name: "Kết quả tạm thời"})).toHaveCount(0);
      if (ending === "COMPLETED") await expect(surface.getByRole("link", {name: "Phòng cuối cùng"})).toBeVisible();
      else await expect(surface).toContainText(ending === "CANCELLED" ? "Đã dừng" : ending === "EXPIRED" ? /hết hạn/i : /hồ sơ (cũ|đã thay đổi)/i);
    }
  });
}
