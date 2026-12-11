// Standing duties that actually RUN (demo / published mode: the recorded REAL results from src/duty_run.json).
//   - every agent gets real jobs: "▶ <job>" while it runs, then says the logged result and shows "✓ <job> — <result>"
//   - every result shown is word-for-word a result the runner logged (nothing invented)
//   - while real jobs flow: no canned status bubbles (SUBS), no simulated chatter, no label-only chores
//   - the HUD jobs line says what it is replaying; a desk run still owns its agents
const { chromium } = require("playwright"); const path = require("path");
(async () => {
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 860 } }); const logs = [];
  page.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !/GPU stall|file:\/\/\/api/.test(m.text())) logs.push(m.text()); }); page.on("pageerror", (e) => logs.push("PAGEERROR " + e.message));
  await page.addInitScript(() => { window.__TOWN_MANUAL = true; });
  await page.goto("file://" + path.resolve(__dirname, "../dist/agent-town.html")); await page.waitForFunction(() => window.__town);
  let fails = 0; const ok = (name, cond, extra = "") => { console.log((cond ? "PASS " : "FAIL ") + name + (extra ? "  " + extra : "")); if (!cond) fails++; };
  const ev = (fn, arg) => page.evaluate(fn, arg);
  await ev(() => { const T = window.__town; T.sim.speed = 5; T.composer.render = () => {}; window.__run = (s) => { for (let i = 0; i < s * 4; i++) T.step(0.05, 1); }; T.ctx.data.boot(); });
  await ev(() => new Promise((r) => setTimeout(r, 300)));
  const nrec = await ev(() => window.__town.ctx.duties.recorded.length);
  ok("the build carries recorded real results for every agent", nrec >= 14 && (await ev(() => new Set(window.__town.ctx.duties.recorded.map((e) => e.agent)).size)) === 7, "jobs=" + nrec);
  await ev(() => window.__town.ctx.duties.useRecorded());
  const rep = await ev(() => {
    const T = window.__town, A = T.agents.list, D = T.ctx.duties, SUBS = new Set(), seenRun = {}, seenDone = {}, bubbles = [], labelTasks = [];
    // the canned lines that must stay quiet
    A.forEach((a) => { seenRun[a.k] = 0; seenDone[a.k] = 0; });
    const subs = { jarvis: ["watching the whole farm", "holding until the payout rule hits"], max: ["+$180 on the day so far", "waiting for the OTE entry"], sam: ["+EV on an NFL under"], mia: ["no edge — staying flat"] };
    Object.values(subs).flat().forEach((s) => SUBS.add(s));
    T.bus.on("duty", ({ agent, phase }) => { if (phase === "start") seenRun[agent.k]++; else seenDone[agent.k]++; });
    for (let t = 1; t <= 600; t++) {
      window.__run(1);
      for (const a of A) {
        if (a.bubble.until > T.agents.time && a.bubble.text) bubbles.push(a.bubble.text);
        if (seenDone[a.k] > 0 && !/^[▶✓✗]/.test(a.task || "")) labelTasks.push(a.k + ": " + a.task);
      }
    }
    return { seenRun, seenDone, canned: bubbles.filter((b) => SUBS.has(b)).slice(0, 3), labelTasks: labelTasks.slice(0, 4), nLabel: labelTasks.length,
      feed: T.ctx.data.D.feed.slice(-60).map((f) => f.t), rec: D.recorded.map((e) => e.message), tasks: A.map((a) => a.k + ": " + a.task) };
  });
  console.log("jobs started:", JSON.stringify(rep.seenRun), " finished:", JSON.stringify(rep.seenDone));
  ok("every agent ran at least 3 real jobs in 10 simulated minutes", Object.values(rep.seenDone).every((n) => n >= 3), JSON.stringify(rep.seenDone));
  const doneLines = rep.feed.filter((t) => /^[✓✗] /.test(t));
  ok("the team feed carries the job results", doneLines.length >= 20, "lines=" + doneLines.length);
  ok("every result in the feed is word-for-word a logged result (nothing invented)", doneLines.every((t) => rep.rec.some((m) => t.includes(m))), doneLines.find((t) => !rep.rec.some((m) => t.includes(m))) || "");
  ok("no canned status bubbles (e.g. '+$180 on the day so far') while real jobs run", rep.canned.length === 0, rep.canned.join(" | "));
  ok("after its first real job an agent never falls back to a label-only chore", rep.nLabel === 0, rep.labelTasks.join(" | "));
  ok("no simulated chatter lines in the feed", !rep.feed.some((t) => /up \$180 on the sim day|\+EV under in the NFL/.test(t)));
  ok("task lines show the running / finished real job", rep.tasks.every((t) => /: [▶✓✗] /.test(t)), rep.tasks.join(" | "));
  ok("HUD jobs line says it is replaying recorded results", await ev(() => /replaying \d+ recorded results/.test(document.getElementById("jobstext").textContent)), await ev(() => document.getElementById("jobstext").textContent));
  // live path: the same start/finish functions the poller uses
  await ev(() => { const D = window.__town.ctx.duties; D.state.source = "live"; D.state.alive = true; D.play({ agent: "iris", job: "x", task: "checking A's stop against the $250 cap", where: "hq", kind: "work" }); });
  await ev(() => window.__run(4));
  ok("a live 'start' sends the agent to the job with ▶", await ev(() => /^▶ checking A's stop/.test(window.__town.agents.byKey.iris.task)));
  await ev(() => window.__town.ctx.duties.finish({ agent: "iris", job: "x", task: "checking A's stop against the $250 cap", ok: true, ms: 12, message: "TEST RESULT 125 pts = $250" }));
  ok("a live 'done' shows the result in the bubble and the task", await ev(() => { const a = window.__town.agents.byKey.iris; return a.bubble.text.includes("TEST RESULT 125 pts") && /^✓ .*TEST RESULT/.test(a.task); }));
  await ev(() => window.__town.ctx.duties.finish({ agent: "sam", job: "q", task: "fetching the latest NQ futures quote", ok: false, ms: 10000, message: "couldn't finish: timed out" }));
  ok("a failed job says it failed", await ev(() => /^✗ .*couldn't finish — timed out/.test(window.__town.agents.byKey.sam.task)));
  await ev(() => window.updateAgentState("max", { state: "Idle" })); await ev(() => window.__run(3));
  ok("asking for Idle shows the agent's last real result, not a label", await ev(() => /^[✓✗] /.test(window.__town.agents.byKey.max.task)), await ev(() => window.__town.agents.byKey.max.task));
  const real = logs.filter((l) => !/favicon/.test(l)); ok("no console errors", real.length === 0, real.slice(0, 3).join(" | "));
  console.log(fails ? "\n" + fails + " FAILED" : "\nALL PASSED"); await browser.close(); process.exit(fails ? 1 : 0);
})();
