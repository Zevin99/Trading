// Town Square: the giant Christmas tree, the firepit with benches, gifts and a signpost.
import * as THREE from "three";
import { PLAZA, FIREPIT, TREE_POS } from "./config.js";
import { M } from "./materials.js";
import { R, TAU } from "./util.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

const v3 = (x, y, z) => new THREE.Vector3(x, y, z);
const face = (fx, fz, tx, tz) => Math.atan2(tx - fx, tz - fz); // yaw so +z looks from f toward t

export function buildSquare({ scene, lighting, fx, world }) {
  const S = { group: new THREE.Group(), spots: [], update: () => {} };
  const G = S.group; scene.add(G);
  const add = (geo, mat, x = 0, y = 0, z = 0, o = {}) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = o.cast !== false; m.receiveShadow = true; (o.parent || G).add(m); return m; };

  /* ── giant Christmas tree ── */
  const tg = new THREE.Group(); tg.position.set(TREE_POS.x, 0.14, TREE_POS.z); G.add(tg);
  add(new THREE.CylinderGeometry(0.45, 0.6, 1.6, 8), M.woodDark, 0, 0.8, 0, { parent: tg });
  const tiers = 6, treeGreen = new THREE.MeshStandardMaterial({ color: 0x1d6a40, roughness: 0.85, flatShading: true });
  const radii = [3.2, 2.7, 2.25, 1.8, 1.35, 0.9], tierY = [];
  radii.forEach((r, i) => {
    const h = 2.1, base = 1.0 + i * 1.55; tierY.push([base, h, r]);
    add(new THREE.ConeGeometry(r, h, 10), treeGreen, 0, base + h / 2, 0, { parent: tg });
    add(new THREE.ConeGeometry(r * 0.58, h * 0.5, 10), M.snow, 0, base + h - h * 0.25 + 0.03, 0, { parent: tg, cast: false });
  });
  const topY = 1.0 + 5 * 1.55 + 2.1; // apex
  // ornaments (instanced, coloured, reflective)
  const orn = new THREE.InstancedMesh(new THREE.SphereGeometry(0.17, 10, 8), new THREE.MeshStandardMaterial({ roughness: 0.22, metalness: 0.7 }), 96), mm = new THREE.Matrix4();
  const ornCols = ["#e63946", "#ffd166", "#4ea8ff", "#f4f4f8", "#ff7bb0", "#7cf5a8"];
  for (let i = 0; i < 96; i++) {
    const ti = Math.floor(R() * tiers), [base, h, r] = tierY[ti], f = 0.12 + R() * 0.7, y = base + f * h * 0.92, rr = r * (1 - f) * 0.97 + 0.1, a = R() * TAU;
    mm.makeTranslation(Math.cos(a) * rr, y, Math.sin(a) * rr); orn.setMatrixAt(i, mm); orn.setColorAt(i, new THREE.Color(ornCols[i % ornCols.length]));
  }
  orn.castShadow = true; tg.add(orn);
  // gold garland helix + fairy-light helix
  const helix = (turns, y0, y1, r0, r1, n, phase = 0) => { const pts = []; for (let i = 0; i <= n; i++) { const f = i / n; pts.push(v3(Math.cos(phase + f * turns * TAU) * (r0 + (r1 - r0) * f), y0 + (y1 - y0) * f, Math.sin(phase + f * turns * TAU) * (r0 + (r1 - r0) * f))); } return pts; };
  tg.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(helix(5.2, 1.5, topY - 0.8, 3.25, 0.35, 120)), 220, 0.075, 5), M.gold));
  const lightCols = ["#ffd27a", "#ff5d73", "#6ad0ff", "#7cf29a", "#ffb0e6", "#fff1c1"];
  helix(6.4, 1.3, topY - 0.5, 3.15, 0.25, 90, 1.1).forEach((p, i) => fx.glow.add(TREE_POS.x + p.x, 0.14 + p.y, TREE_POS.z + p.z, lightCols[i % lightCols.length], 0.42, 0));
  // star
  const sh = new THREE.Shape(); for (let i = 0; i < 10; i++) { const a = (i / 10) * TAU + Math.PI / 2, r = i % 2 ? 0.38 : 0.95; i ? sh.lineTo(Math.cos(a) * r, Math.sin(a) * r) : sh.moveTo(Math.cos(a) * r, Math.sin(a) * r); }
  const star = new THREE.Mesh(new THREE.ExtrudeGeometry(sh, { depth: 0.28, bevelEnabled: true, bevelThickness: 0.06, bevelSize: 0.06, bevelSegments: 1 }), M.starGold);
  star.position.set(0, topY + 0.7, -0.14); star.castShadow = false; const starPivot = new THREE.Group(); starPivot.position.set(0, 0, 0); starPivot.add(star); tg.add(starPivot);
  lighting.addEmissive(M.starGold, 2.2, "const");
  fx.glow.add(TREE_POS.x, 0.14 + topY + 0.75, TREE_POS.z, "#ffd36a", 7.5, 2);
  lighting.addPoint(new THREE.PointLight(0xffc77a, 1, 46, 2), 520).position.set(TREE_POS.x, 6, TREE_POS.z);
  // presents around the base
  const gc = ["#c8242f", "#2f6db5", "#e0a526", "#2f9e6a", "#9b59b6", "#e86a92"];
  for (let i = 0; i < 11; i++) {
    const a = (i / 11) * TAU + R() * 0.4, rr = 3.6 + R() * 1.1, s = 0.45 + R() * 0.55, c = new THREE.Color(gc[i % gc.length]), y = 0.14;
    const b = add(new THREE.BoxGeometry(s, s * (0.7 + R() * 0.5), s), new THREE.MeshStandardMaterial({ color: c, roughness: 0.55 }), TREE_POS.x + Math.cos(a) * rr, y + s * 0.4, TREE_POS.z + Math.sin(a) * rr); b.rotation.y = R() * 3;
    add(new THREE.BoxGeometry(s * 1.04, s * 0.2, s * 0.14), M.gold, 0, 0, 0, { parent: b, cast: false }).position.y = 0.0;
    add(new THREE.BoxGeometry(s * 0.14, s * 0.2, s * 1.04), M.gold, 0, 0, 0, { parent: b, cast: false });
  }
  world.obstacles.push({ x: TREE_POS.x, z: TREE_POS.z, r: 3.6 });
  S.treeCenter = v3(TREE_POS.x, 0, TREE_POS.z);

  /* ── firepit ── */
  const fg = new THREE.Group(); fg.position.set(FIREPIT.x, 0.14, FIREPIT.z); G.add(fg);
  for (let i = 0; i < 11; i++) { const a = (i / 11) * TAU; const st = add(new THREE.DodecahedronGeometry(0.34, 0), M.stoneWarm, Math.cos(a) * 1.05, 0.2, Math.sin(a) * 1.05, { parent: fg }); st.scale.set(1, 0.75, 1.1); st.rotation.y = R() * 3; }
  add(new THREE.CylinderGeometry(0.85, 0.9, 0.12, 12), M.darkMetal, 0, 0.06, 0, { parent: fg });
  for (let i = 0; i < 4; i++) { const l = add(new THREE.CylinderGeometry(0.09, 0.09, 1.3, 6), M.woodDark, 0, 0.28, 0, { parent: fg }); l.rotation.z = Math.PI / 2; l.rotation.y = (i / 4) * Math.PI; }
  const flames = [[0.5, 1.5, 0xff, 0], [0.38, 1.15, 1, 0.22], [0.34, 1.0, 1, -0.2], [0.26, 0.8, 2, 0.05]].map(([r, h, k, off], i) => {
    const m = add(new THREE.ConeGeometry(r, h, 6), k === 2 ? M.fireYellow : M.fireOrange, off, 0.35 + h / 2, i === 1 ? 0.12 : (i === 2 ? -0.1 : 0), { parent: fg, cast: false });
    m.userData = { h, base: 0.35 + h / 2, ph: i * 1.7 }; return m;
  });
  lighting.addPoint(new THREE.PointLight(0xff8a3a, 1, 28, 2), 190, 0.35).position.set(FIREPIT.x, 1.5, FIREPIT.z);
  fx.glow.add(FIREPIT.x, 1.3, FIREPIT.z, "#ff9a4a", 5.2, 1);
  world.obstacles.push({ x: FIREPIT.x, z: FIREPIT.z, r: 1.5 });
  // benches facing the fire (away from the tree so they don't block the stroll ring)
  const awayAng = Math.atan2(FIREPIT.z - TREE_POS.z, FIREPIT.x - TREE_POS.x);
  [-1.15, 0, 1.15].forEach((da, bi) => {
    const a = awayAng + da, bx = FIREPIT.x + Math.cos(a) * 3.0, bz = FIREPIT.z + Math.sin(a) * 3.0, yaw = face(bx, bz, FIREPIT.x, FIREPIT.z);
    const b = new THREE.Group(); b.position.set(bx, 0.14, bz); b.rotation.y = yaw; G.add(b);
    add(new THREE.BoxGeometry(2.1, 0.1, 0.55), M.wood, 0, 0.5, 0, { parent: b }); add(new THREE.BoxGeometry(2.1, 0.5, 0.08), M.wood, 0, 0.85, -0.25, { parent: b });
    [-0.9, 0.9].forEach((lx) => add(new THREE.BoxGeometry(0.1, 0.5, 0.5), M.woodDark, lx, 0.25, 0, { parent: b }));
    add(new THREE.BoxGeometry(2.14, 0.06, 0.6), M.snow, 0, 1.0, -0.25, { parent: b, cast: false }).scale.set(1, 0.6, 0.2);
    world.obstacles.push({ x: bx, z: bz, r: 1.2 });
    [-0.5, 0.5].forEach((o, si) => {
      const px = bx + Math.cos(yaw) * o, pz = bz - Math.sin(yaw) * o;
      S.spots.push({ id: `square.bench${bi}.${si}`, loc: "square", kind: "sit", pose: "sip", seatH: 0.5, pos: v3(px, 0.14, pz), yaw, tags: ["idle", "thinking"], building: null });
    });
  });
  // standing spots around the fire (warm hands)
  for (let i = 0; i < 4; i++) {
    const a = awayAng + Math.PI * 0.5 + (i - 1.5) * 0.95 + Math.PI, x = FIREPIT.x + Math.cos(a + 0.2) * 2.2, z = FIREPIT.z + Math.sin(a + 0.2) * 2.2;
    if (Math.hypot(x - TREE_POS.x, z - TREE_POS.z) < 4.4) continue;
    S.spots.push({ id: `square.fire${i}`, loc: "square", kind: "stand", pose: "warm", pos: v3(x, 0.14, z), yaw: face(x, z, FIREPIT.x, FIREPIT.z), tags: ["thinking", "idle"], building: null });
  }
  // stroll ring + tree-gazing spots
  S.stroll = { cx: TREE_POS.x, cz: TREE_POS.z, r: 6.0 };
  S.spots.push({ id: "square.stroll", loc: "square", kind: "stroll", pose: "walk", ring: S.stroll, pos: v3(TREE_POS.x + 6, 0.14, TREE_POS.z), yaw: 0, tags: ["idle"], building: null });
  for (let i = 0; i < 3; i++) {
    const a = 0.6 + i * 1.8, x = TREE_POS.x + Math.cos(a) * 5.4, z = TREE_POS.z + Math.sin(a) * 5.4;
    if (Math.hypot(x - FIREPIT.x, z - FIREPIT.z) < 3) continue;
    S.spots.push({ id: `square.tree${i}`, loc: "square", kind: "stand", pose: "gaze", pos: v3(x, 0.14, z), yaw: face(x, z, TREE_POS.x, TREE_POS.z), tags: ["idle"], building: null });
  }

  /* ── signpost ── */
  const sp = new THREE.Group(); sp.position.set(4.6, 0.14, 8.0); G.add(sp);
  add(new THREE.CylinderGeometry(0.1, 0.12, 3.4, 6), M.woodDark, 0, 1.7, 0, { parent: sp });
  const boards = [["HQ ▲", 0.2, 0xc8242f], ["Foundry ▶", -0.1, 0x2f6db5], ["Café ▶", 0.1, 0xe0a526], ["◀ Archive", -0.2, 0x2f9e6a], ["Tower ▼", 0.05, 0x9b59b6]];
  boards.forEach(([txt, rot, col], i) => {
    const cv = document.createElement("canvas"); cv.width = 256; cv.height = 64; const g = cv.getContext("2d");
    g.fillStyle = "#" + col.toString(16).padStart(6, "0"); g.fillRect(0, 0, 256, 64); g.strokeStyle = "#f6f0e0"; g.lineWidth = 5; g.strokeRect(3, 3, 250, 58);
    g.fillStyle = "#fff"; g.font = "bold 34px system-ui,sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(txt, 128, 34);
    const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace;
    const b = add(new THREE.BoxGeometry(1.5, 0.38, 0.06), new THREE.MeshStandardMaterial({ map: t, roughness: 0.7 }), 0.0, 3.05 - i * 0.46, 0.1, { parent: sp });
    b.rotation.y = rot;
  });
  add(new THREE.ConeGeometry(0.28, 0.3, 6), M.snow, 0, 3.5, 0, { parent: sp });
  world.obstacles.push({ x: 4.6, z: 8.0, r: 0.5 });

  S.update = (dt, t) => {
    flames.forEach((f) => { const k = 0.85 + 0.3 * Math.sin(t * 9 + f.userData.ph) * Math.sin(t * 5.3 + f.userData.ph * 2); f.scale.set(1 + 0.12 * Math.sin(t * 11 + f.userData.ph), k, 1 + 0.12 * Math.cos(t * 10 + f.userData.ph)); f.position.y = 0.35 + (f.userData.h * k) / 2; });
    starPivot.rotation.y = t * 0.8;
    if (fx.bursts && Math.random() < dt * 5) fx.bursts.trail(v3(FIREPIT.x, 1.6, FIREPIT.z), "#ff9a3a", 1);
  };
  return S;
}
