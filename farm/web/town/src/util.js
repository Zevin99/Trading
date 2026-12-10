// Small shared helpers: math, seeded random, value noise, easing, tweens.
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export const damp = (a, b, lambda, dt) => lerp(a, b, 1 - Math.exp(-lambda * dt));
export const smoothstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
export const TAU = Math.PI * 2;
export const wrapPi = (a) => { a = (a + Math.PI) % TAU; if (a < 0) a += TAU; return a - Math.PI; };
export const angleDamp = (a, b, lambda, dt) => a + wrapPi(b - a) * (1 - Math.exp(-lambda * dt));

export const ease = {
  inOut: (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
  out: (t) => 1 - Math.pow(1 - t, 3),
  inOutSine: (t) => -(Math.cos(Math.PI * t) - 1) / 2,
};

// mulberry32: tiny seeded PRNG so the town is identical on every load
export function rng(seed = 1) {
  let a = seed >>> 0;
  const f = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  f.range = (lo, hi) => lo + f() * (hi - lo);
  f.int = (lo, hi) => Math.floor(lo + f() * (hi - lo + 1));
  f.pick = (arr) => arr[Math.floor(f() * arr.length)];
  return f;
}
export const R = rng(20241224); // world-building random
export const rnd = (a, b) => Math.random() * (b - a) + a; // runtime (non-deterministic) random
export const pick = (a) => a[Math.floor(Math.random() * a.length)];

// 2D value noise + fbm (deterministic, no allocation)
function h2(ix, iz) {
  let h = (ix * 374761393 + iz * 668265263) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967295;
}
export function noise2(x, z) {
  const ix = Math.floor(x), iz = Math.floor(z), fx = x - ix, fz = z - iz;
  const u = fx * fx * (3 - 2 * fx), v = fz * fz * (3 - 2 * fz);
  return lerp(lerp(h2(ix, iz), h2(ix + 1, iz), u), lerp(h2(ix, iz + 1), h2(ix + 1, iz + 1), u), v);
}
export function fbm(x, z, oct = 3) {
  let s = 0, a = 0.5, f = 1;
  for (let i = 0; i < oct; i++) { s += a * noise2(x * f, z * f); f *= 2; a *= 0.5; }
  return s;
}

// Fire-and-forget tweens advanced by the main loop
export class Tweens {
  constructor() { this.list = []; }
  add(duration, onUpdate, onDone, easeFn = ease.inOut) {
    const t = { duration, e: 0, onUpdate, onDone, easeFn, dead: false };
    this.list.push(t);
    return t;
  }
  update(dt) {
    for (const t of this.list) {
      t.e += dt;
      const k = clamp(t.e / t.duration, 0, 1);
      if (!t.dead) t.onUpdate(t.easeFn(k), k);
      if (k >= 1) { t.dead = true; if (t.onDone) t.onDone(); }
    }
    this.list = this.list.filter((t) => !t.dead);
  }
}

// Tiny event bus (HUD <-> sim <-> backend hooks)
export class Bus {
  constructor() { this.h = {}; }
  on(ev, fn) { (this.h[ev] = this.h[ev] || []).push(fn); return () => this.off(ev, fn); }
  off(ev, fn) { this.h[ev] = (this.h[ev] || []).filter((f) => f !== fn); }
  emit(ev, p) { (this.h[ev] || []).forEach((f) => { try { f(p); } catch (e) { console.warn("bus", ev, e); } }); }
}
