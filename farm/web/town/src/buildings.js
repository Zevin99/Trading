// Assembles the six buildings, the gift conveyor (+ the Gift itself), the QA scanner, and the
// location → spots table the agents use to decide where to go.
import * as THREE from "three";
import { BUILDINGS, CONVEYOR, POND } from "./config.js";
import { buildHQ } from "./b_hq.js";
import { buildCafe } from "./b_cafe.js";
import { buildArchive } from "./b_archive.js";
import { buildFoundry } from "./b_foundry.js";
import { buildStudio } from "./b_studio.js";
import { buildTower } from "./b_tower.js";
import { M } from "./materials.js";
import { clamp, damp, ease } from "./util.js";

const v3 = (x, y, z) => new THREE.Vector3(x, y, z);

/** Polyline helper: position at normalised arclength p */
class Poly {
  constructor(pts) {
    this.pts = pts.map((p) => v3(...p)); this.cum = [0];
    for (let i = 1; i < this.pts.length; i++) this.cum.push(this.cum[i - 1] + this.pts[i].distanceTo(this.pts[i - 1]));
    this.len = this.cum[this.cum.length - 1];
  }
  at(p, out = new THREE.Vector3()) {
    const s = clamp(p, 0, 1) * this.len; let i = 1; while (i < this.cum.length - 1 && this.cum[i] < s) i++;
    const k = (s - this.cum[i - 1]) / Math.max(1e-6, this.cum[i] - this.cum[i - 1]);
    return out.copy(this.pts[i - 1]).lerp(this.pts[i], k);
  }
  /** normalised position of the first point along the path with the given z (only for monotonic parts) */
  fracAtZ(z) { for (let i = 1; i < this.pts.length; i++) { const a = this.pts[i - 1], b = this.pts[i]; if ((a.z - z) * (b.z - z) <= 0 && a.z !== b.z) return (this.cum[i - 1] + a.distanceTo(b) * ((z - a.z) / (b.z - a.z))) / this.len; } return 0; }
}

