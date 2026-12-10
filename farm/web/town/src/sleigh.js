// Santa's sleigh + two reindeer. Parked on the tower deck; flies a loop over the town on dispatch.
import * as THREE from "three";
import { M } from "./materials.js";
import { clamp, ease, damp } from "./util.js";

const v3 = (x, y, z) => new THREE.Vector3(x, y, z);

export class Sleigh {
  constructor(ctx, tower) {
    this.ctx = ctx; this.tower = tower;
    this.group = new THREE.Group(); ctx.scene.add(this.group);
    this.state = "parked"; this.u = 0; this.dur = 30; this.onDone = null; this.lastTrail = 0;
    const g = this.group;
    const add = (geo, mat, x, y, z, o = {}) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = true; if (o.rx) m.rotation.x = o.rx; if (o.rz) m.rotation.z = o.rz; (o.parent || g).add(m); return m; };
    const red = new THREE.MeshStandardMaterial({ color: 0xc8242f, roughness: 0.45, flatShading: true });
    // body: tapered box + curled front
    add(new THREE.BoxGeometry(1.5, 0.7, 2.7), red, 0, 0.75, 0);
    add(new THREE.BoxGeometry(1.7, 0.16, 2.9), M.gold, 0, 1.12, 0);
    add(new THREE.BoxGeometry(1.5, 0.9, 0.3), red, 0, 1.2, -1.3);                       // seat back
    const nose = add(new THREE.BoxGeometry(1.4, 0.5, 0.6), red, 0, 0.95, 1.45); nose.rotation.x = -0.35;
    [-0.78, 0.78].forEach((x) => { // runners
      const r = add(new THREE.TorusGeometry(0.9, 0.06, 6, 16, Math.PI * 0.85), M.gold, x, 0.32, 0.5, { rz: 0 }); r.rotation.y = Math.PI / 2; r.rotation.z = Math.PI * 0.08;
      add(new THREE.BoxGeometry(0.1, 0.5, 0.1), M.gold, x, 0.55, -0.6); add(new THREE.BoxGeometry(0.1, 0.5, 0.1), M.gold, x, 0.55, 0.8);
      add(new THREE.BoxGeometry(0.1, 0.1, 3.0), M.gold, x, 0.28, 0.1);
    });
    // sack of gifts (the cargo anchor: workflow parents the gift box here)
    this.cargo = new THREE.Group(); this.cargo.position.set(0, 1.4, -0.35); g.add(this.cargo);
    add(new THREE.IcosahedronGeometry(0.55, 0), new THREE.MeshStandardMaterial({ color: 0x8a5a2b, roughness: 0.9, flatShading: true }), 0.35, 1.4, -0.8);
    // santa-ish driver (just a hat + beard + body so it reads from a distance)
    add(new THREE.ConeGeometry(0.28, 0.5, 8), M.red, -0.3, 2.1, -0.3); add(new THREE.SphereGeometry(0.1, 6, 5), M.white, -0.3, 2.38, -0.3);
    add(new THREE.SphereGeometry(0.27, 10, 8), M.skin, -0.3, 1.85, -0.3); add(new THREE.SphereGeometry(0.25, 8, 6), M.white, -0.3, 1.7, -0.18);
    add(new THREE.CylinderGeometry(0.34, 0.4, 0.7, 8), M.red, -0.3, 1.35, -0.3);
    // reindeer
    this.deer = [];
    const brown = new THREE.MeshStandardMaterial({ color: 0x8a5a33, roughness: 0.85, flatShading: true });
    [-0.75, 0.75].forEach((x, i) => {
      const d = new THREE.Group(); d.position.set(x, 0.85, 4.4 + (i ? 0.0 : 0.0)); g.add(d);
      add(new THREE.BoxGeometry(0.62, 0.62, 1.4), brown, 0, 0, 0, { parent: d });
      add(new THREE.BoxGeometry(0.34, 0.7, 0.34), brown, 0, 0.45, 0.62, { parent: d, rx: -0.5 });
      add(new THREE.BoxGeometry(0.34, 0.34, 0.5), brown, 0, 0.82, 0.88, { parent: d });
      add(new THREE.SphereGeometry(0.075, 8, 6), new THREE.MeshStandardMaterial({ color: 0xff2a2a, emissive: 0xff1010, emissiveIntensity: i ? 0.4 : 2.5 }), 0, 0.82, 1.17, { parent: d });
      [-0.12, 0.12].forEach((ax) => { add(new THREE.CylinderGeometry(0.02, 0.03, 0.55, 4), M.woodDark, ax * 1.4, 1.2, 0.8, { parent: d, rz: ax * 6 }); add(new THREE.CylinderGeometry(0.015, 0.02, 0.3, 4), M.woodDark, ax * 2.4, 1.38, 0.8, { parent: d, rz: ax * 12 }); });
      const legs = [];
      [[-0.2, 0.55], [0.2, 0.55], [-0.2, -0.55], [0.2, -0.55]].forEach(([lx, lz]) => { const pv = new THREE.Group(); pv.position.set(lx, -0.28, lz); d.add(pv); add(new THREE.CylinderGeometry(0.06, 0.05, 0.75, 5), brown, 0, -0.35, 0, { parent: pv }); legs.push(pv); });
      add(new THREE.BoxGeometry(0.04, 0.04, 2.9), M.gold, x * 0.3, -0.05, -1.4 - 0.4, { parent: d });
      this.deer.push({ d, legs, ph: i * 0.6 });
    });
    this.noseGlow = [v3(-0.75, 1.65, 5.57), v3(0.75, 1.65, 5.57)];
    this.light = new THREE.PointLight(0xffd9a0, 1, 16, 2); this.light.position.set(0, 3, 0); g.add(this.light);
    ctx.lighting.addPoint(this.light, 70);

