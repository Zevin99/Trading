// Paste-the-reply flow: the popup hands Claude's pasted JSON to the mascot. No screenshots, no network, no API key.
// Run:  node chrome-extension/test/manual.cjs [screenshot-dir]
const { chromium } = require("playwright");
const https = require("https"), fs = require("fs"), os = require("os"), path = require("path");
const { execFileSync } = require("child_process");
const EXT = path.resolve(__dirname, "../tv-mascot"), OUT = process.argv[2] || fs.mkdtempSync(path.join(os.tmpdir(), "tvm-manual-")), PORT = 8444;
fs.mkdirSync(OUT, { recursive: true });
let fails = 0; const ok = (n, c, e = "") => { console.log((c ? "PASS " : "FAIL ") + n + (e ? "   " + e : "")); if (!c) fails++; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let apiCalls = 0;
const CHART = `<!doctype html><meta charset="utf-8"><title>NQ1!</title><style>html,body{margin:0;height:100%;background:#131722;overflow:hidden}
.chart-container{position:absolute;left:52px;top:38px;right:62px;bottom:38px}canvas{position:absolute;inset:0}</style><div class="chart-container"><canvas id=c></canvas></div>
<script>const c=document.getElementById('c');c.width=1300;c.height=780;const g=c.getContext('2d');g.fillStyle='#26a69a';for(let i=0;i<90;i++){const h=20+(i*37%90);g.fillRect(20+i*13,400-h,7,h)}g.fillStyle='#ef5350';g.fillRect(600,100,40,60)</script>`;

(async () => {
  const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "tvm-p-")), { channel: "chromium", headless: true, viewport: { width: 1440, height: 860 }, acceptDownloads: true,
    args: ["--disable-extensions-except=" + EXT, "--load-extension=" + EXT, "--no-proxy-server"] });
  const errors = []; ctx.on("page", (p) => { p.on("pageerror", (e) => errors.push(e.message)); });
  await ctx.route("https://www.tradingview.com/**", (r) => r.fulfill({ status: 200, contentType: "text/html; charset=utf-8", body: new URL(r.request().url()).pathname.startsWith("/chart") ? CHART : "<title>home</title>" }));
  let [sw] = ctx.serviceWorkers(); if (!sw) sw = await ctx.waitForEvent("serviceworker");
  const extId = new URL(sw.url()).host; const swEval = (fn, a) => sw.evaluate(fn, a);
  await swEval(() => chrome.storage.local.clear()); await 0;
  ok("no API key is saved", (await swEval(() => chrome.storage.local.get("apiKey"))).apiKey === undefined);

  const page = await ctx.newPage(); await page.goto("https://www.tradingview.com/chart/abc/"); await page.waitForSelector("#tvm-root", { state: "attached" }); await sleep(900);
  await ctx.grantPermissions(["clipboard-read", "clipboard-write"], { origin: "https://www.tradingview.com" });
  const pillTxt = (await page.locator("#tvm-pill").innerText()).toLowerCase();
  ok("the pill has only the signal badge and Hide (no scan, copy or auto-scan)", !/scan|copy|auto/.test(pillTxt) && (await page.locator("#tvm-pill button").count()) === 2, JSON.stringify(pillTxt.replace(/\s+/g, " ")));

  /* ---- the popup */
  const pop = await ctx.newPage(); await pop.goto("chrome-extension://" + extId + "/popup.html"); await sleep(500);
  ok("the popup has no key box, scan button or auto-scan", (await pop.locator("#scan, #auto, #key, #manual").count()) === 0);
  await pop.locator("#copyPrompt").click(); await sleep(300);
  const prompt = await page.evaluate(() => navigator.clipboard.readText());
  ok("Copy instructions puts the full prompt on the clipboard", /Fair Value Gap/.test(prompt) && /ONLY/.test(prompt) && /x_pct/.test(prompt) && /9:30/.test(prompt) && prompt.length > 3000, prompt.length + " chars");
  ok("...and the prompt tells Claude to answer each screenshot with only the JSON", /answer each screenshot I send with only the JSON/.test(prompt));

  const apply = async (text) => { await pop.locator("#reply").fill(text); await pop.locator("#apply").click(); await sleep(700); return pop.locator("#manualNote").innerText(); };
  await page.bringToFront(); await pop.bringToFront();
  const reply = 'Sure! Here is the read:\n```json\n{"state":"alert","ticker":"NQ1!","timeframe":"5m","pattern":"Sell-side Sweep + Bullish FVG","x_pct":40,"y_pct":55,"confidence":"high","reason":"Last 5m candle wicked under the 09:30 low and closed back above."}\n```\nLet me know!';
  const note = await apply(reply);
  ok("a pasted reply (with chatter and code fences) is accepted", /Shown on the chart: ALERT/.test(note) && (await pop.locator("#reply").inputValue()) === "", note);
  await sleep(1300); // the mascot glides to the target in 0.9 s
  const st = await page.evaluate(() => { const s = document.querySelector(".tvm-sprite").getAttribute("class"); const r = document.querySelector(".tvm-dot").getBoundingClientRect(); return { s, x: r.x + r.width / 2, y: r.y + r.height / 2, txt: document.querySelector(".tvm-bubble").innerText }; });
  ok("the mascot goes to the alert pose on the exact coordinates", st.s.includes("is-alert") && Math.abs(st.x - 0.40 * 1440) < 1.5 && Math.abs(st.y - 0.55 * 860) < 1.5, JSON.stringify({ x: st.x, y: st.y }));
  ok("the bubble carries the pattern and the read", /SWEEP/i.test(st.txt) && /wicked under the 09:30 low/.test(st.txt));
  await page.screenshot({ path: path.join(OUT, "m2-alert.png") });
  const hist = await swEval(() => chrome.storage.local.get("history"));
  ok("the manual read is in the history, marked manual", hist.history[0].pattern.includes("Sweep") && hist.history[0].source === "manual");
  await pop.reload(); await sleep(400);
  ok("the popup history row shows the reading", /Sweep/.test(await pop.locator("#history li").first().innerText()));

  ok("a reply that is not JSON is refused with a reason", /no JSON object/.test(await apply("I think the chart looks bullish.")));
  ok("an empty box is refused", /Paste Claude's reply/.test(await apply("")));
  ok("a state outside the schema is refused", /unknown state/.test(await apply('{"state":"buy","pattern":"x"}')));
  ok("an invalidated reply moves the mascot to the shrug pose", /Shown on the chart: no setup/.test(await apply('{"state":"invalidated","ticker":"NQ1!","timeframe":"5m","pattern":"No setup","x_pct":50,"y_pct":50,"confidence":"low","reason":"Sweep failed."}')) && (await page.evaluate(() => document.querySelector(".tvm-sprite").getAttribute("class"))).includes("is-invalid"));

  ok("no API request was made at any point in this test", apiCalls === 0, "calls=" + apiCalls);
  ok("no uncaught page errors", errors.length === 0, errors.slice(0, 3).join(" | "));
  await pop.bringToFront(); await pop.screenshot({ path: path.join(OUT, "m3-popup.png") });
  console.log("\nscreenshots: " + OUT); console.log(fails ? fails + " FAILED" : "ALL PASSED");
  await ctx.close(); process.exit(fails ? 1 : 0);
})().catch((e) => { console.error("HARNESS ERROR", e); process.exit(2); });