function makeConveyor(ctx) {
  const G = new THREE.Group(); ctx.scene.add(G);
  const poly = new Poly(CONVEYOR.pts);
  M.belt.map.wrapS = M.belt.map.wrapT = THREE.RepeatWrapping;
  const up = v3(0, 1, 0), q = new THREE.Quaternion();
  for (let i = 1; i < poly.pts.length; i++) {
    const a = poly.pts[i - 1], b = poly.pts[i], dir = b.clone().sub(a), len = dir.length(); dir.normalize();
    q.setFromUnitVectors(v3(0, 0, 1), dir);
    const geo = new THREE.BoxGeometry(0.8, 0.14, len); const uv = geo.attributes.uv; for (let k = 0; k < uv.count; k++) uv.setXY(k, uv.getX(k), uv.getY(k) * (len / 1.4));
    const belt = new THREE.Mesh(geo, M.belt); belt.position.copy(a).add(b).multiplyScalar(0.5); belt.position.y -= 0.07; belt.quaternion.copy(q); belt.castShadow = true; belt.receiveShadow = true; G.add(belt);
    [-1, 1].forEach((s) => { const rail = new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.22, len), M.metal); rail.position.copy(belt.position); rail.quaternion.copy(q); rail.translateX(s * 0.44); rail.translateY(0.06); rail.castShadow = true; G.add(rail); });
    for (let s = 0.5; s < len; s += 2.0) { // legs
      const p = a.clone().lerp(b, s / len); if (p.y < 0.4) continue;
      [-1, 1].forEach((sd) => { const leg = new THREE.Mesh(new THREE.BoxGeometry(0.08, p.y, 0.08), M.metal); leg.position.set(p.x + sd * 0.38, p.y / 2 - 0.07, p.z); leg.castShadow = true; G.add(leg); });
    }
  }
  // QA pad: little table + scanner arch over the belt end
  const qp = CONVEYOR.qaPad, qa = new THREE.Group(); qa.position.set(qp.x, 0, qp.z); G.add(qa);
  const add = (geo, mat, x, y, z) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true; qa.add(m); return m; };
  add(new THREE.BoxGeometry(1.5, 0.12, 1.6), M.darkMetal, 0, 0.99, 0);
  add(new THREE.BoxGeometry(0.1, 0.99, 0.1), M.metal, -0.65, 0.5, -0.7); add(new THREE.BoxGeometry(0.1, 0.99, 0.1), M.metal, 0.65, 0.5, 0.7); add(new THREE.BoxGeometry(0.1, 0.99, 0.1), M.metal, -0.65, 0.5, 0.7); add(new THREE.BoxGeometry(0.1, 0.99, 0.1), M.metal, 0.65, 0.5, -0.7);
  const plateMat = new THREE.MeshStandardMaterial({ color: 0x1b3a2a, emissive: 0x22ff88, emissiveIntensity: 0.4, roughness: 0.4 });
  const plate = add(new THREE.BoxGeometry(1.2, 0.04, 1.2), plateMat, 0, 1.07, 0);
  [-1, 1].forEach((s) => add(new THREE.BoxGeometry(0.12, 2.6, 0.12), M.candy, s * 0.95, 1.3, 0)); add(new THREE.BoxGeometry(2.0, 0.16, 0.2), M.candy, 0, 2.62, 0);
  const lampMat = new THREE.MeshStandardMaterial({ color: 0x113322, emissive: 0x33ff99, emissiveIntensity: 1.5 }); add(new THREE.BoxGeometry(0.5, 0.12, 0.28), lampMat, 0, 2.5, 0);
  const beamMat = new THREE.MeshBasicMaterial({ color: 0x4dff9a, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide, fog: false });
  const beam = add(new THREE.CylinderGeometry(0.1, 0.7, 1.5, 20, 1, true), beamMat, 0, 1.85, 0); beam.castShadow = false;
  const cv = document.createElement("canvas"); cv.width = cv.height = 128; const g = cv.getContext("2d");
  g.fillStyle = "rgba(20,120,60,.92)"; g.beginPath(); g.arc(64, 64, 58, 0, 7); g.fill(); g.strokeStyle = "#b9ffd5"; g.lineWidth = 8; g.stroke();
  g.strokeStyle = "#fff"; g.lineWidth = 16; g.lineCap = "round"; g.lineJoin = "round"; g.beginPath(); g.moveTo(34, 66); g.lineTo(56, 88); g.lineTo(96, 40); g.stroke();
  const ct = new THREE.CanvasTexture(cv); ct.colorSpace = THREE.SRGBColorSpace;
  const check = new THREE.Sprite(new THREE.SpriteMaterial({ map: ct, transparent: true, depthWrite: false, opacity: 0 })); check.scale.setScalar(0.1); check.position.set(0, 3.5, 0); qa.add(check);
  const stationLight = new THREE.PointLight(0x44ff99, 1, 10, 2); stationLight.position.set(0, 2.4, 0); ctx.lighting.addPoint(stationLight, 0); qa.add(stationLight);
  const QA = { scan: 0, scanT: 0, passT: -1, on: false };
  const station = {
    group: qa, pos: v3(qp.x, 1.2, qp.z),
    scanStart() { QA.on = true; QA.scanT = 0; },
    pass() { QA.on = false; QA.passT = 0; },
    reset() { QA.on = false; QA.passT = -1; check.material.opacity = 0; check.scale.setScalar(0.1); },
    update(dt, t) {
      if (QA.on) { QA.scanT += dt; beamMat.opacity = damp(beamMat.opacity, 0.34 + 0.1 * Math.sin(t * 18), 8, dt); beam.scale.y = 1 + 0.12 * Math.sin(t * 7); stationLight.intensity = 90; }
      else { beamMat.opacity = damp(beamMat.opacity, 0, 6, dt); stationLight.intensity = damp(stationLight.intensity, 0, 4, dt); }
      plateMat.emissiveIntensity = QA.on ? 1.6 + Math.sin(t * 20) * 0.6 : (QA.passT >= 0 ? 2.4 : 0.4);
      if (QA.passT >= 0) { QA.passT += dt; const k = ease.out(clamp(QA.passT / 0.5, 0, 1)); check.scale.setScalar(0.1 + k * 1.5); check.position.y = 3.5 + Math.sin(QA.passT * 3) * 0.1; check.material.opacity = QA.passT > 4 ? Math.max(0, 1 - (QA.passT - 4)) : 1; if (QA.passT > 5) QA.passT = -1; }
      M.belt.map.offset.y -= dt * 0.55;
    },
  };
  return { group: G, poly, station };
}

