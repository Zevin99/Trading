// Command Center HUD: stats / project / agent list / timeline / feed (from the Agent Office) +
// Agent Inspector (event log, manual state + location triggers) + Town Controls + camera dock.
import { AGENTS, BUILDINGS, CAMERA_PRESETS } from "./config.js";
import { STATE_LABEL, STATE_COL } from "./agents.js";
import { STEPS } from "./workflow.js";
import { esc } from "./data.js";

const $ = (id) => document.getElementById(id);
const BADGE = { working: "work", collab: "collab", thinking: "think", idle: "" };
const LOCS = [["home", "Home desk"], ["hq", "North Pole HQ"], ["archive", "Archive Library"], ["foundry", "Code Foundry"], ["studio", "Wrapping Studio"], ["cafe", "Cocoa Café"], ["tower", "Dispatch Tower"], ["deck", "Sleigh deck (lift)"], ["square", "Town Square"], ["firepit", "Fire pit"], ["board", "Holo whiteboard"], ["pond", "Frozen pond"]];
const DEFAULT_TASK = { working: "Manual: heads-down", collab: "Manual: pairing up", thinking: "Manual: thinking it over", idle: "Manual: taking a break" };

function place(a) {
  const s = a.mode === "travel" ? a.dest : a.spot; if (!s) return "—";
  const id = s.id || ""; let name = "Town";
  if (s.loc && BUILDINGS[s.loc]) name = BUILDINGS[s.loc].name; else if (s.loc === "square") name = "Town Square"; else if (s.loc === "pond") name = "Frozen Pond"; else if (id === "tower.deck") name = "Sleigh deck";
  if (id === "hq.board") name = "Holo whiteboard (HQ)"; else if (/fire/.test(id)) name = (s.loc === "hq" ? "HQ fireplace" : "Fire pit"); else if (/^pond\.skate/.test(id)) name = "Skating on the pond";
  return (a.mode === "travel" ? "→ " : "") + name;
}

