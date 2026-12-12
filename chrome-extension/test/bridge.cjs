// The Python bridge, end to end: Chromium + the extension -> the real chart_bridge.py server -> a stand-in for `claude` -> the mascot.
// No API key is saved and a counting stand-in for api.anthropic.com proves no API request is made.
// Run:  node chrome-extension/test/bridge.cjs [screenshot-dir]
const { chromium } = require("playwright");
const https = require("https"), fs = require("fs"), os = require("os"), path = require("path");
const { execFileSync, spawn } = require("child_process");
const EXT = path.resolve(__dirname, "../tv-mascot"), BRIDGE = path.resolve(__dirname, "../bridge/chart_bridge.py"), FAKE = path.resolve(__dirname, "../bridge/fake_claude.py");
const OUT = process.argv[2] || fs.mkdtempSync(path.join(os.tmpdir(), "tvm-bridge-")); fs.mkdirSync(OUT, { recursive: true });
const API_PORT = 8445, BRIDGE_PORT = 8771, TOKEN = "e2e-token-0123456789abcdef0123456789";
let fails = 0; const ok = (n, c, e = "") => { console.log((c ? "PASS " : "FAIL ") + n + (e ? "   " + e : "")); if (!c) fails++; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "tvm-cert-"));
execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", tmp + "/k.pem", "-out", tmp + "/c.pem", "-days", "2", "-subj", "/CN=api.anthropic.com", "-addext", "subjectAltName=DNS:api.anthropic.com"], { stdio: "ignore" });
let apiCalls = 0;
const apiServer = https.createServer({ key: fs.readFileSync(tmp + "/k.pem"), cert: fs.readFileSync(tmp + "/c.pem") }, (req, res) => { apiCalls++; req.resume(); res.writeHead(500); res.end("{}"); });
const CHART = `<!doctype html><meta charset="utf-8"><title>NQ1!</title><style>html,body{margin:0;height:100%;background:#131722;overflow:hidden}
.chart-container{position:absolute;left:52px;top:38px;right:62px;bottom:38px}canvas{position:absolute;inset:0}</style><div class="chart-container"><canvas id=c></canvas></div>
<script>const c=document.getElementById('c');c.width=1300;c.height=780;const g=c.getContext('2d');g.fillStyle='#26a69a';for(let i=0;i<90;i++){const h=20+(i*37%90);g.fillRect(20+i*13,400-h,7,h)}g.fillStyle='#ef5350';g.fillRect(600,100,40,60)</script>`;
const dump = path.join(OUT, "bridge-received.png");

function startBridge(mode) {
  const p = spawn("python3", [BRIDGE, "--serve", "--port", String(BRIDGE_PORT), "--token", TOKEN, "--claude-cmd", FAKE, "--min-gap", "0"],
    { env: Object.assign({}, process.env, { FAKE_MODE: mode, FAKE_DUMP: dump }) });
  let out = ""; p.stdout.on("data", (d) => (out += d)); p.stderr.on("data", (d) => (out += d));
  return new Promise(async (resolve) => {
    for (let i = 0; i < 40; i++) { try { const r = await fetch("http://127.0.0.1:" + BRIDGE_PORT + "/health"); if (r.ok) return resolve({ p, log: () => out }); } catch (e) {} await sleep(150); }
    resolve({ p, log: () => out });
  });
}
const stopBridge = (b) => new Promise((r) => { b.p.once("exit", r); b.p.kill("SIGINT"); setTimeout(r, 1500); });