/** The gift box that rides the conveyor and gets carried by agents */
class Gift {
  constructor(ctx, conv) {
    this.ctx = ctx; this.conv = conv; this.group = new THREE.Group(); this.group.visible = false; ctx.scene.add(this.group);
    const papers = [0xc8242f, 0x2a9d8f, 0x7a5af8, 0xe0a526];
    this.paperMat = new THREE.MeshStandardMaterial({ color: papers[0], roughness: 0.5 });
    const s = 0.62;
    const body = new THREE.Mesh(new THREE.BoxGeometry(s, s, s), this.paperMat); body.castShadow = true; this.group.add(body);
    const rb = (w, h, d) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), M.gold); m.castShadow = true; this.group.add(m); return m; };
    rb(s + 0.02, s + 0.02, 0.1); rb(0.1, s + 0.02, s + 0.02);
    this.bow = new THREE.Group(); this.bow.position.y = s / 2 + 0.06; this.group.add(this.bow);
    [-1, 1].forEach((sd) => { const loop = new THREE.Mesh(new THREE.TorusGeometry(0.15, 0.05, 6, 12), M.gold); loop.position.set(sd * 0.15, 0.08, 0); loop.rotation.y = Math.PI / 2 + sd * 0.4; loop.rotation.x = 0.4; this.bow.add(loop); });
    this.bow.add(new THREE.Mesh(new THREE.SphereGeometry(0.07, 8, 6), M.gold));
    this.bow.visible = false;
    this.glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: M.glowDisc, color: 0xffd36b, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, opacity: 0.5 })); this.glow.scale.setScalar(1.8); this.group.add(this.glow);
    this.p = 0; this.target = 0; this.speed = 0.06; this.attached = false; this.onBelt = false; this.t0 = 0;
  }
  spawn() {
    this.group.visible = true; this.bow.visible = false; this.p = 0; this.target = 0; this.onBelt = true; this.attached = false;
    this.paperMat.color.setHex([0xc8242f, 0x2a9d8f, 0x7a5af8, 0xe0a526][Math.floor(Math.random() * 4)]);
    this.conv.poly.at(0, this.group.position); this.group.position.y += 0.4; this.group.scale.setScalar(0.01); this._pop = 0;
    this.ctx.fx.bursts.sparkle(this.group.position, "#ffe9a8", 40, 3.2, 0.45);
  }
  /** send to normalised belt position p at `speed` (fraction of belt per second) */
  goTo(p, speed = 0.06) { this.target = p; this.speed = speed; this.onBelt = true; this.attached = false; }
  get arrived() { return Math.abs(this.p - this.target) < 0.002; }
  carryBy(anchor) { anchor.add(this.group); this.group.position.set(0, 0, 0); this.group.rotation.set(0, 0, 0); this.group.scale.setScalar(1); this.onBelt = false; this.attached = true; }
  placeWorld(parent, pos) { parent.add(this.group); this.group.position.copy(pos); this.attached = false; this.onBelt = false; }
  hide() { this.group.visible = false; this.ctx.scene.add(this.group); this.attached = false; this.onBelt = false; }
  update(dt, t) {
    if (this._pop != null && this._pop < 1) { this._pop = Math.min(1, this._pop + dt * 3); this.group.scale.setScalar(ease.out(this._pop)); }
    if (this.onBelt) {
      const d = this.target - this.p; this.p += Math.sign(d) * Math.min(Math.abs(d), this.speed * dt);
      this.conv.poly.at(this.p, this.group.position); this.group.position.y += 0.36 + Math.sin(t * 2) * 0.01;
      this.group.rotation.y = Math.sin(t * 0.8) * 0.2;
    }
    this.glow.material.opacity = 0.35 + 0.2 * Math.sin(t * 3);
  }
}