export function initHUD(ctx, S, hooks) {
  const { agents, rig, wf, bus, lighting, fx, sim, town } = ctx;
  const D = S.D; let sel = agents.list[0], logN = 0;

  /* ───────── left: stats / project / agents / timeline ───────── */
  function renderStats() {
    const c = agents.counts(), active = c.working + c.collab + c.thinking;
    $("s-active").textContent = active + "/" + agents.list.length;
    const go = D.tasks.filter((t) => t.s === "go").length, done = D.tasks.filter((t) => t.s === "done").length;
    $("s-ongoing").textContent = go; $("s-done").textContent = done;
    const pct = Math.round(D.prog * 100); $("s-prog").textContent = pct + "%"; $("p-name").textContent = D.project; $("p-pct").textContent = pct + "%"; $("p-bar").style.width = pct + "%";
    $("cnt-active").textContent = active; $("cnt-sub").textContent = `${c.working} working · ${c.collab} collab · ${c.thinking} thinking · no one idle`;
    $("conntext").textContent = S.conn; $("brandsub").textContent = S.sub; $("conn").classList.toggle("halt", !!S.halted);
    $("demo-tag").style.display = S.mode === "demo" ? "" : "none";
  }
  function renderAgents() {
    const box = $("agents"); if (!box.children.length) {
      agents.list.forEach((a) => { const el = document.createElement("div"); el.className = "ag"; el.dataset.k = a.k;
        el.innerHTML = `<div class="av" style="background:${a.css}">${a.name[0]}</div><div style="min-width:0"><div><span class="nm">${esc(a.name)}</span> <span class="rl">· ${esc(a.role)}</span></div><div class="sub"></div></div><span class="badge"></span>`;
        el.onclick = () => select(a.k); box.appendChild(el); });
    }
    agents.list.forEach((a, i) => { const el = box.children[i]; el.classList.toggle("sel", a === sel); const b = el.querySelector(".badge"), sub = el.querySelector(".sub");
      const t = (a.state === "working" ? "● " : "") + STATE_LABEL[a.state]; if (b.textContent !== t) { b.textContent = t; b.className = "badge " + BADGE[a.state]; }
      const st = (a.task || "") + " · " + place(a); if (sub.textContent !== st) sub.textContent = st; });
  }
  function renderTimeline() {
    const box = $("timeline"); box.innerHTML = "";
    D.tasks.forEach((t) => { const r = document.createElement("div"); r.className = "row" + (t.s === "done" ? " done" : ""); r.innerHTML = `<span class="dot ${t.s === "done" ? "done" : t.s === "go" ? "go" : ""}"></span><span>${esc(t.t)}</span>`; box.appendChild(r); });
  }
  const AM = {}; AGENTS.forEach((a) => (AM[a.k] = a));
  function renderFeed() {
    const box = $("feed"); box.innerHTML = "";
    D.feed.slice(-16).reverse().forEach((m) => { const a = AM[m.k] || { name: m.k, css: "#9aa0bf" }, el = document.createElement("div"); el.className = "msg";
      el.innerHTML = `<div class="h"><span class="au" style="color:${a.css}">${esc(a.name)}</span><span class="tm">${esc(m.tm)}</span></div><div class="bx">${esc(m.t)}${m.ai ? ' <span class="aitag" title="Written by Claude; every figure in it was checked against the numbers the step computed">AI</span>' : ""}</div>`; box.appendChild(el); });
    $("inchan").textContent = agents.list.length + " in channel";
  }
  function renderSteps(e) {
    const box = $("steps"); if (!box.children.length) STEPS.forEach((s, i) => { const r = document.createElement("div"); r.className = "stp"; r.innerHTML = `<i>${i + 1}</i><div><b>${esc(s.title)}</b><span>${esc(s.place)}</span></div>`; box.appendChild(r); });
    const cur = e ? e.step : -1, run = e && e.running;
    [...box.children].forEach((r, i) => { r.className = "stp" + (e && e.done && e.ok ? " done" : i < cur ? " done" : i === cur && run ? " on" : ""); });
    $("runwf").disabled = !!run; $("runwf").textContent = run ? "Pipeline running…" : "Run Holiday Workflow"; $("stopwf").style.display = run ? "" : "none";
    $("capsub").textContent = run && cur >= 0 ? `Step ${cur + 1}/5 · ${STEPS[cur].title}` : e && e.done ? (e.ok ? "Delivered — merry Christmas!" : "Pipeline " + e.title.toLowerCase()) : "Click an agent to inspect · drag to orbit";
  }

  /* ───────── inspector ───────── */
  function select(k) { sel = agents.byKey[k] || sel; renderInspector(true); renderAgents(); }
  function renderInspector(full) {
    const a = sel; if (!a) return;
    if (full) { $("ichips").innerHTML = agents.list.map((x) => `<button class="chip ${x === a ? "on" : ""}" data-k="${x.k}" style="--c:${x.css}"><i></i>${esc(x.name)}</button>`).join(""); [...$("ichips").children].forEach((b) => (b.onclick = () => select(b.dataset.k)));
      $("ilog").innerHTML = ""; logN = 0; }
    $("i-av").style.background = a.css; $("i-av").textContent = a.name[0]; $("i-name").textContent = a.name; $("i-role").textContent = a.role + " · " + a.duty;
    const b = $("i-state"); b.textContent = STATE_LABEL[a.state]; b.className = "badge " + BADGE[a.state]; $("i-task").textContent = a.task || "—"; $("i-loc").textContent = place(a);
    [...$("i-states").children].forEach((x) => x.classList.toggle("on", x.dataset.state === a.state));
    const log = $("ilog"); const L = a.log; if (L.length < logN) { log.innerHTML = ""; logN = 0; }
    if (L.length > logN) { const stick = log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
      for (let i = logN; i < L.length; i++) { const e = L[i], d = document.createElement("div"); d.className = "ln " + e.level; d.innerHTML = `<time>${e.t}</time><span>${esc(e.text)}</span>`; log.appendChild(d); }
      logN = L.length; while (log.children.length > 90) log.removeChild(log.firstChild); if (stick) log.scrollTop = log.scrollHeight; }
  }
  bus.on("select", (k) => { select(k); document.body.classList.remove("hide-insp"); const c = $("c-insp"); if (c) c.classList.remove("closed"); });
  bus.on("log", ({ agent }) => { if (agent === sel) renderInspector(false); });
  /* ───────── right: MNQ day-trade card (live mode, read-only) ───────── */
  const px = (n) => (n == null ? "—" : Number(n).toLocaleString(undefined, { maximumFractionDigits: 2 }));
  const usd = (n) => (n == null ? "—" : "$" + Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 }));
  const pc = (p) => (p == null ? "—" : (100 * p).toFixed(1) + "%");
  function renderMnq(d) {
    const card = $("c-mnq"), o = (d && d.order) || null, dk = (d && d.desk) || null, sg = d && d.signal, su = d && d.setup;
    if (!d || (!o && !su && !sg && !(dk && dk.idle))) { card.style.display = "none"; return; }
    card.style.display = "";
    const st = d.halted ? "HALTED" : o ? o.status || "—" : sg ? sg.status.replace("_", " ") : "IDLE", ok = st === "READY", bad = st === "BLOCK" || st === "HALTED";
    const b = $("mnq-st"); b.textContent = st; b.style.background = ok ? "#16a34a" : bad ? "#b91c1c" : "#475569"; b.style.color = "#fff"; b.style.borderColor = "transparent";
    const ev = su && su.evidence;
    $("mnq-setup").textContent = su ? su.label + (ev ? ` · backtest out-of-sample PF ${ev.test_pf} on ${ev.test_n} trades` : "") : "";
    $("mnq-signal").textContent = sg ? sg.why : "";
    const oo = o || {};
    $("mnq-n").textContent = oo.contracts != null ? oo.contracts : "—"; $("mnq-n").style.color = oo.contracts ? "var(--green)" : oo.contracts === 0 ? "var(--red)" : "var(--dim)";
    $("mnq-by").textContent = oo.decided_by && oo.decided_by.length ? "limited by " + oo.decided_by.join(", ") : "";
    $("mnq-entry").textContent = px(oo.entry);
    $("mnq-stop").textContent = px(oo.stop) + (oo.risk_points != null ? ` (${oo.risk_points} pt)` : "");
    $("mnq-tgt").textContent = px(oo.target) + (oo.reward_points != null ? ` (${oo.reward_points} pt)` : "");
    $("mnq-risk").textContent = usd(oo.total_risk_usd) + (oo.total_reward_usd != null ? " → " + usd(oo.total_reward_usd) : "");
    const a = oo.account || {}; $("mnq-room").textContent = usd(a.floor_headroom);
    const od = d.odds, bar = $("mnq-bar"), line = $("mnq-odds"), warn = $("mnq-warn");
    if (!od) { bar.innerHTML = ""; line.textContent = "no replay yet"; warn.style.display = "none"; }
    else {
      bar.innerHTML = `<i style="width:${100 * (od.target_first || 0)}%;background:var(--green)"></i><i style="width:${100 * (od.stop_first || 0)}%;background:var(--red)"></i><i style="width:${100 * (od.neither || 0)}%;background:#64748b"></i>`;
      line.textContent = `target ${pc(od.target_first)} · stop ${pc(od.stop_first)} · avg ${od.avg_R != null ? od.avg_R.toFixed(2) + "R" : "—"}`;
      const mism = od.matches_order === false && !!o;
      warn.style.display = mism ? "" : "none"; if (mism) warn.textContent = "Odds are for a different plan — re-run them for this ticket.";
    }
    const bl = (oo.blocks || []).concat(d.halted ? ["kill switch is on — trading halted"] : []);
    $("mnq-blocks").textContent = bl.join(" · ");
    // where this is coming from: a recorded real run (demo), a run happening now, or the latest files
    const src = $("mnq-src"), rp = $("mnq-replay");
    const ai = S.chat && S.chat.ai ? ` · ${S.chat.ai} agent line${S.chat.ai > 1 ? "s" : ""} written by Claude, checked against these numbers` + (S.chat.fell ? ` (${S.chat.fell} failed the check and used the scripted line)` : "") : "";
    src.textContent = (!dk ? "" : dk.playing ? (dk.source === "recorded" ? "● replaying a recorded real run — " : "● the desk is working — ") + (dk.label || "")
      : dk.source === "recorded" ? "recorded real run — " + (dk.label || "") : dk.idle ? "recorded real runs are embedded in this page" : "") + ai;
    rp.style.display = dk && dk.canReplay ? "" : "none"; rp.disabled = !!(dk && dk.playing); rp.textContent = dk && dk.playing ? "desk is working…" : "▶ Replay desk run";
  }
  $("mnq-replay").onclick = () => { if (S.desk && S.desk.replay) S.desk.replay(); };
  bus.on("mnq", renderMnq);

  bus.on("state", () => { renderStats(); renderAgents(); renderInspector(false); });
  bus.on("data", () => { renderStats(); renderTimeline(); renderFeed(); });
  function renderJobs() {
    const d = S.duties, st = d && d.state, el = $("jobstext"); if (!st || !el) return;
    const n = st.finished, f = st.failed ? ` (${st.failed} failed)` : "";
    let t, on = true;
    if (st.source === "live" && st.alive) t = `real jobs: runner live · ${n} done${f}`;
    else if (st.source === "recorded") { const ts = (d.recorded[d.recorded.length - 1] || {}).ts; t = `real jobs: replaying ${d.recorded.length} recorded results${ts ? " from " + new Date(ts).toLocaleDateString(undefined, { month: "short", day: "numeric" }) : ""} · ${n} shown${f}`; }
    else if (S.mode === "demo") { $("jobsline").style.display = "none"; return; }
    else { t = "real jobs: runner offline — run  python jarvis/jarvis.py duties"; on = false; }
    el.textContent = t; $("jobsline").classList.toggle("off", !on);
  }
  bus.on("dutyrunner", renderJobs); bus.on("duty", renderJobs);
  bus.on("wf", (e) => { renderSteps(e); renderStats(); });

  // manual state triggers + location
  $("loc").innerHTML = LOCS.map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
  [...$("i-states").children].forEach((b) => (b.onclick = () => { hooks.updateAgentState(sel.k, { state: b.dataset.state, task: DEFAULT_TASK[b.dataset.state] }); }));
  $("loc-go").onclick = () => { const v = $("loc").value; hooks.updateAgentState(sel.k, { targetBuilding: v === "home" ? sel.def.home : v, task: sel.task }); };
  $("i-follow").onclick = () => rig.followAgent(sel.k);

  /* ───────── town controls ───────── */
  const mark = (sel_, attr, val) => document.querySelectorAll(sel_).forEach((b) => b.classList.toggle("on", b.dataset[attr] === String(val)));
  const api = {
    setLighting(m, dur = 1.8) { lighting.setMode(m, dur); mark("[data-light]", "light", m); },
    setSnow(p) { fx.snow.setPreset(p, 1); $("snowK").value = Math.round(fx.snow.targetIntensity * 100); mark("[data-snow]", "snow", p); },
    setSpeed(n) { sim.speed = n; mark("[data-speed]", "speed", n); },
    camera(n) { rig.auto = rig.auto; rig.flyTo(n, 2.2); },
    focusInstant(n) { if (CAMERA_PRESETS[n]) rig.snap(n); },
  };
  document.querySelectorAll("[data-light]").forEach((b) => (b.onclick = () => api.setLighting(b.dataset.light)));
  document.querySelectorAll("[data-snow]").forEach((b) => (b.onclick = () => api.setSnow(b.dataset.snow)));
  document.querySelectorAll("[data-speed]").forEach((b) => (b.onclick = () => api.setSpeed(+b.dataset.speed)));
  $("snowK").oninput = (e) => { fx.snow.setIntensity(e.target.value / 100); mark("[data-snow]", "snow", ""); };
  $("windK").oninput = (e) => fx.snow.setWind(e.target.value / 100);
  $("tgBloom").onchange = (e) => (ctx.fxState.bloom = e.target.checked);
  $("tgAuto").onchange = (e) => (rig.auto = e.target.checked);
  $("tgRoof").onchange = (e) => { rig.seeInside = e.target.checked; rig.pinFor(rig.preset); };
  $("tgDrift").onchange = (e) => (agents.autoDrift = e.target.checked);
  $("tgAI").onchange = (e) => { if (S.chat) S.chat.off = !e.target.checked; };
  $("tgSteps").onchange = (e) => { ctx.fx.steps.mesh.visible = e.target.checked; };

  /* ───────── camera dock ───────── */
  $("dock-presets").innerHTML = Object.entries(CAMERA_PRESETS).map(([k, p]) => `<button class="chip" data-cam="${k}">${esc(p.label)}</button>`).join("");
  document.querySelectorAll("[data-cam]").forEach((b) => (b.onclick = () => rig.flyTo(b.dataset.cam, 2.2)));
  $("cam-follow").onclick = () => { if (rig.mode === "follow") { rig.stopFollow(); rig.flyTo("overview", 1.8); } else rig.followAgent(sel.k); };
  $("cam-sleigh").onclick = () => rig.sleighRide(rig.mode !== "sleigh");
  const camUI = () => { document.querySelectorAll("[data-cam]").forEach((b) => b.classList.toggle("on", rig.mode !== "follow" && rig.mode !== "sleigh" && b.dataset.cam === rig.preset));
    $("cam-follow").classList.toggle("on", rig.mode === "follow"); $("cam-sleigh").classList.toggle("on", rig.mode === "sleigh"); $("cam-follow").textContent = rig.mode === "follow" ? "Following " + rig.follow.name : "Follow Agent";
    $("cap-cam").textContent = rig.label; };
  bus.on("cam", camUI); camUI();

  /* ───────── project / workflow buttons ───────── */
  $("hide").onclick = () => { document.body.classList.toggle("clean"); $("hide").textContent = document.body.classList.contains("clean") ? "Show panels" : "Hide panels"; };
  $("start").onclick = () => { if (S.giveTask($("task").value)) $("task").value = ""; };
  $("task").addEventListener("keydown", (e) => { if (e.key === "Enter") { if (S.giveTask($("task").value)) $("task").value = ""; } });
  $("runwf").onclick = () => S.runWorkflow({});
  $("stopwf").onclick = () => wf.cancel();
  document.querySelectorAll(".card > .ch").forEach((h) => (h.onclick = () => h.parentElement.classList.toggle("closed")));
  $("mob").onclick = () => document.body.classList.toggle("showright");

  // links back to the rest of the farm
  $("lfarm").href = "https://claude.ai/artifact/7t5kMbzGWhdeZjBhEifWzZ";

  // everything that changes with the simulation (positions, tasks) refreshes at 2 Hz
  setInterval(() => { renderAgents(); renderInspector(false); renderStats(); }, 500);
  renderTimeline(); renderFeed(); renderAgents(); renderInspector(true); renderSteps(null); renderStats(); api.setLighting(new URLSearchParams(location.search).get("mode") || "golden", 0); api.setSnow("flurries"); api.setSpeed(1);
  ctx.hud = api; return api;
}
