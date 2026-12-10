// Building framework: walls/roofs/windows/doors/chimneys + reusable interior props.
import * as THREE from "three";
import { toWorld, apron } from "./layout.js";
import { M } from "./materials.js";
import { lerp, damp } from "./util.js";

export const FLOOR_Y = 0.2;
const v3 = (x, y, z) => new THREE.Vector3(x, y, z);

/** clone a textured material so one wall can tile the texture at real-world scale */
export function tiled(base, wm, hm, scale = 3) {
  const m = base.clone();
  if (base.map) { m.map = base.map.clone(); m.map.needsUpdate = true; m.map.wrapS = m.map.wrapT = THREE.RepeatWrapping; m.map.repeat.set(Math.max(0.5, wm / scale), Math.max(0.5, hm / scale)); }
  return m;
}

export class Building {
  constructor(id, def, ctx) {
    this.id = id; this.def = def; this.ctx = ctx; this.name = def.name;
    this.group = new THREE.Group(); this.group.position.set(def.x, 0, def.z); this.group.rotation.y = def.rot;
    ctx.scene.add(this.group);
    this.w = def.w; this.d = def.d;
    this.roofMats = []; this.doors = []; this.spots = []; this.anim = []; this.pinned = false; this.roofOp = 1; this.inside = 0;
    this.apron = (() => { const [x, z] = apron(def, 2.6); return v3(x, 0, z); })();
    const [dx, dz] = toWorld(def, 0, def.d / 2); this.doorWorld = v3(dx, 0, dz);
  }
  /** local → world (y given) */
  wp(lx, y, lz) { const [x, z] = toWorld(this.def, lx, lz); return v3(x, y, z); }
  yaw(local) { return this.def.rot + local; }
  /** local yaw that makes a spot at (lx,lz) face a WORLD point */
  faceTo(lx, lz, tx, tz) { const p = this.wp(lx, 0, lz); return Math.atan2(tx - p.x, tz - p.z) - this.def.rot; }
  /** world → local */
  local(x, z) { const dx = x - this.def.x, dz = z - this.def.z, c = Math.cos(this.def.rot), s = Math.sin(this.def.rot); return [dx * c - dz * s, dx * s + dz * c]; }

