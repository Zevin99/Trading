// Camera rig on top of OrbitControls: tweened presets, Follow Agent, Sleigh Ride drone flythrough.
// Modes: orbit (user is in charge) · tween (presets) · follow (agent) · sleigh (chase cam on the sleigh)
import * as THREE from "three";
import { CAMERA_PRESETS } from "./config.js";
import { clamp, damp, ease, angleDamp } from "./util.js";

const v3 = (x, y, z) => new THREE.Vector3(x, y, z);
// preset → building whose roof should ghost so you can see inside
const SEE_INSIDE = { hq: "hq", foundry: "foundry", archive: "archive", studio: "studio", cafe: "cafe", tower: "tower" };

export class CameraRig {
  constructor(camera, controls, ctx, agents, bus) {
    this.camera = camera; this.controls = controls; this.ctx = ctx; this.agents = agents; this.bus = bus;
    this.mode = "orbit"; this.tw = null; this.follow = null; this.preset = "overview"; this.auto = true; this.seeInside = true;
    this._p = v3(0, 0, 0); this._t = v3(0, 0, 0); this._off = v3(0, 0, 0); this.yaw = 0; this.landing = false;
    // user grabbing the camera cancels follow / director control
    controls.addEventListener("start", () => { if (this.mode === "tween") this.tw = null, (this.mode = "orbit"); });
  }
  setMode(m) { if (m !== this.mode) { this.mode = m; this.bus.emit("cam", { mode: m, preset: this.preset, follow: this.follow && this.follow.k }); } }

  /** tween to a named preset (or an explicit {pos,target}); dur in real seconds */
  flyTo(p, dur = 2.4, name = null) {
    const P = typeof p === "string" ? CAMERA_PRESETS[p] : p; if (!P) return;
    if (typeof p === "string") { this.preset = p; this.pinFor(p); }
    else if (name) this.preset = name;
    this.follow = null; this.sleighOn = false;
    this.tw = { t: 0, dur: Math.max(0.01, dur), p0: this.camera.position.clone(), t0: this.controls.target.clone(), p1: v3(...P.pos), t1: v3(...P.target) };
    this.controls.enabled = false; this.setMode("tween");
  }
  pinFor(name) { const id = SEE_INSIDE[name]; for (const b of this.ctx.town.list) b.pinned = this.seeInside && b.id === id; }

  /** instant jump (used by tests / first frame) */
  snap(name) { const P = CAMERA_PRESETS[name]; this.camera.position.set(...P.pos); this.controls.target.set(...P.target); this.controls.update(); this.preset = name; this.pinFor(name); this.tw = null; this.controls.enabled = true; this.setMode("orbit"); }

  followAgent(key) {
    const a = this.agents.byKey[key]; if (!a) return;
    this.sleighOn = false; this.tw = null;
    const dir = v3(Math.sin(a.yaw), 0, Math.cos(a.yaw));
    const target = v3(a.pos.x, a.pos.y + 1.1, a.pos.z), pos = target.clone().addScaledVector(dir, -7.5); pos.y += 3.6;
    this.flyTo({ pos: pos.toArray(), target: target.toArray() }, 1.4);
    this.follow = a; this.pendingFollow = true; this.preset = null; this.setMode("tween");
    const id = a.insideId; this.ctx.town.list.forEach((b) => (b.pinned = false));
  }
  stopFollow() { if (this.follow) { this.follow = null; if (this.mode === "follow") this.setMode("orbit"); } }

  sleighRide(on = true) {
    const sl = this.ctx.town.sleigh;
    if (!on) { this.sleighOn = false; this.controls.enabled = true; this.flyTo("overview", 2.2); return; }
    this.follow = null; this.tw = null; this.sleighOn = true; this.landing = false; this.controls.enabled = false;
    this.ctx.town.list.forEach((b) => (b.pinned = false));
    if (!sl.flying) sl.launch(34, () => { if (this.sleighOn) this.sleighRide(false); });
    this._p.copy(this.camera.position); this.setMode("sleigh");
  }

  update(dt, realDt, t) {
    const cam = this.camera, c = this.controls;
    if (this.tw) {
      const w = this.tw; w.t += realDt; const k = ease.inOut(clamp(w.t / w.dur, 0, 1));
      cam.position.lerpVectors(w.p0, w.p1, k); c.target.lerpVectors(w.t0, w.t1, k);
      if (w.t >= w.dur) { this.tw = null; c.enabled = true; this.setMode(this.pendingFollow ? "follow" : "orbit"); this.pendingFollow = false; }
    } else if (this.mode === "follow" && this.follow) {
      const a = this.follow, tg = this._t.set(a.pos.x, a.pos.y + 1.1, a.pos.z), d = this._p.copy(tg).sub(c.target);
      const k = 1 - Math.exp(-realDt * 5); d.multiplyScalar(k); c.target.add(d); cam.position.add(d);
    } else if (this.mode === "sleigh" && this.sleighOn) {
      const sl = this.ctx.town.sleigh, g = sl.group, fwd = this._off.set(0, 0, 1).applyQuaternion(g.quaternion); fwd.y *= 0.25; fwd.normalize();
      const swing = Math.sin(t * 0.35) * 0.9, cs = Math.cos(swing), sn = Math.sin(swing);
      const bx = -fwd.x * cs + fwd.z * sn, bz = -fwd.z * cs - fwd.x * sn;
      const want = this._t.set(g.position.x + bx * 11, g.position.y + 4.6 + Math.sin(t * 0.8) * 0.6, g.position.z + bz * 11);
      cam.position.lerp(want, 1 - Math.exp(-realDt * 2.4));
      const look = this._p.set(g.position.x + fwd.x * 6, g.position.y + 0.6, g.position.z + fwd.z * 6);
      c.target.lerp(look, 1 - Math.exp(-realDt * 4));
      if (!sl.flying) this.sleighRide(false);
    }
    c.update();
  }
  get label() { return this.mode === "follow" && this.follow ? `Following ${this.follow.name}` : this.mode === "sleigh" ? "Sleigh Ride" : this.preset ? CAMERA_PRESETS[this.preset].label : "Free orbit"; }
}
