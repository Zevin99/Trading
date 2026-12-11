// Agent controller: festive avatars, the 4-state machine (Working / Collaborating / Thinking / Idle),
// route building (interior waypoints → door → A* on the snow grid → destination), local collision
// avoidance, footprints, status rings, candy-cane collaboration arcs, DOM nameplates + speech bubbles.
import * as THREE from "three";
import { AGENTS, SUBS, DUTIES, WORK_BUILDINGS, BUILDINGS, POND } from "./config.js";
import { Avatar } from "./avatar.js";
import { Nav } from "./nav.js";
import { EnergyArc } from "./fx.js";
import { inBuilding, onPath } from "./layout.js";
import { FLOOR_Y } from "./bcore.js";
import { clamp, damp, angleDamp, rnd, pick, TAU } from "./util.js";

export const STATES = ["working", "collab", "thinking", "idle"];
export const STATE_LABEL = { working: "Working", collab: "Collaborating", thinking: "Thinking", idle: "Idle" };
export const STATE_COL = { working: "#34d399", collab: "#fbbf24", thinking: "#7aa2ff", idle: "#cfe3ff" };
export function normState(s) {
  s = String(s || "").toLowerCase();
  if (/collab|pair|sync|meet/.test(s)) return "collab";
  if (/think|wait|plan|block|review|pend/.test(s)) return "thinking";
  if (/idle|rest|break|off|sleep|done/.test(s)) return "idle";
  if (/work|busy|run|active|exec|build|code/.test(s)) return "working";
  return null;
}
const GROUND = 0.12, WALK = 1.75;
const v3 = (x, y, z) => new THREE.Vector3(x, y, z);
const clock = () => new Date().toTimeString().slice(0, 8);

export class Agents {
  constructor(ctx, bus) {
    this.ctx = ctx; this.bus = bus; this.town = ctx.town; this.time = 0;
    this.nav = new Nav({ obstacles: ctx.world.obstacles, extraCircles: ctx.town.circles, extraRects: ctx.town.beltRects });
    this.list = []; this.byKey = {}; this.links = []; this.autoDrift = true;
    this.arcs = [ctx.fx.arc, new EnergyArc(ctx.scene), new EnergyArc(ctx.scene), new EnergyArc(ctx.scene), new EnergyArc(ctx.scene)];
    this.labels = document.getElementById("labels");
    this._v = v3(0, 0, 0);
    AGENTS.forEach((def) => this._make(def));
    // start everyone at the place that matches their configured status, instantly
    this.list.forEach((a) => this.setState(a, "idle", { instant: true, quiet: true })); // everyone starts on a standing duty
  }

  /* ───────────────────────── construction ───────────────────────── */
  _make(def) {
    const { scene } = this.ctx, av = new Avatar(def); scene.add(av.root);
    const ringMat = new THREE.MeshBasicMaterial({ color: STATE_COL.idle, transparent: true, opacity: 0.7, depthWrite: false, blending: THREE.AdditiveBlending, fog: false });
    const ring = new THREE.Mesh(new THREE.RingGeometry(0.46, 0.6, 36).rotateX(-Math.PI / 2), ringMat); ring.renderOrder = 3; scene.add(ring);
    const pulseMat = ringMat.clone(), pulse = new THREE.Mesh(new THREE.RingGeometry(0.58, 0.64, 36).rotateX(-Math.PI / 2), pulseMat); pulse.renderOrder = 3; scene.add(pulse);
    const el = document.createElement("div"); el.className = "tag";
    el.innerHTML = `<div class="bub"></div><div class="np" style="--c:${def.css}"><i></i><b>${def.name}</b><span>${def.role}</span></div>`;
    this.labels.appendChild(el);
    const a = {
      k: def.k, def, name: def.name, role: def.role, duty: def.duty, css: def.css, av, root: av.root, pos: av.root.position,
      yaw: 0, speed: 0, state: "idle", task: def.sub, message: "", log: [], spot: null, dest: null, mode: "at", legs: [], resolve: null,
      locked: false, insideId: null, inside: null, activity: null, until: 0, nextChat: rnd(6, 18), nextDrift: rnd(40, 90), lastAct: "", partner: null,
      ring, pulse, ringMat, pulseMat, el, elBub: el.querySelector(".bub"), elNp: el.querySelector(".np"), _bubKey: "", _stCls: "",
      bubble: { text: "", until: 0 }, stride: 0, stuck: 0, ghost: 0, ringT: 0, paceDir: 1, paceWait: 0, lifting: false, queued: null, hold: 0,
      isDuty: false, dutyAt: 0, dutyIdx: -1, dutyText: "", real: "",
    };
    a.root.position.set(0, GROUND, 0);
    el.querySelector(".np").addEventListener("click", (e) => { e.stopPropagation(); this.bus.emit("select", a.k); });
    this.list.push(a); this.byKey[def.k] = a; return a;
  }

