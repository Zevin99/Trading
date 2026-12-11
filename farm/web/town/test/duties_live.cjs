// End to end, LIVE: `jarvis.py serve` (which starts the duty runner) -> /api/duties -> the town served at /town.
// Checks that agents in the browser show results that the runner really produced (read back from /api/duties).
const { chromium } = require("playwright"); const path = require("path"); const { spawn } = require("child_process");
const REPO = path.resolve(__dirname, "../../../.."), URL = "http://127.0.0.1:8788";
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const srv = spawn("python3", [path.join(REPO, "jarvis", "jarvis.py"), "serve"], { cwd: REPO, stdio: ["ignore", "pipe", "pipe"] });
  let out = ""; srv.stdout.on("data", (d) => (out += d)); srv.stderr.on("data", (d) => (out += d));
  let fails = 0; const ok = (name, cond, extra = "") => { console.log((cond ? "PASS " : "FAIL ") + name + (extra ? "  " + extra : "")); if (!cond) fails++; };
  try {
    for (let i = 0; i < 40; i++) { try { const r = await fetch(URL + "/healthz"); if (r.ok) break; } catch (e) {} await wait(250); }
    ok("jarvis serve is up and says the duty runner is on", /Duty runner on/.test(out), out.trim().split("\n").slice(-2).join(" | "));
    const first = await (await fetch(URL + "/api/duties?after=0")).json(); const startSeq = first.last;
    const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"] });
    const page = await browser.newPage({ viewport: { width: 1440, height: 860 } }); const logs = [];
    page.on("pageerror", (e) => logs.push("PAGEERROR " + e.message));
    await page.goto(URL + "/town"); await page.waitForFunction(() => window.__town && window.__town.ctx.data.mode === "live", null, { timeout: 30000 });
    ok("the town is in live mode", true);
    // let the runner work through every agent once (numba compiles on the first backtest job)
    let api = null;
    for (let i = 0; i < 120; i++) {
      api = await (await fetch(URL + "/api/duties?after=" + startSeq)).json();
      const agents = new Set(api.events.filter((e) => e.phase === "done").map((e) => e.agent));
      if (agents.size >= 7) break; await wait(2000);
    }
    const done = api.events.filter((e) => e.phase === "done");
    ok("the runner finished a real job for all 7 agents", new Set(done.map((e) => e.agent)).size === 7, done.length + " jobs");
    ok("every job finished ok", done.every((e) => e.ok), (done.find((e) => !e.ok) || {}).message || "");
    await wait(4000);
    const shown = await page.evaluate(() => window.__town.agents.list.map((a) => ({ k: a.k, task: a.task })));
    const msgs = done.map((e) => e.message);
    const matched = shown.filter((s) => /^[✓✗] /.test(s.task) && msgs.some((m) => s.task.includes(m.slice(0, 50))));
    ok("agents in the browser show the runner's real results (word for word)", matched.length >= 6, matched.length + "/7 | " + shown.map((s) => s.k + ": " + s.task.slice(0, 60)).join(" | "));
    const feed = await page.evaluate(() => window.__town.ctx.data.D.feed.map((f) => f.t));
    ok("the team feed carries those results", msgs.filter((m) => feed.some((t) => t.includes(m))).length >= 5);
    ok("HUD says the runner is live", await page.evaluate(() => /runner live/.test(document.getElementById("jobstext").textContent)), await page.evaluate(() => document.getElementById("jobstext").textContent));
    ok("no page errors", logs.length === 0, logs.join(" | "));
    await page.screenshot({ path: process.argv[2] || "/tmp/town-live-duties.png" });
    await browser.close();
  } finally { srv.kill("SIGINT"); }
  console.log(fails ? "\n" + fails + " FAILED" : "\nALL PASSED"); process.exit(fails ? 1 : 0);
})();
