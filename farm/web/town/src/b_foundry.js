// Toy / Code Foundry — brick workshop with a glowing forge, big turning gears on the façade,
// chunky chimneys, and the output hatch of the gift conveyor.
import * as THREE from "three";
import { Building, FLOOR_Y, workstation, gearGeometry, tiled } from "./bcore.js";
import { BUILDINGS } from "./config.js";
import { M, shingle } from "./materials.js";

const COLS = ["#ffb347", "#ff6b6b", "#ffe6a8", "#7ad7ff"];

export function buildFoundry(ctx) {
  const b = new Building("foundry", BUILDINGS.foundry, ctx), { w, d } = b, H = 4.4;
  b.floor(new THREE.MeshStandardMaterial({ color: 0x4a4658, roughness: 0.9 }));
  b.walls({ H, mat: M.brick });
  // output hatch (right of the door) — cut visually with a dark frame + flap
  b.box(1.3, 1.1, 0.5, new THREE.MeshStandardMaterial({ color: 0x0c0a10 }), 4.5, FLOOR_Y + 1.0, d / 2 - 0.12, { cast: false });
  b.box(1.5, 0.12, 0.6, M.darkMetal, 4.5, FLOOR_Y + 1.62, d / 2 - 0.1); b.box(1.5, 0.12, 0.6, M.darkMetal, 4.5, FLOOR_Y + 0.42, d / 2 - 0.1);
  b.doors2(3.1, 2.6);
  // shed roof with sawtooth look: one big slope + snow
  b.roof({ H, rise: 2.0, ov: 0.8, mat: shingle("#4a4f6a", "#33374d") });
  b.sign("TOY & CODE FOUNDRY", 0, 5.1, d / 2 + 0.3, 5.0, 0.8, "#2a2d3a", "#ffb347");
  [-4.2, -1.5].forEach((x) => b.window("front", x, 2.3, 1.4, 1.2));
  [-3, 0, 3].forEach((z) => b.window("left", z, 2.4, 1.2, 1.2));
  b.window("back", -3.5, 2.4, 1.4, 1.2); b.window("back", 3.5, 2.4, 1.4, 1.2);
  b.string([[-w / 2 - 0.5, H + 0.1, d / 2 + 0.9], [0, H - 0.3, d / 2 + 0.9], [w / 2 + 0.5, H + 0.1, d / 2 + 0.9]], COLS, 0.7, 0.3);
  b.chimney(-3.0, -2.0, 3.0, 8.2, { smoke: 1.5, n: 40 });
  b.chimney(0.2, -3.2, 3.0, 8.9, { smoke: 1.7, n: 44 });

  // turning gears on the façade + roof
  const gearMat = new THREE.MeshStandardMaterial({ color: 0xc9923a, roughness: 0.35, metalness: 0.85 });
  const gears = [];
  [[-4.4, 6.3, 1.25, 12, 1], [-2.1, 5.55, 0.8, 9, -1], [-5.8, 4.9, 0.7, 8, -1]].forEach(([x, y, r, teeth, dir]) => {
    const g = b.add(gearGeometry(r, teeth, 0.28), gearMat, x, y, d / 2 + 0.35, { cast: true }); gears.push({ g, dir, sp: 0.5 / r });
  });
  const big = b.add(gearGeometry(1.8, 14, 0.4), new THREE.MeshStandardMaterial({ color: 0x8a5a24, roughness: 0.5, metalness: 0.55 }), 3.5, H + 2.4, 0.2); big.rotation.y = 0; gears.push({ g: big, dir: 1, sp: 0.25 });
  b.anim.push((dt, t) => gears.forEach((q) => { q.g.rotation.z += dt * q.dir * q.sp; }));

  /* interior */
  b.rug(5, 2.5, -1.5, 2);
  // forge / furnace at the back
  b.box(3.6, 2.4, 1.6, M.stone, 0, FLOOR_Y + 1.2, -d / 2 + 1.0);
  const fireMat = new THREE.MeshStandardMaterial({ color: 0xff9a3a, emissive: 0xff6a00, emissiveIntensity: 2.8 });
  ctx.lighting.addEmissive(fireMat, 2.8, "const");
  b.box(1.9, 1.0, 0.2, fireMat, 0, FLOOR_Y + 0.8, -d / 2 + 1.85, { cast: false });
  b.box(0.5, 1.2, 0.5, M.stone, 0, FLOOR_Y + 3.0, -d / 2 + 0.9);
  const fl = b.light(0, 1.5, -d / 2 + 2.3, 0xff7a2a, 260, 16, 0.4);
  ctx.fx.glow.add(...b.wp(0, FLOOR_Y + 0.9, -d / 2 + 2.0).toArray(), "#ff9a3a", 4.6, 1);
  b.box(0.9, 0.5, 0.5, M.darkMetal, 2.2, FLOOR_Y + 0.5, -2.2); b.box(0.4, 0.3, 0.7, M.darkMetal, 2.2, FLOOR_Y + 0.9, -2.2); // anvil
  // coder desks (left wall side)
  workstation(b, -4.4, -3.9, { hue: "#60a5fa", variant: 0 });
  workstation(b, -4.4, 0.3, { hue: "#34d399", variant: 2 });
  b.spot("desk0", -4.4, -2.55, Math.PI, { kind: "desk", pose: "type", seatH: 0.52, tags: ["working"], via: [[-1.6, 2.4], [-1.6, -1.8]], desk: 0 });
  b.spot("desk1", -4.4, 1.65, Math.PI, { kind: "desk", pose: "type", seatH: 0.52, tags: ["working"], via: [[-1.6, 2.4], [-1.6, 1.65]], desk: 1 });
  b.spot("forge0", -1.8, -2.1, Math.PI, { pose: "watch", tags: ["thinking", "collab"], via: [[0, 1.0]] });
  b.spot("forge1", 1.8, -2.1, Math.PI, { pose: "watch", tags: ["thinking", "collab"], via: [[0, 1.0]] });
  b.spot("bench", 2.2, -0.9, Math.PI, { pose: "type", tags: ["collab"], via: [[0, 1.0]] });
  b.light(-2.5, 3.5, 1.0, 0xffcf8a, 150, 16);
  // toy shelf with little robots/trains (just coloured blocks)
  [-1, 0, 1].forEach((i) => { b.box(0.5, 0.5, 0.5, M.plain([0xe63946, 0x2a9d8f, 0xffb703][i + 1]), 1.0 + i * 0.7, FLOOR_Y + 1.28, -d / 2 + 0.5, { cast: false }); });
  b.box(3.0, 0.08, 0.5, M.woodDark, 1.4, FLOOR_Y + 1.0, -d / 2 + 0.5);
  return b;
}