  /* ───────────────────────── logging / bubbles ───────────────────────── */
  logEvent(a, text, level = "info") {
    const e = { t: clock(), text, level }; a.log.push(e); if (a.log.length > 120) a.log.shift();
    this.bus.emit("log", { agent: a, entry: e });
  }
  /** speech bubble over the agent's head; feed=true also posts it to the Agent communication feed */
  say(a, text, dur = 5.5, feed = false) { a.bubble.text = text; a.bubble.until = this.time + dur; if (feed) this.bus.emit("say", { agent: a, text }); }

  /* ───────────────────────── spots ───────────────────────── */
  free(s, a) { return s.kind === "stroll" || s.kind === "skate" || !s.occupant || s.occupant === a; }
  spotsIn(loc, tag, a) { return (this.town.locs[loc] || []).filter((s) => (!tag || s.tags.includes(tag)) && this.free(s, a)); }
  spot(id) { return this.town.byId[id]; }
  tagFor(st) { return st === "idle" ? "idle" : st; }

  chooseSpot(a, st, loc) {
    const L = this.town.locs;
    if (st === "working") {
      const home = loc || a.def.home;
      const own = (L[home] || []).find((s) => s.kind === "desk" && s.desk === a.def.desk && home === a.def.home && this.free(s, a));
      if (own) return own;
      const desks = (L[home] || []).filter((s) => s.kind === "desk" && this.free(s, a));
      if (desks.length) return pick(desks);
      const w = this.spotsIn(home, "working", a); if (w.length) return pick(w);
    } else if (st === "thinking") {
      let c = loc ? this.spotsIn(loc, "thinking", a) : this.spotsIn("board", null, a); // the strategy board; no fire-pit breaks
      c = c.filter((s) => s !== a.spot); if (c.length) return pick(c);
    } else if (st === "idle") {
      if (loc) { const c = this.spotsIn(loc, "idle", a); if (c.length) return pick(c); }
      return this.nextIdleSpot(a);
    } else if (st === "collab") {
      const c = this.spotsIn(loc || "hq", "collab", a); if (c.length) return pick(c);
    }
    let any = (L[loc || a.def.home] || []).filter((s) => this.free(s, a) && s.id !== "tower.deck");
    if (!any.length) any = (L[a.def.home] || []).filter((s) => s.kind === "desk" && this.free(s, a)); // never leave someone with no place to work
    return any.length ? pick(any) : null;
  }

  nextIdleSpot(a) {
    const acts = [["stroll", 3], ["cocoa", 4.2], ["skate", 2.6], ["tree", 1.4], ["bench", 1.4]].filter(([k]) => k !== a.lastAct);
    let r = Math.random() * acts.reduce((s, x) => s + x[1], 0), kind = acts[0][0];
    for (const [k, w] of acts) { if ((r -= w) <= 0) { kind = k; break; } }
    const L = this.town.locs, S = (re) => Object.values(this.town.byId).filter((s) => re.test(s.id) && this.free(s, a));
    let c = [];
    if (kind === "stroll") c = S(/^square\.stroll$/); else if (kind === "skate") c = S(/^pond\.skate$/);
    else if (kind === "cocoa") c = S(/^cafe\.(counter|in|patio)/); else if (kind === "tree") c = S(/^square\.tree/); else c = S(/^square\.bench/);
    if (!c.length) c = S(/^square\.stroll$/);
    a.lastAct = kind; a.actKind = kind;
    return c.length ? pick(c) : null;
  }