  add(geo, mat, x = 0, y = 0, z = 0, o = {}) {
    const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z);
    m.castShadow = o.cast !== false; m.receiveShadow = o.receive !== false;
    if (o.rx) m.rotation.x = o.rx; if (o.ry) m.rotation.y = o.ry; if (o.rz) m.rotation.z = o.rz;
    (o.parent || this.group).add(m); return m;
  }
  box(w, h, d, mat, x, y, z, o) { return this.add(new THREE.BoxGeometry(w, h, d), mat, x, y, z, o); }
  /** axis-aligned slab from local min/max corners */
  slab(x0, x1, y0, y1, z0, z1, mat, o) { return this.box(x1 - x0, y1 - y0, z1 - z0, mat, (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, o); }

  floor(mat = M.floor, inset = 0.1) { return this.box(this.w - inset, FLOOR_Y, this.d - inset, mat, 0, FLOOR_Y / 2, 0, { cast: false }); }
  rug(w, d, x = 0, z = 0) { const m = this.box(w, 0.03, d, M.rug, x, FLOOR_Y + 0.02, z, { cast: false }); return m; }

  /** four walls (front wall built by caller if frontGap set) */
  walls({ H, mat, t = 0.4, front = true, back = true, left = true, right = true, frontMat }) {
    const { w, d } = this;
    const wm = (ww, hh) => tiled(mat, ww, hh);
    if (back) this.box(w, H, t, wm(w, H), 0, H / 2, -d / 2 + t / 2);
    if (left) this.box(t, H, d, wm(d, H), -w / 2 + t / 2, H / 2, 0);
    if (right) this.box(t, H, d, wm(d, H), w / 2 - t / 2, H / 2, 0);
    if (front) {
      // front wall with a 2.6 m double-door gap
      const gap = 2.6, sw = (w - gap) / 2, fm = frontMat || mat;
      this.box(sw, H, t, tiled(fm, sw, H), -(gap / 2 + sw / 2), H / 2, d / 2 - t / 2);
      this.box(sw, H, t, tiled(fm, sw, H), gap / 2 + sw / 2, H / 2, d / 2 - t / 2);
      this.box(gap, H - 3.1, t, tiled(fm, gap, H - 3.1), 0, 3.1 + (H - 3.1) / 2, d / 2 - t / 2);
    }
  }

  /** frosted glowing window on an exterior wall. side: front|back|left|right */
  window(side, along, y, ww = 1.5, hh = 1.7) {
    const { w, d } = this, o = 0.05;
    const P = { front: [along, y, d / 2 + o, 0], back: [along, y, -d / 2 - o, Math.PI], left: [-w / 2 - o, y, along, -Math.PI / 2], right: [w / 2 + o, y, along, Math.PI / 2] }[side];
    const g = new THREE.Group(); g.position.set(P[0], P[1], P[2]); g.rotation.y = P[3]; this.group.add(g);
    const pane = this.add(new THREE.PlaneGeometry(ww, hh), M.window, 0, 0, 0, { parent: g, cast: false });
    const f = 0.12;
    this.box(ww + f * 2, f, 0.14, M.woodDark, 0, hh / 2 + f / 2, 0.02, { parent: g, cast: false });
    this.box(ww + f * 2, f, 0.14, M.woodDark, 0, -hh / 2 - f / 2, 0.02, { parent: g, cast: false });
    this.box(f, hh, 0.14, M.woodDark, -ww / 2 - f / 2, 0, 0.02, { parent: g, cast: false });
    this.box(f, hh, 0.14, M.woodDark, ww / 2 + f / 2, 0, 0.02, { parent: g, cast: false });
    this.box(ww + 0.5, 0.14, 0.4, M.snow, 0, -hh / 2 - f - 0.04, 0.16, { parent: g, cast: false }); // snowy sill
    this.box(ww + 0.35, 0.1, 0.22, M.snow, 0, hh / 2 + f + 0.05, 0.1, { parent: g, cast: false });  // snow on the lintel
    // little wreath
    const wr = this.add(new THREE.TorusGeometry(Math.min(ww, hh) * 0.24, 0.06, 6, 14), M.green, 0, hh / 2 - 0.1, 0.12, { parent: g, cast: false });
    this.add(new THREE.OctahedronGeometry(0.1, 0), M.red, 0, hh / 2 - 0.1 - Math.min(ww, hh) * 0.24, 0.16, { parent: g, cast: false });
    return g;
  }

  /** double doors that swing inward when an agent comes near */
  doors2(H = 3.1, gap = 2.6) {
    const { d } = this, z = d / 2 - 0.2;
    const mk = (side) => {
      const p = new THREE.Group(); p.position.set(side * gap / 2, 0, z); this.group.add(p);
      const leaf = this.box(gap / 2 - 0.04, H, 0.12, tiled(M.wood, gap / 2, H, 2), -side * (gap / 4 - 0.02), H / 2, 0, { parent: p });
      this.box(gap / 2 - 0.5, H - 1.0, 0.04, M.window, -side * (gap / 4 - 0.02), H * 0.58, 0.08, { parent: p, cast: false });
      this.add(new THREE.SphereGeometry(0.06, 6, 5), M.gold, -side * (gap / 2 - 0.18), 1.2, 0.1, { parent: p, cast: false });
      return p;
    };
    const L = mk(-1), Rr = mk(1);
    this.doorL = L; this.doorR = Rr; this.doorOpen = 0; this.doorTarget = 0;
    this.box(gap + 0.5, 0.3, 0.5, M.woodDark, 0, H + 0.15, d / 2 - 0.05);
    [-1, 1].forEach((s) => this.box(0.25, H, 0.5, M.woodDark, s * (gap / 2 + 0.12), H / 2, d / 2 - 0.05));
    // welcome wreath on the doors
    const w = this.add(new THREE.TorusGeometry(0.4, 0.09, 8, 16), M.green, 0, 2.2, d / 2 + 0.08, { cast: false });
    this.add(new THREE.OctahedronGeometry(0.16, 0), M.red, 0, 1.78, d / 2 + 0.12, { cast: false });
  }
  /** call every frame: nearest-agent distance to the door decides open/closed */
  updateDoors(dt, nearestDist) {
    if (!this.doorL) return;
    this.doorTarget = nearestDist < 3.6 ? 1 : 0;
    this.doorOpen = damp(this.doorOpen, this.doorTarget, 7, dt);
    const a = this.doorOpen * 1.55;
    this.doorL.rotation.y = a; this.doorR.rotation.y = -a;
  }

  /** gable roof (ridge along local X when ridgeX, else along local Z) with ghosting shingles + snow caps */
  roof({ H, rise, ov = 1.0, mat, ridgeX = true, snow = true }) {
    const span = ridgeX ? this.d : this.w, len = ridgeX ? this.w : this.d;
    const half = span / 2 + ov, ang = Math.atan2(rise, half), sl = Math.hypot(half, rise), thick = 0.28;
    const rmat = () => { const m = mat.clone(); m.transparent = true; this.roofMats.push(m); return m; };
    const smat = () => { const m = M.snow.clone(); m.transparent = true; this.roofMats.push(m); return m; };
    for (const s of [1, -1]) {
      const g = new THREE.Group(); this.group.add(g);
      const slab = new THREE.Mesh(new THREE.BoxGeometry(ridgeX ? len + ov * 2 : sl, thick, ridgeX ? sl : len + ov * 2), rmat());
      const cx = (half / 2) * s, cy = H + rise / 2 + thick * 0.2;
      if (ridgeX) { slab.position.set(0, cy, cx); slab.rotation.x = s * ang; } else { slab.position.set(cx, cy, 0); slab.rotation.z = -s * ang; }
      slab.castShadow = true; slab.receiveShadow = true; g.add(slab);
      if (snow) {
        const cap = new THREE.Mesh(new THREE.BoxGeometry(ridgeX ? len + ov * 2 - 0.2 : sl - 0.1, 0.2, ridgeX ? sl - 0.1 : len + ov * 2 - 0.2), smat());
        const nx = Math.sin(ang) * 0.22, ny = Math.cos(ang) * 0.22;
        if (ridgeX) { cap.position.set(0, cy + ny, cx + s * nx); cap.rotation.x = s * ang; } else { cap.position.set(cx + s * nx, cy + ny, 0); cap.rotation.z = -s * ang; }
        cap.castShadow = true; g.add(cap);
      }
    }
    // gable-end triangles (always opaque: they are wall)
    const tri = new THREE.Shape(); tri.moveTo(-span / 2 - ov * 0.4, 0); tri.lineTo(span / 2 + ov * 0.4, 0); tri.lineTo(0, rise + 0.1); tri.closePath();
    for (const s of [1, -1]) {
      const geo = new THREE.ExtrudeGeometry(tri, { depth: 0.4, bevelEnabled: false });
      const m = new THREE.Mesh(geo, tiled(M.wood, span, rise)); m.castShadow = true;
      if (ridgeX) { m.rotation.y = Math.PI / 2; m.position.set(s * (len / 2 - 0.2) - (s > 0 ? 0 : 0.4) , H, 0); if (s > 0) m.position.x = len / 2 - 0.4 + 0.0; else m.position.x = -len / 2; }
      else { m.position.set(0, H, s > 0 ? this.d / 2 - 0.4 : -this.d / 2); }
      this.group.add(m);
    }
    this.roofTop = H + rise;
  }

  chimney(lx, lz, y0, y1, o = {}) {
    const h = y1 - y0, s = o.s || 1;
    this.box(0.95 * s, h, 0.95 * s, M.stone, lx, y0 + h / 2, lz);
    this.box(1.15 * s, 0.18, 1.15 * s, M.stoneWarm, lx, y1 + 0.09, lz);
    this.box(0.9 * s, 0.14, 0.9 * s, M.snow, lx, y1 + 0.25, lz, { cast: false });
    const p = this.wp(lx, y1 + 0.3, lz); this.ctx.fx.smoke.add(p.x, p.y, p.z, o.smoke || 1, o.n || 26);
  }

  sign(text, lx, ly, lz, w = 3.8, h = 0.8, bg = "#5a3a22", fg = "#ffe9b0", ry = 0) {
    const cv = document.createElement("canvas"); cv.width = 512; cv.height = Math.round(512 * h / w); const g = cv.getContext("2d");
    g.fillStyle = bg; g.fillRect(0, 0, cv.width, cv.height); g.strokeStyle = fg; g.lineWidth = 6; g.strokeRect(5, 5, cv.width - 10, cv.height - 10);
    g.fillStyle = fg; g.font = `bold ${Math.round(cv.height * 0.5)}px Georgia,serif`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(text, cv.width / 2, cv.height / 2 + 2);
    const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace;
    const mat = new THREE.MeshStandardMaterial({ map: t, emissiveMap: t, emissive: 0xffffff, emissiveIntensity: 0.5, roughness: 0.6 });
    this.ctx.lighting.addEmissive(mat, 1.0, "window");
    const m = this.box(w, h, 0.12, mat, lx, ly, lz); m.rotation.y = ry; return m;
  }

  light(lx, y, lz, color = 0xffb86b, base = 150, dist = 18, flicker = 0) {
    const l = new THREE.PointLight(color, 1, dist, 2); l.position.copy(this.wp(lx, y, lz));
    this.ctx.lighting.addPoint(l, base, flicker); return l;
  }

  /** register a place an agent can go. via = interior waypoints (local xz) between the door and the spot */
  spot(id, lx, lz, localYaw, o = {}) {
    const inside = o.outside !== true, y = o.y != null ? o.y : (inside ? FLOOR_Y : 0.1);
    const pos = this.wp(lx, y, lz);
    const route = [];
    if (inside) {
      route.push(this.wp(0, FLOOR_Y, this.d / 2 + 0.35), this.wp(0, FLOOR_Y, this.d / 2 - 1.3));
      (o.via || []).forEach(([vx, vz]) => route.push(this.wp(vx, FLOOR_Y, vz)));
    }
    const sp = {
      id: `${this.id}.${id}`, loc: this.id, kind: o.kind || "stand", pose: o.pose || "stand", seatH: o.seatH || 0, pos, yaw: this.yaw(localYaw),
      tags: o.tags || [], building: inside ? this.id : null, apron: inside ? this.apron : null, route, occupant: null, meta: o.meta || null, desk: o.desk,
    };
    this.spots.push(sp); return sp;
  }

  string(points, colors, spacing = 0.75, size = 0.3) { this.ctx.fx.glow.string(points.map((p) => this.wp(p[0], p[1], p[2])), colors, spacing, size); }

  update(dt, t) {
    const target = this.inside > 0 || this.pinned ? 0.14 : 1;
    this.roofOp = damp(this.roofOp, target, 5, dt);
    for (const m of this.roofMats) { m.opacity = this.roofOp; m.depthWrite = this.roofOp > 0.97; }
    for (const a of this.anim) a(dt, t);
  }
}

