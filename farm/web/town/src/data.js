// Data layer (ported from the Agent Office): project/progress/timeline/feed state, the Prop Farm link and the Claude brain.
//   live mode  — page is served by Jarvis (/api/status reachable): real farm state drives the agents, nothing is invented
//   demo mode  — published artifact: reads the farm's localStorage snapshot (if any), uses window.claude.use for the brain,
//                and lets the agents drift between states so the town stays lively.
import { AGENTS, SUBS } from "./config.js";
import { normState } from "./agents.js";
import { pick } from "./util.js";

const KEY = "agent_town_v1";
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const now = () => { const d = new Date(); let h = d.getHours(); const m = d.getMinutes(), ap = h < 12 ? "AM" : "PM"; h = h % 12 || 12; return h + ":" + String(m).padStart(2, "0") + " " + ap; };
export { esc };

export const CHATTER = [
  ["max", "MNQ eval is green — up $180 on the sim day."], ["mia", "Crypto marina is quiet; no edge, staying flat."],
  ["sam", "Found a +EV under in the NFL slate, logging it."], ["iris", "Risk check: every account is inside the max-loss floor."],
  ["jarvis", "Payout threshold isn't hit yet — we hold."], ["rudy", "Reindeer fed, sleigh's fuelled with cocoa."],
  ["mia", "Rebalanced the paper book, flat into the close."], ["jarvis", "Nice work team. Nothing goes live without the CLI."],
  ["sam", "De-vigged the consensus; edge is thin tonight."], ["iris", "Floor buffer looks healthy across the farm."],
  ["max", "OTE entry filled on the sim, risk is one point."], ["jarvis", "Merry Christmas, team — keep it paper until it's proven."],
];
// two-way demo chatter ([from, to, line, reply]) — simulated, like CHATTER, and only ever shown in demo mode
export const CONVOS = [
  ["sam", "max", "Found a thin +EV under in tonight's slate. Want it on your sim book?", "Paper only for now. Log it and I'll check the fill model."],
  ["iris", "max", "Floor buffer looks healthy across the farm. Keep the size small anyway.", "Copy that. One contract until the eval clears."],
  ["mia", "iris", "The crypto marina is flat into the close. No edge, no trade.", "Good. Flat is a position I can sign off on."],
  ["quinn", "max", "The 11:00 breakout holds up out of sample, but nothing survives the multiple-testing bar.", "So it stays on paper. Thanks for not letting me fool myself."],
  ["jarvis", "rudy", "Anything waiting at the tower?", "Sleigh's fuelled with cocoa, nothing is cleared to go out."],
  ["max", "quinn", "Can you replay that setup with a wider stop?", "Sure. A wider stop costs more per contract, so Iris will ask about the cap."],
  ["sam", "iris", "De-vigged the consensus. The edge is thin tonight.", "Thin edges need small stakes. Log it, don't chase it."],
  ["rudy", "jarvis", "Reindeer fed. Do we have a ticket to deliver?", "Not yet. Nothing goes out until Iris clears it."],
];
export const ROLEDESC = { jarvis: "the manager who coordinates the team", max: "the execution agent for the Topstep/MNQ eval bot", mia: "the crypto 'marina' paper-trading agent",
  sam: "the Kalshi sports scout who hunts betting edges", quinn: "the quant who replays 10,000 sessions to price the odds before a ticket goes out", iris: "the risk & QA agent who guards the max-loss floors", rudy: "the sleigh dispatcher who ships finished work" };
const COMP2AGENT = { executor: "max", desk: "iris", kalshi: "sam", crypto_dock: "mia", crypto: "mia" };
const numOrNull = (v) => (typeof v === "number" && isFinite(v) ? v : null);

const DEFAULT = () => ({ project: "Pass the 9× LucidFlex 50K plan", prog: 0.26, harvest: 0, accounts: 0, feed: [],
  tasks: [{ t: "Topstep MNQ eval — grow to payout", s: "go" }, { t: "Crypto marina — keep accounts funded", s: "go" }, { t: "Kalshi park — scan NFL / NBA / NHL / EPL", s: "todo" },
    { t: "Desk — morning plan & risk report", s: "done" }, { t: "Hang the Christmas lights on the farm", s: "done" }] });