  /* ───────────────────────── state machine ───────────────────────── */
  /** the public way to change what an agent is doing. opts: {task, message, targetBuilding, spot, instant, quiet, noMove, partner} */
  setState(a, st, o = {}) {
    st = normState(st) || a.state;
    const real = st === "idle" ? this.afterIdle(a) : null; // real jobs are running: show the agent's last REAL result, not a label
    if (real) { st = "working"; o = Object.assign({}, o, { task: real.task, targetBuilding: o.targetBuilding || real.where, spot: undefined }); }
    if (st === "idle") { // there is no idle in this town: it is the next standing duty (a label of a chore of the role)
      const d = this.nextDuty(a), keep = WORK_BUILDINGS.includes(o.targetBuilding) && !o.spot;
      st = d.kind === "think" ? "thinking" : "working"; a.dutyText = d.text;
      o = Object.assign({}, o, { task: this.shown(a, d.text), targetBuilding: keep ? o.targetBuilding : (d.kind === "think" ? undefined : d.loc), spot: undefined, duty: true });
    }
    a.isDuty = !!o.duty; a.dutyAt = this.time + rnd(30, 50);
    const prev = a.state;
    a.state = st; if (o.task != null) a.task = o.task;
    if (o.message) this.say(a, o.message, 6, true);
    if (!o.quiet && (st !== prev || o.task != null || o.message)) this.logEvent(a, `${STATE_LABEL[st]}${o.task ? " — " + o.task : ""}${o.message ? ` · “${o.message}”` : ""}`, st === "collab" ? "collab" : "state");
    this.bus.emit("state", { agent: a, state: st });
    if (a.locked || o.noMove) return Promise.resolve(true);
    if (st === "collab" && !o.spot && !o.targetBuilding) return this.collab(a, o.partner && this.byKey[o.partner], o);
    const spot = o.spot || this.chooseSpot(a, st, o.targetBuilding || null);
    const pinned = !!(o.spot || o.targetBuilding); // an explicit destination is held longer than a random wander
    a.until = this.time + (st === "idle" ? (pinned ? rnd(75, 105) : rnd(22, 38)) : st === "thinking" ? (pinned ? rnd(80, 110) : rnd(40, 70)) : 1e9);
    if (!spot) return Promise.resolve(false);
    if (spot === a.spot && a.mode !== "travel") { a.until = this.time + rnd(20, 34); return Promise.resolve(true); }
    return o.instant ? (this.teleport(a, spot), Promise.resolve(true)) : this.go(a, spot);
  }

  /** two agents pair up at opposite seats of the holographic table (the arc fires once both sit) */
  collab(a, b, o = {}) {
    if (!b) { const c = this.list.filter((x) => x !== a && !x.locked && x.state !== "collab"); b = pick(c.filter((x) => x.state !== "idle") .concat(c)); }
    if (!b) return Promise.resolve(false);
    const seats = this.town.locs.hq.filter((s) => /\.meet\d$/.test(s.id)), pairs = [[0, 3], [1, 4], [2, 5]];
    const ok = pairs.filter(([i, j]) => this.free(seats[i], a) && this.free(seats[j], b)); const [i, j] = ok.length ? pick(ok) : pairs[0];
    a.partner = b; b.partner = a;
    b.isDuty = false; if (b.state !== "collab") { b.state = "collab"; b.task = `Syncing with ${a.name}`; this.logEvent(b, `Collaborating — pairing with ${a.name}`, "collab"); this.bus.emit("state", { agent: b, state: "collab" }); }
    a.until = b.until = this.time + 1e9;
    if (a.lastCollabMsg !== b.k) { a.lastCollabMsg = b.k; this.say(a, `Syncing with ${b.name}`, 5, true); this.say(b, `On it, ${a.name}!`, 5, true); }
    this.go(b, seats[j]); return this.go(a, seats[i]);
  }

