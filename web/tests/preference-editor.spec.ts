import { expect, test } from "@playwright/test";
import type { Field, Item, Profile } from "../app/contracts";

test("a lost date edit receipt is retried with the original operation and date metadata", async ({ page }) => {
  const owner = "an";
  const search = "99aca06a-4b1f-4627-bce8-f16db20c02c0";
  const conversation = { id: "86f9c2b0-3fa9-46a2-9ab3-8c911c144dfa", search_id: search, title: "Đợt tìm của An", created_at: 10 };
  const field: Field = { key: "move_in_date", group: "move_in_date", label: "Thời điểm chuyển vào",
    description: "Ngày hoặc khoảng ngày chuyển vào", kind: "date_window", options: null, unit: null, minimum: null, maximum: null };
  const date = { start: "2027-01-01", end: "2027-01-07", precision: "PART_OF_MONTH",
    flexible: true, original_text: "đầu tháng sau", timezone: "Asia/Ho_Chi_Minh" };
  const item: Item = { value: date, state: "KNOWN", strength: null, scope: "CURRENT_SEARCH" };
  const profile: Profile = { scope: "EFFECTIVE", versions: { persistent: 0, current_search: 1 },
    profile: { items: { [field.key]: item }, unresolved_notes: [] } };
  const payloads: Record<string, unknown>[] = [];
  await page.route("**/api/v1/**", async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v1/auth/session") return route.fulfill({ json: { account: owner, model_mode: "fixture" } });
    if (path === "/api/v1/conversations") return route.fulfill({ json: { conversations: [conversation] } });
    if (path === "/api/v1/conversations/" + conversation.id) {
      return route.fulfill({ json: { ...conversation, messages: [], active_run_id: null } });
    }
    if (path === "/api/v1/preferences/catalog") return route.fulfill({ json: { fields: [field] } });
    if (path === "/api/v1/preferences") {
      if (request.method() === "GET") return route.fulfill({ json: profile });
      const payload = request.postDataJSON();
      payloads.push(payload);
      if (payloads.length === 1) return route.abort();
      return route.fulfill({ json: { status: "SUCCESS", operation_id: payload.operation_id,
        versions: { persistent: 0, current_search: 2 },
        committed_changes: [{ scope: "CURRENT_SEARCH", field: field.key, old: item, new: { ...item, strength: "HARD" } }],
        snapshot: { ...profile, versions: { persistent: 0, current_search: 2 },
          profile: { items: { [field.key]: { ...item, strength: "HARD" } }, unresolved_notes: [] } } } });
    }
    return route.fulfill({ status: 404, json: {} });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Trợ lý Miu AI", exact: true }).click();
  const fieldRow = page.getByRole("button", { name: /Thời điểm chuyển vào/ });
  await fieldRow.click();
  const dialog = page.getByRole("dialog", { name: "Sửa hồ sơ" });
  await dialog.getByLabel("Mức cần thiết").selectOption("HARD");
  await dialog.getByRole("button", { name: "Lưu thay đổi" }).click();
  await expect.poll(() => payloads[0]?.operations).toEqual([
    { op: "SET", field: field.key, value: date, strength: "HARD" },
  ]);
  await expect(dialog.getByLabel("Mức cần thiết")).toBeDisabled();
  await dialog.getByRole("button", { name: "Đóng", exact: true }).click();
  await page.getByRole("button", { name: "Xác nhận lại lượt lưu", exact: true }).click();
  await expect(dialog.getByLabel("Mức cần thiết")).toHaveValue("HARD");
  await dialog.getByRole("button", { name: "Xác nhận lại lượt lưu" }).click();
  await expect(dialog).toBeHidden();
  expect(payloads).toHaveLength(2);
  expect(payloads[1]).toEqual(payloads[0]);
});

test("a conflict keeps the draft and shows the latest value in the selected write scope", async ({ page }) => {
  const owner = "an";
  const search = "99aca06a-4b1f-4627-bce8-f16db20c02c0";
  const conversation = { id: "86f9c2b0-3fa9-46a2-9ab3-8c911c144dfa", search_id: search, title: "Đợt tìm của An", created_at: 10 };
  const key = "budget.max";
  const field: Field = { key, group: "budget", label: "Ngân sách tối đa",
    description: "Mức ngân sách cao nhất chấp nhận được", kind: "integer", options: null,
    unit: "VND/month", minimum: 1, maximum: 1_000_000_000 };
  const oldVersions = { persistent: 1, current_search: 2 };
  const newVersions = { persistent: 2, current_search: 3 };
  const defaultsBase: Item = { state: "KNOWN", value: 4_000_000, strength: null, scope: "PERSISTENT" };
  const snapshot = (scope: Profile["scope"], versions: Profile["versions"], item: Item): Profile => ({
    scope, versions, profile: { items: { [key]: item }, unresolved_notes: [] },
  });
  const effective = snapshot("EFFECTIVE", oldVersions, { ...defaultsBase, scope: "CURRENT_SEARCH", value: 6_000_000 });
  const original = snapshot("PERSISTENT", oldVersions, defaultsBase);
  const changed = snapshot("PERSISTENT", newVersions, { ...defaultsBase, value: 5_000_000 });
  const payloads: Record<string, unknown>[] = [];
  await page.route("**/api/v1/**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/v1/auth/session") return route.fulfill({ json: { account: owner, model_mode: "fixture" } });
    if (url.pathname === "/api/v1/conversations") return route.fulfill({ json: { conversations: [conversation] } });
    if (url.pathname === "/api/v1/conversations/" + conversation.id) {
      return route.fulfill({ json: { ...conversation, messages: [], active_run_id: null } });
    }
    if (url.pathname === "/api/v1/preferences/catalog") return route.fulfill({ json: { fields: [field] } });
    if (url.pathname === "/api/v1/preferences") {
      if (request.method() === "GET") {
        return route.fulfill({ json: url.searchParams.get("scope") === "PERSISTENT"
          ? payloads.length ? changed : original : effective });
      }
      const payload = request.postDataJSON();
      payloads.push(payload);
      if (payloads.length === 1) return route.fulfill({ status: 409,
        json: { status: "VERSION_CONFLICT", snapshot: { ...effective, versions: newVersions } } });
      return route.fulfill({ json: { status: "SUCCESS", operation_id: payload.operation_id,
        versions: { persistent: 3, current_search: 3 }, committed_changes: [], snapshot: null } });
    }
    return route.fulfill({ status: 404, json: {} });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Trợ lý Miu AI", exact: true }).click();
  await page.getByRole("button", { name: "Xem lại nhu cầu" }).click();
  await page.getByRole("button", { name: "Mặc định", exact: true }).click();
  const row = page.getByRole("button", { name: /Ngân sách tối đa/ });
  await row.click();
  const dialog = page.getByRole("dialog", { name: "Sửa hồ sơ" });
  const scope = dialog.getByLabel("Phạm vi");
  const value = dialog.getByLabel("Giá trị", { exact: true });
  await expect(scope).toHaveValue("CURRENT_SEARCH");
  await expect(value).toHaveValue("4000000");
  await scope.selectOption("PERSISTENT");
  await value.fill("4500000");
  await dialog.getByRole("button", { name: "Lưu thay đổi" }).click();
  const conflict = dialog.getByRole("alert");
  await expect(conflict).toContainText("5.000.000 đ/tháng");
  await expect(conflict).not.toContainText("6.000.000 đ/tháng");

  await dialog.getByRole("button", { name: "Đóng", exact: true }).click();
  await row.click();
  await expect(scope).toHaveValue("PERSISTENT");
  await expect(value).toHaveValue("4500000");
  await dialog.getByRole("button", { name: "Lưu theo bản mới" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Đã lưu vào hồ sơ mặc định." })).toBeVisible();
  expect(payloads[1]?.scope).toBe("PERSISTENT");
  expect(payloads[1]?.expected_versions).toEqual(newVersions);
  expect(payloads[1]?.operation_id).not.toEqual(payloads[0]?.operation_id);
  expect(payloads[1]?.operations).toEqual([{ op: "SET", field: key, value: 4_500_000, strength: null }]);
});
