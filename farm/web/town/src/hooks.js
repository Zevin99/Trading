// Live-data hooks: the two functions your backend (or the browser console) calls to drive the town.
//
//   window.updateAgentState("max", { state: "Working", task: "Compiling gift #1042", message: "On it!", targetBuilding: "foundry" })
//       state           "Working" | "Collaborating" | "Thinking" | "Waiting" | "Idle"   (case-insensitive; synonyms accepted)
//       task            text shown in the Inspector / agent list
//       message         one-line speech bubble (also posted to the communication feed)
//       targetBuilding  hq | archive | foundry | studio | cafe | tower | deck | square | pond | firepit | board  (or the building's name)
//
//   window.triggerWorkflowEvent({ type: "run", task: "Ship the Q4 report" })        // the full Santa's Pipeline
//   window.triggerWorkflowEvent({ type: "step", step: "qa" })                       // dispatch | research | build | qa | ship
//   window.triggerWorkflowEvent({ type: "handoff", from: "sam", to: "max", message: "Context packet ready" })
//   window.triggerWorkflowEvent({ type: "sleigh" })  /  { type: "firework" }  /  { type: "complete" }  /  { type: "cancel" }
//   window.triggerWorkflowEvent({ type: "log", agent: "iris", message: "floor buffer healthy" })
import * as THREE from "three";
import { normState } from "./agents.js";
import { STEPS } from "./workflow.js";

const LOC = [[/^(hq|north|pole|headquarters)/, "hq"], [/^(archive|library|lore)/, "archive"], [/^(foundry|toy|code)/, "foundry"], [/^(studio|design|wrap)/, "studio"],
  [/^(cafe|café|cocoa|coffee)/, "cafe"], [/^(deck|sleigh)/, "deck"], [/^(tower|dispatch)/, "tower"], [/^(square|town|plaza|tree)/, "square"], [/^(pond|ice|skat)/, "pond"],
  [/^(fire|warm|hearth)/, "firepit"], [/^(board|white|holo)/, "board"]];
export const normLoc = (s) => { s = String(s || "").toLowerCase().trim(); if (!s) return null; for (const [re, id] of LOC) if (re.test(s)) return id; return null; };