(async () => {
  await new Promise((r) => apiServer.listen(API_PORT, "127.0.0.1", r));
  let bridge = await startBridge("ok");
  ok("the bridge starts and prints its address and token", /running/.test(bridge.log()) && bridge.log().includes("http://127.0.0.1:" + BRIDGE_PORT));
  const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "tvm-p-")), { channel: "chromium", headless: true, viewport: { width: 1440, height: 860 },
    args: ["--disable-extensions-except=" + EXT, "--load-extension=" + EXT, "--host-resolver-rules=MAP api.anthropic.com 127.0.0.1:" + API_PORT, "--ignore-certificate-errors", "--no-proxy-server"] });
  const errors = []; ctx.on("page", (p) => p.on("pageerror", (e) => errors.push(e.message)));
  await ctx.route("https://www.tradingview.com/**", (r) => r.fulfill({ status: 200, contentType: "text/html; charset=utf-8", body: new URL(r.request().url()).pathname.startsWith("/chart") ? CHART : "<title>home</title>" }));
  let [sw] = ctx.serviceWorkers(); if (!sw) sw = await ctx.waitForEvent("serviceworker");
  const extId = new URL(sw.url()).host, swEval = (fn, a) => sw.evaluate(fn, a);
  await swEval(() => chrome.storage.local.clear()); await swEval(() => chrome.storage.sync.clear());
  const setBridge = (token, url) => swEval(([t, u]) => Promise.all([chrome.storage.sync.set({ bridgeOn: true, bridgeUrl: u, manualMode: false, autoScanSec: 0 }), chrome.storage.local.set({ bridgeToken: t })]), [token, url || "http://127.0.0.1:" + BRIDGE_PORT]);
  await setBridge(TOKEN);
  ok("no API key is saved", (await swEval(() => chrome.storage.local.get("apiKey"))).apiKey === undefined);

  const page = await ctx.newPage(); await page.goto("https://www.tradingview.com/chart/abc/"); await page.waitForSelector("#tvm-root", { state: "attached" }); await sleep(900);
  const btn = page.locator("#tvm-pill button[data-act=scan]"), settle = () => sleep(1500);
  ok("with the bridge on the pill still says Scan Now", /scan now/i.test(await btn.innerText()));

  /* ---- a reading through the bridge */
  await btn.click(); await sleep(2500); await settle();
  ok("the reading did not use the Anthropic API", apiCalls === 0, "api calls=" + apiCalls);
  ok("the bridge printed the reading", /ALERT/.test(bridge.log()) && /Sell-side Liquidity Sweep/.test(bridge.log()), bridge.log().split("\n").filter((l) => /ALERT/.test(l))[0] || "");
  const png = fs.readFileSync(dump);
  ok("the bridge received a real PNG of the page", png[0] === 0x89 && png.slice(1, 4).toString() === "PNG", png.length + " bytes");
  const dims = await page.evaluate(async (b64) => { const img = new Image(); img.src = "data:image/png;base64," + b64; await img.decode();
    const cv = document.createElement("canvas"); cv.width = img.width; cv.height = img.height; const g = cv.getContext("2d"); g.drawImage(img, 0, 0); const d = g.getImageData(0, 0, cv.width, cv.height).data; let orange = 0, cyan = 0, amber = 0;
    for (let i = 0; i < d.length; i += 4) { const r = d[i], gg = d[i + 1], b = d[i + 2]; if (r > 235 && gg > 110 && gg < 160 && b < 70) orange++; if (r < 90 && gg > 190 && b > 200) cyan++; if (r > 235 && gg > 170 && gg < 215 && b < 60) amber++; }
    return { w: img.width, h: img.height, orange, cyan, amber }; }, png.toString("base64"));
  ok("that picture is the full viewport with no mascot, ring or pill in it", dims.w === 1440 && dims.h === 860 && dims.orange < 5 && dims.cyan < 5 && dims.amber < 5, JSON.stringify(dims));
  ok("the mascot is in the alert pose", (await page.locator(".tvm-sprite").getAttribute("class")).includes("is-alert"));
  const dot = await page.evaluate(() => { const r = document.querySelector(".tvm-dot").getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
  ok("it stands on the exact point Claude gave (40 %, 55 %)", Math.abs(dot.x - 0.40 * 1440) < 1.5 && Math.abs(dot.y - 0.55 * 860) < 1.5, JSON.stringify(dot));
  ok("the bubble shows the pattern and the read", /SWEEP/i.test(await page.locator(".tvm-bubble").innerText()) && /wicked under the 09:30 low/.test(await page.locator(".tvm-bubble").innerText()));
  await page.screenshot({ path: path.join(OUT, "b1-alert.png") });
  const hist = await swEval(() => chrome.storage.local.get("history"));
  ok("the reading is in the popup history", hist.history && hist.history[0].pattern.includes("Sweep") && hist.history[0].confidence === "high");

  /* ---- the bridge says no / is not there */
  await swEval(() => chrome.storage.local.set({ bridgeToken: "the-wrong-token" })); await sleep(3300);
  await btn.click(); await sleep(1800);
  ok("a wrong token is reported and auto-scan is switched off", /rejected the token/i.test(await page.locator(".tvm-bubble").innerText()) && (await swEval(async () => (await chrome.storage.sync.get("autoScanSec")).autoScanSec)) === 0, JSON.stringify((await page.locator(".tvm-bubble").innerText()).slice(0, 80)));
  await swEval((t) => chrome.storage.local.set({ bridgeToken: t }), TOKEN);
  await stopBridge(bridge); await sleep(3300);
  await btn.click(); await sleep(1800);
  ok("a bridge that is not running is explained", /Cannot reach the Python bridge/.test(await page.locator(".tvm-bubble").innerText()) && /chart_bridge\.py --serve/.test(await page.locator(".tvm-bubble").innerText()));
  await page.screenshot({ path: path.join(OUT, "b2-down.png") });

  bridge = await startBridge("prose"); await sleep(3300);
  await btn.click(); await sleep(2500);
  ok("when Claude's reply is not JSON the bridge's error reaches the bubble", /no JSON object/.test(await page.locator(".tvm-bubble").innerText()), JSON.stringify((await page.locator(".tvm-bubble").innerText()).slice(0, 90)));
  await stopBridge(bridge);

  /* ---- only this computer is allowed */
  await setBridge(TOKEN, "http://example.com:8765"); await sleep(3300);
  await btn.click(); await sleep(1500);
  ok("a bridge address that is not on this computer is refused before anything is captured", /must run on this computer/.test(await page.locator(".tvm-bubble").innerText()));
  await setBridge(TOKEN, "http://192.168.1.50:8765"); await sleep(3300); await btn.click(); await sleep(1200);
  ok("...including a LAN address", /must run on this computer/.test(await page.locator(".tvm-bubble").innerText()));

  /* ---- the popup */
  bridge = await startBridge("ok");
  await swEval(() => chrome.storage.sync.set({ bridgeOn: false })); await swEval(() => chrome.storage.local.remove("bridgeToken"));
  const pop = await ctx.newPage(); await pop.goto("chrome-extension://" + extId + "/popup.html"); await sleep(500);
  const note = () => pop.locator("#bridgeNote").innerText();
  await pop.locator("#bridgeUrl").fill("http://127.0.0.1:" + BRIDGE_PORT); await pop.locator("#bridgeToken").fill(TOKEN); await pop.locator("#bridgeOn").check(); await pop.locator("#bridgeSave").click(); await sleep(500);
  ok("Save stores the setting and the token, and the token field is cleared", (await swEval(async () => (await chrome.storage.sync.get("bridgeOn")).bridgeOn)) === true && (await swEval(async () => (await chrome.storage.local.get("bridgeToken")).bridgeToken)) === TOKEN && (await pop.locator("#bridgeToken").inputValue()) === "");
  ok("the token is only shown as its first 4 characters", /token saved \(e2e-\.\.\.\)/.test(await pop.locator("#bridgeToken").getAttribute("placeholder")) && !(await pop.content()).includes(TOKEN.slice(8)));
  await pop.locator("#bridgeTest").click(); await sleep(900);
  ok("Test connection says the bridge is OK", /Bridge OK \(backend: cli/.test(await note()), await note());
  await swEval(() => chrome.storage.local.set({ bridgeToken: "nope" })); await pop.locator("#bridgeTest").click(); await sleep(900);
  ok("Test connection spots a wrong token", /token is missing or wrong/.test(await note()), await note());
  await swEval((t) => chrome.storage.local.set({ bridgeToken: t }), TOKEN);
  await pop.locator("#bridgeUrl").fill("http://evil.example.com:8765"); await pop.locator("#bridgeSave").click(); await sleep(300);
  ok("Save refuses an address that is not on this computer", /must be on this computer/.test(await note()) && (await swEval(async () => (await chrome.storage.sync.get("bridgeUrl")).bridgeUrl)) !== "http://evil.example.com:8765");
  await pop.locator("#bridgeUrl").fill("http://127.0.0.1:" + BRIDGE_PORT); await stopBridge(bridge); await pop.locator("#bridgeTest").click(); await sleep(900);
  ok("Test connection says when the bridge is not running", /Cannot reach/.test(await note()), await note());
  await pop.screenshot({ path: path.join(OUT, "b3-popup.png") });

  ok("no Anthropic API request was made in this whole test", apiCalls === 0, "calls=" + apiCalls);
  const real = errors.filter((e) => !/favicon/.test(e)); ok("no uncaught page errors", real.length === 0, real.slice(0, 3).join(" | "));
  console.log("\nscreenshots: " + OUT); console.log(fails ? fails + " FAILED" : "ALL PASSED");
  await ctx.close(); apiServer.close(); process.exit(fails ? 1 : 0);
})().catch((e) => { console.error("HARNESS ERROR", e); process.exit(2); });