  /** the next standing duty for a role: a real chore, never the one it just did */
  nextDuty(a) {
    const L = DUTIES[a.k] || [["working through the queue", a.def.home, "work"]];
    let i = a.dutyIdx; if (L.length > 1) { while (i === a.dutyIdx) i = Math.floor(Math.random() * L.length); } else i = 0;
    a.dutyIdx = i; const [text, loc, kind] = L[i]; return { text, loc, kind };
  }
  /** what the roster shows: the duty, plus the REAL status line from the farm when there is one */
  shown(a, text) { return a.real ? `${text} · ${a.real}` : text; }
  refreshTask(a) { if (a.isDuty && a.dutyText) { a.task = this.shown(a, a.dutyText); this.bus.emit("state", { agent: a, state: a.state }); } }
  /** predicate set by the data layer: true while a real run / workflow owns this agent */
  dutyHold() { return false; }
  /** set by duties.js: true while real jobs are flowing (the canned status lines stay quiet) */
  realOnly() { return false; }
  /** set by duties.js: {task, where} of the agent's last real job result, or null */
  afterIdle() { return null; }

  /** the next autonomous action once an agent has been sitting in a spot for long enough */
  idleAction(a) {
    if (a.locked) return;
    if (a.state === "collab" && a.collabEnd && this.time > a.collabEnd && !this.dutyHold(a)) { a.collabEnd = 0; a.partner = null; this.setState(a, "idle", { quiet: true }); return; } // a sync ends: back to a duty
    if (a.isDuty && this.time > a.dutyAt && !this.dutyHold(a)) { this.setState(a, "idle", { quiet: true }); return; }  // next duty, no gap
    if (a.state === "thinking" && this.time > a.until) { const s = this.chooseSpot(a, "thinking"); a.until = this.time + rnd(40, 70); if (s) this.go(a, s); }
  }

  /* ───────────────────────── routes ───────────────────────── */
  teleport(a, spot) {
    this.release(a); a.legs = []; a.resolve && a.resolve(false); a.resolve = null;
    spot.occupant = a; a.dest = null; this.arrive(a, spot, true);
    a.pos.set(spot.pos.x, spot.pos.y, spot.pos.z); a.yaw = spot.yaw;
    if (spot.ring) this.ringStart(a, spot);
    a.av.root.rotation.y = a.yaw;
  }
  release(a) { if (a.spot && a.spot.occupant === a) a.spot.occupant = null; if (a.dest && a.dest.occupant === a) a.dest.occupant = null; }

  go(a, spot) {
    if (a.lifting) return new Promise((res) => { if (a.queued) a.queued.resolve(false); a.queued = { spot, resolve: res }; });
    const T = this.town;
    this.release(a); if (a.resolve) { a.resolve(false); a.resolve = null; }
    const from = a.mode === "at" || a.mode === "ring" ? a.spot : null;
    a.spot = null; spot.occupant = a; a.dest = spot; a.partnerSeat = null;
    a.legs = this.legsFor(a, from, spot); a.mode = "travel";
    return new Promise((res) => { a.resolve = res; });
  }

