// Real browser against the isolated prototype. Pass --local for Qwen calls.
const { chromium, expect } = require("../../web/node_modules/@playwright/test");
const assert = require("node:assert/strict");
const url = "http://127.0.0.1:13055";
let passed = 0,
  failed = 0;
async function check(browser, width, name, fn) {
  const p = await browser.newPage({
    viewport: { width, height: width < 760 ? 820 : 900 },
    reducedMotion: "reduce",
  });
  const errors = [];
  p.setDefaultTimeout(4000);
  p.on("pageerror", (e) => errors.push(String(e)));
  try {
    await p.goto(url);
    await p.waitForSelector(".hero");
    const act = async (selector) => p.locator(selector).first().click();
    const fit = async () =>
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
        "overflow",
      );
    await fn(p, act, fit);
    await fit();
    assert.deepEqual(errors, []);
    console.log("OK", width, name);
    passed++;
  } catch (e) {
    console.log("FAIL", width, name, String(e).slice(0, 460), errors);
    failed++;
  } finally {
    await p.close();
  }
}
async function main() {
  const b = await chromium.launch();
  try {
    for (const w of [320, 390, 768, 1440]) {
      await check(
        b,
        w,
        "map / pin / detail / Back / missing pin",
        async (p, click, fit) => {
          await fit();
          await click("nav [data-go=explore]");
          await fit();
          if (w < 760) await click("[data-map]");
          await expect(p.locator(".pricePin")).toHaveCount(4);
          const pin = p.locator(".pricePin").first();
          const name = await pin.getAttribute("title");
          await pin.click();
          await expect(p.locator("#title")).toHaveText(name);
          await p.goBack();
          await expect(p.locator("#map")).toBeVisible();
          await click("[data-missing]");
          await expect(p.locator(".card")).toHaveCount(1);
          await expect(p.locator(".card")).toContainText("Thiếu ghim");
          await p.goBack();
          await expect(p.locator(".card")).toHaveCount(5);
        },
      );
      await check(
        b,
        w,
        "compare / cap / feedback / undo",
        async (p, click, fit) => {
          await click("nav [data-go=explore]");
          await click("[data-select=hue]");
          await click("[data-select=lang]");
          await click("[data-panel=compare]");
          await fit();
          await click("#sheet [data-panel=profile]");
          await p.fill("[name=cap]", "4000000");
          await click("#profile .solid");
          await click("[data-edit=hue]");
          await p.fill("[name=parking]", "300000");
          await expect(p.locator("#sum")).toContainText("Vượt trần 50.000");
          await click("#edit .solid");
          await expect(p.locator("table")).toContainText("4.050.000");
          await expect(p.locator("table")).toContainText("Điện nước");
          await click("[data-edit=hue]");
          await click("[data-undo]");
          await expect(p.locator("table")).toContainText("3.750.000");
          await p.keyboard.press("Escape");
          await expect(p.locator("#sheet")).not.toBeVisible();
          await expect(p.locator("[data-card=hue]")).toContainText("3.750.000");
          await expect(p.locator(".pricePin").first()).toHaveText("≥ 3,75 tr");
        },
      );
      await check(
        b,
        w,
        "add / saved / calendar / refresh / cancel",
        async (p, click) => {
          await click(".hero [data-panel=add]");
          await p.fill("[name=title]", "<span>Thử & A</span>");
          await p.fill("[name=address]", "Ngõ khác");
          await p.fill("[name=rent]", "2300123");
          await click("#add .solid");
          await expect(p.locator("#title")).toHaveText("<span>Thử & A</span>");
          await click("#sheet [data-panel=visit]");
          await p.fill("[name=date]", "2030-03-02T17:30");
          await click("#visit .solid");
          await expect(p.locator("#title")).toHaveText("<span>Thử & A</span>");
          await p.keyboard.press("Escape");
          await click("nav [data-go=visits]");
          await p.reload();
          await expect(p.locator(".card")).toContainText("2.300.123");
          await click("[data-visit]");
          await click("[data-cancel]");
          await expect(p.locator(".empty")).toBeVisible();
          await click("nav [data-go=saved]");
          await expect(p.locator(".card")).toHaveCount(1);
          await click(".heart");
          await expect(p.locator(".empty")).toBeVisible();
        },
      );
    }
    await check(
      b,
      1280,
      "unavailable map + model, manual path",
      async (p, click) => {
        await p.route("**/overview", (r) => r.abort());
        await p.route("**/plan", (r) =>
          r.fulfill({ status: 503, json: { detail: "offline" } }),
        );
        await p.reload();
        await p.fill("#search input", "Thử tìm");
        await click("#search .solid");
        await expect(p.locator("#notice")).toContainText("trợ lý");
        await click("nav [data-go=explore]");
        await expect(p.locator("#map")).toContainText("Không mở được");
        await click("[data-save=hue]");
        await click("nav [data-go=saved]");
        await expect(p.locator(".card")).toHaveCount(1);
      },
    );
    await check(
      b,
      390,
      "delayed response / stale result / back / draft",
      async (p, click) => {
        let release;
        const wait = new Promise((r) => (release = r));
        await p.route("**/plan", async (r) => {
          await wait;
          await r
            .fulfill({ json: { action: "find", ids: [] } })
            .catch(() => {});
        });
        await click("nav [data-panel=ai]");
        await p.fill("textarea", "Bản nháp");
        const req = p.waitForRequest("**/plan");
        await click("#ai .solid");
        await req;
        await p.goBack();
        await click("nav [data-go=saved]");
        release();
        await click("nav [data-panel=ai]");
        await expect(p.locator("textarea")).toHaveValue("Bản nháp");
        await p.goBack();
        await expect(p.locator(".empty")).toContainText("Chưa lưu");
      },
    );
    await check(
      b,
      390,
      "draft / Back / history / no double addition",
      async (p, click) => {
        await click(".hero [data-panel=add]");
        await p.fill("[name=title]", "Nháp ở điện thoại");
        await p.fill("[name=address]", "Gần chỗ làm");
        await p.goBack();
        await click("nav [data-go=saved]");
        await click(".row [data-panel=add]");
        await expect(p.locator("[name=title]")).toHaveValue(
          "Nháp ở điện thoại",
        );
        await p.fill("[name=rent]", "3000000");
        await click("#add .solid");
        await p.goBack();
        await expect(p.locator(".card")).toHaveCount(1);
        await click(".row [data-panel=add]");
        await expect(p.locator("[name=title]")).toHaveValue("");
      },
    );
    await check(
      b,
      1440,
      "scope / card / pin / no model call",
      async (p, click) => {
        let n = 0;
        p.on("request", (r) => {
          if (r.url().endsWith("/plan")) n++;
        });
        await click("nav [data-go=explore]");
        await click(".filters [data-panel=profile]");
        await p.fill("[name=cap]", "3600000");
        await p.selectOption("[name=basis]", "rent");
        await click("#profile .solid");
        await expect(p.locator(".results .card")).toHaveCount(3);
        await expect(p.locator(".pricePin").first()).toHaveText("3,6 tr");
        await click(".filters [data-panel=profile]");
        await p.selectOption("[name=basis]", "total");
        await click("#profile .solid");
        await expect(p.locator(".results .card")).toHaveCount(1);
        await expect(p.locator(".pricePin")).toHaveCount(0);
        await expect(p.locator(".results .card")).toContainText("Thiếu ghim");
        assert.equal(n, 0);
      },
    );
    if (process.argv.includes("--local")) {
      await check(
        b,
        390,
        "compare selected via local agent after fee change",
        async (p, click) => {
          await click("nav [data-go=explore]");
          await click("[data-room=hue]");
          await click("#sheet [data-panel=edit]");
          await p.fill("[name=parking]", "215000");
          await click("#edit .solid");
          await expect(p.locator(".sum")).toContainText("3.965.000");
          await p.goBack();
          await click("[data-select=hue]");
          await click("[data-select=lang]");
          await click("nav [data-panel=ai]");
          await p.fill(
            "textarea",
            "So chi phí của hai phòng đang chọn giúp mình.",
          );
          // Wait for the actual plan outcome including the server's 10 s deadline.
          // A timeout or fallback from the server still fails the checks below.
          const response = p.waitForResponse("**/plan", { timeout: 12000 });
          await click("#ai .solid");
          const wire = await response;
          console.log(
            "POST /plan",
            wire.status(),
            Math.round(wire.request().timing().responseStart),
            "ms to headers",
          );
          assert.equal(wire.status(), 200);
          const plan = await wire.json();
          assert.equal(plan.action, "compare");
          assert.equal(plan.costs.hue.floor, 3965000);
          assert.deepEqual(plan.costs.hue.missing, ["utilities"]);
          assert(plan.differences.includes("parking"));
          await expect(p.locator("table")).toContainText("3.965.000");
        },
      );
      await check(
        b,
        1440,
        "local model from UI / selection / defer",
        async (p, click) => {
          const calls = [];
          p.on("request", (r) => {
            if (r.url().endsWith("/plan")) calls.push(r.postDataJSON().request);
          });
          await p.fill(
            "#search input",
            "Cho mình xem các phòng ở Đống Đa, giá thuê không quá 3,6 triệu nhé",
          );
          await click("#search .solid");
          await expect(p.locator(".results .card")).toHaveCount(2, {
            timeout: 12000,
          });
          assert.deepEqual(
            (
              await p
                .locator(".card")
                .evaluateAll((cards) => cards.map((c) => c.dataset.card))
            ).sort(),
            ["kham", "lang"],
          );
          await click(".tools [data-panel=ai]");
          await p.fill("textarea", "Giờ đừng tìm thêm, để khi khác nhé.");
          await click("#ai .solid");
          await expect(p.locator("#ai output")).toContainText("Đã dừng", {
            timeout: 12000,
          });
          assert.equal(calls.length, 2);
        },
      );
    }
  } finally {
    await b.close();
  }
  console.log({ passed, failed });
  if (failed) process.exitCode = 1;
}
main();
