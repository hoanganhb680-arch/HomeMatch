import { expect, test } from "@playwright/test";
import { signInFromHome } from "./sign-in";

test("session changes reach open tabs without a reload or interaction", async ({ page, context }) => {
  const login = page.getByRole("button", {name:"Đăng nhập", exact:true});
  const primary = process.env.HOMEMATCH_LOGIN_USERNAME ?? "an";
  await signInFromHome(page, primary);
  await expect(page.locator(".account")).toBeVisible();
  const peer = await context.newPage();
  await peer.goto("/");
  await expect(peer.locator(".account")).toBeVisible();
  await page.getByRole("button", {name:"Thoát", exact:true}).click();
  await expect(login).toBeVisible();
  await expect(peer.getByRole("button", {name:"Đăng nhập", exact:true})).toBeVisible();
  await expect(peer.locator(".main-panel")).toHaveCount(0);
  await signInFromHome(page, "binh");
  await expect(page.locator(".account")).toBeVisible();
  await expect(peer.locator(".account")).toHaveText(await page.locator(".account").textContent() ?? "");
  await peer.getByRole("button", {name:"Thoát",exact:true}).click();
  await expect(login).toBeVisible();
});

test("sign-in supports keyboard, password visibility, errors, and a narrow viewport", async ({ page }) => {
  const username = process.env.HOMEMATCH_LOGIN_USERNAME ?? "an";
  const password = process.env.DEMO_PASSWORD ?? "homematch-demo";
  await page.goto("/");
  const heading = page.getByRole("heading", { name: "Đăng nhập", exact: true });
  await expect(heading).toBeVisible();

  for (const width of [320, 390, 768, 1440]) {
    await page.setViewportSize({ width, height: 850 });
    await expect(heading).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }

  const account = page.getByRole("textbox", { name: "Tài khoản", exact: true });
  const secret = page.getByLabel("Mật khẩu", { exact: true });
  await expect(account).toHaveAttribute("autocomplete", "username");
  await expect(secret).toHaveAttribute("autocomplete", "current-password");
  await account.fill(username);
  await secret.fill("mat-khau-khong-dung");
  await page.getByRole("button", { name: "Hiện mật khẩu", exact: true }).click();
  await expect(secret).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Ẩn mật khẩu", exact: true }).click();
  await expect(secret).toHaveAttribute("type", "password");
  await secret.press("Enter");
  await expect(page.getByRole("alert").filter({ hasText: "Tài khoản hoặc mật khẩu không đúng." })).toBeVisible();
  await expect(secret).toBeFocused();

  await secret.fill(password);
  await secret.press("Enter");
  await expect(page.getByRole("heading", { name: "Tìm nhà của bạn" })).toBeVisible();
  const session = await page.request.get("/api/v1/auth/session");
  expect(session.ok()).toBeTruthy();
  if (process.env.HOMEMATCH_LOGIN_USERNAME) {
    expect((await session.json()).display_name).toBe(username);
  }
});