  legsFor(a, from, to) {
    const T = this.town, legs = [], P = (p, y) => ({ x: p.x, z: p.z, y: y != null ? y : p.y != null ? p.y : GROUND });
    let pts = [], cur = { x: a.pos.x, z: a.pos.z };
    const flush = () => { if (pts.length) { legs.push({ type: "walk", pts, i: 0 }); pts = []; } };
    const B = (id) => T.B[id], rev = (r) => r.slice().reverse();
    // 1) leave where we are
    if (from && from.id === "tower.deck") { pts.push(P(T.B.tower.deckLand, T.B.tower.deckLand.y)); flush(); legs.push({ type: "lift", dir: "down" }); cur = { x: T.B.tower.lift.bottom.x, z: T.B.tower.lift.bottom.z }; }
    else if (a.insideId) {
      const b = B(a.insideId), doorIn = b.wp(0, FLOOR_Y, b.d / 2 - 1.3), doorExt = b.wp(0, FLOOR_Y, b.d / 2 + 0.35);
      if (to.building === a.insideId) { // inside → inside, never leaves the building
        if (from && from.route) rev(from.route.slice(2)).forEach((p) => pts.push(P(p)));
        pts.push(P(doorIn)); to.route.slice(2).forEach((p) => pts.push(P(p))); pts.push(P(to.pos)); flush(); return legs;
      }
      if (from && from.route) rev(from.route.slice(2)).forEach((p) => pts.push(P(p)));
      pts.push(P(doorIn), P(doorExt), P(b.apron, GROUND)); cur = { x: b.apron.x, z: b.apron.z };
    }
    // 2) cross the snow (A*)
    let end;
    if (to.id === "tower.deck") end = { x: T.B.tower.lift.bottom.x, z: T.B.tower.lift.bottom.z };
    else if (to.building) end = { x: to.apron.x, z: to.apron.z };
    else end = { x: to.pos.x, z: to.pos.z };
    if (Math.hypot(end.x - cur.x, end.z - cur.z) > 0.35) {
      const path = this.nav.path(cur.x, cur.z, end.x, end.z) || [[end.x, end.z]];
      path.forEach(([x, z], i) => { if (i === 0 && Math.hypot(x - cur.x, z - cur.z) < 0.4 && pts.length) return; pts.push({ x, z, y: GROUND }); });
    }
    // 3) go in
    if (to.id === "tower.deck") {
      pts.push(P(T.B.tower.lift.bottom, 0.14)); flush(); legs.push({ type: "lift", dir: "up" });
      pts.push(P(T.B.tower.deckLand, T.B.tower.deckLand.y), P(to.pos, to.pos.y));
    } else if (to.building) { to.route.forEach((p) => pts.push(P(p))); pts.push(P(to.pos)); }
    else pts.push(P(to.pos));
    flush(); return legs;
  }

  arrive(a, spot, instant = false) {
    a.spot = spot; a.dest = null; a.mode = "at"; spot.occupant = a;
    const sit = spot.kind === "sit" || spot.kind === "desk";
    a.av.setPose(spot.kind === "pace" ? "stand" : spot.pose, { sit, seatH: spot.seatH || 0.52 });
    if (spot.ring || spot.kind === "pace") this.ringStart(a, spot);
    if (!instant && a.resolve) { const r = a.resolve; a.resolve = null; r(true); }
    if (instant) { a.mode = spot.ring || spot.kind === "pace" ? "ring" : "at"; }
  }
  ringStart(a, spot) {
    a.mode = "ring"; a.paceWait = 0;
    if (spot.kind === "pace") { a.paceDir = 1; a.paceWait = 1.2; }
    else { const r = spot.ring; a.ringT = Math.atan2(a.pos.z - r.cz, a.pos.x - r.cx); a.ringDir = Math.random() < 0.5 ? 1 : -1; }
  }

  /* ───────────────────────── per-frame ───────────────────────── */
  update(dt, t) {
    this.time += dt;
    for (const a of this.list) {
      if (a.mode === "travel") this.stepTravel(a, dt); else if (a.mode === "ring") this.stepRing(a, dt); else this.stepAt(a, dt);
      this.finish(a, dt, t);
    }
    this.updateArcs(dt);
    if (this.autoDrift) for (const a of this.list) if (!a.locked && this.time > a.nextDrift && this.time > a.hold && !this.dutyHold(a)) this.drift(a);
  }

  /** demo behaviour: every so often an agent picks a new state so the town stays alive without a backend */
  drift(a) {
    a.nextDrift = this.time + rnd(38, 85);
    // never a break: the next duty, or a sync with a teammate (which ends the same way, on the next duty)
    if (a.state !== "collab" && Math.random() < 0.15) { this.setState(a, "collab"); const e = this.time + rnd(26, 42); a.collabEnd = e; if (a.partner) a.partner.collabEnd = e; } else this.setState(a, "idle");
  }

  stepAt(a, dt) {
    const s = a.spot; a.speed = damp(a.speed, 0, 8, dt);
    if (s) {
      const sh = s.kind === "desk" ? 0.4 : 0, tx = s.pos.x + Math.sin(s.yaw) * sh, tz = s.pos.z + Math.cos(s.yaw) * sh;
      a.pos.x = damp(a.pos.x, tx, 5, dt); a.pos.z = damp(a.pos.z, tz, 5, dt); a.pos.y = damp(a.pos.y, s.pos.y, 8, dt);
      a.yaw = angleDamp(a.yaw, s.yaw, 7, dt);
    }
    a.av.setMotion(0, dt);
    if (!a.locked) this.idleAction(a);
  }

