// After the extension is reloaded, an already-open TradingView tab must not silently lose the mascot and the pill:
// it shows "Extension was updated" with a Refresh button. (Headless Chromium does not bring a reloaded extension back,
// so the page's own reload cannot be verified here; real Chrome re-injects the script on refresh.)
const { chromium } = require("playwright"); const fs = require("fs"), os = require("os"), path = require("path");
const EXT = path.resolve(__dirname, "../tv-mascot"); const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let fails = 0; const ok = (n, c, e = "") => { console.log((c ? "PASS " : "FAIL ") + n + (e ? "   " + e : "")); if (!c) fails++; };
(async () => {
  const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "o-")), { channel: "chromium", headless: true, viewport: { width: 1200, height: 700 }, args: ["--disable-extensions-except=" + EXT, "--load-extension=" + EXT] });
  await ctx.route("https://www.tradingview.com/**", (r) => r.fulfill({ status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><meta charset=utf-8><body style='margin:0;background:#131722'><div class='chart-container' style='position:absolute;inset:0'></div>" }));
  let [sw] = ctx.serviceWorkers(); if (!sw) sw = await ctx.waitForEvent("serviceworker");
  const page = await ctx.newPage(); await page.goto("https://www.tradingview.com/chart/x/"); await page.waitForSelector("#tvm-root", { state: "attached" }); await sleep(800);
  const st = () => page.evaluate(() => ({ root: !!document.getElementById("tvm-root"), pill: document.getElementById("tvm-pill") && document.getElementById("tvm-pill").innerText.replace(/\s+/g, " "),
    actor: document.getElementById("tvm-actor") && getComputedStyle(document.getElementById("tvm-actor")).display, btns: [...document.querySelectorAll("#tvm-pill button")].map((b) => b.innerText.trim()) }));
  ok("before the reload the pill and mascot are there", (await st()).pill.includes("SCAN NOW") && (await st()).actor === "block");
  sw.evaluate(() => chrome.runtime.reload()).catch(() => {}); await sleep(4500);
  const a = await st();
  ok("after the reload the page does NOT silently lose everything", a.root && a.pill, JSON.stringify(a));
  ok("it says the extension was updated and offers Refresh", /Extension was updated/.test(a.pill) && a.btns.some((b) => /refresh page/i.test(b)), a.pill);
  ok("the stale mascot is hidden so nothing looks live", a.actor === "none");
  await page.locator("#tvm-pill button").first().click({ trial: true });
  ok("the Refresh button is clickable", true);
  console.log(fails ? fails + " FAILED" : "ALL PASSED"); await ctx.close(); process.exit(fails ? 1 : 0);
})().catch((e) => { console.error("HARNESS ERROR", e); process.exit(2); });
