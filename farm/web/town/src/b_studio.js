// Design & Wrapping Studio — pastel workshop: wrapping tables, ribbon rolls, easel, big windows.
// Outside, the gift conveyor rises into a candy-striped gantry (the wrapping station) right over the door path.
import * as THREE from "three";
import { Building, FLOOR_Y, workstation, tiled, roundTable } from "./bcore.js";
import { BUILDINGS, CONVEYOR } from "./config.js";
import { M, shingle } from "./materials.js";

const COLS = ["#ff8fb8", "#7ce3d2", "#ffe08a", "#b8a2ff"];

export function buildStudio(ctx) {
  const b = new Building("studio", BUILDINGS.studio, ctx), { w, d } = b, H = 4.0;
  const plaster = new THREE.MeshStandardMaterial({ color: 0xf3c4d4, roughness: 0.85 });
  b.floor(); b.rug(6, 3.6, 0, 1.0);
  b.walls({ H, mat: plaster });
  b.slab(-w / 2, w / 2, 0, 0.8, -d / 2 - 0.03, d / 2 + 0.03, tiled(M.stone, 10, 0.8), { cast: false });
  [-w / 2 + 0.15, -3.2, 3.2, w / 2 - 0.15].forEach((x) => b.box(0.25, H, 0.3, M.white, x, H / 2, d / 2 + 0.02));
  b.doors2(3.1, 2.6);
  b.roof({ H, rise: 2.8, ov: 1.0, mat: shingle("#2a9d8f", "#1b6f66") });
  b.sign("DESIGN & WRAPPING", 0, 4.9, d / 2 + 0.3, 5.0, 0.8, "#7b2d5a", "#ffe6f3");
  [-4.4, 4.4].forEach((x) => b.window("front", x, 2.1, 1.8, 1.7));
  [-3, 0, 3].forEach((z) => b.window("left", z, 2.2, 1.5, 1.6));
  b.window("back", -3, 2.2, 1.6, 1.6); b.window("back", 3, 2.2, 1.6, 1.6);
  b.string([[-w / 2 - 0.6, H + 0.1, d / 2 + 0.9], [0, H - 0.3, d / 2 + 0.9], [w / 2 + 0.6, H + 0.1, d / 2 + 0.9]], COLS, 0.65, 0.3);
  b.chimney(3.4, -2.2, 3.0, 7.0, { smoke: 0.9, n: 20 });

  /* interior: big wrapping table, ribbon rolls, easel, writer's desk */
  b.box(3.8, 0.12, 1.6, M.woodPale, 1.0, FLOOR_Y + 0.95, -0.2); [[-1.7, -0.6], [1.7, -0.6], [-1.7, 0.6], [1.7, 0.6]].forEach(([x, z]) => b.box(0.12, 0.9, 0.12, M.woodDark, 1.0 + x, FLOOR_Y + 0.45, -0.2 + z));
  const giftCols = [0xe63946, 0x2a9d8f, 0xffb703, 0x8e5ba8, 0x4ea8ff];
  giftCols.forEach((c, i) => { b.box(0.4 + (i % 2) * 0.15, 0.4, 0.4, M.plain(c, 0.55), 0.0 + i * 0.5, FLOOR_Y + 1.2, -0.3 + (i % 2) * 0.3, { cast: false }); b.box(0.44, 0.08, 0.1, M.gold, i * 0.5, FLOOR_Y + 1.42, -0.3 + (i % 2) * 0.3, { cast: false }); });
  // ribbon rack
  b.box(0.12, 2.6, 2.6, M.woodDark, w / 2 - 0.6, FLOOR_Y + 1.3, -1.6);
  ["#e63946", "#ffd166", "#2a9d8f", "#7a5af8", "#ff8fb8"].forEach((c, i) => { const r = b.add(new THREE.CylinderGeometry(0.28, 0.28, 0.3, 14), M.plain(new THREE.Color(c).getHex(), 0.5), w / 2 - 0.95, FLOOR_Y + 0.5 + i * 0.5, -2.5 + i * 0.5, { cast: false }); r.rotation.z = Math.PI / 2; });
  // easel with a little design on it
  const e = new THREE.Group(); e.position.set(-3.6, FLOOR_Y, 2.6); e.rotation.y = 0.5; b.group.add(e);
  [-0.5, 0.5].forEach((x) => b.box(0.06, 2.0, 0.06, M.woodDark, x, 1.0, 0, { parent: e, rz: 0 }));
  b.box(1.2, 0.9, 0.05, M.white, 0, 1.4, 0.05, { parent: e }); b.box(0.8, 0.4, 0.02, M.plain(0xe63946), 0, 1.45, 0.09, { parent: e, cast: false }); b.box(0.4, 0.4, 0.02, M.plain(0x2a9d8f), -0.2, 1.3, 0.1, { parent: e, cast: false });
  workstation(b, -4.6, -3.9, { hue: "#2dd4bf", variant: 1, lamp: true });
  workstation(b, 4.2, -3.9, { hue: "#ff8fb8", variant: 0 });
  b.spot("desk0", -4.6, -2.55, Math.PI, { kind: "desk", pose: "type", seatH: 0.52, tags: ["working"], via: [[-4.4, 1.8], [-4.6, -1.6]], desk: 0 });
  b.spot("desk1", 4.2, -2.55, Math.PI, { kind: "desk", pose: "type", seatH: 0.52, tags: ["working"], via: [[4.0, 2.4], [4.2, -1.8]], desk: 1 });
  b.spot("table0", 0.0, 1.0, Math.PI, { pose: "wrap", tags: ["working", "collab"], via: [[-1.6, 2.6]] });
  b.spot("table1", 2.0, 1.0, Math.PI, { pose: "wrap", tags: ["working", "collab"], via: [[2.0, 2.6]] });
  b.light(0, 3.4, 0.4, 0xffc4dd, 160, 17);

  /* wrapping gantry over the walkway (where the conveyor rises to y=3 and crosses the door path) */
  const cx = CONVEYOR.x, g = new THREE.Group(); g.position.set(cx, 0, CONVEYOR.wrapZ); ctx.scene.add(g);
  const gm = (c) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.6 });
  [[-0.95, -2.3], [0.55, -2.3], [-0.95, 2.3], [0.55, 2.3]].forEach(([x, z]) => { const p = new THREE.Mesh(new THREE.BoxGeometry(0.16, 3.0, 0.16), M.candy); p.position.set(x, 1.5, z); p.castShadow = true; g.add(p); });
  const hood = new THREE.Mesh(new THREE.BoxGeometry(1.9, 0.14, 4.9), new THREE.MeshStandardMaterial({ map: M.candy.map, roughness: 0.6 })); hood.position.set(-0.2, 3.55, 0); hood.castShadow = true; g.add(hood);
  const head = new THREE.Group(); head.position.set(0, 3.1, 0); g.add(head);
  const hb = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.5, 0.9), gm(0x7b2d5a)); hb.castShadow = true; head.add(hb);
  const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.7, 6), M.metal); arm.position.y = -0.55; head.add(arm);
  const ribbonSpool = new THREE.Mesh(new THREE.TorusGeometry(0.22, 0.09, 6, 14), M.red); ribbonSpool.position.set(0.55, 0.1, 0); ribbonSpool.rotation.y = Math.PI / 2; head.add(ribbonSpool);
  const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.12, 8, 6), M.lamp); lamp.position.set(0, 0.35, 0.5); head.add(lamp);
  ctx.fx.glow.add(cx, 3.5, CONVEYOR.wrapZ, "#ffd0e8", 2.2, 1);
  b.gantry = { head, base: 3.1, active: 0, pos: new THREE.Vector3(cx, 3.0, CONVEYOR.wrapZ) };
  b.anim.push((dt, t) => { const a = b.gantry.active; head.position.y = 3.1 - a * 0.28 + Math.sin(t * 3) * 0.02 * a; ribbonSpool.rotation.x += dt * (1 + a * 8); });
  // wrapping-station spot beside the belt (outside, on the walkway side)
  const wx = 19.0, wz = CONVEYOR.wrapZ - 1.5, [wl, wd] = b.local(wx, wz);
  b.spot("wrap", wl, wd, b.faceTo(wl, wd, cx, wz), { outside: true, pose: "wrap", tags: ["working", "collab"] });
  // QA inspection table + spot
  const qp = CONVEYOR.qaPad, [ql, qd] = b.local(19.5, qp.z);
  b.spot("qa", ql, qd, b.faceTo(ql, qd, qp.x, qp.z), { outside: true, pose: "inspect", tags: ["working", "collab"] });
  return b;
}
