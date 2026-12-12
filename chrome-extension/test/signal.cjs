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
const DAY = 86400;
const base = Date.UTC(2026, 11, 11, 14, 30) / 1000;                       // today 9:30 NY
/* 16 earlier sessions: 78 five-minute bars each, range ~100 pts (so ATR ~ 100, stop ~ 25 pts), closing at 20000 */
const prior = []; for (let d = 16; d >= 1; d--) for (let i = 0; i < 78; i++) { const c = 20000 + (i % 2 ? 50 : -50) * (i === 77 ? 0 : 1); prior.push({ t: base - d * DAY + i * 300, o: c, h: c + 5, l: c - 5, c }); }
prior.forEach((x) => { if (x.t % DAY === 0) x.h += 0; });
const todayBars = (n, f, gap = 0.003) => Array.from({ length: n }, (_, i) => { const c = f(i); return { t: base + i * 300, o: i === 0 ? 20000 * (1 + gap) : c, h: c + 2, l: c - 2, c }; });
const OR = (i) => 20060 + Math.sin(i) * 4;                                    // first 9 bars: high about 20066
const mk = (n, f, gap) => [...prior, ...todayBars(n, f, gap)];
const at = (n) => (base + n * 300) * 1000 + 60000;
const up = (i) => (i < 9 ? OR(i) : 20090 + (i - 9) * 0.5);
const S2 = (n, f, gap) => S.computeSignal(mk(n, f, gap), at(n));
ok("range still forming at 9:45", S2(3, up).side === "building");
ok("gap up, range set, no close above yet = WAIT", S2(10, (i) => (i < 9 ? OR(i) : 20040)).side === "wait");
const b = S2(20, up);
ok("close above the range high after 10:20 = BUY with stop below entry", b.side === "buy" && b.stop < b.entry && Math.abs(b.entry - b.stop - 0.25 * b.atr) < 0.01, JSON.stringify([b.side, b.entry, b.stop, b.atr]));
ok("the 10:15 bar closes at 10:20, the earliest allowed entry", S2(10, up).side === "buy" && /at 10:20/.test(S2(10, up).text));
ok("no gap (0.05%) = SKIP", S2(20, up, 0.0005).side === "skip");
ok("gap down = SKIP", S2(20, up, -0.004).side === "skip");
ok("stop is hit later = SKIP (one trade a day)", S2(30, (i) => (i < 9 ? OR(i) : i < 12 ? 20090 : 20000)).side === "skip");
ok("no entry by 14:00 = SKIP", S2(60, (i) => (i < 9 ? OR(i) : 20040)).side === "skip");
ok("after 15:55 it is FLAT", S2(78, up).side === "flat");
ok("an old session is marked not live", S.computeSignal(mk(20, up), at(20) + 3 * 3600e3).live === false);
ok("too little history says so", S.computeSignal(todayBars(20, up), at(20)).side === "none");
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
  ok("it asked for the right symbol", hits.length >= 1 && /MNQ%3DF|MNQ=F/.test(hits[0]) && /interval=5m&range=1mo/.test(hits[0]), hits[0]);
  await page.locator(".tvm-sig").click(); await sleep(400);
  const bt = await page.locator(".tvm-bubble").innerText();
  ok("clicking the badge explains it", /Gap-up opening-range indicator/i.test(bt) && /Closed above the opening-range high/.test(bt) && /not advice/.test(bt), JSON.stringify(bt.slice(0, 120)));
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
