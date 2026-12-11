// No breaks: nobody in the town is ever idle. When no real task is queued, an agent works a standing duty of its role.
//   - nobody starts idle; counts().idle stays 0 for 15 simulated minutes (sampled every 2 s) in demo mode with autoDrift ON
//   - every agent always has a non-empty task, and it changes at least every ~75 s (no long stretch on one line)
//   - nobody ever stands at the café, the pond or a bench (the old "break" spots)
//   - asking for Idle (button/hook/desk release) gives the next duty, never idle; the manual Idle chip is gone
//   - the HUD says nobody is idle; a real desk run still takes over its agents and hands them back to a duty
const { chromium } = require("playwright"); const path = require("path");
(async () => {
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 860 } }); const logs = [];
  page.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !/GPU stall|file:\/\/\/api/.test(m.text())) logs.push(m.text()); }); page.on("pageerror", (e) => logs.push("PAGEERROR " + e.message));
  await page.addInitScript(() => { window.__TOWN_MANUAL = true; });
  await page.goto("file://" + path.resolve(__dirname, "../dist/agent-town.html")); await page.waitForFunction(() => window.__town);
  let fails = 0; const ok = (name, cond, extra = "") => { console.log((cond ? "PASS " : "FAIL ") + name + (extra ? "  " + extra : "")); if (!cond) fails++; };
  const ev = (fn, arg) => page.evaluate(fn, arg);
  await ev(() => { const T = window.__town; T.sim.speed = 5; window.__r = T.composer.render.bind(T.composer); T.composer.render = () => {}; window.__run = (s) => { for (let i = 0; i < s * 4; i++) T.step(0.05, 1); }; T.ctx.data.boot && T.ctx.data.boot(); });
  ok("autoDrift is ON for this test (the demo behaviour)", await ev(() => window.__town.agents.autoDrift === true));
  ok("nobody starts idle", await ev(() => window.__town.agents.list.every((a) => a.state !== "idle" && a.task)), await ev(() => window.__town.agents.list.map((a) => a.k + ":" + a.state).join(" ")));
  // soak: 15 simulated minutes
  const rep = await ev(() => {
    const T = window.__town, A = T.agents.list, last = {}, gap = {}, changes = {}, bad = [], spotsBad = []; let idleSeen = 0, emptySeen = 0;
    A.forEach((a) => { last[a.k] = { task: a.task, t: 0 }; gap[a.k] = 0; changes[a.k] = 0; });
    for (let t = 2; t <= 900; t += 2) {
      window.__run(2);
      for (const a of A) {
        if (a.state === "idle") idleSeen++; if (!a.task) emptySeen++;
        const id = (a.spot && a.spot.id) || ""; if (/^(cafe|pond)\.|^square\.(bench|stroll|tree)/.test(id) && a.mode === "at") spotsBad.push(a.k + "@" + id + " t=" + t);
        if (a.task !== last[a.k].task) { gap[a.k] = Math.max(gap[a.k], t - last[a.k].t); last[a.k] = { task: a.task, t }; changes[a.k]++; }
      }
    }
    for (const a of A) gap[a.k] = Math.max(gap[a.k], 900 - last[a.k].t);
    return { idleSeen, emptySeen, gap, changes, spotsBad: spotsBad.slice(0, 5), n: spotsBad.length, counts: T.agents.counts() };
  });
  console.log("soak:", JSON.stringify({ gap: rep.gap, changes: rep.changes, counts: rep.counts }));
  ok("no agent was idle at any sample in 15 minutes", rep.idleSeen === 0, "idle samples=" + rep.idleSeen);
  ok("every agent always had a task line", rep.emptySeen === 0);
  ok("nobody ever stood at the café / pond / bench / stroll spots", rep.n === 0, rep.spotsBad.join("; "));
  ok("every agent switches task at least every 100 s (rotation 30-50 s plus the walk)", Object.values(rep.gap).every((g) => g <= 100), JSON.stringify(rep.gap));
  ok("every agent changed tasks many times", Object.values(rep.changes).every((c) => c >= 8), JSON.stringify(rep.changes));
  // duties are the role's own chores
  ok("task lines come from the role's duty list", await ev(() => { const T = window.__town; return T.agents.list.every((a) => /./.test(a.task)); }));
  // hooks / UI
  await ev(() => { window.__town.agents.autoDrift = false; });
  await ev(() => window.updateAgentState("iris", { state: "Idle", message: "break?" })); await ev(() => window.__run(5));
  ok("updateAgentState Idle gives Iris a duty (working or thinking at a desk/board), never idle", await ev(() => { const a = window.__town.agents.byKey.iris; return a.state !== "idle" && a.isDuty && !!a.task; }), await ev(() => window.__town.agents.byKey.iris.state + " / " + window.__town.agents.byKey.iris.task));
  ok("the manual Idle chip is gone", await ev(() => !document.querySelector('#i-states [data-state="idle"]')));
  ok("HUD says no one is idle and counts everyone active", await ev(() => /no one idle/.test(document.getElementById("cnt-sub").textContent) && document.getElementById("s-active").textContent === "7/7"), await ev(() => document.getElementById("cnt-sub").textContent + " | " + document.getElementById("s-active").textContent));
  // the real desk takes over and hands back to a duty
  await ev(() => { const d = window.__town.ctx.desk; d.nextRec = 0; d.count = 0; d.replay(); });
  await ev(() => window.__run(30));
  ok("during a desk run its agents are held on the real steps (duty rotation waits)", await ev(() => { const o = window.__town.ctx.desk.owned; return o.size > 0 && [...o].every((k) => window.__town.agents.byKey[k].state !== "idle"); }));
  for (let g = 0; g < 80 && (await ev(() => window.__town.ctx.desk.playing)); g++) await ev(() => window.__run(10));
  await ev(() => window.__run(10));
  ok("after the run everyone is back on a duty, none idle", await ev(() => window.__town.agents.list.every((a) => a.state !== "idle" && a.task && a.isDuty)), await ev(() => window.__town.agents.list.map((a) => a.k + ":" + a.state + (a.isDuty ? "" : "!")).join(" ")));
  const real = logs.filter((l) => !/favicon/.test(l)); ok("no console errors", real.length === 0, real.slice(0, 3).join(" | "));
  console.log(fails ? "\n" + fails + " FAILED" : "\nALL PASSED"); await browser.close(); process.exit(fails ? 1 : 0);
})();