/* ───────────── shared interior props ───────────── */
const _scr = {};
const scr = (hue, v) => (_scr[hue + v] = _scr[hue + v] || M.screen(hue, v));

export function workstation(b, lx, lz, { hue = "#5aa0ff", variant = 0, dual = true, mug = true, lamp = false } = {}) {
  const y = FLOOR_Y, top = y + 0.82;
  b.box(2.4, 0.1, 1.1, M.woodPale, lx, top, lz);
  [[-1.1, -0.45], [1.1, -0.45], [-1.1, 0.45], [1.1, 0.45]].forEach(([dx, dz]) => b.box(0.1, 0.77, 0.1, M.woodDark, lx + dx, y + 0.385, lz + dz));
  b.box(0.62, 0.62, 0.9, M.wood, lx + 0.85, y + 0.5, lz, { cast: true });
  const mons = dual ? [-0.55, 0.55] : [0];
  mons.forEach((mx, i) => {
    const g = new THREE.Group(); g.position.set(lx + mx, top + 0.05, lz - 0.3); g.rotation.y = dual ? -Math.sign(mx) * 0.3 : 0; b.group.add(g);
    b.box(0.08, 0.3, 0.08, M.darkMetal, 0, 0.17, 0, { parent: g, cast: false });
    b.box(0.35, 0.03, 0.22, M.darkMetal, 0, 0.02, 0, { parent: g, cast: false });
    b.box(0.98, 0.6, 0.05, M.darkMetal, 0, 0.62, 0, { parent: g, cast: false });
    b.box(0.9, 0.52, 0.02, scr(hue, (variant + i) % 3), 0, 0.62, 0.035, { parent: g, cast: false });
  });
  b.box(0.7, 0.03, 0.22, M.darkMetal, lx, top + 0.07, lz + 0.22, { cast: false });
  if (mug) b.add(new THREE.CylinderGeometry(0.07, 0.065, 0.14, 8), M.white, lx + 0.95, top + 0.12, lz + 0.18, { cast: false });
  if (lamp) { b.add(new THREE.CylinderGeometry(0.02, 0.02, 0.5, 5), M.darkMetal, lx - 1.0, top + 0.3, lz - 0.3, { cast: false }); b.add(new THREE.ConeGeometry(0.16, 0.2, 8), M.lamp, lx - 1.0, top + 0.58, lz - 0.3, { cast: false }); }
  // desk-sized Christmas tree
  b.add(new THREE.ConeGeometry(0.15, 0.4, 6), M.green, lx - 1.0, top + 0.3, lz + 0.2, { cast: false });
  b.add(new THREE.SphereGeometry(0.035, 6, 5), M.starGold, lx - 1.0, top + 0.53, lz + 0.2, { cast: false });
  chair(b, lx, lz + 1.35, 0);
}

