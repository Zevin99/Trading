// Festive low-poly avatar: Santa hat / elf cap / knit beanie + scarf, mittens, boots.
// Legs use simple hinge angles; arms are 2-bone IK driven by hand targets, so typing, sipping,
// carrying a gift or pointing are all just different hand positions that ease into each other.
import * as THREE from "three";
import { damp, clamp, smoothstep, lerp } from "./util.js";
import { M } from "./materials.js";

const v3 = (x, y, z) => new THREE.Vector3(x, y, z);
const L_THIGH = 0.34, L_SHIN = 0.4, L_UP = 0.29, L_FORE = 0.3, STAND_HIP = 0.8;
const DOWN = v3(0, -1, 0);

const fm = (color, o = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.78, flatShading: true, ...o });
const SH = { // shared materials
  skin: fm(0xf2c7a5), pants: fm(0x2b3050), boot: fm(0x3a2a22), white: fm(0xf4f7ff, { roughness: 0.95 }), black: fm(0x15161c, { roughness: 0.5 }),
  red: fm(0xd1303a), green: fm(0x2e8b57), gold: fm(0xe8b53a, { metalness: 0.6, roughness: 0.35 }), cheek: fm(0xf29a95), belt: fm(0x1d1d26, { roughness: 0.4 }),
  candy: M.candy,
};

export const POSE_NAMES = ["stand", "type", "meet", "sip", "warm", "think", "gaze", "browse", "wrap", "inspect", "watch", "load", "cheer", "wave", "point", "skate", "walk", "sleep"];

const DEF = { hipY: STAND_HIP, tl: 0, tr: 0, sl: 0, sr: 0, lean: 0, hx: 0, hy: 0, roll: 0, lx: 0.06, ly: -0.5, lz: 0.03, rx: 0.06, ry: -0.5, rz: 0.03, bob: 0, mug: 0, spread: 0.0 };
const KEYS = Object.keys(DEF);

export class Avatar {
  constructor(def) {
    this.def = def; this.t0 = Math.random() * 10;
    const col = def.col, coat = fm(col), coatDark = fm(new THREE.Color(col).multiplyScalar(0.8).getHex());
    const root = (this.root = new THREE.Group());
    const body = (this.body = new THREE.Group()); root.add(body);
    const pelvis = (this.pelvis = new THREE.Group()); pelvis.position.y = STAND_HIP; body.add(pelvis);
    const mesh = (geo, mat, parent, x = 0, y = 0, z = 0, cast = true) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = cast; m.receiveShadow = false; parent.add(m); return m; };

    mesh(new THREE.BoxGeometry(0.4, 0.17, 0.24), SH.pants, pelvis, 0, 0.0, 0);
    const torso = (this.torso = new THREE.Group()); torso.position.y = 0.06; pelvis.add(torso);
    mesh(new THREE.CylinderGeometry(0.2, 0.25, 0.52, 8), coat, torso, 0, 0.26, 0);
    mesh(new THREE.CylinderGeometry(0.265, 0.27, 0.07, 8), SH.white, torso, 0, 0.0, 0);        // coat trim
    mesh(new THREE.CylinderGeometry(0.235, 0.24, 0.06, 8), SH.belt, torso, 0, 0.14, 0);         // belt
    mesh(new THREE.BoxGeometry(0.09, 0.08, 0.04), SH.gold, torso, 0, 0.14, 0.24, false);       // buckle
    for (let i = 0; i < 3; i++) mesh(new THREE.SphereGeometry(0.022, 5, 4), SH.black, torso, 0, 0.26 + i * 0.1, 0.215 - i * 0.012, false);
    // scarf ring + tail
    const scarfMat = def.hat === "scarf" ? SH.candy : def.hat === "elf" ? SH.red : SH.white;
    const ring = mesh(new THREE.TorusGeometry(0.19, def.hat === "scarf" ? 0.075 : 0.06, 6, 10), scarfMat, torso, 0, 0.55, 0); ring.rotation.x = Math.PI / 2;
    const tail = mesh(new THREE.BoxGeometry(0.1, def.hat === "scarf" ? 0.34 : 0.24, 0.04), scarfMat, torso, 0.1, 0.4, 0.2); tail.rotation.z = 0.12;

