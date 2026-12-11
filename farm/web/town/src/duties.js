// Standing duties that actually RUN.
//
// `jarvis.py duties` (jarvis/core/duties.py) executes each agent's chores for real - the live NQ quote, the 1-minute bar
// checks, candidate A on the latest session, backtests of A's variants, the random-direction control, the MFFU 25K
// account pricing, the stop/floor checks, the rule and setup test suites, the crypto / prop paper books, the dispatch
// ticket, git pre-flight - and logs a "start" and a "done" event for each job. This module plays that log:
//
//   start  -> the agent walks to the job's building and works (Thinking at the board for "think" jobs), task "▶ <job>"
//   done   -> the agent says the REAL result (speech bubble + team feed + inspector log); task "✓ <job> — <result>"
//             a failed job says so ("✗ couldn't finish: ...")
//
//   live mode  — polls Jarvis /api/duties; while the runner is alive the label-only rotation is switched off.
//   demo mode  — the published artifact has no Jarvis: it replays the latest real result of every job, embedded at
//                build time from src/duty_run.json (embed_duties.py), marked "recorded <date>".
//
// The MNQ desk run and the Santa's Pipeline still take precedence: an agent they own only logs its duty result.
// Runs on the simulation clock (update(dt)), so 1x / 2x / 5x and the headless tests drive it.
import RECORDED from "./duty_run.json";

const ORDER = ["sam", "max", "quinn", "iris", "jarvis", "mia", "rudy"];
const short = (s, n = 90) => { s = String(s || ""); return s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s; };
const day = (ts) => { const d = new Date(ts); return isNaN(d) ? "" : d.toLocaleDateString(undefined, { month: "short", day: "numeric" }); };