export function chair(b, lx, lz, yawLocal = 0, mat = M.darkMetal, seat = M.red) {
  const g = new THREE.Group(); g.position.set(lx, FLOOR_Y, lz); g.rotation.y = yawLocal; b.group.add(g);
  b.box(0.62, 0.1, 0.62, seat, 0, 0.5, 0, { parent: g });
  b.box(0.62, 0.62, 0.08, seat, 0, 0.88, 0.3, { parent: g });
  b.add(new THREE.CylinderGeometry(0.05, 0.05, 0.42, 6), mat, 0, 0.26, 0, { parent: g });
  for (let i = 0; i < 5; i++) { const a = (i / 5) * 6.283; b.box(0.34, 0.04, 0.06, mat, Math.cos(a) * 0.17, 0.04, Math.sin(a) * 0.17, { parent: g, cast: false }).rotation.y = -a; }
  return g;
}

export function bookshelf(b, lx, lz, yawLocal, { w = 3.0, h = 2.8, rows = 4 } = {}) {
  const g = new THREE.Group(); g.position.set(lx, FLOOR_Y, lz); g.rotation.y = yawLocal; b.group.add(g);
  b.box(w, h, 0.5, M.woodDark, 0, h / 2, 0, { parent: g });
  b.box(w - 0.16, h - 0.16, 0.3, M.wood, 0, h / 2, 0.12, { parent: g, cast: false });
  const cols = ["#c0392b", "#2e6da4", "#d4a037", "#3c9a63", "#8e5ba8", "#e8e2d0", "#c86a3a"];
  const count = Math.floor((w - 0.3) / 0.12) * rows, inst = new THREE.InstancedMesh(new THREE.BoxGeometry(0.1, 1, 0.26), new THREE.MeshStandardMaterial({ roughness: 0.7 }), count), m = new THREE.Matrix4();
  let n = 0;
  for (let r = 0; r < rows; r++) {
    const y0 = 0.28 + r * ((h - 0.4) / rows);
    b.box(w - 0.1, 0.06, 0.34, M.woodDark, 0, y0 - 0.03, 0.14, { parent: g, cast: false });
    for (let i = 0; i < Math.floor((w - 0.3) / 0.12); i++) {
      const bh = 0.38 + Math.random() * 0.22;
      m.compose(v3(-w / 2 + 0.18 + i * 0.12, y0 + bh / 2, 0.16), new THREE.Quaternion().setFromEuler(new THREE.Euler(0, 0, (Math.random() - 0.5) * 0.05)), v3(1, bh, 1));
      inst.setMatrixAt(n, m); inst.setColorAt(n, new THREE.Color(cols[(i * 3 + r * 5) % cols.length])); n++;
    }
  }
  inst.count = n; g.add(inst); return g;
}

