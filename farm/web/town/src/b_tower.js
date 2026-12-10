// Sleigh Dispatch Tower — control room at ground level, a glass lift up the front leg,
// a launch deck with the parked sleigh, a rotating beacon, and a short ramp.
import * as THREE from "three";
import { Building, FLOOR_Y, workstation, tiled } from "./bcore.js";
import { BUILDINGS } from "./config.js";
import { M } from "./materials.js";
import { Sleigh } from "./sleigh.js";

const COLS = ["#ffd27a", "#ff6b6b", "#6ad0ff", "#7cf29a", "#ffb0e6"];
const DECK_Y = 13.2;

function brace(b, p0, p1, t = 0.12, mat = M.darkMetal) {
  const a = new THREE.Vector3(...p0), c = new THREE.Vector3(...p1), len = a.distanceTo(c);
  const m = new THREE.Mesh(new THREE.BoxGeometry(t, len, t), mat); m.position.copy(a).add(c).multiplyScalar(0.5);
  m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), c.clone().sub(a).normalize()); m.castShadow = true; b.group.add(m); return m;
}

export function buildTower(ctx) {
  const b = new Building("tower", BUILDINGS.tower, ctx), { w, d } = b, H = 4.2;
  b.floor(); b.rug(4.5, 3, 0, 0);
  b.walls({ H, mat: M.wood, front: false });
  // glass front
  const gap = 1.3, posts = [-4.3, -2.6, -gap - 0.2, gap + 0.2, 2.6, 4.3];
  b.slab(-w / 2, -gap, 0, 0.8, d / 2 - 0.4, d / 2, tiled(M.stone, 8, 0.8)); b.slab(gap, w / 2, 0, 0.8, d / 2 - 0.4, d / 2, tiled(M.stone, 8, 0.8));
  posts.forEach((x) => b.box(0.3, H, 0.45, M.woodDark, x, H / 2, d / 2 - 0.2));
  for (let i = 0; i < posts.length - 1; i++) { if (posts[i] === -gap - 0.2) continue; b.slab(posts[i] + 0.15, posts[i + 1] - 0.15, 0.8, 3.7, d / 2 - 0.12, d / 2 - 0.06, M.glassTint, { cast: false }); }
  b.slab(-w / 2, w / 2, 3.7, H, d / 2 - 0.4, d / 2, tiled(M.woodDark, 9, 0.5));
  b.doors2(3.1, 2.6);
  b.sign("SLEIGH DISPATCH", 0, 5.0, d / 2 + 0.3, 4.6, 0.8, "#7a1a22", "#ffe9c2");
  [-2.5, 0, 2.5].forEach((z) => { b.window("left", z, 2.4, 1.3, 1.5); b.window("right", z, 2.4, 1.3, 1.5); });
  b.window("back", -2, 2.4, 1.5, 1.5); b.window("back", 2, 2.4, 1.5, 1.5);

  // control-room roof (ghosts when someone is inside)
  const rm = M.stoneWarm.clone(); rm.transparent = true; b.roofMats.push(rm); const sm = M.snow.clone(); sm.transparent = true; b.roofMats.push(sm);
  b.box(w + 0.8, 0.3, d + 0.8, rm, 0, H + 0.15, 0); b.box(w + 0.6, 0.22, d + 0.6, sm, 0, H + 0.4, 0, { cast: false });

  // four tapered legs + cross bracing up to the deck
  const L = 4.0, top = DECK_Y - 0.25;
  [[-L, -L], [L, -L], [-L, L], [L, L]].forEach(([x, z]) => { b.box(0.6, top, 0.6, M.darkMetal, x, top / 2, z); b.box(0.8, 0.14, 0.8, M.snow, x, H + 0.55, z, { cast: false }); });
  for (const [a, c] of [[[-L, -L], [L, -L]], [[L, -L], [L, L]], [[L, L], [-L, L]], [[-L, L], [-L, -L]]]) {
    for (let k = 0; k < 2; k++) {
      const y0 = H + 0.9 + k * 4.2, y1 = y0 + 4.2;
      brace(b, [a[0], y0, a[1]], [c[0], y1, c[1]]); brace(b, [c[0], y0, c[1]], [a[0], y1, a[1]]);
      brace(b, [a[0], y1, a[1]], [c[0], y1, c[1]], 0.14);
    }
  }
  // deck (wide enough to include the lift landing at the front-right)
  b.box(13.8, 0.5, 13.4, M.woodDark, 0.4, DECK_Y - 0.25, 0.5);
  b.box(13.5, 0.14, 13.1, M.snow, 0.4, DECK_Y + 0.05, 0.5, { cast: false });
  b.box(5.2, 0.05, 5.6, M.rug, 0.25, DECK_Y + 0.14, 0.7, { cast: false });
  // railings (candy-cane posts + rails) with string lights; leave a gap at the lift landing
  const dx0 = -6.5, dx1 = 7.3, dz0 = -6.2, dz1 = 7.2, rails = [];
  const post = (x, z) => { b.add(new THREE.CylinderGeometry(0.06, 0.06, 1.2, 6), M.candy, x, DECK_Y + 0.6, z, { cast: false }); };
  for (let x = dx0; x <= dx1 + 0.01; x += 1.4) { post(x, dz0); if (!(x > 3.0 && x < 7.0)) post(x, dz1); }
  for (let z = dz0; z <= dz1 + 0.01; z += 1.4) { post(dx0, z); if (!(z > 3.8 && z < 7.2)) post(dx1, z); }
  b.box(dx1 - dx0, 0.08, 0.08, M.red, (dx0 + dx1) / 2, DECK_Y + 1.15, dz0, { cast: false }); b.box(0.08, 0.08, dz1 - dz0, M.red, dx0, DECK_Y + 1.15, (dz0 + dz1) / 2, { cast: false });
  b.box(3.4, 0.08, 0.08, M.red, -4.8, DECK_Y + 1.15, dz1, { cast: false }); b.box(0.08, 0.08, 3.6, M.red, dx1, DECK_Y + 1.15, dz0 + 1.8, { cast: false });
  b.string([[dx0, DECK_Y + 1.05, dz0], [(dx0 + dx1) / 2, DECK_Y + 0.8, dz0], [dx1, DECK_Y + 1.05, dz0]], COLS, 0.6, 0.3);
  b.string([[dx0, DECK_Y + 1.05, dz0], [dx0, DECK_Y + 0.8, 0.5], [dx0, DECK_Y + 1.05, dz1]], COLS, 0.6, 0.3);
  b.string([[dx0, DECK_Y + 1.05, dz1], [-2.5, DECK_Y + 0.8, dz1], [2.9, DECK_Y + 1.05, dz1]], COLS, 0.6, 0.3);
  // beacon mast (rotating light + star)
  b.box(0.18, 5.8, 0.18, M.darkMetal, -5.4, DECK_Y + 2.9, -5.2);
  const beacon = new THREE.Group(); beacon.position.set(-5.4, DECK_Y + 5.9, -5.2); b.group.add(beacon);
  const bm = new THREE.MeshStandardMaterial({ color: 0xff3b3b, emissive: 0xff2020, emissiveIntensity: 2.2 }); ctx.lighting.addEmissive(bm, 2.2, "const");
  b.add(new THREE.SphereGeometry(0.28, 10, 8), bm, 0, 0, 0, { parent: beacon, cast: false });
  const cone = b.add(new THREE.ConeGeometry(0.9, 3.4, 12, 1, true), new THREE.MeshBasicMaterial({ color: 0xff5050, transparent: true, opacity: 0.16, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending, fog: false }), 1.8, 0, 0, { parent: beacon, cast: false });
  cone.rotation.z = -Math.PI / 2;
  ctx.fx.glow.add(...b.wp(-5.4, DECK_Y + 5.9, -5.2).toArray(), "#ff4040", 3.5, 2);
  b.anim.push((dt, t) => { beacon.rotation.y = t * 2.4; });
  // launch ramp ahead of the deck
  const ramp = b.box(3.4, 0.3, 8.0, M.candy, 0.25, DECK_Y + 0.9, dz1 + 3.3, { rx: -0.2 });
  b.box(0.2, 5.0, 0.2, M.darkMetal, -1.0, DECK_Y - 1.6, dz1 + 2.6); b.box(0.2, 5.0, 0.2, M.darkMetal, 1.5, DECK_Y - 1.6, dz1 + 2.6);

  // glass lift on the front-right (cage + rails). Bottom pad outside, top lands on the deck extension.
  const lx = 5.2, lz = d / 2 + 1.35;
  [[-0.8, -0.8], [0.8, -0.8], [-0.8, 0.8], [0.8, 0.8]].forEach(([x, z]) => b.box(0.12, DECK_Y, 0.12, M.metal, lx + x, DECK_Y / 2, lz + z));
  const cage = new THREE.Group(); cage.position.set(lx, 0.12, lz); b.group.add(cage);
  b.box(1.5, 0.12, 1.5, M.darkMetal, 0, 0, 0, { parent: cage }); b.box(1.5, 0.08, 1.5, M.red, 0, 2.2, 0, { parent: cage });
  [[-0.7, -0.7], [0.7, -0.7], [-0.7, 0.7], [0.7, 0.7]].forEach(([x, z]) => b.box(0.06, 2.2, 0.06, M.gold, x, 1.1, z, { parent: cage }));
  [0, 1].forEach((i) => b.box(1.4, 1.5, 0.04, M.glassTint, 0, 1.0, i ? 0.7 : -0.7, { parent: cage, cast: false })); b.box(0.04, 1.5, 1.4, M.glassTint, -0.7, 1.0, 0, { parent: cage, cast: false });
  b.box(1.4, 0.4, 0.06, M.glassTint, 0, 0.3, 0.7, { parent: cage, cast: false });
  ctx.fx.glow.add(...b.wp(lx, 2.4, lz).toArray(), "#fff1c1", 1.8, 1);
  b.lift = { cage, y: 0.12, yBottom: 0.12, yTop: DECK_Y + 0.14, speed: 3.6, local: { x: lx, z: lz },
    bottom: b.wp(lx, 0.1, lz + 0.0), top: b.wp(lx, DECK_Y + 0.15, lz) };
  b.lift.update = (dt) => {}; // movement is driven by the agent controller via setLiftY
  b.setLiftY = (y) => { b.lift.y = y; cage.position.y = y; };
  // front-right lift gate + deck landing spots
  const loadL = [3.6, 3.4], wd = b.wp(loadL[0], DECK_Y + 0.15, loadL[1]);
  b.deckSpot = { id: "tower.deck", loc: "tower", kind: "stand", pose: "load", pos: wd, yaw: b.faceTo(loadL[0], loadL[1], b.wp(0.25, 0, 0.4).x, b.wp(0.25, 0, 0.4).z), tags: [], building: null };
  b.deckLand = b.wp(lx, DECK_Y + 0.15, lz - 0.3);

  /* control room */
  workstation(b, -2.0, -3.0, { hue: "#ef4444", variant: 1, lamp: true });
  workstation(b, 2.4, -3.0, { hue: "#fbbf24", variant: 2 });
  b.spot("desk0", -2.0, -1.65, Math.PI, { kind: "desk", pose: "type", seatH: 0.52, tags: ["working"], via: [[-2.0, 1.6]], desk: 0 });
  b.spot("desk1", 2.4, -1.65, Math.PI, { kind: "desk", pose: "type", seatH: 0.52, tags: ["working"], via: [[2.4, 1.6]], desk: 1 });
  b.spot("radar", 0, 0.4, 0, { pose: "think", tags: ["thinking"], via: [] });
  // radar table
  b.add(new THREE.CylinderGeometry(0.9, 0.9, 0.1, 18), M.darkMetal, 0, FLOOR_Y + 0.9, -0.6);
  b.add(new THREE.CylinderGeometry(0.25, 0.4, 0.9, 8), M.darkMetal, 0, FLOOR_Y + 0.45, -0.6);
  const rad = b.add(new THREE.CircleGeometry(0.8, 28), new THREE.MeshBasicMaterial({ color: 0x35ff9a, transparent: true, opacity: 0.35, blending: THREE.AdditiveBlending, depthWrite: false }), 0, FLOOR_Y + 0.97, -0.6, { cast: false, rx: -Math.PI / 2 });
  const sweep = b.add(new THREE.PlaneGeometry(0.8, 0.04), new THREE.MeshBasicMaterial({ color: 0x9fffd0, transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending, depthWrite: false }), 0, FLOOR_Y + 0.98, -0.6, { cast: false, rx: -Math.PI / 2 });
  b.anim.push((dt, t) => { sweep.rotation.z = t * 2.4; });
  b.light(0, 3.2, 0.4, 0xffc27a, 150, 14);
  b.light(0, DECK_Y + 2.4, 0.6, 0xfff0d0, 120, 20);

  // sleigh on the deck
  b.sleigh = new Sleigh(ctx, b);
  return b;
}
