// Built-in indicator + roaming. Unit-tests the opening-range rule, then runs the extension in Chromium against a local stand-in for Yahoo.
// Run: node chrome-extension/test/signal.cjs [screenshot-dir]
const { chromium } = require("playwright");
const https = require("https"), fs = require("fs"), os = require("os"), path = require("path");
const { execFileSync } = require("child_process");
const S = require("../tv-mascot/signal.js");
const EXT = path.resolve(__dirname, "../tv-mascot"), OUT = process.argv[2] || fs.mkdtempSync(path.join(os.tmpdir(), "tvm-sig-")), PORT = 8445;
fs.mkdirSync(OUT, { recursive: true });
let fails = 0; const ok = (n, c, e = "") => { console.log((c ? "PASS " : "FAIL ") + n + (e ? "   " + e : "")); if (!c) fails++; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ---- unit: the rule. 2026-12-11 is winter, so 9:30 New York = 14:30 UTC. */
const base = Date.UTC(2026, 11, 11, 14, 30) / 1000;
const mk = (n, f) => Array.from({ length: n }, (_, i) => { const c = f(i); return { t: base + i * 300, o: c, h: c + 0.5, l: c - 0.5, c }; });
const up = (i) => (i < 9 ? 100 + Math.sin(i) : 103 + (i - 9) * 0.1);
const at = (n) => (base + n * 300) * 1000 + 60000;
ok("range still forming at 9:45", S.computeSignal(mk(3, up), at(3)).side === "building");
ok("range set, nothing outside yet", S.computeSignal(mk(9, up), at(9)).side === "wait");
const b = S.computeSignal(mk(20, up), at(20));
ok("close above the range high is BUY, since 10:15", b.side === "buy" && b.since === "10:15" && b.live === true, JSON.stringify(b));
ok("close below the range low is SELL", S.computeSignal(mk(20, (i) => (i < 9 ? 100 + Math.sin(i) : 97)), at(20)).side === "sell");
ok("back inside the range is WAIT", S.computeSignal(mk(30, (i) => (i < 9 ? 100 + Math.sin(i) : i < 20 ? 104 : 100)), at(30)).side === "wait");
ok("after 15:55 it is FLAT", S.computeSignal(mk(78, up), at(78)).side === "flat");
ok("an old session is marked not live", S.computeSignal(mk(20, up), at(20) + 3 * 3600e3).live === false);
ok("overnight bars before 9:30 are ignored", S.computeSignal([{ t: base - 7200, o: 1, h: 2, l: 0, c: 1 }, ...mk(20, up)], at(20)).side === "buy");
ok("garbage bars do not throw", S.computeSignal([null, { t: 1 }, { t: base, o: NaN, h: 1, l: 1, c: 1 }], 0).side === "none" && S.computeSignal(null, 0).side === "none");
ok("symbols map to Yahoo", S.yahooSymbol("MNQ1!") === "MNQ=F" && S.yahooSymbol("CME_MINI:NQ1!") === "NQ=F" && S.yahooSymbol("MESZ2026") === "MES=F" && S.yahooSymbol("AAPL") === null);

/* ---- e2e */
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "tvm-cert-"));
execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", tmp + "/k.pem", "-out", tmp + "/c.pem", "-days", "2", "-subj", "/CN=query1.finance.yahoo.com", "-addext", "subjectAltName=DNS:query1.finance.yahoo.com"], { stdio: "ignore" });
const bars = mk(40, up); const hits = [];
const server = https.createServer({ key: fs.readFileSync(tmp + "/k.pem"), cert: fs.readFileSync(tmp + "/c.pem") }, (req, res) => {
  hits.push(req.url); res.writeHead(200, { "content-type": "application/json" });
  res.end(JSON.stringify({ chart: { result: [{ timestamp: bars.map((x) => x.t), indicators: { quote: [{ open: bars.map((x) => x.o), high: bars.map((x) => x.h), low: bars.map((x) => x.l), close: bars.map((x) => x.c) }] } }] } }));
});
const CHART = `<!doctype html><meta charset="utf-8"><title>MNQ1! 26,343.75 ▲</title><body style="margin:0;background:#131722"><div class="chart-container" style="position:absolute;left:52px;top:38px;right:62px;bottom:38px"></div>`;
(async () => {
  await new Promise((r) => server.listen(PORT, "127.0.0.1", r));
  const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "tvm-p-")), { channel: "chromium", headless: true, viewport: { width: 1440, height: 860 },
    args: ["--disable-extensions-except=" + EXT, "--load-extension=" + EXT, "--host-resolver-rules=MAP query1.finance.yahoo.com 127.0.0.1:" + PORT, "--ignore-certificate-errors", "--no-proxy-server"] });
  const errors = []; ctx.on("page", (p) => p.on("pageerror", (e) => errors.push(e.message)));
  await ctx.route("https://www.tradingview.com/**", (r) => r.fulfill({ status: 200, contentType: "text/html; charset=utf-8", body: CHART }));
  const page = await ctx.newPage(); await page.goto("https://www.tradingview.com/chart/abc/?symbol=CME_MINI%3AMNQ1%21");
  await page.waitForSelector("#tvm-root", { state: "attached" }); await sleep(3200);
  const badge = await page.locator(".tvm-sig").innerText();
  ok("the pill shows the built-in signal from the price feed", /^BUY \(last\)$/.test(badge.trim()), JSON.stringify(badge));
  ok("it asked for the right symbol", hits.length >= 1 && /MNQ%3DF|MNQ=F/.test(hits[0]) && /interval=5m/.test(hits[0]), hits[0]);
  await page.locator(".tvm-sig").click(); await sleep(400);
  const bt = await page.locator(".tvm-bubble").innerText();
  ok("clicking the badge explains it", /Opening-range signal/i.test(bt) && /Closed above the opening-range high/.test(bt) && /not advice/.test(bt), JSON.stringify(bt.slice(0, 120)));
  /* roaming */
  const pos = () => page.evaluate(() => { const a = document.getElementById("tvm-actor").getBoundingClientRect(); return { x: Math.round(a.x), y: Math.round(a.y) }; });
  const seen = []; for (let i = 0; i < 4; i++) { seen.push(await pos()); await sleep(7000); }
  const moved = new Set(seen.map((p) => p.x + "," + p.y)).size;
  ok("the mascot wanders to new spots on the chart", moved >= 3, JSON.stringify(seen));
  const inChart = await page.evaluate(() => { const a = document.getElementById("tvm-actor"); const l = parseFloat(a.style.left), t = parseFloat(a.style.top); return l > 52 && l < 1440 - 62 && t > 38 && t < 860 - 38; });
  ok("...and stays inside the chart area", inChart);
  await page.screenshot({ path: path.join(OUT, "s1-roam.png") });
  /* a pasted reading still wins over roaming */
  const pop = await ctx.newPage(); await pop.goto("chrome-extension://" + new URL((ctx.serviceWorkers()[0]).url()).host + "/popup.html"); await sleep(400);
  await page.bringToFront(); await pop.bringToFront();
  await pop.locator("#reply").fill('{"state":"alert","ticker":"MNQ1!","timeframe":"5m","pattern":"Test","x_pct":40,"y_pct":55,"confidence":"high","reason":"x"}'); await pop.locator("#apply").click(); await sleep(1800);
  const p1 = await pos(); await sleep(7500); const p2 = await pos();
  ok("a pasted alert pins the mascot (no roaming away from it)", p1.x === p2.x && p1.y === p2.y, JSON.stringify([p1, p2]));
  ok("no uncaught page errors", errors.length === 0, errors.slice(0, 3).join(" | "));
  console.log(fails ? fails + " FAILED" : "ALL PASSED"); await ctx.close(); server.close(); process.exit(fails ? 1 : 0);
})().catch((e) => { console.error("HARNESS ERROR", e); process.exit(2); });