    // head
    const head = (this.head = new THREE.Group()); head.position.y = 0.82; torso.add(head);
    const skull = mesh(new THREE.IcosahedronGeometry(0.235, 1), SH.skin, head, 0, 0, 0); skull.scale.set(1, 1.02, 0.98);
    [-1, 1].forEach((s) => { mesh(new THREE.SphereGeometry(0.03, 6, 5), SH.black, head, s * 0.085, 0.035, 0.205, false); mesh(new THREE.SphereGeometry(0.036, 6, 4), SH.cheek, head, s * 0.14, -0.05, 0.17, false); });
    mesh(new THREE.SphereGeometry(0.036, 6, 5), fm(0xe9847b), head, 0, -0.01, 0.24, false);
    if (def.hat === "santa") { // beard + moustache
      const beard = mesh(new THREE.IcosahedronGeometry(0.17, 0), SH.white, head, 0, -0.17, 0.12); beard.scale.set(1.15, 1.05, 0.7);
      const mus = mesh(new THREE.IcosahedronGeometry(0.07, 0), SH.white, head, 0, -0.06, 0.225); mus.scale.set(1.8, 0.7, 0.6);
    }
    // hats
    const hat = new THREE.Group(); hat.position.y = 0.16; head.add(hat);
    if (def.hat === "santa") {
      const cone = mesh(new THREE.ConeGeometry(0.255, 0.46, 8), SH.red, hat, 0, 0.23, -0.02); cone.rotation.x = -0.25;
      const band = mesh(new THREE.CylinderGeometry(0.265, 0.265, 0.1, 10), SH.white, hat, 0, 0.0, 0);
      mesh(new THREE.SphereGeometry(0.07, 7, 6), SH.white, hat, 0, 0.42, -0.13);
    } else if (def.hat === "elf") {
      const cone = mesh(new THREE.ConeGeometry(0.22, 0.6, 7), SH.green, hat, 0, 0.3, -0.05); cone.rotation.x = -0.2;
      mesh(new THREE.CylinderGeometry(0.235, 0.235, 0.08, 9), SH.red, hat, 0, 0.0, 0);
      mesh(new THREE.SphereGeometry(0.05, 6, 5), SH.gold, hat, 0, 0.58, -0.17);
      [-1, 1].forEach((s) => { const ear = mesh(new THREE.ConeGeometry(0.06, 0.2, 4), SH.skin, head, s * 0.25, 0.04, 0, false); ear.rotation.z = -s * 1.2; });
    } else { // knit beanie
      mesh(new THREE.SphereGeometry(0.255, 9, 6, 0, Math.PI * 2, 0, Math.PI / 2), coatDark, hat, 0, 0.0, 0);
      mesh(new THREE.CylinderGeometry(0.26, 0.26, 0.09, 10), SH.white, hat, 0, -0.01, 0);
      mesh(new THREE.SphereGeometry(0.07, 7, 6), SH.white, hat, 0, 0.27, 0);
    }

    // arms (2-bone) — left = +x, right = -x
    this.arms = [1, -1].map((s) => {
      const up = new THREE.Group(); up.position.set(s * 0.29, 0.46, 0); torso.add(up);
      mesh(new THREE.SphereGeometry(0.085, 6, 5), coat, up, 0, 0, 0);
      const um = mesh(new THREE.CylinderGeometry(0.065, 0.058, L_UP, 6), coat, up, 0, -L_UP / 2, 0);
      const fo = new THREE.Group(); fo.position.y = -L_UP; up.add(fo);
      mesh(new THREE.SphereGeometry(0.058, 6, 5), coat, fo, 0, 0, 0, false);
      mesh(new THREE.CylinderGeometry(0.056, 0.05, L_FORE, 6), coat, fo, 0, -L_FORE / 2, 0);
      mesh(new THREE.CylinderGeometry(0.062, 0.062, 0.05, 6), SH.white, fo, 0, -L_FORE + 0.03, 0, false); // cuff
      mesh(new THREE.SphereGeometry(0.068, 6, 5), SH.white, fo, 0, -L_FORE - 0.04, 0);                   // mitten
      return { s, up, fo, hand: new THREE.Object3D() };
    });
    this.arms.forEach((a) => { a.hand.position.y = -L_FORE - 0.05; a.fo.add(a.hand); });
    // mug in the right hand
    const mug = (this.mug = new THREE.Group()); mug.position.set(0, -0.0, 0.07); this.arms[1].hand.add(mug);
    mesh(new THREE.CylinderGeometry(0.052, 0.045, 0.1, 8), SH.white, mug, 0, 0.0, 0); mesh(new THREE.CircleGeometry(0.045, 8).rotateX(-Math.PI / 2), fm(0x4a2b1a, { roughness: 0.3 }), mug, 0, 0.051, 0, false); mug.visible = false;

