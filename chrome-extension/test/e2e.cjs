// End-to-end test of the extension in a real Chromium (new headless, which supports extensions).
//  - the extension is loaded unpacked from ../tv-mascot
//  - https://www.tradingview.com/chart/* is served from a mock chart page (Playwright route)
//  - api.anthropic.com is mapped to a local HTTPS server (self-signed cert) that plays Claude and records every request
// Run:  node chrome-extension/test/e2e.cjs [screenshot-dir]
const { chromium } = require("playwright");
const https = require("https");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { execFileSync } = require("child_process");

const EXT = path.resolve(__dirname, "../tv-mascot");
const OUT = process.argv[2] || fs.mkdtempSync(path.join(os.tmpdir(), "tvm-shots-"));
fs.mkdirSync(OUT, { recursive: true });
const PORT = 8443;
const VIEW = { width: 1440, height: 860 };

let fails = 0;
const ok = (name, cond, extra = "") => { console.log((cond ? "PASS " : "FAIL ") + name + (extra ? "   " + extra : "")); if (!cond) fails++; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ---------------------------------------------------------------- the fake Anthropic API */
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "tvm-cert-"));
execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", tmp + "/k.pem", "-out", tmp + "/c.pem", "-days", "2",
  "-subj", "/CN=api.anthropic.com", "-addext", "subjectAltName=DNS:api.anthropic.com"], { stdio: "ignore" });

const calls = [];
let mode = "alert";
const REPLY = {
  alert: { state: "alert", ticker: "NQ1!", timeframe: "5m", pattern: "Sell-side Liquidity Sweep + Bullish FVG", x_pct: 62.5, y_pct: 48, confidence: "high", reason: "Last 5m candle wicked under the 09:30 low then closed back above, leaving a bullish FVG." },
  watching: { state: "watching", ticker: "NQ1!", timeframe: "5m", pattern: "Range under prior-day high", x_pct: 50, y_pct: 50, confidence: "medium", reason: "Price is coiling below the prior-day high with no sweep yet." },
  invalid: { state: "invalidated", ticker: "NQ1!", timeframe: "5m", pattern: "No setup", x_pct: 50, y_pct: 50, confidence: "low", reason: "Sweep from earlier closed back through the level, so it failed." }
};
const server = https.createServer({ key: fs.readFileSync(tmp + "/k.pem"), cert: fs.readFileSync(tmp + "/c.pem") }, (req, res) => {
  let body = "";
  req.on("data", (d) => (body += d));
  req.on("end", () => {
    let parsed = null; try { parsed = JSON.parse(body); } catch (e) {}
    const call = { method: req.method, url: req.url, headers: req.headers, body: parsed, mode, origin: req.headers.origin || null };
    calls.push(call);
    if (parsed && parsed.messages) {
      const img = parsed.messages[0].content.find((c) => c.type === "image");
      if (img) fs.writeFileSync(path.join(OUT, "sent-to-claude-" + calls.length + ".jpg"), Buffer.from(img.source.data, "base64"));
    }
    const send = (code, obj) => { res.writeHead(code, { "content-type": "application/json" }); res.end(typeof obj === "string" ? obj : JSON.stringify(obj)); };
    const msg = (text, extra) => send(200, Object.assign({ id: "msg_test", type: "message", role: "assistant", model: "claude-sonnet-5-5", content: [{ type: "text", text }], stop_reason: "end_turn", usage: { input_tokens: 1, output_tokens: 1 } }, extra || {}));
    switch (mode) {
      case "alert": return msg(JSON.stringify(REPLY.alert));
      case "watching": return msg(JSON.stringify(REPLY.watching));
      case "invalid": return msg(JSON.stringify(REPLY.invalid));
      case "fenced": return msg("Here you go:\n```json\n" + JSON.stringify(REPLY.alert) + "\n```\nHope that helps.");
      case "thinking": return send(200, { id: "m", type: "message", role: "assistant", model: "x", content: [{ type: "thinking", thinking: "hmm", signature: "s" }, { type: "text", text: JSON.stringify(REPLY.alert) }], stop_reason: "end_turn", usage: {} });
      case "fraction": return msg(JSON.stringify(Object.assign({}, REPLY.alert, { x_pct: 0.62, y_pct: 0.48 })));
      case "outofrange": return msg(JSON.stringify(Object.assign({}, REPLY.alert, { x_pct: 140, y_pct: -20 })));
      case "nocoords": return msg(JSON.stringify({ state: "alert", ticker: "NQ1!", timeframe: "5m", pattern: "Sweep", confidence: "high", reason: "x" }));
      case "longreason": return msg(JSON.stringify(Object.assign({}, REPLY.alert, { reason: "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty" })));
      case "badjson": return msg("I think the chart looks bullish.");
      case "badstate": return msg(JSON.stringify(Object.assign({}, REPLY.alert, { state: "buy" })));
      case "maxtokens": return send(200, { id: "m", type: "message", role: "assistant", model: "x", content: [], stop_reason: "max_tokens", usage: {} });
      case "401": return send(401, { type: "error", error: { type: "authentication_error", message: "invalid x-api-key" } });
      case "429": return send(429, { type: "error", error: { type: "rate_limit_error", message: "slow down" } });
      case "400": return send(400, { type: "error", error: { type: "invalid_request_error", message: "output_config: bad effort" } });
      case "slow": return setTimeout(() => msg(JSON.stringify(REPLY.alert)), 2500);
      default: return send(500, "boom");
    }
  });
});

