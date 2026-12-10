// Geometry helpers shared by the world builder, buildings and the nav grid.
import { BUILDINGS, PATHS, PATH_HALF_W, PLAZA, POND } from "./config.js";

/** world → building-local (x right, z FRONT) */
export function toLocal(d, x, z) {
  const dx = x - d.x, dz = z - d.z, c = Math.cos(d.rot), s = Math.sin(d.rot);
  return [dx * c - dz * s, dx * s + dz * c];
}
/** building-local → world */
export function toWorld(d, lx, lz) {
  const c = Math.cos(d.rot), s = Math.sin(d.rot);
  return [d.x + lx * c + lz * s, d.z - lx * s + lz * c];
}
export const inBuilding = (d, x, z, m = 0) => { const [lx, lz] = toLocal(d, x, z); return Math.abs(lx) <= d.w / 2 + m && Math.abs(lz) <= d.d / 2 + m; };
export const doorPos = (d) => toWorld(d, 0, d.d / 2);
export const apron = (d, out = 2.6) => toWorld(d, 0, d.d / 2 + out);

export function distSeg(px, pz, ax, az, bx, bz) {
  const abx = bx - ax, abz = bz - az, l2 = abx * abx + abz * abz || 1e-9;
  const t = Math.max(0, Math.min(1, ((px - ax) * abx + (pz - az) * abz) / l2));
  return Math.hypot(px - (ax + abx * t), pz - (az + abz * t));
}
export function distPoly(px, pz, poly) {
  let m = 1e9;
  for (let i = 0; i < poly.length - 1; i++) m = Math.min(m, distSeg(px, pz, poly[i][0], poly[i][1], poly[i + 1][0], poly[i + 1][1]));
  return m;
}
export const distAnyPath = (px, pz, skip = -1) => { let m = 1e9; PATHS.forEach((p, i) => { if (i !== skip) m = Math.min(m, distPoly(px, pz, p)); }); return m; };
export const onPath = (px, pz, extra = 0) => distAnyPath(px, pz) <= PATH_HALF_W + extra || Math.hypot(px - PLAZA.x, pz - PLAZA.z) <= PLAZA.r + extra;
export const inPond = (px, pz, m = 0) => { const dx = (px - POND.x) / (POND.rx + m), dz = (pz - POND.z) / (POND.rz + m); return dx * dx + dz * dz <= 1; };
export const inAnyBuilding = (px, pz, m = 0) => Object.values(BUILDINGS).some((b) => inBuilding(b, px, pz, m));
export const nearAnyApron = (px, pz, r) => Object.values(BUILDINGS).some((b) => { const [ax, az] = apron(b, 2.2); return Math.hypot(px - ax, pz - az) < r; });
