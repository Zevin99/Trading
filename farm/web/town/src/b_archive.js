// The Archive & Lore Library — stone-and-timber reading hall: tall shelves, glowing floating
// tome, globe, reading desks, and a round corner tower with a conical roof.
import * as THREE from "three";
import { Building, FLOOR_Y, workstation, bookshelf, tiled } from "./bcore.js";
import { BUILDINGS } from "./config.js";
import { M, shingle } from "./materials.js";

const COLS = ["#ffe6a8", "#a8d8ff", "#ffc2e1", "#c9ffd0"];

export function buildArchive(ctx) {
  const b = new Building("archive", BUILDINGS.archive, ctx), { w, d } = b, H = 4.8;
  b.floor(); b.rug(6, 4, 0, 0.2);
  b.walls({ H, mat: M.stone });
  b.doors2(3.1, 2.6);
  // timber framing over the stone
  [-w / 2 + 0.2, -3.2, 3.2, w / 2 - 0.2].forEach((x) => b.box(0.3, H, 0.3, M.woodDark, x, H / 2, d / 2 + 0.02));
  b.box(w + 0.1, 0.3, 0.5, M.woodDark, 0, H - 0.15, d / 2 + 0.02);
  b.roof({ H, rise: 4.4, ov: 0.9, mat: shingle("#3f5f8f", "#2a4268"), ridgeX: false });
  b.sign("ARCHIVE & LORE", 0, 5.6, d / 2 + 0.25, 4.6, 0.8, "#1d2a44", "#cfe6ff");

  [-4.4, 4.4].forEach((x) => b.window("front", x, 2.6, 1.3, 2.4));
  [-3, 0, 3].forEach((z) => { b.window("left", z, 2.7, 1.2, 2.4); b.window("right", z, 2.7, 1.2, 2.4); });
  b.window("back", -2.5, 2.7, 1.4, 2.4); b.window("back", 2.5, 2.7, 1.4, 2.4);
  b.string([[-w / 2 - 0.7, H + 0.1, d / 2 + 0.9], [0, H - 0.25, d / 2 + 0.9], [w / 2 + 0.7, H + 0.1, d / 2 + 0.9]], COLS, 0.7, 0.3);
  b.chimney(-4.2, -1.5, 3.0, 8.6, { smoke: 0.9, n: 20 });

  // corner tower (decor) at the back-left
  const tw = new THREE.Group(); tw.position.set(-w / 2 + 0.2, 0, -d / 2 + 0.2); b.group.add(tw);
  b.add(new THREE.CylinderGeometry(1.7, 1.9, 7.2, 12), tiled(M.stone, 6, 7), 0, 3.6, 0, { parent: tw });
  b.add(new THREE.ConeGeometry(2.2, 3.2, 12), shingle("#3f5f8f", "#2a4268"), 0, 8.8, 0, { parent: tw });
  b.add(new THREE.ConeGeometry(1.6, 1.4, 12), M.snow, 0, 9.5, 0, { parent: tw, cast: false });
  for (let i = 0; i < 3; i++) { const a = Math.PI * 0.75 + i * 0.5; const win = b.add(new THREE.PlaneGeometry(0.7, 1.4), M.window, Math.cos(a) * 1.92, 3 + i * 1.6 , Math.sin(a) * 1.92, { parent: tw, cast: false }); win.rotation.y = -a + Math.PI / 2; }
  ctx.fx.glow.add(...b.wp(-w / 2 + 0.2, 9.6, -d / 2 + 0.2).toArray(), "#cfe6ff", 2.0, 2);

  /* interior */
  bookshelf(b, -w / 2 + 0.75, -1.6, Math.PI / 2, { w: 3.6, h: 3.6, rows: 5 });
  bookshelf(b, -w / 2 + 0.75, 2.2, Math.PI / 2, { w: 3.0, h: 3.6, rows: 5 });
  bookshelf(b, w / 2 - 0.75, -1.6, -Math.PI / 2, { w: 3.6, h: 3.6, rows: 5 });
  bookshelf(b, w / 2 - 0.75, 2.2, -Math.PI / 2, { w: 3.0, h: 3.6, rows: 5 });
  bookshelf(b, 0, -d / 2 + 0.55, 0, { w: 3.4, h: 3.6, rows: 5 });
  // reading desks (researcher + a spare)
  workstation(b, -3.6, -3.1, { hue: "#ec4899", variant: 1, lamp: true });
  workstation(b, 3.6, -3.1, { hue: "#a78bfa", variant: 2, lamp: true });
  b.spot("desk0", -3.6, -1.75, Math.PI, { kind: "desk", pose: "type", seatH: 0.52, tags: ["working"], via: [[-2.2, 2.6], [-2.2, -0.6]], desk: 0 });
  b.spot("desk1", 3.6, -1.75, Math.PI, { kind: "desk", pose: "type", seatH: 0.52, tags: ["working"], via: [[2.2, 2.6], [2.2, -0.6]], desk: 1 });
  // browsing spots in front of the shelves
  b.spot("shelf0", -w / 2 + 1.9, -1.6, -Math.PI / 2, { pose: "browse", tags: ["working", "thinking"], via: [[-2.2, 2.4], [-2.2, -1.6]] });
  b.spot("shelf1", w / 2 - 1.9, -1.6, Math.PI / 2, { pose: "browse", tags: ["working", "thinking"], via: [[2.2, 2.4], [2.2, -1.6]] });
  b.spot("shelf2", 0, -d / 2 + 1.7, Math.PI, { pose: "browse", tags: ["working", "thinking"], via: [[0, -0.2]] });

  // floating glowing tome + globe on a pedestal
  const ped = new THREE.Group(); ped.position.set(0, FLOOR_Y, 0.9); b.group.add(ped);
  b.add(new THREE.CylinderGeometry(0.5, 0.65, 1.0, 10), M.stoneWarm, 0, 0.5, 0, { parent: ped });
  const book = new THREE.Group(); book.position.set(0, 1.9, 0); ped.add(book);
  const glowPaper = new THREE.MeshStandardMaterial({ color: 0xfff1c2, emissive: 0xffd36b, emissiveIntensity: 1.4, roughness: 0.6, side: THREE.DoubleSide });
  ctx.lighting.addEmissive(glowPaper, 1.4, "const");
  [-1, 1].forEach((s) => { const p = b.add(new THREE.BoxGeometry(0.55, 0.04, 0.78), glowPaper, s * 0.28, 0, 0, { parent: book, cast: false }); p.rotation.z = -s * 0.22; });
  b.add(new THREE.BoxGeometry(0.08, 0.1, 0.8), M.red, 0, -0.04, 0, { parent: book, cast: false });
  ctx.fx.glow.add(...b.wp(0, FLOOR_Y + 2.0, 0.9).toArray(), "#ffd36b", 3.2, 1);
  b.anim.push((dt, t) => { book.position.y = 1.9 + Math.sin(t * 1.5) * 0.08; book.rotation.y = t * 0.5; });
  const globe = new THREE.Mesh(new THREE.SphereGeometry(0.55, 14, 10), new THREE.MeshStandardMaterial({ color: 0x2e6da4, roughness: 0.5, flatShading: true }));
  globe.position.set(5.0, FLOOR_Y + 1.3, 3.2); globe.castShadow = true; b.group.add(globe);
  b.box(0.1, 1.1, 0.1, M.woodDark, 5.0, FLOOR_Y + 0.55, 3.2); b.anim.push((dt, t) => { globe.rotation.y = t * 0.35; });
  b.light(0, 3.8, 0.4, 0xffcf8a, 190, 18); b.light(0, 2.6, 0.9, 0xffd36b, 60, 8);
  // ladder
  b.box(0.1, 3.5, 0.06, M.woodDark, -w / 2 + 1.35, FLOOR_Y + 1.75, 0.8, { rz: 0.0 }); b.box(0.1, 3.5, 0.06, M.woodDark, -w / 2 + 1.95, FLOOR_Y + 1.75, 0.8);
  for (let i = 0; i < 7; i++) b.box(0.62, 0.05, 0.05, M.woodDark, -w / 2 + 1.65, FLOOR_Y + 0.4 + i * 0.5, 0.8, { cast: false });
  return b;
}
