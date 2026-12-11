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
    ok("desk closes and releases everyone", await ev(() => { const d = window.__town.ctx.desk; return !d.playing && d.owned.size === 0 && window.__town.agents.list.every((a) => a.state !== "idle" && a.task); }), "last=" + last.stage);
    const card = await ev(() => ({ st: document.getElementById("mnq-st").textContent, n: document.getElementById("mnq-n").textContent, odds: document.getElementById("mnq-odds").textContent, entry: document.getElementById("mnq-entry").textContent, setup: document.getElementById("mnq-setup").textContent, src: document.getElementById("mnq-src").textContent }));
    const verdict = (/READY|BLOCK/.exec(last.message) || [])[0];
    ok("card ends on the real verdict and numbers", card.st === verdict && /target [\d.]+% · stop [\d.]+%/.test(card.odds) && card.entry !== "—" && /PF/.test(card.setup), JSON.stringify(card));
    ok("card says it is a recorded run", /recorded real run/.test(card.src), card.src);
    await page.screenshot({ path: (process.argv[2] || "/tmp/desk") + "_run" + (idx + 1) + ".png" });
  }
  // ───── Claude-written dialogue (stubbed brain): a good line is used and tagged, an invented number falls back ─────
  await ev(() => { const T = window.__town, S = T.ctx.data; T.ctx.desk.noAmbient = true; S.brain = async () => ({ text: window.__stub }); });
  ok("grounded(): rounding is fine, an invented figure is not", await ev(() => { const g = window.__town.ctx.desk.grounded; const f = "stop first 11.0%, risk $435 a contract, entry 26902.50";
    return g("The stop comes first 11% of the time, $435 a contract.", f) && g("I'll size one contract at 26,903.", f) && !g("That is a 9999 point stop.", f) && !g("Risk is $520 a contract.", f); }));
  ok("clean(): strips markdown, quotes and a name prefix; drops refusals", await ev(() => { const c = window.__town.ctx.desk.clean; return c('Max: "**Copy** that, `Sam`."') === "Copy that, Sam." && c("As an AI I can't do that.") === "" && c("ok") === ""; }));
  // a real browser has frame boundaries between steps, so the model's answer can arrive mid-run; give the page the same
  await ev(() => { window.__runA = async (s) => { for (let i = 0; i < s; i++) { window.__run(1); await new Promise((r) => setTimeout(r, 0)); } }; });
  const playRun = async (idx) => { await ev((i) => { const d = window.__town.ctx.desk; d.nextRec = i; d.replay(); }, idx); await ev(() => window.__runA(130)); };
  const replyLines = async (events) => ev((evs) => { const F = window.__town.ctx.data.D.feed, nm = (k) => k[0].toUpperCase() + k.slice(1);
    return evs.filter((e) => e.reply).map((e) => F.filter((f) => f.k === e.to && f.t.startsWith("→ " + nm(e.agent) + " · ")).pop()); }, events);
  const ev1 = await ev(() => window.__town.ctx.desk.recorded[1].events); const nReplies = ev1.filter((e) => e.reply).length;
  await ev(() => { window.__stub = "Understood. I will keep to the limits and take it from here."; window.__town.ctx.data.D.feed.length = 0; window.__town.ctx.desk.chat.stats.ai = 0; window.__town.ctx.desk.chat.stats.fell = 0; });
  await playRun(1);
  let lines = await replyLines(ev1);
  ok(`with Claude connected every reply is written by the model and tagged AI (${nReplies})`, lines.length === nReplies && lines.every((f) => f && f.ai && /Understood\. I will keep to the limits/.test(f.t)) && (await ev(() => window.__town.ctx.desk.chat.stats.ai)) === nReplies);
  ok("the AI tag shows in the channel feed", await ev(() => document.querySelectorAll("#feed .aitag").length > 0));
  await ev(() => { window.__stub = "That is a 9999 point stop, far too wide for me."; window.__town.ctx.data.D.feed.length = 0; window.__town.ctx.desk.chat.stats.ai = 0; window.__town.ctx.desk.chat.stats.fell = 0; });
  await playRun(1);
  lines = await replyLines(ev1);
  ok("a line with an invented number is refused: the scripted reply is used, untagged", lines.every((f, i) => f && !f.ai && f.t.endsWith(ev1.filter((e) => e.reply)[i].reply)) && (await ev(() => window.__town.ctx.desk.chat.stats.fell)) === nReplies, "fell=" + (await ev(() => window.__town.ctx.desk.chat.stats.fell)));
  await ev(() => { window.__stub = "Understood. I will keep to the limits and take it from here."; window.__town.ctx.desk.chat.stats.off = true; window.__town.ctx.data.D.feed.length = 0; });
  await playRun(1);
  lines = await replyLines(ev1);
  ok("the toggle turns Claude off: scripted replies again", lines.every((f, i) => f && !f.ai && f.t.endsWith(ev1.filter((e) => e.reply)[i].reply)));
  await ev(() => { const d = window.__town.ctx.desk; d.chat.stats.off = false; window.__stub = "Honestly, the stop is the part I trust most."; window.__town.ctx.data.D.feed.length = 0; d.chat.stats.ai = 0; d.converse("quinn", "max", "the latest desk run", "stop 26685.0, entry 26902.5", 4); });
  await ev(() => window.__runA(70));
  const talk = await ev(() => window.__town.ctx.data.D.feed.filter((f) => f.ai).map((f) => f.k + ":" + f.t));
  ok("open conversation: four lines, the two agents alternate, all tagged AI", talk.length === 4 && talk.map((t) => t.split(":")[0]).join(",") === "quinn,max,quinn,max", talk.join(" | ").slice(0, 160));
  await ev(() => { window.__town.ctx.desk.chat.stats.off = true; });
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