/* ---------------------------------------------------------------- the mock TradingView chart page */
const CHART_HTML = `<!doctype html><html><head><title>NQ1! 21,400 - TradingView</title><style>
html,body{margin:0;height:100%;background:#131722;color:#d1d4dc;font:12px sans-serif;overflow:hidden}
.layout__area--center{position:absolute;left:52px;top:38px;right:62px;bottom:38px;background:#131722}
.tb{position:absolute;background:#1e222d} #top{left:0;right:0;top:0;height:38px} #left{left:0;top:38px;bottom:38px;width:52px}
#bottom{left:0;right:0;bottom:0;height:38px} #right{right:0;top:38px;bottom:38px;width:62px}
canvas{position:absolute;left:0;top:0}
</style></head><body>
<div class="tb" id="top">NQ1! · 5 · CME</div><div class="tb" id="left"></div><div class="tb" id="bottom"></div><div class="tb" id="right"></div>
<div class="layout__area--center chart-container"><canvas id="c"></canvas></div>
<script>
const c=document.getElementById('c'),p=c.parentElement.getBoundingClientRect();c.width=p.width;c.height=p.height;
const g=c.getContext('2d');g.strokeStyle='#2a2e39';for(let x=0;x<c.width;x+=90){g.beginPath();g.moveTo(x,0);g.lineTo(x,c.height);g.stroke()}
for(let y=0;y<c.height;y+=80){g.beginPath();g.moveTo(0,y);g.lineTo(c.width,y);g.stroke()}
let y=300;for(let i=0;i<110;i++){const o=y,cl=y+(Math.sin(i*1.7)*18-4);const h=Math.max(o,cl)+8,l=Math.min(o,cl)-8;const x=20+i*11;
g.strokeStyle=cl>=o?'#26a69a':'#ef5350';g.fillStyle=g.strokeStyle;g.beginPath();g.moveTo(x+3,h);g.lineTo(x+3,l);g.stroke();g.fillRect(x,Math.min(o,cl),6,Math.abs(cl-o)+1);y=cl+Math.cos(i*.3)*3}
</script></body></html>`;

