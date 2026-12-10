// Grid A* navigation over the island. Outdoor only: agents leave buildings through each spot's
// interior `route` waypoints and the grid takes over from the building's front apron.
//   • blocked cells: building footprints, the pond, trees/lamps/props (world.obstacles), conveyor legs
//   • walkway tiles are cheaper than snow, so agents prefer the brick paths
//   • the raw A* result is string-pulled (line-of-sight smoothing) but never at the cost of leaving a path
import { BUILDINGS, ISLAND, PLAZA } from "./config.js";
import { inBuilding, inPond, onPath } from "./layout.js";

const CELL = 0.8, HALF = 44, N = Math.ceil((HALF * 2) / CELL);
const AGENT_R = 0.38;

class Heap { // tiny binary min-heap keyed on f
  constructor() { this.a = []; }
  get size() { return this.a.length; }
  push(n, f) { const a = this.a; a.push([f, n]); let i = a.length - 1; while (i > 0) { const p = (i - 1) >> 1; if (a[p][0] <= a[i][0]) break; [a[p], a[i]] = [a[i], a[p]]; i = p; } }
  pop() { const a = this.a, top = a[0], last = a.pop(); if (a.length) { a[0] = last; let i = 0; for (;;) { let l = i * 2 + 1, r = l + 1, m = i; if (l < a.length && a[l][0] < a[m][0]) m = l; if (r < a.length && a[r][0] < a[m][0]) m = r; if (m === i) break; [a[m], a[i]] = [a[i], a[m]]; i = m; } } return top[1]; }
}