export function roundTable(b, lx, lz, r = 0.6, h = 0.95, mat = M.wood) {
  const g = new THREE.Group(); g.position.set(lx, FLOOR_Y, lz); b.group.add(g);
  b.add(new THREE.CylinderGeometry(r, r, 0.07, 14), mat, 0, h, 0, { parent: g });
  b.add(new THREE.CylinderGeometry(0.07, 0.1, h, 6), M.woodDark, 0, h / 2, 0, { parent: g });
  b.add(new THREE.CylinderGeometry(r * 0.5, r * 0.55, 0.05, 10), M.woodDark, 0, 0.03, 0, { parent: g });
  return g;
}

export function stool(b, lx, lz, y0 = FLOOR_Y, color = M.red) {
  const g = new THREE.Group(); g.position.set(lx, y0, lz); b.group.add(g);
  b.add(new THREE.CylinderGeometry(0.26, 0.26, 0.09, 10), color, 0, 0.5, 0, { parent: g });
  [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sz]) => b.box(0.05, 0.48, 0.05, M.woodDark, sx * 0.15, 0.25, sz * 0.15, { parent: g, cast: false }));
  return g;
}

export function mug(parent, x, y, z, color = M.white) {
  const g = new THREE.Group(); g.position.set(x, y, z); parent.add(g);
  const c = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.065, 0.15, 8), color); c.castShadow = true; g.add(c);
  const cocoa = new THREE.Mesh(new THREE.CircleGeometry(0.065, 8), new THREE.MeshStandardMaterial({ color: 0x4a2b1a, roughness: 0.4 })); cocoa.rotation.x = -Math.PI / 2; cocoa.position.y = 0.07; g.add(cocoa);
  const h = new THREE.Mesh(new THREE.TorusGeometry(0.05, 0.015, 5, 8, Math.PI), color); h.position.set(0.085, 0, 0); h.rotation.z = -Math.PI / 2; g.add(h);
  return g;
}

