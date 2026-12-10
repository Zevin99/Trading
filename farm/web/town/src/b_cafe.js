// Cocoa Café — striped awning, patio tables with steaming mugs, counter, cosy benches.
import * as THREE from "three";
import { Building, FLOOR_Y, roundTable, stool, mug, tiled } from "./bcore.js";
import { BUILDINGS } from "./config.js";
import { M, shingle } from "./materials.js";

const COLS = ["#ffd27a", "#ff8a8a", "#ffe6a8", "#ffc2e1"];

export function buildCafe(ctx) {
  const b = new Building("cafe", BUILDINGS.cafe, ctx), { w, d } = b, H = 3.4;
  b.floor(); b.walls({ H, mat: M.wood });
  b.slab(-w / 2, w / 2, 0, 0.7, -d / 2 - 0.03, d / 2 + 0.03, tiled(M.stone, 10, 0.7), { cast: false }); // stone skirt
  b.doors2(3.1, 2.6);
  b.roof({ H, rise: 2.5, ov: 1.0, mat: shingle("#2f6d4a", "#1f4d34") });
  [-3.2, 3.2].forEach((x) => b.window("front", x, 1.85, 2.0, 1.7));
  [-2.2, 2.2].forEach((z) => { b.window("left", z, 1.9, 1.6, 1.6); b.window("right", z, 1.9, 1.6, 1.6); });
  b.window("back", -2.5, 1.9, 1.6, 1.6); b.window("back", 2.5, 1.9, 1.6, 1.6);
  b.chimney(3.2, -1.2, 2.6, 6.4, { smoke: 1.0, n: 22 });

  // striped awning over the patio + corner posts
  const aw = b.box(w + 0.8, 0.12, 2.3, M.candy, 0, H - 0.15, d / 2 + 1.0); aw.rotation.x = 0.33;
  [-1, 1].forEach((s) => { b.box(0.12, 2.9, 0.12, M.woodDark, s * (w / 2 + 0.25), 1.45, d / 2 + 2.0); });
  b.box(w + 0.8, 0.22, 0.1, M.snow, 0, H - 0.0, d / 2 + 0.2, { cast: false });
  b.sign("COCOA CAFÉ", 0, H - 0.72, d / 2 + 2.05, 3.4, 0.62, "#4b2a18", "#ffe0b0");
  b.string([[-5.4, 2.9, d / 2 + 2.2], [-2.6, 2.55, d / 2 + 2.2], [0, 2.65, d / 2 + 2.2], [2.6, 2.55, d / 2 + 2.2], [5.4, 2.9, d / 2 + 2.2]], COLS, 0.6, 0.3);
  b.string([[-w / 2 - 0.6, H + 0.05, d / 2 + 1.5], [0, H - 0.2, d / 2 + 1.5], [w / 2 + 0.6, H + 0.05, d / 2 + 1.5]], COLS, 0.7, 0.28);

  // interior: counter, espresso machine, shelves, two little tables
  b.rug(5, 3.2, 0, 0.6);
  b.box(6.2, 1.0, 0.9, M.woodDark, 0, FLOOR_Y + 0.5, -2.6); b.box(6.4, 0.08, 1.1, M.woodPale, 0, FLOOR_Y + 1.04, -2.6);
  b.box(0.9, 0.6, 0.5, M.metal, -1.6, FLOOR_Y + 1.38, -2.7); b.add(new THREE.CylinderGeometry(0.12, 0.12, 0.3, 8), M.metal, -1.3, FLOOR_Y + 1.28, -2.45, { cast: false });
  for (let i = 0; i < 4; i++) mug(b.group, 1.0 + i * 0.35, FLOOR_Y + 1.16, -2.45, i % 2 ? M.red : M.white);
  b.box(5.4, 0.08, 0.35, M.woodDark, 0, 2.5, -d / 2 + 0.5); b.box(5.4, 0.08, 0.35, M.woodDark, 0, 1.9, -d / 2 + 0.5);
  for (let i = 0; i < 9; i++) { b.add(new THREE.CylinderGeometry(0.1, 0.1, 0.3, 7), M.plain([0xe8c9a0, 0xc0392b, 0x2e6da4][i % 3]), -2.4 + i * 0.6, 2.7, -d / 2 + 0.5, { cast: false }); }
  b.sign("HOT COCOA ★ 5 pts", 3.0, 2.6, -d / 2 + 0.28, 2.0, 0.9, "#222", "#ffd36b");
  [-3.0, 3.0].forEach((tx, ti) => {
    roundTable(b, tx, 0.4, 0.62, 0.8); mug(b.group, tx + 0.1, FLOOR_Y + 0.88, 0.4);
    stool(b, tx - 0.95, 0.4); stool(b, tx + 0.95, 0.4);
    b.spot(`in${ti * 2}`, tx - 0.95, 0.4, Math.PI / 2, { kind: "sit", pose: "sip", seatH: 0.5, tags: ["idle", "thinking"], via: [[tx, 2.3]] });
    b.spot(`in${ti * 2 + 1}`, tx + 0.95, 0.4, -Math.PI / 2, { kind: "sit", pose: "sip", seatH: 0.5, tags: ["idle", "thinking"], via: [[tx, 2.3]] });
  });
  b.spot("counter0", -0.8, -1.35, Math.PI, { pose: "sip", tags: ["idle", "thinking"], via: [[0, 1.2]] });
  b.spot("counter1", 1.4, -1.35, Math.PI, { pose: "sip", tags: ["idle", "thinking"], via: [[0, 1.2]] });
  b.light(0, 2.7, 0.2, 0xffb26b, 170, 17);
  b.light(0, 2.4, d / 2 + 2.0, 0xffc27a, 90, 12);

  // patio: tables with steaming mugs, stools
  [-4.6, 4.6].forEach((tx, ti) => {
    const lz = d / 2 + 1.5;
    roundTable(b, tx, lz, 0.62, 0.8).position.y = 0.1; mug(b.group, tx + 0.12, 0.1 + 0.88, lz); mug(b.group, tx - 0.2, 0.1 + 0.88, lz + 0.2, M.red);
    const p = b.wp(tx + 0.12, 1.1, lz); ctx.fx.smoke.add(p.x, p.y, p.z, 0.26, 8);
    stool(b, tx - 0.95, lz, 0.1); stool(b, tx + 0.95, lz, 0.1);
    b.spot(`patio${ti * 2}`, tx - 0.95, lz, Math.PI / 2, { kind: "sit", pose: "sip", seatH: 0.5, tags: ["idle", "thinking"], outside: true, y: 0.1 });
    b.spot(`patio${ti * 2 + 1}`, tx + 0.95, lz, -Math.PI / 2, { kind: "sit", pose: "sip", seatH: 0.5, tags: ["idle", "thinking"], outside: true, y: 0.1 });
    ctx.world.obstacles.push({ ...(() => { const q = b.wp(tx, 0, lz); return { x: q.x, z: q.z }; })(), r: 1.5 });
  });
  return b;
}