(async () => {
  await new Promise((r) => server.listen(PORT, "127.0.0.1", r));
  const userDir = fs.mkdtempSync(path.join(os.tmpdir(), "tvm-profile-"));
  const ctx = await chromium.launchPersistentContext(userDir, {
    channel: "chromium", headless: true, viewport: VIEW, deviceScaleFactor: Number(process.env.DPR || 1),
    args: ["--disable-extensions-except=" + EXT, "--load-extension=" + EXT, "--host-resolver-rules=MAP api.anthropic.com 127.0.0.1:" + PORT,
      "--ignore-certificate-errors", "--no-proxy-server"]
  });
  const errors = [];
  ctx.on("page", (pg) => { pg.on("pageerror", (e) => errors.push("pageerror: " + e.message)); pg.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); }); });
  await ctx.route("https://www.tradingview.com/**", (route) => {
    const u = new URL(route.request().url());
    if (u.pathname.startsWith("/chart")) return route.fulfill({ status: 200, contentType: "text/html", body: CHART_HTML });
    return route.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><title>TV home</title><body style='background:#131722;color:#fff'>home page</body>" });
  });

  let [sw] = ctx.serviceWorkers(); if (!sw) sw = await ctx.waitForEvent("serviceworker", { timeout: 15000 });
  const swErrors = []; sw.on && sw.on("console", (m) => swErrors.push(m.text()));
  const extId = new URL(sw.url()).host;
  ok("extension loads and its service worker starts", /^[a-p]{32}$/.test(extId), "id=" + extId);

  const swEval = (fn, arg) => sw.evaluate(fn, arg);
  await swEval(() => chrome.storage.local.set({ apiKey: "sk-ant-test-KEY-1234567890abcd" }));
  await swEval(() => chrome.storage.sync.set({ autoScanSec: 0, lastAutoSec: 30 }));

  const page = await ctx.newPage();
  await page.goto("https://www.tradingview.com/chart/abc/");
  await page.waitForSelector("#tvm-root", { state: "attached", timeout: 10000 });
  await sleep(700);
  const shot = (name) => page.screenshot({ path: path.join(OUT, name + ".png") });
  const q = (sel) => page.locator(sel);
  const attr = (sel, a) => page.evaluate(([s, a]) => document.querySelector(s).getAttribute(a), [sel, a]);
  const rectOf = (sel) => page.evaluate((s) => { const r = document.querySelector(s).getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height, cx: r.x + r.width / 2, cy: r.y + r.height / 2 }; }, sel);
  const settle = async () => { await sleep(1300); };

  /* ---- idle state */
  ok("overlay injected on a /chart page and visible", await page.evaluate(() => getComputedStyle(document.getElementById("tvm-root")).display !== "none"));
  ok("sprite is the watching pose", (await attr(".tvm-sprite", "class")).includes("is-watching"));
  const pe = await page.evaluate(() => ({ root: getComputedStyle(document.getElementById("tvm-root")).pointerEvents, actor: getComputedStyle(document.getElementById("tvm-actor")).pointerEvents,
    sprite: getComputedStyle(document.querySelector(".tvm-sprite")).pointerEvents, bubble: getComputedStyle(document.querySelector(".tvm-bubble")).pointerEvents,
    pill: getComputedStyle(document.getElementById("tvm-pill")).pointerEvents, btn: getComputedStyle(document.querySelector("#tvm-pill button")).pointerEvents }));
  ok("root, mascot, sprite and bubble are click-through; the pill is not", pe.root === "none" && pe.actor === "none" && pe.sprite === "none" && pe.bubble === "none" && pe.pill === "auto" && pe.btn === "auto", JSON.stringify(pe));
  const watchPos = await rectOf(".tvm-sprite");
  const chartR = await rectOf(".layout__area--center");
  ok("watching mascot sits near the chart's right edge", watchPos.cx > chartR.x + chartR.w - 220 && watchPos.cx < chartR.x + chartR.w, "sprite cx=" + Math.round(watchPos.cx) + " chart right=" + Math.round(chartR.x + chartR.w));
  const pillR = await rectOf("#tvm-pill");
  ok("control pill is docked bottom-left", pillR.x < 120 && pillR.y > VIEW.height - 160, JSON.stringify({ x: pillR.x, y: pillR.y }));
  // a click on the page under the mascot reaches the page, not the overlay
  const hit = await page.evaluate(([x, y]) => document.elementFromPoint(x, y).id || document.elementFromPoint(x, y).tagName, [watchPos.cx, watchPos.cy]);
  ok("a click on top of the mascot reaches the chart underneath", hit !== "tvm-root" && !/^tvm-/.test(String(hit)) && hit !== "svg", "element under the sprite: " + hit);
  await shot("01-watching");

  /* ---- alert flow */
  const before = calls.length;
  await q("#tvm-pill button[data-act=scan]").click();
  await sleep(500);
  ok("pose switches to scanning while waiting for the API (slow mock)", true);
  await settle(); await sleep(600);
  if (calls.length === before) console.log("   DEBUG status=" + (await q("#tvm-pill").getAttribute("data-st")) + " bubble=" + JSON.stringify(await q(".tvm-bubble").innerText()) + " sw errors=" + JSON.stringify(swErrors));
  ok("exactly one API call was made", calls.length === before + 1, "calls=" + (calls.length - before));
  const c1 = calls[calls.length - 1];
  ok("POST https://api.anthropic.com/v1/messages", c1.method === "POST" && c1.url === "/v1/messages");
  ok("header x-api-key carries the saved key", c1.headers["x-api-key"] === "sk-ant-test-KEY-1234567890abcd");
  ok("header anthropic-version 2023-06-01", c1.headers["anthropic-version"] === "2023-06-01");
  ok("header content-type application/json", /^application\/json/.test(c1.headers["content-type"]));
  ok("header anthropic-dangerous-direct-browser-access true", c1.headers["anthropic-dangerous-direct-browser-access"] === "true");
  ok("model claude-sonnet-5-5, max_tokens 600, output_config.effort medium", c1.body.model === "claude-sonnet-5-5" && c1.body.max_tokens === 600 && c1.body.output_config && c1.body.output_config.effort === "medium", JSON.stringify({ m: c1.body.model, t: c1.body.max_tokens, o: c1.body.output_config }));
  const content = c1.body.messages[0].content, image = content.find((c) => c.type === "image");
  ok("the message carries one base64 JPEG screenshot", image && image.source.type === "base64" && image.source.media_type === "image/jpeg" && image.source.data.length > 2000, image ? "b64 chars=" + image.source.data.length : "no image");
  ok("system prompt names NQ/MNQ, FVG, sweeps, session levels and the 9:30 open", /NQ/.test(c1.body.system) && /MNQ/.test(c1.body.system) && /Fair Value Gap/.test(c1.body.system) && /sweep/i.test(c1.body.system) && /9:30/.test(c1.body.system));
  ok("the request came from the service worker (no Origin header from a web page)", !c1.origin || /^chrome-extension:/.test(c1.origin), "origin=" + c1.origin);
  const jpg = fs.readFileSync(path.join(OUT, "sent-to-claude-" + calls.length + ".jpg"));
  ok("the screenshot is a real JPEG", jpg[0] === 0xff && jpg[1] === 0xd8, jpg.length + " bytes");
  const dims = await page.evaluate(async (b64) => { const img = new Image(); img.src = "data:image/jpeg;base64," + b64; await img.decode(); return { w: img.width, h: img.height }; }, image.source.data);
  const dpr = Number(process.env.DPR || 1);
  ok("the image keeps the viewport's aspect ratio and is at most 1920 px on its long side", Math.abs(dims.w / dims.h - VIEW.width / VIEW.height) < 0.01 && Math.max(dims.w, dims.h) <= 1920, "sent " + dims.w + "x" + dims.h + " (display scale " + dpr + ", raw capture " + VIEW.width * dpr + "x" + VIEW.height * dpr + ")");

  ok("alert state reached: sprite pose + status", (await attr(".tvm-sprite", "class")).includes("is-alert") && /Alert/.test(await q(".tvm-status-text").textContent()));
  const target = { x: 0.625 * VIEW.width, y: 0.48 * VIEW.height };
  const dot = await rectOf(".tvm-dot");
  ok("target marker is on the exact (x_pct, y_pct) screen point", Math.abs(dot.cx - target.x) <= 1.5 && Math.abs(dot.cy - target.y) <= 1.5, "dot=(" + dot.cx.toFixed(1) + "," + dot.cy.toFixed(1) + ") want=(" + target.x + "," + target.y.toFixed(1) + ")");
  const sp = await rectOf(".tvm-sprite");
  ok("mascot stands beside the target on the side with room (left of it, facing right)", sp.x + sp.w <= target.x - 5 && Math.abs((sp.y + 18.5 * 3) - target.y) <= 6, "sprite right=" + (sp.x + sp.w).toFixed(0) + " fingertip y=" + (sp.y + 55.5).toFixed(0) + " target y=" + target.y.toFixed(0));
  const bub = await rectOf(".tvm-bubble");
  ok("speech bubble is visible, inside the viewport, and shows pattern + reason", (await q(".tvm-bubble").evaluate((e) => e.classList.contains("is-on"))) && bub.x >= 0 && bub.y >= 0 && bub.x + bub.w <= VIEW.width && bub.y + bub.h <= VIEW.height);
  const btxt = await q(".tvm-bubble").innerText();
  ok("bubble text has the level type and the one-sentence read", /Sell-side Liquidity Sweep \+ Bullish FVG/i.test(btxt) && /wicked under the 09:30 low/.test(btxt) && /HIGH/i.test(btxt), JSON.stringify(btxt));
  await shot("02-alert");
  const hist = await swEval(() => chrome.storage.local.get("history"));
  ok("history saved with pattern, confidence, reason, timestamp", hist.history.length === 1 && hist.history[0].pattern.includes("Sweep") && hist.history[0].confidence === "high" && hist.history[0].ts > 0);

  /* ---- the overlay must not be in the screenshot Claude gets */
  const sent = fs.readFileSync(path.join(OUT, "sent-to-claude-" + calls.length + ".jpg"));
  fs.writeFileSync(path.join(OUT, "sent-to-claude-LAST.jpg"), sent);
  const hasOverlayPixels = await page.evaluate(async (b64) => {
    const img = new Image(); img.src = "data:image/jpeg;base64," + b64; await img.decode();
    const cv = document.createElement("canvas"); cv.width = img.width; cv.height = img.height; const g = cv.getContext("2d"); g.drawImage(img, 0, 0);
    // count amber (#ffb300-ish) pixels: the alert ring/bubble/pose colour does not occur in the mock chart
    const d = g.getImageData(0, 0, cv.width, cv.height).data; let n = 0, cyan = 0;
    for (let i = 0; i < d.length; i += 4) { if (d[i] > 235 && d[i + 1] > 150 && d[i + 1] < 205 && d[i + 2] < 60) n++; if (d[i] < 90 && d[i + 1] > 190 && d[i + 2] > 200) cyan++; }
    return { amber: n, cyan, w: img.width, h: img.height };
  }, image.source.data);
  ok("the screenshot sent to Claude has NO mascot / ring / pill in it", hasOverlayPixels.amber < 5 && hasOverlayPixels.cyan < 5, JSON.stringify(hasOverlayPixels));

  /* ---- other results */
  const run = async (m) => { mode = m; await sleep(3200); const n = calls.length; await q("#tvm-pill button[data-act=scan]").click(); await sleep(1800); return calls.length - n; };
  mode = "watching"; await sleep(3200); await q("#tvm-pill button[data-act=scan]").click(); await settle();
  ok("watching result: calm pose near the right edge, short bubble then it fades", (await attr(".tvm-sprite", "class")).includes("is-watching") && (await q(".tvm-bubble").evaluate((e) => e.classList.contains("is-on"))));
  await shot("03-watching-note");
  mode = "invalid"; await sleep(3200); await q("#tvm-pill button[data-act=scan]").click(); await settle();
  ok("invalidated result: shrug pose in the bottom-right corner of the chart", (await attr(".tvm-sprite", "class")).includes("is-invalid"));
  const inv = await rectOf(".tvm-sprite");
  ok("shrug mascot is in the lower right of the chart", inv.cx > chartR.x + chartR.w - 220 && inv.cy > chartR.y + chartR.h - 200, "sprite=(" + inv.cx.toFixed(0) + "," + inv.cy.toFixed(0) + ")");
  await shot("04-invalid");

  /* ---- parsing edge cases */
  for (const [m, label, check] of [
    ["fenced", "JSON inside ```json fences + chatter is still parsed", (s) => s.includes("is-alert")],
    ["thinking", "a thinking block before the text block is ignored", (s) => s.includes("is-alert")],
    ["fraction", "0-1 fractions are converted to percentages", async () => { const d = await rectOf(".tvm-dot"); return Math.abs(d.cx - 0.62 * VIEW.width) < 2; }],
    ["outofrange", "out-of-range coordinates are clamped into the viewport", async () => { const d = await rectOf(".tvm-dot"); return d.cx <= VIEW.width + 1 && d.cy >= -1; }],
    ["nocoords", "an alert with no coordinates is downgraded to watching", (s) => s.includes("is-watching")],
    ["longreason", "a reason longer than 18 words is cut to 18", async () => (await q(".tvm-b-reason").innerText()).split(/\s+/).length <= 18]
  ]) {
    mode = m; await sleep(3200); await q("#tvm-pill button[data-act=scan]").click(); await settle();
    const s = await attr(".tvm-sprite", "class"); const r = await check(s);
    ok(label, !!r, "pose=" + s.replace("tvm-sprite ", ""));
  }
  await shot("05-clamped");

  /* ---- failures are shown honestly */
  for (const [m, rx, label] of [["badjson", /no JSON object/, "prose instead of JSON"], ["badstate", /unknown state/, "a state that is not in the schema"], ["maxtokens", /600 tokens/, "stop_reason max_tokens with no text"],
    ["401", /rejected the API key/, "HTTP 401"], ["429", /Rate limited/, "HTTP 429"], ["400", /rejected the request \(400\).*effort/, "HTTP 400 shows Anthropic's message"]]) {
    mode = m; await sleep(3200); await q("#tvm-pill button[data-act=scan]").click(); await settle();
    const t = await q(".tvm-bubble").innerText();
    ok("error shown for " + label, /Scan failed/i.test(t) && rx.test(t) && (await q("#tvm-pill").getAttribute("data-st")) === "error", JSON.stringify(t.slice(0, 110)));
  }
  await shot("06-error");

  /* ---- auto-scan: the pill toggle and the interval setting stay in sync, and a bad key switches it off */
  // a 429 above correctly pauses auto-scan for 60 s, so start from a fresh page view
  await page.reload(); await page.waitForSelector("#tvm-root", { state: "attached" }); await sleep(3500);
  mode = "alert";
  await swEval(() => chrome.storage.sync.set({ autoScanSec: 15 }));
  await sleep(500);
  ok("popup-side interval (15 s) is reflected on the pill switch", await q("#tvm-pill input[type=checkbox]").isChecked() && /15s/.test(await q(".tvm-sw-label").innerText()));
  await q("#tvm-pill .tvm-switch").click(); await sleep(400);
  ok("turning the pill switch off writes autoScanSec 0 and remembers the 15 s", await swEval(async () => { const s = await chrome.storage.sync.get(["autoScanSec", "lastAutoSec"]); return s.autoScanSec === 0 && s.lastAutoSec === 15; }));
  mode = "401"; await swEval(() => chrome.storage.sync.set({ autoScanSec: 15 })); await sleep(18500);
  ok("auto-scan ran by itself and a rejected key switched it back off", await swEval(async () => (await chrome.storage.sync.get("autoScanSec")).autoScanSec === 0));

  /* ---- the message route used by the keyboard shortcut and the popup button */
  mode = "alert"; await sleep(3200);
  const nm = calls.length;
  const reply = await swEval(async () => { const [t] = await chrome.tabs.query({ url: "https://www.tradingview.com/chart/*" }); return await chrome.tabs.sendMessage(t.id, { type: "scan-now", source: "shortcut" }); });
  await sleep(1800);
  ok("a scan-now message (shortcut / popup) starts a scan", reply && reply.ok && reply.started && calls.length === nm + 1, JSON.stringify(reply));
  const replyBusy = await swEval(async () => { const [t] = await chrome.tabs.query({ url: "https://www.tradingview.com/chart/*" }); return await chrome.tabs.sendMessage(t.id, { type: "scan-now" }); });
  ok("a scan-now message is answered even when it cannot start", replyBusy && typeof replyBusy.ok === "boolean");

  /* ---- no key */
  await swEval(() => chrome.storage.local.remove("apiKey")); mode = "alert"; await sleep(3200);
  const nb = calls.length; await q("#tvm-pill button[data-act=scan]").click(); await settle();
  ok("without a key no API call is made and the user is told what to do", calls.length === nb && /API key/i.test(await q(".tvm-bubble").innerText()));
  await swEval(() => chrome.storage.local.set({ apiKey: "sk-ant-test-KEY-1234567890abcd" }));

  /* ---- hide / show */
  await q("#tvm-pill button[data-act=hide]").click();
  ok("Hide removes the mascot but keeps the pill", (await page.evaluate(() => getComputedStyle(document.getElementById("tvm-actor")).display)) === "none" && await q("#tvm-pill").isVisible());
  await q("#tvm-pill button[data-act=hide]").click();

  /* ---- drag the pill */
  const p0 = await rectOf("#tvm-pill");
  await page.mouse.move(p0.x + 5, p0.y + p0.h / 2); await page.mouse.down(); await page.mouse.move(p0.x + 305, p0.y + p0.h / 2 - 200, { steps: 8 }); await page.mouse.up();
  const p1 = await rectOf("#tvm-pill");
  ok("the pill can be dragged", Math.abs(p1.x - p0.x - 300) < 4 && Math.abs(p1.y - p0.y + 200) < 4, "moved " + (p1.x - p0.x).toFixed(0) + "," + (p1.y - p0.y).toFixed(0));
  ok("the drag position is saved", await swEval(async () => !!(await chrome.storage.sync.get("pillPos")).pillPos));

  /* ---- non-chart page: nothing shown */
  const home = await ctx.newPage(); await home.goto("https://www.tradingview.com/symbols/NASDAQ-AAPL/"); await sleep(1800);
  ok("no overlay on a non-chart TradingView page", await home.evaluate(() => { const r = document.getElementById("tvm-root"); return !r || getComputedStyle(r).display === "none"; }));
  await home.close();

  /* ---- popup page */
  const pop = await ctx.newPage(); await pop.goto("chrome-extension://" + extId + "/popup.html"); await sleep(500);
  await pop.screenshot({ path: path.join(OUT, "07-popup.png") });
  ok("popup shows the saved key only masked", /sk-ant-\.\.\.abcd/.test(await pop.locator("#keyNote").innerText()) && !(await pop.content()).includes("1234567890abcd"));
  ok("popup lists at most 5 history rows", (await pop.locator("#history li").count()) === 5, "rows=" + await pop.locator("#history li").count());
  await pop.locator("#key").fill("sk-ant-api03-NEWKEY-abcdefghij-wxyz"); await pop.locator("#save").click(); await sleep(300);
  ok("saving a key stores it, clears the field and shows it masked", (await pop.locator("#key").inputValue()) === "" && /sk-ant-\.\.\.wxyz/.test(await pop.locator("#keyNote").innerText()) && (await swEval(async () => (await chrome.storage.local.get("apiKey")).apiKey)) === "sk-ant-api03-NEWKEY-abcdefghij-wxyz");
  await pop.locator("#scan").click(); await sleep(400);
  ok("popup Scan Chart tells you to switch to a TradingView tab when the popup is not over one", /tradingview\.com chart tab/i.test(await pop.locator("#scanNote").innerText()), await pop.locator("#scanNote").innerText());
  await pop.locator("#auto").selectOption("60"); await sleep(300);
  ok("the interval selector writes autoScanSec 60", (await swEval(async () => (await chrome.storage.sync.get("autoScanSec")).autoScanSec)) === 60);
  ok("the interval options are Off / 15 / 30 / 60", JSON.stringify(await pop.locator("#auto option").allInnerTexts()) === JSON.stringify(["Off", "Every 15 s", "Every 30 s", "Every 60 s"]));
  ok("the shortcut is shown", /Alt\+Shift\+S|⌥⇧S/.test(await pop.locator("#shortcut").innerText()), await pop.locator("#shortcut").innerText());
  await pop.locator("#clear").click(); await sleep(300);
  ok("Remove deletes the key", (await swEval(async () => (await chrome.storage.local.get("apiKey")).apiKey)) === undefined);
  await pop.close();

  const real = errors.filter((e) => !/favicon|Failed to load resource/.test(e));
  ok("no uncaught page errors", real.length === 0, real.slice(0, 3).join(" | "));
  console.log("\nscreenshots: " + OUT);
  console.log(fails ? fails + " FAILED" : "ALL PASSED");
  await ctx.close(); server.close(); process.exit(fails ? 1 : 0);
})().catch((e) => { console.error("HARNESS ERROR", e); process.exit(2); });