export function buildBuildings(ctx) {
  const B = {};
  B.hq = buildHQ(ctx); B.cafe = buildCafe(ctx); B.archive = buildArchive(ctx); B.foundry = buildFoundry(ctx); B.studio = buildStudio(ctx); B.tower = buildTower(ctx);
  const list = Object.values(B);
  const conveyor = makeConveyor(ctx);
  const gift = new Gift(ctx, conveyor);
  const stops = { spawn: 0, hatch: conveyor.poly.fracAtZ(-12.5) + 0.0, wrap: conveyor.poly.fracAtZ(CONVEYOR.wrapZ), qa: 1.0 };
  stops.hatch = conveyor.poly.cum[1] / conveyor.poly.len;

  // pond spots: standing at the shore + a skating loop
  const pondSpots = [];
  [[-1.0, 1.55], [-0.4, 1.5], [0.2, -1.5]].forEach(([a, r], i) => {
    const ang = Math.PI * (0.05 + i * 0.28) + 0.3, x = POND.x + Math.cos(ang) * (POND.rx + 1.6), z = POND.z + Math.sin(ang) * (POND.rz + 1.4);
    pondSpots.push({ id: `pond.edge${i}`, loc: "pond", kind: "stand", pose: "gaze", pos: v3(x, 0, z), yaw: Math.atan2(POND.x - x, POND.z - z), tags: ["idle", "thinking"], building: null });
  });
  pondSpots.push({ id: "pond.skate", loc: "pond", kind: "skate", pose: "skate", pos: v3(POND.x + POND.rx + 1.6, 0, POND.z - 0.5), yaw: -Math.PI / 2, ring: { cx: POND.x, cz: POND.z, rx: POND.rx - 1.2, rz: POND.rz - 1.0 }, tags: ["idle"], building: null });

  const locs = {};
  const allSpots = [...ctx.square.spots, ...pondSpots];
  list.forEach((b) => allSpots.push(...b.spots));
  allSpots.push(B.tower.deckSpot);
  allSpots.forEach((s) => { (locs[s.loc] = locs[s.loc] || []).push(s); });
  locs.board = allSpots.filter((s) => s.id === "hq.board");
  locs.firepit = allSpots.filter((s) => /^square\.(fire|bench)/.test(s.id));
  locs.tree = allSpots.filter((s) => /^square\.(tree|stroll)/.test(s.id));
  locs.deck = [B.tower.deckSpot];
  locs.qa = allSpots.filter((s) => s.id === "studio.qa");
  locs.wrap = allSpots.filter((s) => s.id === "studio.wrap");
  const byId = {}; allSpots.forEach((s) => (byId[s.id] = s));

  // nav obstacles contributed by the conveyor + lift
  const beltRects = [{ x0: 20.6, x1: 21.8, z0: -12.9, z1: -3.6 }, { x0: 20.6, x1: 21.8, z0: 1.6, z1: 11.2 }];
  const circles = [[20.25, -3.3], [21.75, -3.3], [20.25, 1.3], [21.75, 1.3]].map(([x, z]) => ({ x, z, r: 0.3 }));

  function update(dt, t, agents) {
    list.forEach((b) => {
      b.inside = agents.reduce((n, a) => n + (a.inside === b.id ? 1 : 0), 0);
      let near = 1e9; for (const a of agents) near = Math.min(near, Math.hypot(a.pos.x - b.doorWorld.x, a.pos.z - b.doorWorld.z));
      b.updateDoors(dt, near); b.update(dt, t);
    });
    conveyor.station.update(dt, t); gift.update(dt, t);
    B.tower.sleigh.update(dt, t);
    const g = B.studio.gantry; if (g) g.active = damp(g.active, gift.group.visible && gift.onBelt && Math.abs(gift.p - stops.wrap) < 0.05 ? 1 : 0, 6, dt);
  }
  return { B, list, byId, locs, spots: allSpots, conveyor, gift, stops, station: conveyor.station, sleigh: B.tower.sleigh, beltRects, circles, update };
}
