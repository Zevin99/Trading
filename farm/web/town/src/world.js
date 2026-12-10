// The floating winter diorama: island, snowdrifts, frozen pond, plaza, brick walkways,
// snowy pines, candy-cane street lamps, garlands, snowmen and distant floating islets.
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { ISLAND, PLAZA, POND, PATHS, PATH_HALF_W, BUILDINGS } from "./config.js";
import { M } from "./materials.js";
import { R, TAU, fbm, noise2, smoothstep, lerp } from "./util.js";
import { distPoly, distAnyPath, inAnyBuilding, inPond, nearAnyApron, toWorld, apron } from "./layout.js";

const v3 = (x, y, z) => new THREE.Vector3(x, y, z);

function paint(geo, color) { // add a constant vertex colour to a geometry (for merged vertex-coloured meshes)
  const c = new THREE.Color(color), n = geo.attributes.position.count, a = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) a.set([c.r, c.g, c.b], i * 3);
  geo.setAttribute("color", new THREE.BufferAttribute(a, 3));
  return geo;
}

/* ─────────── island: noisy rim, snow lip, hanging rock underside ─────────── */
function islandGeometry() {
  const Rr = ISLAND.R, seg = 84, flatR = ISLAND.flatR;
  const topRf = [0, 0.12, 0.24, 0.36, 0.48, 0.6, 0.7, 0.78, flatR / Rr, 0.88, 0.915, 0.95, 0.98, 1.0];
  const cliff = [[0.992, -0.8], [0.97, -2.2], [0.935, -4.0], [0.87, -6.8], [0.78, -10.2], [0.66, -14.2], [0.52, -18.8], [0.38, -23.6], [0.22, -28.6], [0.0, -35]];
  const rings = topRf.length + cliff.length, pos = new Float32Array(rings * seg * 3), col = new Float32Array(rings * seg * 3);
  const white = new THREE.Color("#f7fbff"), blue = new THREE.Color("#dce8fa"), rock1 = new THREE.Color("#6a667f"), rock2 = new THREE.Color("#454766"), rock3 = new THREE.Color("#2e3049"), tmp = new THREE.Color();
  const rimY = (th) => { const Rt = Rr * (1 + (noise2(Math.cos(th) * 1.7 + 5, Math.sin(th) * 1.7 + 5) - 0.5) * 0.11); return { Rt, y: fbm(Math.cos(th) * Rt * 0.09 + 3, Math.sin(th) * Rt * 0.09) * 1.4 - 2.2 }; };
  for (let ri = 0; ri < rings; ri++) {
    for (let j = 0; j < seg; j++) {
      const th = (j / seg) * TAU, { Rt, y: ry } = rimY(th);
      let rf, y; const ci = ri - topRf.length;
      if (ci < 0) {
        rf = topRf[ri]; const r = rf * Rt; y = 0;
        if (r > flatR) { const k = (r - flatR) / (Rt - flatR); y = fbm(Math.cos(th) * r * 0.09 + 3, Math.sin(th) * r * 0.09) * 1.5 * smoothstep(0, 0.5, k) - Math.pow(k, 2.2) * 2.2; }
        const nn = fbm(Math.cos(th) * r * 0.12, Math.sin(th) * r * 0.12);
        tmp.copy(white).lerp(blue, nn * 1.1);
      } else {
        rf = cliff[ci][0] * (1 + (noise2(th * 6, ci * 3.1) - 0.5) * 0.07); y = ry + cliff[ci][1] * (1 + (noise2(th * 4 + 9, ci) - 0.5) * 0.18);
        const drip = noise2(th * 9, 4.2) > 0.58 ? 1 : 0;
        if (ci === 0) tmp.copy(white); else if (ci === 1) tmp.copy(white).lerp(rock1, drip ? 0.15 : 0.55);
        else if (ci < 4) tmp.copy(rock1).lerp(rock2, ci / 4).lerp(white, drip * 0.25); else tmp.copy(rock2).lerp(rock3, Math.min(1, (ci - 3) / 6));
        tmp.lerp(new THREE.Color("#8fb4e8"), noise2(th * 7, ci * 1.7) * 0.12);
      }
      const x = Math.cos(th) * rf * Rt, z = Math.sin(th) * rf * Rt;
      pos.set([x, y, z], (ri * seg + j) * 3); col.set([tmp.r, tmp.g, tmp.b], (ri * seg + j) * 3);
    }
  }
  const idx = [];
  for (let ri = 0; ri < rings - 1; ri++) for (let j = 0; j < seg; j++) {
    const a = ri * seg + j, b = ri * seg + ((j + 1) % seg), c = (ri + 1) * seg + j, d = (ri + 1) * seg + ((j + 1) % seg);
    idx.push(a, b, c, b, d, c);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("color", new THREE.BufferAttribute(col, 3)); g.setIndex(idx);
  const flat = g.toNonIndexed(); flat.computeVertexNormals();
  return flat;
}

/* ─────────── a merged low-poly pine: trunk + 4 tiers + snow caps ─────────── */
function pineGeometry() {
  const parts = [paint(new THREE.CylinderGeometry(0.22, 0.34, 1.5, 6).translate(0, 0.75, 0), "#5b3d26")];
  const radii = [2.1, 1.7, 1.32, 0.95];
  radii.forEach((r, i) => {
    const h = 2.2, base = 1.0 + i * 1.3;
    parts.push(paint(new THREE.ConeGeometry(r, h, 7).translate(0, base + h / 2, 0), i % 2 ? "#215f3a" : "#1b5334"));
    parts.push(paint(new THREE.ConeGeometry(r * 0.6, h * 0.56, 7).translate(0, base + h - h * 0.28 + 0.04, 0), "#f4f8ff"));
    parts.push(paint(new THREE.CylinderGeometry(r * 0.99, r * 0.99, 0.12, 7).translate(0, base + 0.06, 0), "#e8f0fb")); // snow on the skirt of the tier
  });
  return mergeGeometries(parts.map((p) => p.index ? p.toNonIndexed() : p));
}

export function buildWorld({ scene, lighting, fx }) {
  const world = { group: new THREE.Group(), obstacles: [], floaters: [], lampSpots: [], trees: [] };
  const G = world.group; scene.add(G);
  const add = (geo, mat, x = 0, y = 0, z = 0, o = {}) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = o.cast !== false; m.receiveShadow = o.receive !== false; (o.parent || G).add(m); return m; };

  /* island */
  const island = add(islandGeometry(), new THREE.MeshStandardMaterial({ vertexColors: true, flatShading: true, roughness: 0.95 }), 0, 0, 0, { cast: false });
  world.island = island;
  // hanging icicles around the cliff
  const iceMat = new THREE.MeshStandardMaterial({ color: 0xcfe9ff, emissive: 0x6fa0ff, emissiveIntensity: 0.12, roughness: 0.15, transparent: true, opacity: 0.88, flatShading: true });
  for (let i = 0; i < 34; i++) {
    const th = R() * TAU, h = 1.4 + R() * 3.2, rr = ISLAND.R * (0.935 + R() * 0.03);
    const c = add(new THREE.ConeGeometry(0.26 + R() * 0.28, h, 5), iceMat, Math.cos(th) * rr, -3.6 - h / 2 - R() * 0.8, Math.sin(th) * rr, { cast: false });
    c.rotation.x = Math.PI; c.rotation.z = (R() - 0.5) * 0.2;
  }
  // floating rocks below + a few distant islets for the diorama feel
  const rockMat = new THREE.MeshStandardMaterial({ color: 0x4a4c6c, roughness: 0.95, flatShading: true });
  for (let i = 0; i < 9; i++) {
    const th = R() * TAU, rr = 40 + R() * 70, s = 1.4 + R() * 3.4, y = -30 - R() * 38;
    const g = new THREE.Group(); g.position.set(Math.cos(th) * rr, y, Math.sin(th) * rr);
    add(new THREE.IcosahedronGeometry(s, 0), rockMat, 0, 0, 0, { parent: g, cast: false });
    add(new THREE.ConeGeometry(s * 0.7, s * 0.5, 6), M.snow, 0, s * 0.72, 0, { parent: g, cast: false });
    G.add(g); world.floaters.push({ g, y, ph: R() * 6, sp: 0.2 + R() * 0.3, amp: 0.5 + R() * 0.8 });
  }
  const pineGeo = pineGeometry();
  const pineMat = new THREE.MeshStandardMaterial({ vertexColors: true, flatShading: true, roughness: 0.9 });
  for (let i = 0; i < 5; i++) {
    const th = (i / 5) * TAU + 0.4 + R() * 0.5, rr = 92 + R() * 55, g = new THREE.Group(), y = -8 + R() * 38, s = 4 + R() * 3.2;
    g.position.set(Math.cos(th) * rr, y, Math.sin(th) * rr);
    add(new THREE.ConeGeometry(s, s * 1.9, 7), rockMat, 0, -s * 0.95, 0, { parent: g, cast: false }).rotation.x = Math.PI;
    add(new THREE.CylinderGeometry(s, s * 0.95, 0.7, 9), M.snow, 0, 0.05, 0, { parent: g, cast: false });
    const t = add(pineGeo, pineMat, 0.4, 0.3, 0, { parent: g, cast: false }); t.scale.setScalar(0.7 + R() * 0.5);
    G.add(g); world.floaters.push({ g, y, ph: R() * 6, sp: 0.15 + R() * 0.2, amp: 0.8 + R() });
  }

  /* frozen pond */
  const pond = add(new THREE.CircleGeometry(1, 56).rotateX(-Math.PI / 2), M.ice, POND.x, 0.05, POND.z, { cast: false });
  pond.scale.set(POND.rx, 1, POND.rz);
  const rimRocks = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 0), M.snowBlue, 34), mm = new THREE.Matrix4(), qq = new THREE.Quaternion();
  for (let i = 0; i < 34; i++) {
    const th = (i / 34) * TAU + R() * 0.1, rx = (POND.rx + 0.5 + R() * 0.6), rz = (POND.rz + 0.5 + R() * 0.6), s = 0.55 + R() * 0.7;
    qq.setFromEuler(new THREE.Euler(R(), R() * 6, R()));
    mm.compose(v3(POND.x + Math.cos(th) * rx, 0.12, POND.z + Math.sin(th) * rz), qq, v3(s * 1.3, s * 0.55, s));
    rimRocks.setMatrixAt(i, mm);
  }
  rimRocks.castShadow = true; rimRocks.receiveShadow = true; G.add(rimRocks);
  world.pond = pond;

  /* town square plaza (shoveled cobblestones with a snow bank ring) */
  const plaza = add(new THREE.CylinderGeometry(PLAZA.r, PLAZA.r + 0.25, 0.22, 56), [M.stone, M.cobble, M.stone], PLAZA.x, 0.09, PLAZA.z, { cast: false });
  const bank = add(new THREE.TorusGeometry(PLAZA.r + 0.35, 0.3, 6, 56).rotateX(Math.PI / 2), M.snow, PLAZA.x, 0.2, PLAZA.z, { cast: false });
  bank.scale.y = 0.7;
  world.plaza = plaza;

  /* brick walkways (merged strips) + shoveled snow berms (instanced) */
  const strips = [];
  PATHS.forEach((poly) => {
    for (let i = 0; i < poly.length - 1; i++) {
      const [ax, az] = poly[i], [bx, bz] = poly[i + 1], len = Math.hypot(bx - ax, bz - az), ang = Math.atan2(bz - az, bx - ax);
      const g = new THREE.PlaneGeometry(len + 0.1, PATH_HALF_W * 2); g.rotateX(-Math.PI / 2); g.rotateY(-ang); g.translate((ax + bx) / 2, 0.075, (az + bz) / 2);
      const uv = g.attributes.uv; for (let k = 0; k < uv.count; k++) uv.setXY(k, uv.getX(k) * (len / 2.4), uv.getY(k) * 1.1);
      strips.push(g);
      if (i > 0) { const c = new THREE.CircleGeometry(PATH_HALF_W, 14); c.rotateX(-Math.PI / 2); c.translate(ax, 0.076, az); strips.push(c); }
    }
  });
  G.add(Object.assign(new THREE.Mesh(mergeGeometries(strips.map((g) => g.toNonIndexed ? (g.index ? g.toNonIndexed() : g) : g)), M.brick), { receiveShadow: true }));
  const bermCount = []; const bermM = [];
  PATHS.forEach((poly, pi) => {
    for (let i = 0; i < poly.length - 1; i++) {
      const [ax, az] = poly[i], [bx, bz] = poly[i + 1], len = Math.hypot(bx - ax, bz - az), dx = (bx - ax) / len, dz = (bz - az) / len, ang = Math.atan2(bz - az, bx - ax);
      for (let s = 1.2; s < len - 1.0; s += 2.5) for (const side of [-1, 1]) {
        const px = ax + dx * s - dz * side * (PATH_HALF_W + 0.38), pz = az + dz * s + dx * side * (PATH_HALF_W + 0.38);
        if (distAnyPath(px, pz, pi) < PATH_HALF_W + 0.9 || Math.hypot(px - PLAZA.x, pz - PLAZA.z) < PLAZA.r + 1.0 || inAnyBuilding(px, pz, 0.6) || nearAnyApron(px, pz, 3.4) || inPond(px, pz, 1)) continue;
        bermM.push({ x: px, z: pz, ang, len: 2.2 + R() * 0.6 });
      }
    }
  });
  const berms = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.5, 0.5, 1, 6).rotateZ(Math.PI / 2), M.snow, bermM.length || 1);
  bermM.forEach((b, i) => { qq.setFromAxisAngle(v3(0, 1, 0), -b.ang); mm.compose(v3(b.x, 0.1, b.z), qq, v3(b.len, 0.55, 0.82 + R() * 0.2)); berms.setMatrixAt(i, mm); });
  berms.castShadow = true; berms.receiveShadow = true; G.add(berms);

  /* pines: dense ring at the rim + scattered between buildings (instanced, one draw call) */
  const treeSpots = [];
  const tryTree = (x, z, s) => {
    if (inAnyBuilding(x, z, 3.2) || distAnyPath(x, z) < PATH_HALF_W + 2.2 || Math.hypot(x - PLAZA.x, z - PLAZA.z) < PLAZA.r + 2.4 || inPond(x, z, 3.5) || nearAnyApron(x, z, 5.5)) return false;
    if (Math.hypot(x, z) > ISLAND.R - 3) return false;
    treeSpots.push({ x, z, s }); return true;
  };
  for (let i = 0; i < 120; i++) { const th = R() * TAU, r = 36 + R() * 14; tryTree(Math.cos(th) * r, Math.sin(th) * r, 0.95 + R() * 0.9); }
  for (let i = 0; i < 260 && treeSpots.length < 165; i++) { const th = R() * TAU, r = 8 + R() * 34; tryTree(Math.cos(th) * r, Math.sin(th) * r, 0.7 + R() * 0.7); }
  const pines = new THREE.InstancedMesh(pineGeo, pineMat, treeSpots.length);
  treeSpots.forEach((t, i) => {
    qq.setFromAxisAngle(v3(0, 1, 0), R() * TAU); mm.compose(v3(t.x, 0, t.z), qq, v3(t.s, t.s * (0.9 + R() * 0.25), t.s));
    pines.setMatrixAt(i, mm); const k = 0.82 + R() * 0.22; pines.setColorAt(i, new THREE.Color(k, k + R() * 0.06, k));
    world.obstacles.push({ x: t.x, z: t.z, r: 0.95 * t.s }); world.trees.push(t);
  });
  pines.castShadow = true; pines.receiveShadow = true; G.add(pines);
  // fairy lights spiralling up the prettiest inner trees
  const bulbCols = ["#ffd27a", "#ff6b6b", "#6ad0ff", "#7cf29a", "#ffb0e6", "#fff1c1"];
  treeSpots.filter((t) => t.s > 1.0 && Math.hypot(t.x, t.z) < 40).slice(0, 22).forEach((t) => {
    for (let k = 0; k < 18; k++) {
      const f = k / 18, y = (1.4 + f * 5.2) * t.s, rr = (1.85 * (1 - f) + 0.25) * t.s * 0.92, a = f * TAU * 3.2 + t.x;
      fx.glow.add(t.x + Math.cos(a) * rr, y, t.z + Math.sin(a) * rr, bulbCols[k % bulbCols.length], 0.33, 0);
    }
  });

  /* snowdrifts: two layers (blue-shadow base + bright crown), piled against walls and around the rim */
  const drifts = [];
  const tryDrift = (x, z, s) => {
    if (distAnyPath(x, z) < PATH_HALF_W + 1.4 || Math.hypot(x - PLAZA.x, z - PLAZA.z) < PLAZA.r + 1.6 || inPond(x, z, 1.5) || nearAnyApron(x, z, 5) || inAnyBuilding(x, z, 0.3)) return;
    if (world.obstacles.some((o) => Math.hypot(o.x - x, o.z - z) < o.r + s * 0.6)) return;
    drifts.push({ x, z, s });
  };
  Object.values(BUILDINGS).forEach((b) => {
    for (let k = 0; k < 11; k++) {
      const side = k % 4, t = (R() - 0.5) * 2;
      const lx = side < 2 ? t * (b.w / 2 + 0.5) : (side === 2 ? -(b.w / 2 + 1.0) : (b.w / 2 + 1.0)), lz = side < 2 ? (side === 0 ? -(b.d / 2 + 1.1) : (b.d / 2 + 1.4)) : t * (b.d / 2 + 0.5);
      const [wx, wz] = toWorld(b, lx, lz); tryDrift(wx + (R() - 0.5), wz + (R() - 0.5), 0.9 + R() * 1.0);
    }
  });
  for (let i = 0; i < 70; i++) { const th = R() * TAU, r = 25 + R() * 24; tryDrift(Math.cos(th) * r, Math.sin(th) * r, 1.1 + R() * 2.0); }
  const dA = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 1), M.snowBlue, drifts.length), dB = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 1), M.snow, drifts.length);
  drifts.forEach((d, i) => {
    qq.setFromAxisAngle(v3(0, 1, 0), R() * TAU); mm.compose(v3(d.x, -0.1, d.z), qq, v3(d.s * 1.7, d.s * 0.55, d.s * 1.2)); dA.setMatrixAt(i, mm);
    mm.compose(v3(d.x + (R() - 0.5) * 0.3, 0.05 + d.s * 0.07, d.z + (R() - 0.5) * 0.3), qq, v3(d.s * 1.25, d.s * 0.5, d.s * 0.85)); dB.setMatrixAt(i, mm);
  });
  [dA, dB].forEach((m) => { m.castShadow = true; m.receiveShadow = true; G.add(m); });

  /* candy-cane street lamps (+ garlands between the plaza ones) */
  const poleGeo = new THREE.CylinderGeometry(0.075, 0.075, 3.3, 8), hookGeo = new THREE.TorusGeometry(0.4, 0.07, 6, 16, Math.PI), capGeo = new THREE.ConeGeometry(0.2, 0.2, 6), lanternGeo = new THREE.SphereGeometry(0.15, 8, 6);
  const lampAt = (x, z, towardX, towardZ) => {
    const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = Math.atan2(-(towardZ - z), towardX - x);
    add(poleGeo, M.candy, 0, 1.65, 0, { parent: g }); add(hookGeo, M.candy, 0.4, 3.3, 0, { parent: g });
    add(lanternGeo, M.lamp, 0.8, 3.02, 0, { parent: g, cast: false }); add(capGeo, M.red, 0.8, 3.24, 0, { parent: g, cast: false });
    const w = add(new THREE.TorusGeometry(0.2, 0.06, 6, 12), M.green, 0, 2.55, 0, { parent: g, cast: false }); w.rotation.x = Math.PI / 2;
    add(new THREE.SphereGeometry(0.1, 6, 5), M.red, 0.18, 2.55, 0, { parent: g, cast: false });
    G.add(g);
    const c = Math.cos(g.rotation.y), s = Math.sin(g.rotation.y); // world position of the lantern
    const lx = x + 0.8 * c, lz = z - 0.8 * s;
    fx.glow.add(lx, 3.0, lz, "#ffd9a0", 3.1, 1);
    world.obstacles.push({ x, z, r: 0.3 }); world.lampSpots.push({ x: lx, z: lz, y: 3.0, px: x, pz: z });
  };
  PATHS.forEach((poly, pi) => {
    let acc = 3.5, side = 1;
    for (let i = 0; i < poly.length - 1; i++) {
      const [ax, az] = poly[i], [bx, bz] = poly[i + 1], len = Math.hypot(bx - ax, bz - az), dx = (bx - ax) / len, dz = (bz - az) / len;
      for (let s = acc; s < len - 1.8; s += 9) {
        const x = ax + dx * s - dz * side * (PATH_HALF_W + 0.85), z = az + dz * s + dx * side * (PATH_HALF_W + 0.85);
        if (Math.hypot(x - PLAZA.x, z - PLAZA.z) > PLAZA.r + 1.4 && !inAnyBuilding(x, z, 1) && distAnyPath(x, z, pi) > PATH_HALF_W + 1.1) lampAt(x, z, x - (-dz * side) * 2, z - dx * side * 2);
        side = -side; acc = 9 - (len - s) % 9;
      }
      acc = Math.max(2, acc - len);
    }
  });
  const ringLamps = [];
  for (let k = 0; k < 12; k++) {
    const a = k * (TAU / 12) + 0.26, x = PLAZA.x + Math.cos(a) * (PLAZA.r + 0.9), z = PLAZA.z + Math.sin(a) * (PLAZA.r + 0.9);
    if (distAnyPath(x, z) < PATH_HALF_W + 1.0 || inAnyBuilding(x, z, 1.5)) continue;
    lampAt(x, z, PLAZA.x, PLAZA.z); ringLamps.push({ x, z });
  }
  // garlands (with red bows + fairy lights) between neighbouring ring lamps
  const garlandMat = new THREE.MeshStandardMaterial({ color: 0x2e7d4b, roughness: 0.85, flatShading: true });
  const bowGeo = new THREE.OctahedronGeometry(0.17, 0);
  for (let i = 0; i < ringLamps.length; i++) {
    const a = ringLamps[i], b = ringLamps[(i + 1) % ringLamps.length];
    if (Math.hypot(a.x - b.x, a.z - b.z) > 9.5) continue;
    const mid = v3((a.x + b.x) / 2, 2.55, (a.z + b.z) / 2), curve = new THREE.CatmullRomCurve3([v3(a.x, 3.1, a.z), mid, v3(b.x, 3.1, b.z)]);
    G.add(Object.assign(new THREE.Mesh(new THREE.TubeGeometry(curve, 14, 0.07, 5), garlandMat), { castShadow: true }));
    add(bowGeo, M.red, mid.x, mid.y + 0.1, mid.z, { cast: false });
    fx.glow.string([v3(a.x, 3.1, a.z), mid.clone().setY(2.5), v3(b.x, 3.1, b.z)], bulbCols, 0.85, 0.3);
  }

  /* snowmen */
  [[8.5, -9.5, 0.4], [-15.5, 12.5, -0.8], [14, 7.5, 2.4]].forEach(([x, z, rot]) => {
    if (distAnyPath(x, z) < PATH_HALF_W + 1.2 || Math.hypot(x - PLAZA.x, z - PLAZA.z) < PLAZA.r + 1) { x += 3; }
    const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = rot; G.add(g);
    [[0.78, 0.7], [0.56, 1.72], [0.4, 2.52]].forEach(([r, y]) => add(new THREE.IcosahedronGeometry(r, 1), M.snow, 0, y - 0.1 + 0.1, 0, { parent: g }));
    [[-0.14, 2.6], [0.14, 2.6]].forEach(([ex, ey]) => add(new THREE.SphereGeometry(0.04, 6, 5), M.black, ex, ey, 0.37, { parent: g, cast: false }));
    add(new THREE.ConeGeometry(0.06, 0.4, 6), M.plain(0xf28c28), 0, 2.5, 0.5, { parent: g, cast: false }).rotation.x = Math.PI / 2;
    [0.8, 1.15].forEach((ey) => add(new THREE.SphereGeometry(0.05, 6, 5), M.black, 0, 1.7 + (ey - 0.8) * -1, 0.55, { parent: g, cast: false }));
    add(new THREE.TorusGeometry(0.36, 0.1, 6, 14), M.red, 0, 2.2, 0, { parent: g, cast: false }).rotation.x = Math.PI / 2;
    add(new THREE.BoxGeometry(0.12, 0.5, 0.06), M.red, 0.3, 1.95, 0.1, { parent: g, cast: false });
    add(new THREE.CylinderGeometry(0.3, 0.3, 0.05, 10), M.black, 0, 2.92, 0, { parent: g, cast: false });
    add(new THREE.CylinderGeometry(0.2, 0.22, 0.34, 10), M.black, 0, 3.1, 0, { parent: g, cast: false });
    [-1, 1].forEach((sd) => { const arm = add(new THREE.CylinderGeometry(0.03, 0.03, 0.9, 4), M.woodDark, sd * 0.7, 1.85, 0, { parent: g, cast: false }); arm.rotation.z = sd * 1.0; });
    world.obstacles.push({ x, z, r: 0.95 });
  });

  world.update = (dt, t) => { world.floaters.forEach((f) => { f.g.position.y = f.y + Math.sin(t * f.sp + f.ph) * f.amp; f.g.rotation.y += dt * 0.02; }); };
  return world;
}