export class Nav {
  constructor({ obstacles = [], extraCircles = [], extraRects = [] }) {
    this.blocked = new Uint8Array(N * N); this.cost = new Float32Array(N * N).fill(1);
    this.circles = [...obstacles, ...extraCircles]; this.rects = extraRects;
    for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
      const [x, z] = this.center(i, j), k = j * N + i;
      let b = Math.hypot(x, z) > ISLAND.flatR - 2.2;
      if (!b) for (const d of Object.values(BUILDINGS)) if (inBuilding(d, x, z, AGENT_R + 0.35)) { b = true; break; }
      if (!b && inPond(x, z, AGENT_R + 0.5)) b = true;
      if (!b) for (const o of this.circles) if (Math.hypot(x - o.x, z - o.z) < o.r + AGENT_R) { b = true; break; }
      if (!b) for (const r of this.rects) if (x > r.x0 - AGENT_R && x < r.x1 + AGENT_R && z > r.z0 - AGENT_R && z < r.z1 + AGENT_R) { b = true; break; }
      this.blocked[k] = b ? 1 : 0;
      this.cost[k] = onPath(x, z, 0.2) ? 0.55 : 1.0 + (Math.hypot(x - PLAZA.x, z - PLAZA.z) < 6 ? 0 : 0);
    }
    this.g = new Float32Array(N * N); this.from = new Int32Array(N * N); this.seen = new Uint32Array(N * N); this.stamp = 0;
  }
  center(i, j) { return [-HALF + (i + 0.5) * CELL, -HALF + (j + 0.5) * CELL]; }
  cellOf(x, z) { return [Math.max(0, Math.min(N - 1, Math.floor((x + HALF) / CELL))), Math.max(0, Math.min(N - 1, Math.floor((z + HALF) / CELL)))]; }
  isBlocked(x, z) { const [i, j] = this.cellOf(x, z); return this.blocked[j * N + i] === 1; }
  /** nearest free cell centre (spiral search) */
  nearestFree(x, z) {
    const [ci, cj] = this.cellOf(x, z);
    if (!this.blocked[cj * N + ci]) return [x, z];
    for (let r = 1; r < 14; r++) {
      let best = null, bd = 1e9;
      for (let dj = -r; dj <= r; dj++) for (let di = -r; di <= r; di++) {
        if (Math.max(Math.abs(di), Math.abs(dj)) !== r) continue;
        const i = ci + di, j = cj + dj; if (i < 0 || j < 0 || i >= N || j >= N || this.blocked[j * N + i]) continue;
        const [px, pz] = this.center(i, j), d = Math.hypot(px - x, pz - z); if (d < bd) { bd = d; best = [px, pz]; }
      }
      if (best) return best;
    }
    return [x, z];
  }
  /** free line of sight with sampling every ~0.3 m; returns accumulated cost or -1 when blocked */
  los(ax, az, bx, bz) {
    const d = Math.hypot(bx - ax, bz - az), n = Math.max(1, Math.ceil(d / 0.3)); let c = 0;
    for (let s = 0; s <= n; s++) {
      const t = s / n, x = ax + (bx - ax) * t, z = az + (bz - az) * t, [i, j] = this.cellOf(x, z), k = j * N + i;
      if (this.blocked[k]) return -1; c += this.cost[k] * (d / n);
    }
    return c;
  }
  /** → array of [x,z] (start excluded when identical), or null when unreachable */
  path(sx, sz, gx, gz) {
    [sx, sz] = this.nearestFree(sx, sz); [gx, gz] = this.nearestFree(gx, gz);
    const [si, sj] = this.cellOf(sx, sz), [gi, gj] = this.cellOf(gx, gz), S = sj * N + si, G = gj * N + gi;
    if (S === G) return [[gx, gz]];
    const st = ++this.stamp, open = new Heap(), g = this.g, from = this.from, seen = this.seen, closed = new Uint8Array(N * N);
    g[S] = 0; seen[S] = st; from[S] = -1; open.push(S, 0);
    const h = (k) => { const i = k % N, j = (k / N) | 0; const dx = Math.abs(i - gi), dz = Math.abs(j - gj); return (Math.max(dx, dz) + 0.414 * Math.min(dx, dz)) * CELL * 0.55; };
    let found = false, guard = 0;
    while (open.size && guard++ < 40000) {
      const k = open.pop(); if (closed[k]) continue; closed[k] = 1;
      if (k === G) { found = true; break; }
      const i = k % N, j = (k / N) | 0;
      for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
        if (!di && !dj) continue; const ni = i + di, nj = j + dj; if (ni < 0 || nj < 0 || ni >= N || nj >= N) continue;
        const nk = nj * N + ni; if (this.blocked[nk] || closed[nk]) continue;
        if (di && dj && (this.blocked[j * N + ni] || this.blocked[nj * N + i])) continue; // no corner cutting
        const step = (di && dj ? 1.414 : 1) * CELL * 0.5 * (this.cost[k] + this.cost[nk]), ng = g[k] + step;
        if (seen[nk] !== st || ng < g[nk]) { seen[nk] = st; g[nk] = ng; from[nk] = k; open.push(nk, ng + h(nk)); }
      }
    }
    if (!found) return null;
    const cells = []; for (let k = G; k !== -1; k = from[k]) cells.push(k); cells.reverse();
    let pts = cells.map((k) => this.center(k % N, (k / N) | 0));
    pts[0] = [sx, sz]; pts[pts.length - 1] = [gx, gz];
    return this.smooth(pts);
  }
  /** string-pulling that refuses shortcuts that cost noticeably more than the walkway they replace */
  smooth(pts) {
    if (pts.length < 3) return pts;
    const seg = (a, b) => { // cost of the original polyline between index a and b
      let c = 0; for (let i = a; i < b; i++) { const d = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]); const [ci, cj] = this.cellOf((pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2); c += d * this.cost[cj * N + ci]; } return c;
    };
    const out = [pts[0]]; let a = 0;
    while (a < pts.length - 1) {
      let best = a + 1;
      for (let b = pts.length - 1; b > a + 1; b--) {
        const lc = this.los(pts[a][0], pts[a][1], pts[b][0], pts[b][1]);
        if (lc >= 0 && lc <= seg(a, b) * 1.04) { best = b; break; }
      }
      out.push(pts[best]); a = best;
    }
    return out;
  }
}