export function installHooks(ctx, S) {
  const { agents, wf, bus, town, fx } = ctx;
  const A = (id) => agents.byKey[String(id || "").toLowerCase()] || null;

  function updateAgentState(agentId, patch = {}) {
    const a = A(agentId); if (!a) { console.warn("[town] unknown agent", agentId); return false; }
    let st = patch.state != null ? normState(patch.state) : null; const loc = normLoc(patch.targetBuilding);
    if (st === "idle" && a.locked) st = "working"; // no idle in this town; an unlocked agent turns it into its next duty (agents.setState)
    a.hold = agents.time + 180; // an external feed pauses the demo behaviour for this agent
    if (a.locked) { // the pipeline owns it right now: update the labels only
      if (patch.task != null) a.task = patch.task; if (st) a.state = st; if (patch.message) agents.say(a, patch.message, 6, true);
      agents.logEvent(a, `(queued — pipeline running) ${st || ""} ${patch.task || ""}`.trim(), "info"); bus.emit("state", { agent: a, state: a.state }); return true;
    }
    if (loc === "deck") { agents.setState(a, st || a.state, { task: patch.task, message: patch.message, noMove: true }); a.isDuty = false; a.until = agents.time + 90; agents.go(a, town.byId["tower.deck"]); return true; }
    agents.setState(a, st || a.state, { task: patch.task, message: patch.message, targetBuilding: loc || undefined });
    return true;
  }

  function triggerWorkflowEvent(p = {}) {
    const type = String(p.type || p.event || "run").toLowerCase();
    switch (type) {
      case "run": case "start": case "pipeline": case "workflow": return wf.run(p);
      case "step": { const id = String(p.step || "").toLowerCase(); const s = STEPS.find((x) => x.id === id || x.title.toLowerCase().includes(id)); return s ? wf.run(p, s.id) : false; }
      case "cancel": case "stop": case "reset": wf.cancel(); return true;
      case "handoff": case "message": case "link": {
        const a = A(p.from), b = A(p.to); if (!a || !b || a.locked || b.locked) return false;
        agents.link(a, b, true); if (p.message) agents.say(a, p.message, 5, true); agents.logEvent(a, `→ ${b.name}${p.message ? ": " + p.message : ""}`, "collab");
        agents.logEvent(b, `← ${a.name}${p.message ? ": " + p.message : ""}`, "collab"); setTimeout(() => agents.link(a, b, false), (p.seconds || 6) * 1000); return true; }
      case "sleigh": case "launch": { town.sleigh.launch(p.seconds || 26); fx.bursts.firework(new THREE.Vector3(0, 36, 30), 240, undefined, 11); return true; }
      case "firework": case "fireworks": { const o = p.pos || [0, 36, 2]; fx.bursts.firework(new THREE.Vector3(o[0], o[1], o[2]), p.count || 300, undefined, 12); return true; }
      case "complete": case "done": { fx.bursts.firework(new THREE.Vector3(0, 34, 2), 400, undefined, 13); agents.list.forEach((a) => { if (!a.locked && a.mode === "at") { const sit = a.spot && (a.spot.kind === "sit" || a.spot.kind === "desk"); a.av.setPose("cheer", { sit: !!sit, seatH: (a.spot && a.spot.seatH) || 0.52 }); } }); return true; }
      case "log": { const a = A(p.agent || p.id); if (!a) return false; agents.logEvent(a, p.message || "", p.level || "info"); if (p.bubble) agents.say(a, p.message, 5, true); return true; }
      case "agent": case "state": return updateAgentState(p.id || p.agent, p);
      default: console.warn("[town] unknown workflow event", p); return false;
    }
  }

  window.updateAgentState = updateAgentState; window.triggerWorkflowEvent = triggerWorkflowEvent;

  /* ─────────────────────────────────────────────────────────────────────────────────────
     LIVE BACKEND STUB — wire the town to your own server. Messages are JSON:
       { "type": "agent", "id": "max", "state": "Working", "task": "…", "message": "…", "targetBuilding": "foundry" }
       { "type": "workflow", "event": "run", "task": "…" }          (an array of either is fine)

     WebSocket:
       // const ws = new WebSocket("wss://your-host/agent-town");
       // ws.onmessage = (ev) => dispatch(JSON.parse(ev.data));
       // ws.onclose = () => setTimeout(connect, 2000);          // reconnect
     Server-Sent Events:
       // const es = new EventSource("https://your-host/agent-town/stream");
       // es.onmessage = (ev) => dispatch(JSON.parse(ev.data));
     …or just open the page with  ?ws=wss://your-host/agent-town   /   ?sse=https://your-host/stream
     ───────────────────────────────────────────────────────────────────────────────────── */
  function dispatch(m) {
    if (Array.isArray(m)) return m.forEach(dispatch);
    if (!m || typeof m !== "object") return;
    if (m.type === "workflow") return triggerWorkflowEvent({ ...m, type: m.event || m.kind || "run" });
    if (m.type === "agent" || m.id || m.agent) return updateAgentState(m.id || m.agent, m);
    return triggerWorkflowEvent(m);
  }
  const q = new URLSearchParams(location.search);
  const ws = q.get("ws"), sse = q.get("sse");
  if (ws && /^wss?:\/\//.test(ws)) { const connect = () => { const s = new WebSocket(ws); s.onmessage = (ev) => { try { dispatch(JSON.parse(ev.data)); } catch (e) {} }; s.onclose = () => setTimeout(connect, 2500); S.conn = "websocket · " + ws; agents.autoDrift = false; }; connect(); }
  if (sse && /^https?:\/\//.test(sse)) { const es = new EventSource(sse); es.onmessage = (ev) => { try { dispatch(JSON.parse(ev.data)); } catch (e) {} }; S.conn = "sse · " + sse; agents.autoDrift = false; }
  return { updateAgentState, triggerWorkflowEvent, dispatch };
}