  stepRing(a, dt) {
    const s = a.spot; if (!s) { a.mode = "at"; return; }
    let cx, cz, vmax;
    if (s.kind === "pace") {
      const A = s.meta.a, Bp = s.meta.b, tgt = a.paceDir > 0 ? Bp : A; a.av.setPose("think", {});
      if (a.paceWait > 0) { a.paceWait -= dt; a.speed = damp(a.speed, 0, 8, dt); a.av.setMotion(0, dt); a.yaw = angleDamp(a.yaw, Math.atan2(tgt.x - a.pos.x, tgt.z - a.pos.z), 4, dt); return; }
      cx = tgt.x; cz = tgt.z; vmax = 1.15;
      if (Math.hypot(cx - a.pos.x, cz - a.pos.z) < 0.15) { a.paceDir *= -1; a.paceWait = rnd(1.4, 3.2); }
    } else {
      const r = s.ring, skate = s.kind === "skate"; vmax = skate ? 2.9 : 1.25;
      const radius = skate ? (r.rx + r.rz) / 2 : r.r, w = (skate ? 2.35 : 1.15) / radius;
      a.ringT += a.ringDir * w * dt;
      cx = r.cx + Math.cos(a.ringT) * (skate ? r.rx : r.r); cz = r.cz + Math.sin(a.ringT) * (skate ? r.rz : r.r);
      a.av.setPose(skate ? (Math.hypot(a.pos.x - cx, a.pos.z - cz) < 2.2 && Math.abs(Math.hypot((a.pos.x - r.cx) / r.rx, (a.pos.z - r.cz) / r.rz) - 1) < 0.5 ? "skate" : "stand") : "stand", {});
      if (skate) vmax = 4.2;
    }
    const dx = cx - a.pos.x, dz = cz - a.pos.z, d = Math.hypot(dx, dz) || 1e-6, step = Math.min(d, vmax * dt);
    a.pos.x += (dx / d) * step; a.pos.z += (dz / d) * step; a.pos.y = damp(a.pos.y, s.kind === "skate" ? 0.1 : GROUND, 8, dt);
    a.speed = step / Math.max(dt, 1e-4); if (d > 0.05) a.yaw = angleDamp(a.yaw, Math.atan2(dx, dz), 8, dt);
    a.av.setMotion(a.av.pose === "skate" ? 0 : a.speed, dt);
    if (!a.locked) this.idleAction(a);
  }