export function gearGeometry(r = 1, teeth = 12, thick = 0.25, hole = 0.25) {
  const parts = [new THREE.CylinderGeometry(r, r, thick, 24).rotateX(Math.PI / 2), new THREE.CylinderGeometry(hole * 0.0 + 0.001, 0.001, thick, 3).rotateX(Math.PI / 2)];
  const out = [parts[0]];
  for (let i = 0; i < teeth; i++) { const a = (i / teeth) * Math.PI * 2, t = new THREE.BoxGeometry(r * 0.32, r * 0.3, thick); t.translate(0, r + r * 0.1, 0); t.rotateZ(a); out.push(t); }
  const merged = mergeSimple(out); return merged;
}
function mergeSimple(list) {
  // tiny merge helper: concatenates non-indexed geometries (position+normal only)
  const arr = list.map((g) => (g.index ? g.toNonIndexed() : g));
  let n = 0; arr.forEach((g) => (n += g.attributes.position.count));
  const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3), uv = new Float32Array(n * 2); let o = 0;
  arr.forEach((g) => { pos.set(g.attributes.position.array, o * 3); nor.set(g.attributes.normal.array, o * 3); if (g.attributes.uv) uv.set(g.attributes.uv.array, o * 2); o += g.attributes.position.count; });
  const out = new THREE.BufferGeometry(); out.setAttribute("position", new THREE.BufferAttribute(pos, 3)); out.setAttribute("normal", new THREE.BufferAttribute(nor, 3)); out.setAttribute("uv", new THREE.BufferAttribute(uv, 2)); return out;
}

/** blinking LED panel (server rack front) — all in one tiny shader */
export function ledMaterial(U) {
  return new THREE.ShaderMaterial({
    uniforms: { uTime: U.time },
    vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: `uniform float uTime; varying vec2 vUv;
      float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
      void main(){ vec2 g = vec2(6.0, 22.0); vec2 id = floor(vUv * g); vec2 f = fract(vUv * g);
        float r = h(id); float on = step(0.5, fract(sin(uTime * (0.8 + r * 3.0) + r * 40.0) * 0.5 + 0.5 + r));
        float dot_ = smoothstep(0.42, 0.18, length(f - 0.5));
        vec3 col = r < 0.45 ? vec3(0.2, 1.0, 0.45) : (r < 0.75 ? vec3(1.0, 0.7, 0.15) : vec3(0.3, 0.7, 1.0));
        vec3 base = vec3(0.04, 0.045, 0.07);
        gl_FragColor = vec4(base + col * dot_ * (0.25 + 0.95 * on) * 1.6, 1.0); }`,
  });
}