export function createData(ctx) {
  const { bus, agents, wf } = ctx;
  let D; try { D = Object.assign(DEFAULT(), JSON.parse(localStorage.getItem(KEY) || "{}")); } catch (e) { D = DEFAULT(); }
  if (!Array.isArray(D.tasks) || !D.tasks.length) D.tasks = DEFAULT().tasks; if (!Array.isArray(D.feed)) D.feed = [];
  const S = { D, mode: "demo", brain: null, busy: false, conn: "demo mode — simulated team", sub: "the Prop Farm night shift", halted: false, wf: null,
    desk: { playing: false, owned: new Set() } }; // desk.js fills this in: the agents acting out the MNQ pipeline
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify({ project: D.project, prog: D.prog, tasks: D.tasks, feed: D.feed.slice(-40) })); } catch (e) {} };
  const changed = () => { save(); bus.emit("data", S); };
  const postMsg = (k, t, o) => { D.feed.push({ k, t, tm: now(), ai: !!(o && o.ai) }); D.feed = D.feed.slice(-40); changed(); };
  S.postMsg = postMsg; S.changed = changed;
  agents.dutyHold = (a) => S.desk.owned.has(a.k) || S.desk.playing || wf.running; // a real run / workflow owns the agent: duty rotation waits

  // agent speech → the communication feed (only lines flagged for it)
  bus.on("say", ({ agent, text }) => postMsg(agent.k, text));

  /* ───── Claude brain ───── */
  const statusLine = () => `Project "${D.project}" is at ${Math.round(D.prog * 100)}%. Farm: harvest $${Math.round(D.harvest || 0).toLocaleString()}, ${D.accounts || 0} accounts. Everything is paper / dry-run — no real trades.`;
  async function ask(text, onText) {
    if (S.mode === "live") { const r = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) }); if (!r.ok) throw new Error("ask " + r.status); const j = await r.json(); if (onText && j.reply) onText(j.reply); return j.reply || ""; }
    const r = await S.brain(text, { cache: false, modelTier: "quick", onText: onText ? ({ text: t }) => onText(t) : undefined }); return (r && r.text) || "";
  }
  const nearest = (k) => { k = String(k || "").toLowerCase().replace(/[^a-z]/g, ""); if (agents.byKey[k]) return k;
    const by = { developer: "max", engineer: "max", coder: "max", executor: "max", trader: "mia", marina: "mia", crypto: "mia", writer: "mia", scout: "sam", sports: "sam", kalshi: "sam", analyst: "sam", research: "sam", risk: "iris", qa: "iris", compliance: "iris", manager: "jarvis", dispatch: "rudy" };
    for (const w in by) if (k.indexOf(w) >= 0) return by[w]; return "max"; };
  const parsePlan = (raw) => { const s = raw.indexOf("["), e = raw.lastIndexOf("]"); if (s < 0 || e <= s) return null;
    try { const arr = JSON.parse(raw.slice(s, e + 1)); return Array.isArray(arr) ? arr.filter((x) => x && x.task).map((x) => ({ agent: nearest(x.agent), task: String(x.task).slice(0, 130) })).slice(0, 4) : null; } catch (e) { return null; } };
  const defaultPlan = (task) => [{ agent: "max", task: "Draft the execution approach for: " + task }, { agent: "iris", task: "Risk-check the approach and set the max-loss floor" }, { agent: "mia", task: "Check whether the crypto book is affected" }];

  /** the written side of a task: Jarvis plans, teammates report, Jarvis wraps up (the 3D side is the pipeline) */
  async function brainTask(task) {
    const J = agents.byKey.jarvis;
    if (!S.brain) { // no brain available: a short scripted exchange
      const crew = pick([["max", "mia"], ["max", "sam"], ["mia", "iris"], ["max", "mia", "iris"]]);
      postMsg("jarvis", 'New task for the team: "' + task + '". Let\'s get it done.');
      setTimeout(() => postMsg(crew[0], "On it — starting now."), 900); setTimeout(() => postMsg(crew[crew.length - 1], "Taking the " + pick(["design", "data", "risk", "research"]) + " side."), 1900); return;
    }
    S.busy = true;
    try {
      postMsg("jarvis", 'On it — breaking down "' + task + '".');
      let plan = null;
      try { plan = parsePlan(await ask(`You are Jarvis, manager of a paper-trading "prop farm" team (bots only; the team NEVER places real trades). Teammates: max (Executor — MNQ/Topstep eval), mia (Marina — crypto paper book), sam (Scout — Kalshi sports edges), iris (Risk/QA — floors & drawdown). ${statusLine()} The user's task: "${task}". Break it into 2-4 concrete subtasks and assign each to one teammate. Reply with ONLY a JSON array like [{"agent":"max","task":"..."}] and nothing else.`)); } catch (e) {}
      if (!plan || !plan.length) plan = defaultPlan(task);
      D.tasks = plan.map((p) => ({ t: p.task, s: "go", k: p.agent })).concat(D.tasks.filter((t) => t.wf)).slice(0, 8); changed();
      const results = [];
      await Promise.all(plan.map(async (p) => {
        const a = agents.byKey[p.agent] || agents.byKey.max; a.task = p.task.slice(0, 60); const m = { k: a.k, t: "…", tm: now() }; D.feed.push(m); D.feed = D.feed.slice(-40); bus.emit("data", S);
        try { const txt = await ask(`You are ${a.name}, ${ROLEDESC[a.k]}, on a paper-trading "prop farm" team. You NEVER place real trades or move money — you analyze, plan and report only. ${statusLine()} The team's task: "${task}". Jarvis assigned you: "${p.task}". Do the thinking and report back what you found or did in ONE or TWO sentences, concrete and in character. Any numbers are sim / paper estimates.`, (t) => { m.t = t; bus.emit("data", S); });
          m.t = txt || m.t; results.push({ name: a.name, text: txt }); agents.say(a, (txt || "").slice(0, 90), 7); } catch (e) { m.t = "(couldn't reach the brain this time)"; }
        const row = D.tasks.find((t) => t.k === p.agent && t.s === "go"); if (row) row.s = "done"; changed();
      }));
      try { const w = await ask(`You are Jarvis, the manager. The team just finished work on "${task}". Their reports:\n` + results.map((r) => "- " + r.name + ": " + r.text).join("\n") + `\nGive ONE warm, brief sentence wrapping up for the channel.`); postMsg("jarvis", w || "Good work, team — all wrapped up."); } catch (e) { postMsg("jarvis", "Good work, team — all wrapped up."); }
    } finally { S.busy = false; changed(); }
  }

  /** "Give the team a task": the 3D pipeline runs the work, the brain writes the words */
  function giveTask(txt) {
    txt = (txt || "").trim(); if (!txt) return false;
    if (S.desk.playing) { postMsg("jarvis", "The MNQ desk is mid-run — I'll take “" + txt + "” when it closes."); return false; }
    if (wf.running) { postMsg("jarvis", "The pipeline is mid-delivery — I'll take “" + txt + "” as soon as the sleigh is away."); return false; }
    if (S.mode === "live" && !S.brain) postMsg("jarvis", "Live farm state is shown on the town. To brief the team in words I need a Claude key on the server — set ANTHROPIC_API_KEY (or jarvis/anthropic_key.txt) and restart Jarvis.");
    wf.run({ task: txt }); brainTask(txt); return true;
  }
  S.ask = ask; S.statusLine = statusLine; // used by chat.js: Claude-written dialogue between agents
  S.giveTask = giveTask; S.runWorkflow = (payload) => wf.run(payload || {});

  /* ───── workflow progress → project card / timeline ───── */
  bus.on("wf", (e) => {
    S.wf = e;
    if (e.start) { D.project = e.task; D.prog = 0.04; D.tasks = D.tasks.filter((t) => !t.wf); D.tasks.unshift({ t: e.task, s: "go", wf: true }); D.tasks = D.tasks.slice(0, 8); }
    else if (e.running && e.step >= 0) D.prog = Math.max(D.prog, 0.06 + 0.88 * (e.step / e.total));
    if (e.done) { const row = D.tasks.find((t) => t.wf && t.t === e.task); if (e.ok) { D.prog = 1; if (row) row.s = "done"; D.delivered = (D.delivered || 0) + 1; } else if (row) D.tasks = D.tasks.filter((t) => t !== row); }
    changed();
  });

  /* ───── farm link ───── */
  function readFarm() { try { const d = JSON.parse(localStorage.getItem("prop_farm_3d_v3") || "null"); if (d && Array.isArray(d.acc)) return d; } catch (e) {} return null; }
  function syncFarmSnapshot() {
    const f = readFarm(); if (!f) { S.conn = "Prop Farm snapshot (open the farm to link live)"; return; }
    const tot = f.acc.reduce((s, a) => s + (+a.payouts || 0), 0), paid = f.acc.filter((a) => a.status && a.status !== "planned"), seed = paid.reduce((s, a) => s + (+a.fee || 0), 0);
    D.harvest = tot; D.accounts = f.acc.length; S.conn = "demo · harvest $" + Math.round(tot).toLocaleString() + " · " + f.acc.length + " accounts";
  }
  let prevSnap = null;
  const subFor = (key, c) => { const d = (c && c.data) || {}; if (!c || !c.up) return c && c.halted ? "halted (kill switch)" : "offline";
    if (key === "max") { const bal = numOrNull(d.balance), dp = numOrNull(d.day_pnl); let s = (bal != null ? "$" + Math.round(bal).toLocaleString() : "") + (dp != null ? " · day " + (dp >= 0 ? "+" : "−") + "$" + Math.abs(Math.round(dp)) : ""); if (d.strategy) s += " · " + d.strategy; return s.trim() || "running"; }
    if (key === "sam") { const n = (d.edges || d.opportunities || d.picks || []).length; return n ? n + " edge" + (n > 1 ? "s" : "") + " found" : "scanning the slate"; }
    if (key === "mia") { const n = (d.accounts || []).length; return n ? n + " account" + (n > 1 ? "s" : "") + " on the book" : "paper book flat"; }
    if (key === "iris") return "risk feed up"; return c.label || "up"; };
  async function pollFarm() {
    let s; try { s = await (await fetch("/api/status", { cache: "no-store" })).json(); } catch (e) { S.conn = "farm server offline — run: jarvis serve"; bus.emit("data", S); return; }
    S.brain = s.brain === "claude" ? S.brain || true : null;
    const pay = s.payouts || {}; D.harvest = pay.payouts_total || 0; D.accounts = (pay.accounts || []).length; S.halted = !!s.halted;
    S.conn = "live · " + s.up + "/" + s.total + " up" + (s.halted ? " · HALTED" : "") + " · brain " + s.brain + (pay.payouts_total != null ? " · harvest $" + Math.round(pay.payouts_total).toLocaleString() : "");
    S.sub = S.brain ? "live AI agents · the Prop Farm" : "live farm state · the Prop Farm";
    const byName = {}; (s.components || []).forEach((c) => (byName[c.name] = c));
    agents.list.forEach((a) => {
      if (S.desk.owned.has(a.k)) return; // the desk is acting out a real pipeline run: leave this agent to it
      // no agent idles: each one keeps working its standing duties, and the REAL status from the farm rides along on the line
      let sub;
      if (a.k === "jarvis") sub = (s.halted ? "HALTED · " : "") + s.up + "/" + s.total + " up · brain " + s.brain;
      else if (a.k === "rudy") sub = "sleigh on standby";
      else if (a.k === "quinn") sub = "replays run when the desk opens";
      else { const cn = Object.keys(COMP2AGENT).find((k) => COMP2AGENT[k] === a.k && byName[k]), c = cn ? byName[cn] : null; sub = (c && (!c.up || c.halted) ? (c.halted ? "HALTED · " : "DOWN · ") : "") + subFor(a.k, c); }
      a.real = sub; a.hold = agents.time + 1e9; agents.refreshTask(a);
    });
    const ex = byName.executor && byName.executor.data;
    if (ex) { const st = numOrNull(ex.starting_balance), bal = numOrNull(ex.balance), tg = numOrNull(ex.target);
      if (st != null && bal != null && tg != null && tg > st && !wf.running && !S.desk.playing) { D.prog = Math.max(0, Math.min(1, (bal - st) / (tg - st))); D.project = "Eval: " + (ex.account || "account") + " — $" + Math.round(bal).toLocaleString() + " / $" + Math.round(tg).toLocaleString(); } }
    if ((pay.accounts || []).length && !wf.running && !S.desk.playing) D.tasks = pay.accounts.slice(0, 6).map((a) => ({ t: (a.label || a.source) + (a.payouts > 0 ? " — $" + Math.round(a.payouts) + " paid" : a.status ? " — " + a.status : ""), s: a.payouts > 0 ? "done" : "go" }));
    // real events: component up/down, kill switch, booked payouts (a payout sends the sleigh out)
    if (prevSnap) {
      const prev = {}; (prevSnap.components || []).forEach((c) => (prev[c.name] = c));
      (s.components || []).forEach((c) => { const p = prev[c.name]; if (!p) return; const ag = COMP2AGENT[c.name] || "jarvis";
        if (c.up && !p.up) postMsg(ag, c.label + " is back up."); if (!c.up && p.up) postMsg(ag, c.label + " went down.");
        if (c.halted && !p.halted) postMsg(ag, "Kill switch ON — " + c.label + " halted."); if (!c.halted && p.halted) postMsg(ag, "Kill switch cleared — " + c.label + " resumed."); });
      const a = s.payouts && s.payouts.payouts_total, b = prevSnap.payouts && prevSnap.payouts.payouts_total;
      if (typeof a === "number" && typeof b === "number" && a > b) { postMsg("jarvis", "Payout booked: +$" + Math.round(a - b).toLocaleString() + " (harvest $" + Math.round(a).toLocaleString() + ")."); if (!wf.running && !S.desk.playing) wf.run({ task: "Payout +$" + Math.round(a - b).toLocaleString() + " — deliver it!" }); }
    }
    prevSnap = s; changed();
  }

  // MNQ day-trade summary (read-only; Jarvis /api/mnq). Live mode only — never invented in demo.
  async function pollMnq() {
    if (S.desk.playing) return; // the desk is showing this run step by step; the finished state comes back after
    try { const r = await fetch("/api/mnq", { cache: "no-store" }); if (!r.ok) throw 0; S.mnq = await r.json(); } catch (e) { S.mnq = null; }
    bus.emit("mnq", S.mnq && Object.assign({}, S.mnq, { desk: { source: "live", playing: false, canReplay: !!(S.desk.canReplay && S.desk.canReplay()) } }));
  }

  /* ───── start up: detect live vs demo ───── */
  async function boot() {
    let live = false;
    try { const ctl = new AbortController(), tm = setTimeout(() => ctl.abort(), 1800); const r = await fetch("/api/status", { cache: "no-store", signal: ctl.signal }); clearTimeout(tm); live = r.ok && /json/.test(r.headers.get("content-type") || ""); } catch (e) {}
    if (live) { S.mode = "live"; agents.autoDrift = false; S.sub = "live farm state · the Prop Farm"; await pollFarm(); setInterval(pollFarm, 4000); pollMnq(); setInterval(pollMnq, 5000); }
    else {
      S.mode = "demo"; syncFarmSnapshot(); setInterval(syncFarmSnapshot, 6000);
      try { const cap = window.claude && window.claude.use ? await window.claude.use("sample") : null; if (cap) { S.brain = cap; S.conn += " · Claude brain on"; S.sub = "live AI agents · the Prop Farm"; } } catch (e) {}
      setInterval(() => { if (S.duties && S.duties.active()) return; /* real jobs are flowing: no simulated chatter */ if (!S.busy && !wf.running && !S.desk.playing) { if (S.desk.talk && Math.random() < 0.4 && !(S.chat && S.chat.ready())) { const [a, b, l, r] = pick(CONVOS); S.desk.talk(a, b, l, r); return; } const [k, t] = pick(CHATTER); if (Math.random() < 0.7) postMsg(k, t); } }, 7200); // demo chatter only — labelled as simulated
    }
    changed();
    if (S.desk.start) S.desk.start();
    if (S.duties) S.duties.start();
  }
  S.boot = boot;
  return S;
}
