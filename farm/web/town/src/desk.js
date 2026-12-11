// The MNQ desk in the town: the agents act out the REAL pipeline, step by step.
//
// `mnq.py desk` (see .claude/skills/mnq-daytrade) appends one event per step to trader/mnq_events.jsonl:
//   { run, ts, stage, agent, state, task, message, where, to, dur, view, launch, release }
// Every message is built from a value that step computed (the day's ATR and gap, the signal, the plan,
// the 10,000-replay odds, the contract count, the risk verdict). This module plays those events:
// the named agent walks to the named building, changes state, says the message, hands off to the
// next agent, and (for a READY ticket) the sleigh goes up. Nothing here invents a trade.
//
//   live mode  — polls Jarvis /api/mnq/events; a run that is happening now is acted out as it arrives,
//                and "Replay" replays the latest run.
//   demo mode  — (the published artifact has no Jarvis) plays the recorded real run(s) embedded at build
//                time from src/mnq_run.json, labelled "recorded".
//
// It runs on the SIMULATION clock (update(dt)), so the 1x / 2x / 5x switch and the tests drive it.
import RECORDED from "./mnq_run.json";
import { createChat, grounded, clean } from "./chat.js";

const STAGES = ["kickoff", "data", "features", "signal", "plan", "odds", "ticket", "risk", "dispatch", "done"];
const STATE = { working: "Working", collab: "Collaborating", thinking: "Thinking", idle: "Idle" };
const cap = (k) => String(k || "").charAt(0).toUpperCase() + String(k || "").slice(1);
const IDLE_AFTER = 150; // sim seconds without a new event before an unfinished live run is let go

