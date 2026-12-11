// The desk test: the agents really act out the recorded MNQ runs (real data from `mnq.py desk`).
//   - each step's agent ends up in the building the event names, in the state it names, with its message in the feed
//   - a READY ticket launches the sleigh, a BLOCKed one does not
//   - the MNQ card shows the real numbers and ends on the real verdict; everybody is released at the end
const { chromium } = require("playwright"); const path = require("path");
(async () => {
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 860 } }); const logs = [];
  page.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !/GPU stall|file:\/\/\/api/.test(m.text())) logs.push(m.text()); }); page.on("pageerror", (e) => logs.push("PAGEERROR " + e.message));
  await page.addInitScript(() => { window.__TOWN_MANUAL = true; });
  await page.goto("file://" + path.resolve(__dirname, "../dist/agent-town.html")); await page.waitForFunction(() => window.__town);
  let fails = 0; const ok = (name, cond, extra = "") => { console.log((cond ? "PASS " : "FAIL ") + name + (extra ? "  " + extra : "")); if (!cond) fails++; };
  const ev = (fn, arg) => page.evaluate(fn, arg);
  await ev(() => { const T = window.__town; T.agents.autoDrift = false; T.sim.speed = 5; window.__r = T.composer.render.bind(T.composer); T.composer.render = () => {}; window.__run = (s) => { for (let i = 0; i < s * 4; i++) T.step(0.05, 1); }; T.ctx.data.boot(); });
  const info = await ev(() => { const d = window.__town.ctx.desk; return { n: d.recorded.length, agents: window.__town.agents.list.map((a) => a.k) }; });
  ok("town has 7 agents including Quinn", info.agents.length === 7 && info.agents.includes("quinn"), info.agents.join(","));
  ok("recorded real runs are embedded", info.n >= 2, "runs=" + info.n);
  ok("MNQ card shows a Replay button before any run", await ev(() => { const c = document.getElementById("c-mnq"); return c.style.display !== "none" && document.getElementById("mnq-replay").style.display !== "none"; }));
  const BUILD = (loc) => loc;
  for (let idx = 0; idx < info.n; idx++) {
    const label = await ev((i) => window.__town.ctx.desk.recorded[i].label, idx);
    console.log("--- run " + (idx + 1) + ": " + label);
    const events = await ev((i) => window.__town.ctx.desk.recorded[i].events, idx);
    await ev((i) => { const d = window.__town.ctx.desk; d.nextRec = i; d.count = 0; window.__sleighSeen = false; d.replay(); }, idx);
    ok("replay starts the desk", await ev(() => window.__town.ctx.desk.playing === true));
    let launched = false, bad = [], replies = 0;
    for (let i = 0; i < events.length; i++) {
      for (let g = 0; g < 400 && (await ev(() => window.__town.ctx.desk.count)) < i + 1; g++) await ev(() => window.__run(0.5));
      const e = events[i];
      await ev((dur) => window.__run(Math.max(1, dur - 1)), e.dur || 8); // walk, then check just before the next step
      const got = await ev((k) => { const a = window.__town.agents.byKey[k]; const s = a.mode === "travel" ? a.dest : a.spot; return { state: a.state, loc: s && s.loc, mode: a.mode, task: a.task }; }, e.agent);
      const want = e.where;
      if (e.state !== "idle" && (got.state !== e.state || (want && got.loc !== want))) bad.push(`${e.stage}: ${e.agent} wanted ${e.state}@${want}, got ${got.state}@${got.loc}/${got.mode}`);
      if (e.state !== "idle" && e.task && got.task !== e.task) bad.push(`${e.stage}: task "${got.task}" != "${e.task}"`);
      if (e.launch) { await ev(() => window.__run(1)); launched = await ev(() => window.__town.ctx.town.sleigh.flying); }
      const nm = (k) => k[0].toUpperCase() + k.slice(1);
      const said = (e.to ? "→ " + nm(e.to) + " · " : "") + e.message;
      const fed = await ev(([k, m]) => window.__town.ctx.data.D.feed.some((f) => f.k === k && f.t === m), [e.agent, said]);
      if (!fed) bad.push(`${e.stage}: "${said.slice(0, 40)}…" not in the feed`);
      if (e.reply) { // the other agent answered, from the same numbers
        replies++;
        const want = "→ " + nm(e.agent) + " · " + e.reply;
        const got = await ev(([k, m]) => window.__town.ctx.data.D.feed.some((f) => f.k === k && f.t === m), [e.to, want]);
        if (!got) bad.push(`${e.stage}: ${e.to} did not answer "${e.reply.slice(0, 40)}…"`);
      }
    }
    ok(`every step: the named agent is in the named building, state and task set, message in the feed (${events.length} steps)`, bad.length === 0, bad.slice(0, 3).join(" | "));
    ok(`agents talk to each other: ${replies} hand-offs were answered by the receiving agent`, replies >= 5 && bad.length === 0, "replies=" + replies);
    await ev(() => window.__run(14));
    const want = events.some((e) => e.launch);
    ok("the sleigh launches exactly when the ticket is READY", launched === want, `ready=${want} launched=${launched}`);
    const last = events[events.length - 1];
    ok("desk closes and releases everyone", await ev(() => { const d = window.__town.ctx.desk; return !d.playing && d.owned.size === 0 && window.__town.agents.list.every((a) => a.state === "idle"); }), "last=" + last.stage);
    const card = await ev(() => ({ st: document.getElementById("mnq-st").textContent, n: document.getElementById("mnq-n").textContent, odds: document.getElementById("mnq-odds").textContent, entry: document.getElementById("mnq-entry").textContent, setup: document.getElementById("mnq-setup").textContent, src: document.getElementById("mnq-src").textContent }));
    const verdict = (/READY|BLOCK/.exec(last.message) || [])[0];
    ok("card ends on the real verdict and numbers", card.st === verdict && /target [\d.]+% · stop [\d.]+%/.test(card.odds) && card.entry !== "—" && /PF/.test(card.setup), JSON.stringify(card));
    ok("card says it is a recorded run", /recorded real run/.test(card.src), card.src);
    await page.screenshot({ path: (process.argv[2] || "/tmp/desk") + "_run" + (idx + 1) + ".png" });
  }
  // free conversation between two agents (also used for the demo chatter): line, arc, then the answer
  await ev(() => { window.__town.ctx.desk.talk("sam", "max", "Found a thin edge tonight.", "Paper only. Log it."); });
  await ev(() => window.__run(2));
  ok("talk(): the arc links the two and the first line is up", await ev(() => window.__town.agents.links.length >= 1 && /thin edge/.test(window.__town.agents.byKey.sam.bubble.text)));
  await ev(() => window.__run(7));
  ok("talk(): the other agent answers, both lines in the channel", await ev(() => { const F = window.__town.ctx.data.D.feed; return F.some((f) => f.k === "sam" && f.t === "→ Max · Found a thin edge tonight.") && F.some((f) => f.k === "max" && f.t === "→ Sam · Paper only. Log it."); }));
  ok("project timeline shows the real steps", await ev(() => window.__town.ctx.data.D.tasks.length >= 6 && window.__town.ctx.data.D.tasks.every((t) => t.s === "done")));
  ok("no console errors", logs.length === 0, logs.slice(0, 3).join(" | "));
  console.log(fails ? "\n" + fails + " FAILED" : "\nall desk checks passed"); await browser.close(); process.exit(fails ? 1 : 0);
})();