    // flight path starts and ends at the pad
    const p0 = tower.wp(0.25, 13.5, 0.4), fwd = tower.wp(0, 0, 1).sub(tower.wp(0, 0, 0)).normalize();
    this.pad = p0.clone(); this.padYaw = Math.atan2(fwd.x, fwd.z);
    const P = [[0, 13.6, 30], [0, 15.8, 21], [-7, 19, 9], [-15, 22, -6], [-22, 25, -22], [-4, 28, -37], [22, 26, -32], [38, 23, -12], [37, 20, 10], [26, 18, 25], [11, 15.8, 32], [0.2, 14.2, 30.8], [0.25, 13.6, 30.9]];
    this.curve = new THREE.CatmullRomCurve3(P.map((p) => v3(...p)), false, "catmullrom", 0.5);
    this.park();
  }
  park() {
    this.state = "parked"; this.group.position.copy(this.pad); this.group.rotation.set(0, this.padYaw, 0);
  }
  /** take off: fly the loop then land back on the tower deck */
  launch(dur = 26, onDone) {
    if (this.state === "flying") return; this.state = "flying"; this.u = 0; this.dur = dur; this.onDone = onDone || null; this.prevPos = this.group.position.clone();
  }
  get flying() { return this.state === "flying"; }
  /** world position + forward vector for the camera rig */
  pose() { return { pos: this.group.position, quat: this.group.quaternion }; }
  update(dt, t) {
    this.deer.forEach((q) => q.legs.forEach((l, i) => { l.rotation.x = this.state === "flying" ? Math.sin(t * 9 + q.ph + i * 1.6) * 0.7 : 0; }));
    if (this.state !== "flying") return;
    this.u = clamp(this.u + dt / this.dur, 0, 1);
    const k = ease.inOutSine(this.u), p = this.curve.getPoint(k), tg = this.curve.getTangent(k).normalize();
    this.group.position.copy(p);
    const yaw = Math.atan2(tg.x, tg.z), pitch = -Math.asin(clamp(tg.y, -1, 1));
    const ahead = this.curve.getTangent(Math.min(1, k + 0.02)), roll = clamp((Math.atan2(ahead.x, ahead.z) - yaw + (Math.abs(Math.atan2(ahead.x, ahead.z) - yaw) > Math.PI ? Math.sign(yaw) * Math.PI * 2 : 0)) * -9, -0.6, 0.6);
    this.group.rotation.set(pitch, yaw, roll, "YXZ");
    this.lastTrail -= dt; if (this.lastTrail <= 0) { this.lastTrail = 0.05; const tp = p.clone().add(tg.clone().multiplyScalar(-2.6)); this.ctx.fx.bursts.trail(tp, Math.random() < 0.5 ? "#ffd166" : "#ff8fb8", 3); }
    if (this.u >= 1) { this.park(); const cb = this.onDone; this.onDone = null; if (cb) cb(); }
  }
}
