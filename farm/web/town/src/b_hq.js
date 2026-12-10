// North Pole HQ — the AI office: glass-and-timber lodge, glowing dual-monitor desks, blinking
// server racks wrapped in fairy lights, a holographic conference table, a fireplace.
import * as THREE from "three";
import { Building, FLOOR_Y, workstation, chair, ledMaterial, tiled } from "./bcore.js";
import { BUILDINGS } from "./config.js";
import { M, shingle } from "./materials.js";
import { U } from "./lighting.js";
import { hologramMaterial } from "./fx.js";
import { holoGridTex } from "./textures.js";
import { wrapPi } from "./util.js";

const COLS = ["#ffd27a", "#ff6b6b", "#6ad0ff", "#7cf29a", "#ffb0e6"];

export function buildHQ(ctx) {
  const b = new Building("hq", BUILDINGS.hq, ctx), { w, d } = b, H = 4.6;
  const wall = M.wood;

  b.floor(); b.rug(8.5, 6.0, 0, 0.8);
  b.walls({ H, mat: wall, front: false });
  // glass-and-timber front: stone base, timber posts, tinted glass panes
  const gap = 1.3, posts = [-10.8, -7.2, -3.6, -gap - 0.2, gap + 0.2, 3.6, 7.2, 10.8];
  b.slab(-w / 2, -gap, 0, 0.9, d / 2 - 0.4, d / 2, tiled(M.stone, 10, 0.9));
  b.slab(gap, w / 2, 0, 0.9, d / 2 - 0.4, d / 2, tiled(M.stone, 10, 0.9));
  posts.forEach((x) => b.box(0.34, H, 0.5, M.woodDark, x, H / 2, d / 2 - 0.2));
  for (let i = 0; i < posts.length - 1; i++) {
    if (posts[i] === -gap - 0.2) continue; // door bay
    const x0 = posts[i] + 0.17, x1 = posts[i + 1] - 0.17;
    b.slab(x0, x1, 0.9, 4.15, d / 2 - 0.12, d / 2 - 0.06, M.glassTint, { cast: false });
    b.slab(x0, x1, 2.5, 2.58, d / 2 - 0.2, d / 2 - 0.0, M.woodDark, { cast: false }); // transom
  }
  b.slab(-w / 2, w / 2, 4.15, H, d / 2 - 0.4, d / 2, tiled(M.woodDark, 20, 0.5));
  b.doors2(3.1, 2.6);
  b.sign("NORTH POLE HQ", 0, 5.2, d / 2 + 0.3, 5.6, 0.95, "#3d2a1a", "#ffe9a8");
  b.roof({ H, rise: 3.4, ov: 1.3, mat: shingle("#9b2c2c", "#6e1f1f") });

  // windows (back wall + side walls)
  [-7.5, -2.5, 2.5, 7.5].forEach((x) => b.window("back", x, 2.7, 1.9, 1.9));
  b.window("left", -3.2, 2.5, 1.6, 1.8); b.window("left", 4.6, 2.5, 1.6, 1.8); b.window("right", 3.8, 2.5, 1.6, 1.8);

  // eave fairy lights + icicle drops
  b.string([[-12.2, 4.7, 7.5], [-6, 4.35, 7.5], [0, 4.45, 7.5], [6, 4.35, 7.5], [12.2, 4.7, 7.5]], COLS, 0.7, 0.34);
  for (let x = -11.6; x <= 11.6; x += 1.25) ctx.fx.glow.add(...b.wp(x, 4.3 - Math.random() * 0.4, 7.52).toArray(), COLS[Math.floor(Math.random() * 5)], 0.25, 0);
  b.string([[-12.2, 4.7, -7.5], [0, 4.4, -7.5], [12.2, 4.7, -7.5]], COLS, 0.8, 0.28);
  b.chimney(-9.7, 2.0, 3.0, 8.9, { smoke: 1.3, n: 34 });
  b.chimney(6.8, -2.8, 3.0, 8.4, { smoke: 1.0, n: 26 });

  /* ── interior ── */
  const desks = [[-7.5, "#f59e0b", 0], [-3.0, "#8b5cf6", 1], [3.0, "#60a5fa", 2], [7.5, "#ec4899", 0]];
  desks.forEach(([lx, hue, v], i) => {
    workstation(b, lx, -4.3, { hue, variant: v, lamp: i % 2 === 0 });
    const sgn = lx < 0 ? -1 : 1;
    b.spot(`desk${i}`, lx, -2.95, Math.PI, { kind: "desk", pose: "type", seatH: 0.52, tags: ["working"], via: [[sgn * 5.4, 3.2], [sgn * 5.4, -1.2], [lx, -1.8]], desk: i });
  });

  // holographic conference table
  const tc = { x: 0, z: 0.8 };
  b.add(new THREE.CylinderGeometry(2.0, 2.0, 0.1, 28), M.woodPale, tc.x, FLOOR_Y + 0.9, tc.z);
  b.add(new THREE.CylinderGeometry(0.4, 0.7, 0.9, 12), M.darkMetal, tc.x, FLOOR_Y + 0.45, tc.z);
  const emitter = b.add(new THREE.CylinderGeometry(0.62, 0.62, 0.04, 20), new THREE.MeshStandardMaterial({ color: 0x0b2a2a, emissive: 0x57ffd9, emissiveIntensity: 1.6 }), tc.x, FLOOR_Y + 0.97, tc.z, { cast: false });
  ctx.lighting.addEmissive(emitter.material, 1.6, "const");
  const holoMat = hologramMaterial("#7cf5d0"), holo = new THREE.Group(); holo.position.set(tc.x, FLOOR_Y + 2.05, tc.z); b.group.add(holo);
  holo.add(new THREE.Mesh(new THREE.IcosahedronGeometry(0.6, 1), holoMat));
  holo.add(new THREE.Mesh(new THREE.TorusGeometry(0.95, 0.025, 6, 40), holoMat));
  const ring2 = new THREE.Mesh(new THREE.TorusGeometry(0.8, 0.02, 6, 40), holoMat); ring2.rotation.x = 1.2; holo.add(ring2);
  const beam = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.62, 1.0, 16, 1, true), holoMat); beam.position.y = -0.55; holo.add(beam);
  b.anim.push((dt, t) => { holo.rotation.y = t * 0.7; ring2.rotation.z = t * 1.4; holo.position.y = FLOOR_Y + 2.05 + Math.sin(t * 1.6) * 0.06; });
  b.light(0, 2.7, 0.8, 0x7cf5d0, 70, 9);
  for (let k = 0; k < 6; k++) {
    const a = Math.PI / 6 + k * (Math.PI / 3), sx = tc.x + Math.cos(a) * 2.6, sz = tc.z + Math.sin(a) * 2.6, yaw = Math.atan2(tc.x - sx, tc.z - sz);
    chair(b, sx, sz, yaw + Math.PI, M.darkMetal, M.green);
    const via = []; const diff = wrapPi(a - Math.PI / 2), steps = Math.max(1, Math.ceil(Math.abs(diff) / (Math.PI / 4)));
    if (Math.abs(diff) > 0.3) for (let i = 1; i <= steps; i++) { const aa = Math.PI / 2 + diff * (i / steps); via.push([tc.x + Math.cos(aa) * 4.5, tc.z + Math.sin(aa) * 4.5]); }
    b.spot(`meet${k}`, sx, sz, yaw, { kind: "sit", pose: "meet", seatH: 0.52, tags: ["collab", "thinking"], via });
  }

  // server racks along the right wall, wrapped in fairy lights
  const led = ledMaterial(U);
  [-4.6, -3.4, -2.2, -1.0].forEach((z, i) => {
    b.box(0.95, 2.55, 1.0, M.darkMetal, 10.25, FLOOR_Y + 1.28, z);
    const p = b.add(new THREE.PlaneGeometry(0.82, 2.25), led, 9.76, FLOOR_Y + 1.3, z, { cast: false }); p.rotation.y = -Math.PI / 2;
    for (let k = 0; k < 20; k++) ctx.fx.glow.add(...b.wp(9.66, FLOOR_Y + 0.2 + k * 0.12, z + Math.sin(k * 1.25 + i) * 0.42).toArray(), COLS[(k + i) % 5], 0.17, 0);
  });
  b.light(9.0, 2.6, -2.8, 0x66aaff, 60, 8);

  // fireplace (left wall) + stockings + mantel
  b.box(1.0, 3.4, 3.2, M.stone, -10.1, FLOOR_Y + 1.7, 2.0);
  b.box(0.3, 1.4, 1.8, new THREE.MeshStandardMaterial({ color: 0x120a08, roughness: 1 }), -9.55, FLOOR_Y + 0.8, 2.0, { cast: false });
  b.box(1.2, 0.18, 3.6, M.woodDark, -9.95, FLOOR_Y + 2.05, 2.0);
  const flames = [0, 1, 2].map((i) => b.add(new THREE.ConeGeometry(0.32 - i * 0.05, 0.9 + i * 0.1, 6), i === 1 ? M.fireYellow : M.fireOrange, -9.85, FLOOR_Y + 0.7, 1.5 + i * 0.5, { cast: false }));
  b.add(new THREE.CylinderGeometry(0.1, 0.1, 1.6, 6), M.woodDark, -9.85, FLOOR_Y + 0.3, 2.0, { cast: false }).rotation.x = Math.PI / 2;
  [1.2, 2.0, 2.8].forEach((z, i) => { b.box(0.14, 0.55, 0.3, i % 2 ? M.green : M.red, -9.35, FLOOR_Y + 1.75, z, { cast: false }); b.box(0.16, 0.12, 0.34, M.white, -9.35, FLOOR_Y + 2.0, z, { cast: false }); });
  b.add(new THREE.TorusGeometry(0.55, 0.12, 8, 18), M.green, -9.55, FLOOR_Y + 3.0, 2.0, { cast: false, ry: Math.PI / 2 });
  const fl = b.light(-9.0, 1.2, 2.0, 0xff8c3a, 170, 14, 0.35);
  b.anim.push((dt, t) => flames.forEach((f, i) => { const k = 0.85 + 0.3 * Math.sin(t * 9 + i * 2) * Math.sin(t * 5 + i); f.scale.set(1, k, 1); f.position.y = FLOOR_Y + 0.25 + (0.9 + i * 0.1) * k * 0.5; }));
  b.spot("fire0", -8.7, 0.6, -Math.PI / 2, { pose: "warm", tags: ["thinking", "idle"], via: [[-5.6, 3.4]] });
  b.spot("fire1", -8.7, 3.5, -Math.PI / 2, { pose: "warm", tags: ["thinking", "idle"], via: [[-5.6, 3.4]] });

  // interior christmas tree (front-left corner) + presents
  const t = new THREE.Group(); t.position.set(-9.4, FLOOR_Y, 5.0); b.group.add(t);
  [1.0, 0.8, 0.6].forEach((r, i) => b.add(new THREE.ConeGeometry(r, 1.2, 8), M.green, 0, 0.7 + i * 0.75, 0, { parent: t }));
  b.add(new THREE.OctahedronGeometry(0.13, 0), M.starGold, 0, 2.95, 0, { parent: t, cast: false });
  for (let k = 0; k < 24; k++) { const f = k / 24, a = f * 18, r = 0.95 * (1 - f) + 0.1; ctx.fx.glow.add(...b.wp(-9.4 + Math.cos(a) * r, FLOOR_Y + 0.5 + f * 2.3, 5.0 + Math.sin(a) * r).toArray(), COLS[k % 5], 0.2, 0); }
  b.box(0.5, 0.4, 0.5, M.red, -8.4, FLOOR_Y + 0.2, 5.4); b.box(0.4, 0.3, 0.4, M.plain(0x2f6db5), -10.2, FLOOR_Y + 0.15, 5.3);

  // pendant lamps + wall garland
  [-5.5, 5.5].forEach((x) => { b.add(new THREE.CylinderGeometry(0.02, 0.02, 1.0, 4), M.darkMetal, x, H - 0.5, 0.8, { cast: false }); b.add(new THREE.ConeGeometry(0.4, 0.3, 10), M.lamp, x, H - 1.1, 0.8, { cast: false }); });
  b.light(-5.5, 3.6, 1.0, 0xffc27a, 210, 22); b.light(5.5, 3.6, 1.0, 0xffc27a, 210, 22);
  b.light(0, 3.3, -4.0, 0xffd9a0, 120, 14);

  /* ── holographic whiteboard outside (thinking agents pace in front of it) ── */
  const bw = new THREE.Group(); bw.position.set(-8, 0, d / 2 + 3.0); b.group.add(bw);
  [-2.3, 2.3].forEach((x) => { b.box(0.14, 2.7, 0.14, M.darkMetal, x, 1.35, 0, { parent: bw }); b.add(new THREE.CylinderGeometry(0.34, 0.4, 0.14, 10), M.darkMetal, x, 0.07, 0, { parent: bw }); });
  const boardTex = (() => { const cv = document.createElement("canvas"); cv.width = 512; cv.height = 288; const g = cv.getContext("2d");
    g.fillStyle = "rgba(20,70,80,.55)"; g.fillRect(0, 0, 512, 288); g.strokeStyle = "rgba(160,255,230,.9)"; g.lineWidth = 3; g.strokeRect(6, 6, 500, 276);
    g.fillStyle = "#b9fff0"; g.font = "bold 26px system-ui"; g.fillText("SANTA'S PIPELINE", 22, 44);
    ["Plan", "Research", "Build", "Wrap", "QA", "Ship"].forEach((s, i) => { const x = 22 + i * 82; g.strokeStyle = "#7cf5d0"; g.strokeRect(x, 80, 70, 40); g.fillStyle = "#e8fffa"; g.font = "15px system-ui"; g.fillText(s, x + 8, 106); if (i < 5) { g.beginPath(); g.moveTo(x + 70, 100); g.lineTo(x + 82, 100); g.stroke(); } });
    g.strokeStyle = "#ffd36b"; g.lineWidth = 2; g.beginPath(); g.moveTo(24, 230); for (let i = 1; i < 12; i++) g.lineTo(24 + i * 40, 230 - Math.sin(i * 0.9) * 50 - i * 6); g.stroke();
    for (let i = 0; i < 5; i++) { g.fillStyle = "rgba(160,255,230,.6)"; g.fillRect(24, 140 + i * 9, 80 + Math.random() * 220, 4); }
    const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; return t; })();
  const boardMat = new THREE.MeshBasicMaterial({ map: boardTex, transparent: true, opacity: 0.88, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending, fog: false });
  const board = b.add(new THREE.PlaneGeometry(4.4, 2.5), boardMat, 0, 1.9, 0, { parent: bw, cast: false });
  b.anim.push((dt, t) => { board.position.y = 1.9 + Math.sin(t * 1.3) * 0.04; boardMat.opacity = 0.78 + 0.1 * Math.sin(t * 7); });
  ctx.fx.glow.add(...b.wp(-8, 1.9, d / 2 + 3.0).toArray(), "#7cf5d0", 4.5, 1);
  b.spot("board", -8, d / 2 + 2.0, 0, { outside: true, kind: "pace", pose: "think", tags: ["thinking"], meta: { a: b.wp(-10.2, 0.1, d / 2 + 2.1), b: b.wp(-5.8, 0.1, d / 2 + 2.1) } });
  b.boardWorld = b.wp(-8, 1.6, d / 2 + 3.0);

  b.deskCount = desks.length;
  return b;
}
