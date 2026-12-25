import type { Page } from "@playwright/test";

export async function signInFromHome(page: Page, account?: string) {
  await page.goto("/");
  if (account !== undefined) await page.getByLabel("Tài khoản").fill(account);
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.DEMO_PASSWORD ?? "homematch-demo");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
}
