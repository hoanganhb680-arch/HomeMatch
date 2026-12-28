// A disposable preview process. Keep the same browser context and origin across a hard restart.
const assert = require("node:assert/strict");
const { spawn, execFileSync } = require("node:child_process");
const { once } = require("node:events");
const { createServer } = require("node:net");
const { resolve } = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { chromium, expect } = require("../../web/node_modules/@playwright/test");

async function main() {
  const reserve = createServer();
  reserve.listen(0, "127.0.0.1");
  await once(reserve, "listening");
  const { port } = reserve.address();
  await new Promise((done) => reserve.close(done));
  const origin = "http://127.0.0.1:" + port;
  const cwd = resolve(__dirname, "../..");
  const python = process.platform === "win32" ? "Scripts/python.exe" : "bin/python";
  // On Windows the venv launcher may start another process. Spawn the
  // interpreter itself so the PID being stopped always owns the socket.
  const executable = resolve(cwd, "backend/.venv", python);
  const [binary, packages] = JSON.parse(execFileSync(executable,
    ["-c", "import json,sys,sysconfig; print(json.dumps([sys._base_executable,sysconfig.get_path('purelib')]))"],
    { encoding: "utf8", windowsHide: true }));
  let server;
  async function start() {
    server = spawn(binary,
      ["-m", "uvicorn", "prototype.server:app", "--host", "127.0.0.1",
        "--port", String(port), "--no-access-log"],
      { cwd, env: { ...process.env, PYTHONPATH: packages }, windowsHide: true, stdio: "inherit" });
    for (let i = 0; i < 150; i++) {
      assert.equal(server.exitCode, null);
      if ((await fetch(origin + "/catalog").catch(() => null))?.ok) return;
      await delay(100);
    }
    throw Error("Preview did not start");
  }
  async function stop() {
    if (!server || server.exitCode !== null || server.signalCode !== null) return;
    const closed = once(server, "exit");
    server.kill("SIGKILL");
    await closed;
  }

  const browser = await chromium.launch();
  try {
    await start();
    const page = await browser.newPage();
    await page.goto(origin);
    await page.click("nav [data-go=explore]");
    await page.locator("[data-save]").first().click();
    await page.click("nav [data-go=saved]");
    await expect(page.locator(".card")).toHaveCount(1);
    const saved = await page.locator(".card [data-save]").getAttribute("data-save");
    assert.ok(saved);
    await stop();
    await page.reload().then(() => assert.fail("Expected a disconnected origin"),
      (error) => assert.match(error.message, /ERR_CONNECTION|ERR_EMPTY_RESPONSE/));
    await start();
    await page.goto(origin);
    await page.click("nav [data-go=saved]");
    await expect(page.locator(".card")).toHaveCount(1);
    await expect(page.locator(".card [data-save]")).toHaveAttribute("data-save", saved);
    const other = await browser.newPage();
    await other.goto(origin);
    await other.click("nav [data-go=saved]");
    await expect(other.locator(".card")).toHaveCount(0);
    console.log("Saved room survived preview restart and stayed isolated by browser context.");
  } finally {
    await stop();
    await browser.close();
  }
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