export function createDuties(ctx, S, hooks) {
  const { agents, wf, bus } = ctx, desk = S.desk;
  const recorded = (RECORDED && Array.isArray(RECORDED.events) ? RECORDED.events : []).filter((e) => e && e.agent && e.message);
  const st = { source: null, alive: false, lastSeq: 0, started: 0, finished: 0, failed: 0, running: {}, results: {}, polling: false, nextAt: 4, turn: 0, recIdx: {} };
  let later = [];

  const owned = (a) => !a || a.locked || wf.running || desk.playing || (desk.owned && desk.owned.has(a.k));

  /** a job begins: walk to its building and work on it */
  function start(ev) {
    const a = agents.byKey[ev.agent]; if (!a) return;
    st.started++; st.running[a.k] = ev; (st.lastWhere = st.lastWhere || {})[a.k] = ev.where;
    if (owned(a)) { agents.logEvent(a, `(busy with the desk) duty started: ${ev.task}`, "info"); return; }
    hooks.updateAgentState(a.k, { state: ev.kind === "think" ? "Thinking" : "Working", task: "▶ " + ev.task, targetBuilding: ev.where });
    a.isDuty = false; a.realJob = ev; a.hold = agents.time + 600;
    bus.emit("duty", { agent: a, phase: "start", ev });
  }

  /** a job finished: the agent reports what it actually computed */
  function done(ev, tag) {
    const a = agents.byKey[ev.agent]; if (!a) return;
    st.finished++; if (!ev.ok) st.failed++; delete st.running[a.k];
    const mark = ev.ok ? "✓" : "✗", text = (ev.ok ? "" : "couldn't finish — ") + String(ev.message || "").replace(/^couldn't finish: /, "") + (tag ? " " + tag : "");
    st.results[a.k] = { task: ev.task, message: text, ok: ev.ok, ts: ev.ts };
    S.postMsg(a.k, `${mark} ${ev.task}: ${text}`);
    agents.logEvent(a, `${mark} ${ev.task} (${((ev.ms || 0) / 1000).toFixed(1)} s): ${text}`, ev.ok ? "state" : "warn");
    if (!owned(a)) {
      a.task = `${mark} ${ev.task} — ${short(text, 70)}`; a.realJob = null; a.isDuty = false;
      agents.say(a, short(text, 120), Math.max(7, Math.min(13, 3 + text.length / 22)), false);
      bus.emit("state", { agent: a, state: a.state });
    }
    bus.emit("duty", { agent: a, phase: "done", ev });
    S.changed();
  }

  /* ───────── live: follow Jarvis' duty log ───────── */
  async function poll() {
    if (st.polling) return; st.polling = true;
    try {
      const r = await fetch("/api/duties?after=" + st.lastSeq, { cache: "no-store" }); if (!r.ok) throw 0;
      const j = await r.json(), evs = j.events || [], first = st.lastSeq === 0;
      st.alive = !!j.alive; st.source = st.alive ? "live" : (st.source === "live" ? "stale" : st.source);
      if (first) {
        // history: each agent's newest finished result becomes its task line; only jobs still running are acted out
        const lastDone = {}, open = {};
        evs.forEach((e) => { if (e.phase === "done") { lastDone[e.agent] = e; delete open[e.agent]; } else if (e.phase === "start") open[e.agent] = e; });
        Object.values(lastDone).forEach((e) => { const a = agents.byKey[e.agent]; if (!a) return; st.results[a.k] = { task: e.task, message: e.message, ok: e.ok, ts: e.ts }; if (!owned(a) && st.alive) { a.task = `${e.ok ? "✓" : "✗"} ${e.task} — ${short(e.message, 70)}`; a.isDuty = false; } });
        if (st.alive) Object.values(open).forEach(start);
      } else evs.forEach((e) => (e.phase === "start" ? start(e) : e.phase === "done" ? done(e) : null));
      st.lastSeq = Math.max(st.lastSeq, j.last || 0); bus.emit("dutyrunner", st);
    } catch (e) { st.alive = false; } finally { st.polling = false; }
  }

  /* ───────── demo: replay the recorded real results ───────── */
  function nextRecorded() {
    for (let i = 0; i < ORDER.length; i++) {
      const k = ORDER[(st.turn + i) % ORDER.length], a = agents.byKey[k]; if (!a || owned(a) || st.running[k]) continue;
      const mine = recorded.filter((e) => e.agent === k); if (!mine.length) continue;
      st.turn = (st.turn + i + 1) % ORDER.length;
      const ev = mine[(st.recIdx[k] = ((st.recIdx[k] ?? -1) + 1) % mine.length)];
      start(ev);
      const work = Math.max(7, Math.min(16, (ev.ms || 0) / 1000 + 6)); // walk + work: the real job time, at least long enough to see
      later.push({ t: work, fn: () => done(ev, `(recorded ${day(ev.ts)})`) });
      return true;
    }
    return false;
  }

  /* ───────── the clock ───────── */
  function update(dt) {
    if (later.length) { later.forEach((x) => (x.t -= dt)); const due = later.filter((x) => x.t <= 0); if (due.length) { later = later.filter((x) => x.t > 0); due.forEach((x) => x.fn()); } }
    if (st.source !== "recorded") return;
    if ((st.nextAt -= dt) <= 0) { nextRecorded(); st.nextAt = 7 + Math.random() * 3; }
  }

  function active() { return st.source === "recorded" || (st.source === "live" && st.alive); }
  function startUp() {
    // while real jobs are flowing, an agent never falls back to a label-only chore: it keeps its last real result
    const prev = agents.dutyHold.bind(agents);
    agents.dutyHold = (a) => prev(a) || active();
    agents.realOnly = () => active();
    agents.afterIdle = (a) => { const r = active() && st.results[a.k]; return r ? { task: `${r.ok ? "✓" : "✗"} ${r.task} — ${short(r.message, 70)}`, where: (st.lastWhere || {})[a.k] } : null; };
    if (S.mode === "live") { st.source = "live"; poll(); setInterval(poll, 2500); }
    else if (recorded.length && !window.__TOWN_MANUAL) st.source = "recorded";
    bus.emit("dutyrunner", st);
  }
  const api = { state: st, update, start: startUp, poll, play: start, finish: done, nextRecorded, active, recorded,
    useRecorded() { st.source = "recorded"; st.nextAt = 0; bus.emit("dutyrunner", st); } };
  return api;
}