  stepTravel(a, dt) {
    const leg = a.legs[0];
    if (!leg) { if (a.dest) this.arrive(a, a.dest); else { a.mode = "at"; if (a.resolve) { const r = a.resolve; a.resolve = null; r(true); } } return; }
    if (leg.type === "lift") return this.stepLift(a, leg, dt);
    const wp = leg.pts[leg.i], last = leg.i === leg.pts.length - 1;
    let dx = wp.x - a.pos.x, dz = wp.z - a.pos.z, d = Math.hypot(dx, dz);
    if (d < (last ? 0.07 : 0.24)) { leg.i++; if (leg.i >= leg.pts.length) a.legs.shift(); return; }
    let dirx = dx / d, dirz = dz / d, slow = 1;
    // local avoidance (outdoors only; interiors are roomy and the routes are authored)
    if (!a.insideId && a.ghost <= 0) {
      let sx = 0, sz = 0;
      for (const o of this.list) {
        if (o === a || Math.abs(o.pos.y - a.pos.y) > 1.6) continue;
        const ox = a.pos.x - o.pos.x, oz = a.pos.z - o.pos.z, dd = Math.hypot(ox, oz);
        if (dd > 1.2 || dd < 1e-3) continue;
        const w = (1.2 - dd) / 1.2; sx += (ox / dd) * w; sz += (oz / dd) * w;
        const ahead = -(ox * dirx + oz * dirz) / dd;
        if (ahead > 0.55) { slow = Math.min(slow, 0.45 + (dd - 0.55)); sx += dirz * w * 0.9; sz += -dirx * w * 0.9; } // step to the right
      }
      if (sx || sz) {
        let nx = dirx + sx * 1.35, nz = dirz + sz * 1.35; const nl = Math.hypot(nx, nz) || 1; nx /= nl; nz /= nl;
        const tx = a.pos.x + nx * 0.35, tz = a.pos.z + nz * 0.35;
        if (!this.nav.isBlocked(tx, tz) || this.nav.isBlocked(a.pos.x, a.pos.z)) { dirx = nx; dirz = nz; }
      }
    }
    const want = (a.av.carrying ? 2.05 : leg.speed || WALK) * (last ? clamp(d / 0.9, 0.45, 1) : 1) * slow;
    a.speed = damp(a.speed, want, 7, dt);
    const step = Math.min(a.speed * dt, d * 1.01), px = a.pos.x, pz = a.pos.z;
    a.pos.x += dirx * step; a.pos.z += dirz * step; a.pos.y = damp(a.pos.y, wp.y, 9, dt);
    a.yaw = angleDamp(a.yaw, Math.atan2(dirx, dirz), 10, dt);
    a.av.setPose("stand", {}); a.av.setMotion(a.speed, dt);
    // stuck detection → briefly ignore avoidance so two agents can never deadlock
    a.ghost -= dt; if (step < a.speed * dt * 0.35 && a.speed > 0.5) a.stuck += dt; else a.stuck = Math.max(0, a.stuck - dt);
    if (a.stuck > 1.2) { a.ghost = 1.4; a.stuck = 0; }
    // footprints on untouched snow
    a.stride += Math.hypot(a.pos.x - px, a.pos.z - pz);
    if (a.stride > 0.62) { a.stride = 0; if (!a.insideId && a.pos.y < 0.6 && !onPath(a.pos.x, a.pos.z, -0.1)) { a._side = -(a._side || 1); this.ctx.fx.steps.stamp(a.pos.x, a.pos.z, a.yaw, a._side); } }
  }

  stepLift(a, leg, dt) {
    const b = this.town.B.tower, L = b.lift, up = leg.dir === "up", from = up ? L.yBottom : L.yTop, to = up ? L.yTop : L.yBottom;
    a.lifting = true; a.speed = damp(a.speed, 0, 8, dt); a.av.setMotion(0, dt); a.av.setPose("stand", {});
    if (!leg.on) { // call the cage first, then step in
      const y = L.y + clamp(from - L.y, -L.speed * dt, L.speed * dt); b.setLiftY(y);
      const cx = L.bottom.x, cz = L.bottom.z; a.pos.x = damp(a.pos.x, cx, 6, dt); a.pos.z = damp(a.pos.z, cz, 6, dt);
      if (Math.abs(y - from) < 0.01 && Math.hypot(a.pos.x - cx, a.pos.z - cz) < 0.08) leg.on = true;
      return;
    }
    const y = L.y + clamp(to - L.y, -L.speed * dt, L.speed * dt); b.setLiftY(y);
    a.pos.set(L.bottom.x, y + 0.02, L.bottom.z);
    if (Math.abs(y - to) < 0.01) { a.legs.shift(); a.lifting = false; if (a.queued) { const q = a.queued; a.queued = null; this.go(a, q.spot).then(q.resolve); } }
  }

  finish(a, dt, t) {
    // inside which building (ground floor only)?
    let ins = null; if (a.pos.y < 2.5) for (const k in BUILDINGS) if (inBuilding(BUILDINGS[k], a.pos.x, a.pos.z, -0.25)) { ins = k; break; }
    a.insideId = ins; a.inside = ins;
    a.root.rotation.y = a.yaw; a.av.update(dt, t + a.av.t0);
    // status ring follows the feet
    const col = a.state === "collab" ? (Math.sin(t * 5) > 0 ? "#ff4d6d" : "#ffd166") : STATE_COL[a.state];
    a.ringMat.color.set(col); a.pulseMat.color.set(col);
    const k = (t * (a.state === "working" ? 0.9 : 0.6) + a.av.t0) % 1, yy = a.pos.y + 0.045;
    a.ring.position.set(a.pos.x, yy, a.pos.z); a.pulse.position.set(a.pos.x, yy, a.pos.z);
    const strength = a.state === "idle" ? 0.35 : 0.85;
    a.ringMat.opacity = strength * (0.75 + 0.25 * Math.sin(t * 3 + a.av.t0));
    a.pulse.scale.setScalar(1 + k * 1.1); a.pulseMat.opacity = a.state === "idle" ? 0 : (1 - k) * 0.5;
    // chatter while working
    if (!a.locked && this.time > a.nextChat && a.state === "working" && a.mode === "at") { a.nextChat = this.time + rnd(26, 44); const l = SUBS[a.k]; if (l && a.bubble.until < this.time && !this.realOnly()) this.say(a, pick(l), 5); }
  }

