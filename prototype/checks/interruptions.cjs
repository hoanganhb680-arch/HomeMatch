// A fresh context per scenario. Trace only timings and statuses, never messages or cookies.
const { chromium, expect } = require("../../web/node_modules/@playwright/test");
const assert = require("node:assert/strict");
const url = "http://127.0.0.1:13055";
const limit = { timeout: 1600 };
let failed = 0;
async function scenario(browser, name, test) {
  const context = await browser.newContext({ reducedMotion: "reduce" });
  const errors = [],
    traffic = {};
  const start = Date.now();
  context.setDefaultTimeout(2500);
  context.on("response", (r) => {
    const key = new URL(r.url()).pathname + " " + r.status();
    traffic[key] = (traffic[key] || 0) + 1;
  });
  context.on("page", (page) =>
    page.on("pageerror", (err) => errors.push(err.name)),
  );
  const open = async () => {
    const page = await context.newPage();
    await page.goto(url);
    await page.click("nav [data-go=explore]");
    return page;
  };
  let error;
  try {
    await test(open, context);
    assert.deepEqual(errors, []);
  } catch (e) {
    failed++;
    error = String(e).split("\n").slice(0, 6).join(" ").slice(0, 270);
  } finally {
    console.log(
      JSON.stringify({
        name,
        ms: Date.now() - start,
        errors,
        traffic: Object.fromEntries(
          Object.entries(traffic).filter(
            ([k]) =>
              !k.startsWith("/static") &&
              !k.startsWith("/fonts") &&
              !k.startsWith("/leaflet"),
          ),
        ),
        pass: !error,
        error,
      }),
    );
    await context.close();
  }
}
async function edit(p) {
  await p.locator("[data-room]").first().click();
  await p.click("#sheet [data-panel=edit]");
}
async function holdWrites(p) {
  await p.evaluate(
    () =>
      new Promise((ready) => {
        navigator.locks.request(
          "homematch:preview:05",
          () =>
            new Promise((done) => {
              window.releaseWrite = done;
              ready();
            }),
        );
      }),
  );
}
(async () => {
  const browser = await chromium.launch();
  try {
    await scenario(browser, "ranked-find-survives-back", async (open, c) => {
      const p = await open();
      const ids = (
        await p
          .locator(".card")
          .evaluateAll((items) => items.map((item) => item.dataset.card))
      )
        .slice(0, 3)
        .reverse();
      await c.route("**/plan", (r) =>
        r.fulfill({ json: { action: "find", ids } }),
      );
      await p.fill("#search input", "Tìm phòng");
      await p.click("#search .solid");
      await expect(p.locator(".card")).toHaveCount(ids.length, limit);
      await p.locator("[data-room]").first().click();
      await p.goBack();
      await expect(p.locator(".card").first()).toHaveAttribute(
        "data-card",
        ids[0],
        limit,
      );
      assert.deepEqual(
        await p
          .locator(".card")
          .evaluateAll((items) => items.map((item) => item.dataset.card)),
        ids,
      );
    });
    await scenario(browser, "partial-comparison", async (open, c) => {
      const p = await open();
      const ids = await p
        .locator(".card")
        .evaluateAll((items) =>
          items.slice(0, 2).map((item) => item.dataset.card),
        );
      await c.route("**/plan", (r) =>
        r.fulfill({
          json: { action: "compare", ids, costs: {} },
        }),
      );
      await p.click("[data-panel=ai]:visible");
      await p.fill("#ai textarea", "So hai phòng");
      await p.click("#ai .solid");
      await expect(p.locator("#ai output")).not.toBeEmpty(limit);
      await expect(p.locator("#ai textarea")).toHaveValue(
        "So hai phòng",
        limit,
      );
      await expect(p.locator("table")).toHaveCount(0, limit);
    });
    await scenario(browser, "unchanged-fees", async (open) => {
      const p = await open();
      await edit(p);
      await p.click("#edit .solid");
      await expect(p.locator(".sum")).toBeVisible(limit);
      await expect(p.locator("#sheet")).not.toContainText(
        "Có phí bạn cập nhật",
        limit,
      );
      await p.click("#sheet [data-panel=edit]");
      await expect(p.locator("[data-undo]")).toHaveCount(0, limit);
    });
    await scenario(browser, "invalid-catalog-cost", async (open, c) => {
      await c.route("**/catalog", async (route) => {
        const items = await (await route.fetch()).json();
        items[0].parking = "150000";
        await route.fulfill({ json: items });
      });
      const p = await open();
      await expect(p.locator("[role=alert]")).toBeVisible(limit);
      await expect(p.locator(".card")).toHaveCount(0, limit);
      await c.unroute("**/catalog");
      await p.click("[data-retry]");
      await expect(p.locator(".card").first()).toBeVisible(limit);
    });
    await scenario(browser, "damaged-local-data", async (open, c) => {
      const raw = JSON.stringify({
        saved: [],
        added: [null],
        edits: {},
        visits: {},
      });
      await c.addInitScript((value) => {
        if (location.protocol === "http:")
          localStorage.setItem("homematch:preview:05", value);
      }, raw);
      const p = await open();
      await expect(p.locator(".card").first()).toBeVisible(limit);
      await expect(p.locator("[role=alert]")).toContainText("dữ liệu", limit);
      await p.locator("[data-save]").first().click();
      await expect(p.locator("#notice")).toContainText("Chưa lưu", limit);
      assert.equal(
        await p.evaluate(() => localStorage.getItem("homematch:preview:05")),
        raw,
      );
    });
    await scenario(browser, "new-draft-while-saving", async (open) => {
      const p = await open();
      await p.click("nav [data-go=saved]");
      await p.click(".row [data-panel=add]");
      await p.fill("[name=title]", "Tin trước");
      await p.fill("[name=address]", "Khu thử");
      await p.fill("[name=rent]", "3740000");
      await holdWrites(p);
      await p.click("#add .solid");
      await p.goBack();
      await p.click(".row [data-panel=add]");
      await p.fill("[name=title]", "Tin sau");
      await p.evaluate(() => window.releaseWrite());
      await p.waitForFunction(() =>
        localStorage.getItem("homematch:preview:05"),
      );
      await p.goBack();
      await expect(p.locator(".card")).toHaveCount(1, limit);
      await p.click(".row [data-panel=add]");
      await expect(p.locator("[name=title]")).toHaveValue("Tin sau", limit);
    });
    await scenario(browser, "reopened-form-while-saving", async (open) => {
      const p = await open();
      await edit(p);
      await holdWrites(p);
      await p.fill("[name=parking]", "193400");
      await p.click("#edit .solid");
      await p.goBack();
      await p.click("#sheet [data-panel=edit]");
      await p.fill("[name=utilities]", "283400");
      await p.evaluate(() => window.releaseWrite());
      await p.waitForFunction(() =>
        localStorage.getItem("homematch:preview:05"),
      );
      await p.click("#edit .solid");
      await expect(p.locator(".sum")).toBeVisible(limit);
      await p.reload();
      await expect(p.locator("#sheet")).toContainText("193.400", limit);
      await expect(p.locator("#sheet")).toContainText("283.400", limit);
    });
    await scenario(browser, "visit-conflict-keeps-draft", async (open) => {
      const a = await open(),
        b = await open();
      for (const p of [a, b]) {
        await p.locator("[data-room]").first().click();
        await p.click("#sheet [data-panel=visit]");
      }
      await a.fill("[name=date]", "2031-08-01T13:45");
      await b.fill("[name=date]", "2031-08-02T11:30");
      await a.click("#visit .solid");
      await expect(a.locator(".sum")).toBeVisible(limit);
      await b.click("#visit .solid");
      await expect(b.locator("[data-reload]")).toBeVisible(limit);
      await expect(b.locator("[name=date]")).toHaveValue(
        "2031-08-02T11:30",
        limit,
      );
      await b.click("[data-reload]");
      await expect(b.locator("[name=date]")).toHaveValue(
        "2031-08-01T13:45",
        limit,
      );
    });
    await scenario(browser, "bad-geometry-retry", async (open, c) => {
      await c.route("**/overview", (r) =>
        r.fulfill({
          json: {
            type: "FeatureCollection",
            bbox: [105, 20, 106, 22],
            features: [
              {
                type: "Feature",
                properties: {},
                geometry: { type: "Point", coordinates: [] },
              },
            ],
          },
        }),
      );
      const p = await open();
      await expect(p.locator("#map")).toContainText("Không mở được", limit);
      await c.unroute("**/overview");
      await p.click("#map button");
      await expect(p.locator(".pricePin").first()).toBeVisible(limit);
    });
    await scenario(browser, "tabs-save", async (open) => {
      const a = await open(),
        b = await open();
      await Promise.all([
        a.locator("[data-save]").nth(0).click(),
        b.locator("[data-save]").nth(1).click(),
      ]);
      await a.reload();
      await a.click("nav [data-go=saved]");
      await expect(a.locator(".card")).toHaveCount(2, limit);
    });
    await scenario(browser, "tabs-different-fields", async (open) => {
      const a = await open(),
        b = await open();
      await edit(a);
      await edit(b);
      await a.fill("[name=parking]", "180333");
      await b.fill("[name=utilities]", "276444");
      await a.click("#edit .solid");
      await expect(a.locator(".sum")).toBeVisible(limit);
      await b.click("#edit .solid");
      await expect(b.locator(".sum")).toBeVisible(limit);
      await b.reload();
      await expect(b.locator("#sheet")).toContainText("180.333", limit);
      await expect(b.locator("#sheet")).toContainText("276.444", limit);
    });
    await scenario(browser, "tabs-same-field-conflict", async (open) => {
      const a = await open(),
        b = await open();
      await edit(a);
      await edit(b);
      await a.fill("[name=parking]", "155000");
      await b.fill("[name=parking]", "266000");
      await a.click("#edit .solid");
      await expect(a.locator(".sum")).toBeVisible(limit);
      await b.click("#edit .solid");
      await expect(b.locator(".feedback")).toContainText("chưa ghi đè", limit);
      await expect(b.locator("[name=parking]")).toHaveValue("266000", limit);
      await b.click("[data-reload]");
      await expect(b.locator("[name=parking]")).toHaveValue("155000", limit);
      await a.reload();
      await expect(a.locator("#sheet")).toContainText("155.000", limit);
    });
    await scenario(browser, "zero-budget", async (open) => {
      const p = await open();
      await p.click(".filters [data-panel=profile]");
      await p.fill("[name=cap]", "0");
      await p.click("#profile .solid");
      await expect(p.locator("#profile")).toBeVisible(limit);
      assert.equal(
        await p.locator("[name=cap]").evaluate((e) => e.checkValidity()),
        false,
      );
    });
    await scenario(browser, "invalid-catalog-response", async (open, c) => {
      await c.route("**/catalog", (r) =>
        r.fulfill({ status: 503, json: { detail: "unavailable" } }),
      );
      const p = await open();
      await expect(p.locator("[role=alert]")).toBeVisible(limit);
      await p.click(".empty [data-panel=add]");
      await expect(p.locator("#add")).toBeVisible(limit);
      await p.goBack();
      await c.unroute("**/catalog");
      await p.click("[data-retry]");
      await expect(p.locator(".card").first()).toBeVisible(limit);
    });
    await scenario(browser, "budget-scope-conflict", async (open) => {
      const a = await open(),
        b = await open();
      for (const page of [a, b])
        await page.click(".filters [data-panel=profile]");
      await a.fill("[name=cap]", "4500000");
      await b.selectOption("[name=basis]", "rent");
      await a.click("#profile .solid");
      await expect(a.locator("#profile")).toHaveCount(0, limit);
      await b.click("#profile .solid");
      await expect(b.locator("[data-reload]")).toBeVisible(limit);
      await b.click("[data-reload]");
      await expect(b.locator("[name=cap]")).toHaveValue("4500000", limit);
      await expect(b.locator("[name=basis]")).toHaveValue("total", limit);
    });
    await scenario(browser, "storage-full", async (open, c) => {
      await c.addInitScript(() => {
        Storage.prototype.setItem = () => {
          throw new DOMException(
            "Simulated full storage",
            "QuotaExceededError",
          );
        };
      });
      const p = await open();
      await p.locator("[data-save]").first().click();
      await expect(p.locator("#notice")).toContainText("Chưa lưu", limit);
      await expect(p.locator(".heart.filled")).toHaveCount(0, limit);
      await edit(p);
      await p.fill("[name=parking]", "177111");
      await p.click("#edit .solid");
      await expect(p.locator(".feedback")).toContainText("Chưa lưu", limit);
      await expect(p.locator("[name=parking]")).toHaveValue("177111", limit);
    });
    await scenario(browser, "map-back-online", async (open, c) => {
      await c.route("**/overview", (r) => r.abort());
      const p = await open();
      await expect(p.locator("#map")).toContainText("Không mở được", limit);
      await c.unroute("**/overview");
      await p.click("nav [data-go=saved]");
      await p.click("nav [data-go=explore]");
      await expect(p.locator(".pricePin").first()).toBeVisible(limit);
    });
    await scenario(browser, "back-while-saving", async (open) => {
      const p = await open();
      await p.click("nav [data-go=saved]");
      await p.click(".row [data-panel=add]");
      await p.fill("[name=title]", "Nháp đang chờ");
      await p.fill("[name=address]", "Khu thử");
      await p.fill("[name=rent]", "3740000");
      await holdWrites(p);
      await p.click("#add .solid");
      await p.goBack();
      await expect(p.locator("#sheet")).not.toBeVisible(limit);
      await p.evaluate(() => window.releaseWrite());
      await expect(p.locator(".card")).toHaveCount(1, limit);
      await expect(p.locator("#sheet")).not.toBeVisible(limit);
      await p.click(".row [data-panel=add]");
      await expect(p.locator("[name=title]")).toHaveValue("", limit);
    });
  } finally {
    await browser.close();
  }
  if (failed) process.exitCode = 1;
})();