export function createDesk(ctx, S, hooks) {
  const { agents, wf, bus } = ctx, D = S.D, desk = S.desk;
  const chat = createChat(S); chat.stats.ready = chat.ready;
  const recorded = (RECORDED && Array.isArray(RECORDED.runs) ? RECORDED.runs : []).filter((r) => r && r.events && r.events.length);
  Object.assign(desk, { recorded, source: null, label: "", view: null, stage: -1, lastLive: null, nextRec: 0, seen: 0, count: 0 });
  let runFacts = [], queue = [], hold = 0, quiet = 0, runId = null, rows = [], lastSeq = 0, polling = false, later = [];

  /* ───────── agents talking to each other ───────── */
  /** one line, said aloud (bubble), posted to the channel as "→ Name · text" and kept in the inspector log */
  function speak(a, text, dur, to, ai) {
    if (!a || !text) return;
    if (to) to.bubble.until = Math.min(to.bubble.until, agents.time); // taking turns: the one being answered stops talking
    agents.say(a, text, dur, false);
    S.postMsg(a.k, (to ? "→ " + to.name + " · " : "") + text, { ai });
    agents.logEvent(a, (to ? "→ " + to.name + ": " : "") + (ai ? "(Claude) " : "") + text, "collab");
  }
  const sleep = (sec) => new Promise((res) => later.push({ t: sec, fn: res }));
  const pc = (x) => (x == null ? "" : (100 * x).toFixed(1) + "%");
  /** the figures a line may use: the step's own text plus the card's numbers (everything an agent says must come from these) */
  function viewFacts(v) {
    v = v || {}; const o = v.order || {}, od = v.odds || {}, sg = v.signal || {}, e = (v.setup && v.setup.evidence) || {}, p = [];
    if (sg.status) p.push(`signal ${sg.status}: ${sg.why}`);
    if (o.status) p.push(`ticket ${o.status}: ${o.contracts} contracts, entry ${o.entry}, stop ${o.stop}, target ${o.target}, risk per contract $${o.risk_per_contract_usd}, total risk $${o.total_risk_usd}${(o.blocks || []).length ? ", blocks: " + o.blocks.join("; ") : ""}`);
    if (od.replays) p.push(`odds from ${od.replays} replays: target first ${pc(od.target_first)}, stop first ${pc(od.stop_first)}, average ${od.avg_R}R`);
    if (e.test_pf) p.push(`backtest out of sample: PF ${e.test_pf} over ${e.test_n} trades, ${e.test_win_pct}% wins; in sample PF ${e.train_pf}`);
    return p.join(". ");
  }
  const factsNow = () => runFacts.join(" ") + " " + viewFacts(desk.view);
  /** a short exchange: `a` says `line` to `b`, an arc links them, then `b` answers `reply` */
  function talk(from, to, line, reply, o = {}) {
    const a = agents.byKey[from], b = agents.byKey[to]; if (!a || !b || a.locked || b.locked) return false;
    const gap = o.gap || 4.5;
    hooks.triggerWorkflowEvent({ type: "handoff", from: a.k, to: b.k, seconds: gap + (o.tail || 4) });
    if (line) speak(a, line, gap + 1, b);
    if (reply) later.push({ t: gap, fn: () => speak(b, reply, o.tail ? o.tail + 1 : 6, a) });
    return true;
  }

  /* ───────── what the MNQ card shows ───────── */
  function card() {
    const v = desk.view; if (!v && !desk.source) return null;
    return Object.assign({ instrument: "MNQ", paper: true }, v || {}, { desk: { source: desk.source, label: desk.label, playing: desk.playing, stage: desk.stage, canReplay: canReplay() } });
  }
  const canReplay = () => (S.mode === "live" ? !!(desk.lastLive && desk.lastLive.events.length) : recorded.length > 0);
  const refresh = () => { bus.emit("mnq", card() || (S.mode === "demo" && recorded.length ? { desk: { idle: true, canReplay: true } } : null)); bus.emit("desk", desk); };

  function beginRun(ev, meta) {
    runId = ev.run; rows = []; runFacts = []; desk.view = {}; desk.stage = -1;
    desk.label = (meta && meta.label) || ("live run " + String(ev.run || "").replace(/T.*/, "")); desk.playing = true;
    if (wf.running) wf.cancel();
    const setup = ev.view && ev.view.setup; D.project = "MNQ desk — " + (setup ? setup.label : desk.label); D.prog = 0.03; D.tasks = [];
  }

  /** play ONE event: the named agent does the named thing */
  function apply(ev, meta) {
    if (ev.run !== runId) beginRun(ev, meta);
    desk.count++;
    const a = agents.byKey[ev.agent]; if (!a) return;
    desk.owned.add(ev.agent); if (ev.to) desk.owned.add(ev.to);
    hooks.updateAgentState(ev.agent, { state: STATE[ev.state] || "Working", task: ev.task || undefined, targetBuilding: ev.where || undefined });
    const dur = ev.dur || 8, to = ev.to && agents.byKey[ev.to];
    // the real result stays on screen for the whole step (no generic chatter in between); a hand-off is a real exchange:
    // the next agent answers with a line built from the same numbers
    speak(a, ev.message, Math.max(6, dur - 1), to || null);
    runFacts.push(ev.message, ev.reply || "");
    if (ev.view) desk.view = Object.assign({}, desk.view, ev.view); // the facts below include this step's own numbers
    if (to) {
      hooks.triggerWorkflowEvent({ type: "handoff", from: ev.agent, to: ev.to, seconds: Math.max(5, Math.min(dur, 10)) });
      if (ev.reply) { // the receiving agent answers: in its own words when Claude is connected (checked), else the scripted line
        const p = { done: false, val: null };
        if (chat.ready()) chat.answer(a, to, ev.message, factsNow(), ev.reply).then((v) => { p.done = true; p.val = v; });
        const at = Math.min(6, Math.max(3.5, dur * 0.45)), rd = Math.max(4, dur * 0.4);
        const deliver = (tries) => {
          if (!chat.ready() && !p.done) return speak(to, ev.reply, rd, a); // no brain: the scripted reply
          if (!p.done && tries < 4) return later.push({ t: 1, fn: () => deliver(tries + 1) });
          const r = p.done ? p.val : { text: ev.reply, ai: false }; speak(to, r.text, rd, a, r.ai);
        };
        later.push({ t: at, fn: () => deliver(0) });
      }
    }
    if (ev.launch) hooks.triggerWorkflowEvent({ type: "sleigh", seconds: 24 });
    if (ev.view) desk.view = Object.assign({}, desk.view, ev.view);
    const i = STAGES.indexOf(ev.stage); desk.stage = i;
    // the project card + timeline show the real steps as they happen
    rows.forEach((r) => (r.s = "done"));
    if (ev.stage !== "done") rows.push({ t: cap(ev.agent) + " · " + (ev.task || ev.stage), s: "go" });
    D.tasks = rows.slice(-8); D.prog = ev.stage === "done" ? 1 : Math.max(D.prog, 0.06 + 0.88 * ((i < 0 ? 0 : i) / (STAGES.length - 1)));
    if (ev.release) ev.release.forEach((k) => {
      const r = agents.byKey[k]; if (!r) return;
      hooks.updateAgentState(k, { state: "Idle", task: r.def && r.def.sub ? r.def.sub : "standing by" });
    });
    S.changed(); refresh();
  }

  function finish() {
    desk.playing = false; desk.owned.clear(); rows.forEach((r) => (r.s = "done")); D.tasks = rows.slice(-8);
    desk.stage = STAGES.length - 1; S.changed(); refresh();
  }

  /* ───────── open conversation (Claude, when connected) ───────── */
  let chatting = false, convoCount = 0;
  const MAX_CONVOS = 8; // per page load: it is the viewer's / the server's Claude quota
  /** `a` and `b` chat for a few turns about `topic`; each line is written by the model and checked against `facts` */
  async function converse(aKey, bKey, topic, facts, turns = 4) {
    const a = agents.byKey[aKey], b = agents.byKey[bKey]; if (!a || !b || chatting || !chat.ready()) return 0;
    chatting = true; const hist = []; let from = a, to = b, said = 0;
    try {
      for (let i = 0; i < turns; i++) {
        if (desk.playing || wf.running || from.locked || to.locked || !chat.ready()) break;
        const t = await chat.line(from, to, topic, facts, hist); if (!t) break;
        hooks.triggerWorkflowEvent({ type: "handoff", from: from.k, to: to.k, seconds: 9 });
        const read = Math.max(4, Math.min(9, 2.5 + t.length / 22)); speak(from, t, read, to, true);
        hist.push({ name: from.name, text: t }); said++; [from, to] = [to, from];
        await sleep(read + 0.5);
      }
    } finally { chatting = false; }
    return said;
  }
  const PAIRS = [["quinn", "max"], ["iris", "mia"], ["jarvis", "rudy"], ["sam", "max"], ["iris", "jarvis"], ["mia", "quinn"], ["sam", "iris"]];
  function ambient() {
    if (desk.noAmbient || chatting || desk.playing || wf.running || S.busy || convoCount >= MAX_CONVOS || !chat.ready()) return;
    const pair = PAIRS[Math.floor(Math.random() * PAIRS.length)]; if (pair.some((k) => !agents.byKey[k] || agents.byKey[k].locked)) return;
    const vf = factsNow().trim(), has = vf.length > 20;
    convoCount++;
    converse(pair[0], pair[1], has ? "the latest MNQ desk run and what to do about it" : "how the paper-trading farm is doing tonight",
      has ? vf : S.statusLine(), 4 + Math.floor(Math.random() * 2));
  }

  /* ───────── the clock ───────── */
  function update(dt) {
    if (later.length) { later.forEach((x) => (x.t -= dt)); const due = later.filter((x) => x.t <= 0); if (due.length) { later = later.filter((x) => x.t > 0); due.forEach((x) => x.fn()); } }
    if (!desk.playing) return;
    if (hold > 0) { hold -= dt; return; }
    if (queue.length) {
      const [ev, meta] = queue.shift(); quiet = 0; apply(ev, meta); hold = Math.max(2, ev.dur || 8);
      return;
    }
    if (desk.stage === STAGES.length - 1) { finish(); return; }
    if ((quiet += dt) > IDLE_AFTER) finish(); // a live run that never reached "done"
  }

  /* ───────── entry points ───────── */
  function play(events, meta) {
    queue = events.map((e) => [e, meta || {}]); later = []; hold = 0; quiet = 0; runId = null; desk.source = (meta && meta.source) || "recorded";
    desk.playing = queue.length > 0; desk.owned.clear(); if (queue.length) { agents.list.forEach((a) => (a.hold = agents.time + 180)); }
    refresh(); return desk.playing;
  }
  function replay() {
    if (desk.playing) return false;
    if (S.mode === "live") { if (!desk.lastLive) return false; return play(desk.lastLive.events, { source: "live", label: "replay of the latest desk run" }); }
    if (!recorded.length) return false;
    const r = recorded[desk.nextRec++ % recorded.length];
    return play(r.events, { source: "recorded", label: r.label || "recorded run" });
  }

  /* ───────── live: follow Jarvis' event log ───────── */
  async function poll() {
    if (polling) return; polling = true;
    try {
      const r = await fetch("/api/mnq/events?after=" + lastSeq, { cache: "no-store" }); if (!r.ok) throw 0;
      const j = await r.json(); const first = lastSeq === 0 && !desk.seen; desk.seen++;
      const evs = j.events || [];
      if (evs.length) {
        const fresh = Date.now() - Date.parse(evs[evs.length - 1].ts) < 180000;
        if (desk.lastLive && desk.lastLive.run === j.run && !first) desk.lastLive.events = desk.lastLive.events.concat(evs); else desk.lastLive = { run: j.run, events: evs.slice() };
        if (!first || fresh) { // a run happening right now: act it out as it arrives (an old log is kept for Replay only)
          if (!desk.playing) { runId = null; desk.source = "live"; desk.playing = true; desk.owned.clear(); queue = []; hold = 0; quiet = 0; }
          evs.forEach((e) => queue.push([e, { source: "live", label: "live run " + (j.run || "") }]));
        } else { desk.view = evs.reduce((m, e) => Object.assign(m, e.view || {}), {}); desk.source = null; }
      }
      lastSeq = Math.max(lastSeq, j.last || 0); refresh();
    } catch (e) { /* Jarvis has no desk log yet */ } finally { polling = false; }
  }
  function start() {
    desk.canReplay = canReplay; desk.replay = replay; desk.play = play;
    setInterval(ambient, 28000); // open chats between the agents, only when a Claude brain is connected
    setTimeout(ambient, 12000);
    if (S.mode === "live") { poll(); setInterval(poll, 2500); }
    else {
      refresh();
      const q = new URLSearchParams(location.search); // ?desk=0 keeps the demo quiet
      if (recorded.length && q.get("desk") !== "0" && !window.__TOWN_MANUAL) setTimeout(() => { if (!wf.running && !desk.playing) replay(); }, 3500);
    }
  }
  desk.chat = chat; desk.grounded = grounded; desk.clean = clean; desk.talk = talk; desk.converse = converse; desk.update = update; desk.start = start; desk.replay = replay; desk.play = play; desk.canReplay = canReplay; desk.card = card;
  return desk;
}