  /* ───────────────────────── arcs between collaborators ───────────────────────── */
  link(a, b, on = true) {
    this.links = this.links.filter(([x, y]) => !((x === a && y === b) || (x === b && y === a)));
    if (on) this.links.push([a, b]);
  }
  chest(a, out) { return out.set(a.pos.x, a.pos.y + (a.av.sit ? a.av.pelvis.position.y + 0.55 : 1.35), a.pos.z); }
  updateArcs(dt) {
    const pairs = [...this.links];
    for (const a of this.list) {
      const b = a.partner; if (!b || b.partner !== a || a.k > b.k) continue;
      if (a.state === "collab" && b.state === "collab" && a.mode !== "travel" && b.mode !== "travel") pairs.push([a, b]); else if (a.state !== "collab" || b.state !== "collab") { a.partner = b.partner = null; }
    }
    this.arcs.forEach((arc, i) => {
      const p = pairs[i]; if (p) arc.set(this.chest(p[0], arc.a.clone()), this.chest(p[1], arc.b.clone()), true); else arc.set(arc.a, arc.b, false);
    });
  }
  /* ───────────────────────── overlays (nameplates + bubbles) ───────────────────────── */
  project(camera, W, H, dt = 0.016) {
    const v = this._v; this.arcs.forEach((arc) => arc.update(dt));
    for (const a of this.list) {
      const head = a.pos.y + a.av.pelvis.position.y + 1.62;
      v.set(a.pos.x, head, a.pos.z); const dist = camera.position.distanceTo(v); v.project(camera);
      const vis = v.z < 1 && Math.abs(v.x) < 1.15 && Math.abs(v.y) < 1.15 && dist < 230;
      // text + status classes only touch the DOM when something changed
      const st = a.state, bub = a.bubble, showSay = bub.until > this.time && bub.text, thinking = !showSay && a.state === "thinking";
      const key = showSay ? "s:" + bub.text : thinking ? "t" : "";
      if (key !== a._bubKey) {
        a._bubKey = key; a.elBub.className = "bub" + (key ? " on" : "") + (thinking ? " dots" : "");
        a.elBub.innerHTML = thinking ? "<u></u><u></u><u></u>" : showSay ? bub.text.replace(/[<>&]/g, "") : "";
      }
      const cls = "tag " + st + (vis ? "" : " off"); if (cls !== a._stCls) { a._stCls = cls; a.el.className = cls; }
      if (vis) {
        const s = clamp(46 / dist, 0.62, 1.08);
        a.el.style.transform = `translate3d(${((v.x * 0.5 + 0.5) * W).toFixed(1)}px,${((-v.y * 0.5 + 0.5) * H).toFixed(1)}px,0) translate(-50%,-100%) scale(${s.toFixed(3)})`;
        a.el.style.zIndex = String(1000 - Math.round(dist));
      }
    }
  }

  /** screen-space click picking */
  pickAt(px, py, camera, W, H) {
    let best = null, bd = 42; const v = this._v;
    for (const a of this.list) {
      v.set(a.pos.x, a.pos.y + a.av.pelvis.position.y + 0.9, a.pos.z).project(camera); if (v.z > 1) continue;
      const d = Math.hypot((v.x * 0.5 + 0.5) * W - px, (-v.y * 0.5 + 0.5) * H - py); if (d < bd) { bd = d; best = a; }
    }
    return best;
  }

  counts() { const c = { working: 0, collab: 0, thinking: 0, idle: 0 }; this.list.forEach((a) => c[a.state]++); return c; }
}