    // legs (hinged)
    this.legs = [1, -1].map((s) => {
      const th = new THREE.Group(); th.position.set(s * 0.115, -0.04, 0); pelvis.add(th);
      mesh(new THREE.CylinderGeometry(0.085, 0.07, L_THIGH, 6), SH.pants, th, 0, -L_THIGH / 2, 0);
      const sh = new THREE.Group(); sh.position.y = -L_THIGH; th.add(sh);
      mesh(new THREE.CylinderGeometry(0.068, 0.058, L_SHIN, 6), SH.pants, sh, 0, -L_SHIN / 2, 0);
      mesh(new THREE.BoxGeometry(0.13, 0.1, 0.25), SH.boot, sh, 0, -L_SHIN - 0.0, 0.06);
      mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.06, 6), SH.white, sh, 0, -L_SHIN + 0.08, 0, false);
      return { th, sh };
    });

    // carry anchor (for the gift box) + bubble anchor
    this.carryAnchor = new THREE.Group(); this.carryAnchor.position.set(0, 0.22, 0.46); torso.add(this.carryAnchor);
    this.cur = { ...DEF }; this.tgt = { ...DEF };
    this.pose = "stand"; this.sit = false; this.seatH = 0.52; this.walk = 0; this.phase = 0; this.carrying = false; this.phaseOff = Math.random() * 6;
    this._q = new THREE.Quaternion(); this._u = v3(); this._f = v3(); this._p = v3(); this._pole = v3(); this._t = v3();
    this.height = 2.35;
  }

  /** set the pose name and sitting flag. Seated height comes from the seat. */
  setPose(name, { sit = false, seatH = 0.52 } = {}) { this.pose = name; this.sit = sit; this.seatH = seatH; }
  /** 0 = standing still … 1 = full walk; phase advances with distance */
  setMotion(speed, dt, stride = 0.9) { this.walk = speed; this.phase += (speed / stride) * dt * Math.PI * 1.15; }

  _targets(t) {
    const T = this.tgt; Object.assign(T, DEF); const P = this.pose, A = clamp(this.walk / 1.7, 0, 1.15), ph = t + this.phaseOff;
    const sitDown = () => { T.hipY = this.seatH + 0.07; T.tl = T.tr = 1.25; T.sl = T.sr = 1.25; };
    if (this.sit) sitDown();
    const breathe = Math.sin(ph * 1.6) * 0.012;
    switch (P) {
      case "type": T.lean = 0.3; T.hx = 0.08; T.hy = Math.sin(ph * 0.6) * 0.38;
        T.lx = 0.12; T.ly = -0.3 + Math.sin(ph * 17) * 0.012; T.lz = 0.5 + Math.sin(ph * 11) * 0.016;
        T.rx = 0.12; T.ry = -0.3 + Math.sin(ph * 19 + 1) * 0.012; T.rz = 0.5 + Math.sin(ph * 13 + 2) * 0.016; break;
      case "meet": T.lean = 0.12; T.hy = Math.sin(ph * 0.5) * 0.55; T.hx = 0.03;
        T.lx = 0.05; T.ly = -0.34; T.lz = 0.46;
        T.rx = 0.08 + Math.sin(ph * 2.1) * 0.07; T.ry = -0.12 + Math.sin(ph * 1.4 + 1) * 0.13; T.rz = 0.5; break;
      case "sip": { const k = smoothstep(0.1, 0.55, Math.sin(ph * 0.85)); if (this.sit) T.lean = 0.08;
        T.lx = 0.1; T.ly = -0.34; T.lz = 0.2;
        T.rx = lerp(0.07, 0.04, k); T.ry = lerp(-0.3, 0.1, k); T.rz = lerp(0.36, 0.26, k); T.hx = -0.16 * k + 0.04; T.hy = Math.sin(ph * 0.35) * 0.3; T.mug = 1; break; }
      case "warm": T.lean = 0.07 + breathe * 4; T.hx = 0.1; T.hy = Math.sin(ph * 0.4) * 0.15; T.lx = 0.1; T.ly = -0.18; T.lz = 0.55; T.rx = 0.1; T.ry = -0.2; T.rz = 0.55 + Math.sin(ph * 2.2) * 0.03; break;
      case "think": T.hx = 0.14; T.hy = Math.sin(ph * 0.45) * 0.35; T.lean = 0.04;
        T.lx = -0.18; T.ly = -0.3; T.lz = 0.3; T.rx = -0.1; T.ry = 0.2 + Math.sin(ph * 1.4) * 0.015; T.rz = 0.24; break;
      case "gaze": T.hx = -0.34; T.hy = Math.sin(ph * 0.3) * 0.3; T.lean = -0.04; T.ly = -0.5 + breathe; if (this.sit) { T.lx = 0.1; T.ly = -0.35; T.lz = 0.2; T.rx = 0.1; T.ry = -0.35; T.rz = 0.2; } break;
      case "browse": T.hx = -0.22; T.hy = Math.sin(ph * 0.8) * 0.45; T.lean = 0.05;
        T.rx = 0.0; T.ry = 0.3 + Math.sin(ph * 0.8) * 0.05; T.rz = 0.5; T.lx = 0.12; T.ly = -0.3; T.lz = 0.4; break;
      case "wrap": T.lean = 0.22; T.hx = 0.3; T.lx = 0.06 + Math.cos(ph * 2.2) * 0.08; T.ly = -0.36; T.lz = 0.5 + Math.sin(ph * 2.2) * 0.07; T.rx = 0.06 + Math.cos(ph * 2.2 + 3) * 0.08; T.ry = -0.36; T.rz = 0.5 + Math.sin(ph * 2.2 + 3) * 0.07; break;
      case "inspect": T.hx = 0.22; T.hy = Math.sin(ph * 1.4) * 0.2; T.lean = 0.1; T.rx = 0.06; T.ry = -0.06; T.rz = 0.56; T.lx = 0.3; T.ly = -0.3; T.lz = 0.02; break;
      case "watch": T.hx = 0.05; T.hy = Math.sin(ph * 0.5) * 0.3; T.lx = -0.2; T.ly = -0.3; T.lz = 0.3; T.rx = -0.2; T.ry = -0.22; T.rz = 0.32; break;
      case "load": T.lean = 0.22; T.hx = 0.2; T.lx = -0.12; T.ly = -0.18; T.lz = 0.52; T.rx = -0.12; T.ry = -0.18; T.rz = 0.52; break;
      case "cheer": T.bob = Math.abs(Math.sin(ph * 6)) * 0.07; T.hx = -0.2; T.lx = 0.14; T.ly = 0.5 + Math.sin(ph * 7) * 0.05; T.lz = 0.12; T.rx = 0.14; T.ry = 0.5 + Math.sin(ph * 7 + 2) * 0.05; T.rz = 0.12; break;
      case "wave": T.rx = 0.26 + Math.sin(ph * 9) * 0.12; T.ry = 0.46; T.rz = 0.1; T.hy = 0.25; break;
      case "point": T.rx = 0.02; T.ry = 0.02; T.rz = 0.6; T.hy = -0.15; T.lean = 0.05; break;
      case "skate": { const sw = Math.sin(ph * 2.3); T.lean = 0.3; T.hx = 0.1; T.hipY = STAND_HIP - 0.07; T.tl = -0.35 - sw * 0.35; T.tr = -0.35 + sw * 0.35; T.sl = 0.6 + Math.max(0, sw) * 0.3; T.sr = 0.6 + Math.max(0, -sw) * 0.3;
        T.lx = 0.5; T.ly = -0.18 + sw * 0.04; T.lz = -0.08; T.rx = 0.5; T.ry = -0.18 - sw * 0.04; T.rz = -0.08; T.roll = -sw * 0.1; break; }
      case "sleep": T.hx = 0.35; T.lean = 0.2; T.ly = -0.3; T.lz = 0.3; T.ry = -0.3; T.rz = 0.3; break;
      default: T.ly = -0.5 + breathe * 2; T.ry = -0.5 + breathe * 2; T.hy = Math.sin(ph * 0.5) * 0.12;
    }
    // walking overlay (any standing pose gets replaced while moving)
    if (!this.sit && A > 0.05 && P !== "skate") {
      const s = Math.sin(this.phase), c = Math.cos(this.phase);
      T.tl = -s * 0.62 * A; T.tr = s * 0.62 * A; T.sl = A * (0.12 + 0.8 * Math.max(0, c)); T.sr = A * (0.12 + 0.8 * Math.max(0, -c));
      T.bob = Math.abs(Math.sin(this.phase)) * 0.045 * A; T.lean = 0.1 * A; T.hx = 0.02; T.hy = Math.sin(this.phase) * 0.06 * A; T.roll = Math.sin(this.phase) * 0.03 * A;
      T.lx = 0.06; T.ly = -0.5; T.lz = s * 0.3 * A; T.rx = 0.06; T.ry = -0.5; T.rz = -s * 0.3 * A;
    }
    if (this.carrying) { T.lx = -0.2; T.ly = -0.3; T.lz = 0.42; T.rx = -0.2; T.ry = -0.3; T.rz = 0.42; if (!this.sit) { T.lean = Math.max(T.lean, 0.06); T.hx = Math.max(T.hx, 0.12); } }
    if (this.pose === "sleep") T.mug = 0;
  }

  _ik(arm, tx, ty, tz) {
    const s = arm.s, t = this._t.set(tx * s, ty, tz), d0 = t.length(), d = clamp(d0, 0.1, L_UP + L_FORE - 0.01);
    const dir = d0 > 1e-4 ? t.divideScalar(d0) : this._f.set(0, -1, 0).clone();
    const cosA = clamp((L_UP * L_UP + d * d - L_FORE * L_FORE) / (2 * L_UP * d), -1, 1), A = Math.acos(cosA);
    const pole = this._pole.set(s * 0.55, -1, -0.45).normalize(); pole.addScaledVector(dir, -pole.dot(dir));
    if (pole.lengthSq() < 1e-5) pole.set(s, 0, 0); pole.normalize();
    const u = this._u.copy(dir).multiplyScalar(Math.cos(A)).addScaledVector(pole, Math.sin(A));
    const hand = this._p.copy(dir).multiplyScalar(d), f = this._f.copy(hand).addScaledVector(u, -L_UP).normalize();
    arm.up.quaternion.setFromUnitVectors(DOWN, u);
    f.applyQuaternion(this._q.copy(arm.up.quaternion).invert()); arm.fo.quaternion.setFromUnitVectors(DOWN, f);
  }

  update(dt, t) {
    this._targets(t); const c = this.cur, T = this.tgt, k = this.sit ? 9 : 12;
    for (const key of KEYS) c[key] = damp(c[key], T[key], key === "mug" ? 10 : k, dt);
    this.pelvis.position.y = c.hipY + c.bob; this.body.rotation.z = c.roll;
    this.torso.rotation.x = c.lean; this.head.rotation.set(c.hx - c.lean * 0.7, c.hy, 0);
    this.legs[0].th.rotation.x = -c.tl; this.legs[1].th.rotation.x = -c.tr; this.legs[0].sh.rotation.x = c.sl; this.legs[1].sh.rotation.x = c.sr;
    this._ik(this.arms[0], c.lx, c.ly, c.lz); this._ik(this.arms[1], c.rx, c.ry, c.rz);
    this.mug.visible = c.mug > 0.5;
  }
}
