// GPU particle systems + effects: snowfall, chimney smoke, fairy-light glow points,
// firework / sparkle bursts, footprints in the snow, candy-cane energy arcs, holograms.
import * as THREE from "three";
import { U } from "./lighting.js";
import { clamp, rng } from "./util.js";

/* ──────────────────────────  SNOWFALL  ──────────────────────────
 * One Points draw. Every flake's motion is computed in the vertex shader from (seed, time):
 *   fall  = y - t*speed (wrapped)       drift = wind*t + sin wobble
 * Positions wrap inside a box that follows the camera target, so snow is always around you.
 * uIntensity culls a fraction of flakes (aRand > intensity ⇒ size 0): Clear / Flurries / Blizzard. */
export class Snow {
  constructor(scene, count = 14000) {
    const r = rng(99), pos = new Float32Array(count * 3), rand = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) { pos[i * 3] = r(); pos[i * 3 + 1] = r(); pos[i * 3 + 2] = r(); rand[i * 3] = r(); rand[i * 3 + 1] = r(); rand[i * 3 + 2] = r(); }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); // normalized 0..1 spawn cell
    g.setAttribute("aRand", new THREE.BufferAttribute(rand, 3));
    this.u = {
      uTime: U.time, uCenter: { value: new THREE.Vector3() }, uBox: { value: new THREE.Vector3(120, 56, 120) },
      uWind: { value: new THREE.Vector2(0.6, 0.2) }, uSpeed: { value: 1.6 }, uIntensity: { value: 0.35 },
      uColor: { value: new THREE.Color("#ffffff") }, uScale: U.vscale, uBright: U.bright, uSize: { value: 0.16 },
    };
    this.mat = new THREE.ShaderMaterial({
      uniforms: this.u, transparent: true, depthWrite: false, fog: false,
      vertexShader: `
        attribute vec3 aRand; uniform float uTime, uSpeed, uIntensity, uScale, uSize; uniform vec3 uCenter, uBox; uniform vec2 uWind;
        varying float vA;
        void main(){
          float on = step(aRand.x, uIntensity);                       // fraction of flakes that exist
          float fallK = uSpeed * (0.55 + aRand.y * 0.9);
          vec3 p = position * uBox;
          p.y -= uTime * fallK;
          p.x += uTime * uWind.x * (0.6 + aRand.z) + sin(uTime * (0.6 + aRand.z) + aRand.y * 40.0) * 0.9;
          p.z += uTime * uWind.y * (0.6 + aRand.z) + cos(uTime * (0.5 + aRand.y) + aRand.z * 40.0) * 0.9;
          vec3 c = uCenter - uBox * 0.5; c.y = -6.0;
          p = c + mod(p - c, uBox);                                    // wrap into the camera-following box
          vec4 mv = viewMatrix * vec4(p, 1.0);
          float dist = -mv.z;
          float near = smoothstep(1.5, 5.0, dist), far = 1.0 - smoothstep(70.0, 130.0, dist);
          vA = on * near * far * (0.55 + 0.45 * aRand.z);
          gl_PointSize = uSize * (0.6 + aRand.y * 1.1) * uScale / max(dist, 0.1) * on;
          gl_PointSize = clamp(gl_PointSize, 0.0, 22.0);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform vec3 uColor; uniform float uBright; varying float vA;
        void main(){ float d = length(gl_PointCoord - 0.5) * 2.0; float a = smoothstep(1.0, 0.15, d) * vA;
          if (a < 0.01) discard; gl_FragColor = vec4(uColor * (0.75 + 0.5 * uBright), a); }`,
    });
    this.points = new THREE.Points(g, this.mat);
    this.points.frustumCulled = false; this.points.renderOrder = 20;
    scene.add(this.points);
    this.preset = "flurries";
    this.setPreset("flurries", 1);
  }
  /** Clear | Flurries | Blizzard (slider scales the preset's intensity) */
  setPreset(name, k = 1) {
    this.preset = name;
    const P = { clear: [0, 0.3, 0.2, 1.2], flurries: [0.3, 0.9, 0.35, 1.5], blizzard: [1, 4.2, 1.6, 2.6] }[name] || [0.3, 0.9, 0.35, 1.5];
    this.baseWind = [P[1], P[2]]; const w = this.windK == null ? 1 : this.windK;
    this.targetIntensity = P[0] * k; this.targetWind = [P[1] * w, P[2] * w]; this.targetSpeed = P[3];
  }
  /** wind slider: scales the active preset's wind (0 = still air … 2 = gale) */
  setWind(k) { this.windK = k; this.targetWind = [this.baseWind[0] * k, this.baseWind[1] * k]; }
  setIntensity(k) { // direct slider 0..1
    this.targetIntensity = clamp(k, 0, 1);
  }
  update(dt, center, tint) {
    const u = this.u, e = 1 - Math.exp(-dt * 1.6);
    u.uIntensity.value += (this.targetIntensity - u.uIntensity.value) * e;
    u.uWind.value.x += (this.targetWind[0] - u.uWind.value.x) * e; u.uWind.value.y += (this.targetWind[1] - u.uWind.value.y) * e;
    u.uSpeed.value += (this.targetSpeed - u.uSpeed.value) * e;
    u.uCenter.value.copy(center);
    u.uColor.value.copy(tint);
    this.points.visible = u.uIntensity.value > 0.003;
  }
}

/* ──────────────────────────  CHIMNEY SMOKE  ──────────────────────────  */
export class Smoke {
  constructor(scene) {
    this.emitters = []; this.scene = scene; this.u = {
      uTime: U.time, uScale: U.vscale, uBright: U.bright, uWind: { value: new THREE.Vector2(0.7, 0.2) }, uWarm: { value: 0 },
    };
    this.mat = new THREE.ShaderMaterial({
      uniforms: this.u, transparent: true, depthWrite: false, fog: false,
      vertexShader: `
        attribute vec4 aOrigin; attribute vec2 aSeed; uniform float uTime, uScale; uniform vec2 uWind; varying float vA; varying float vT;
        void main(){
          float t = fract(uTime * (0.09 + aSeed.y * 0.05) + aSeed.x);
          vT = t;
          vec3 p = aOrigin.xyz;
          p.y += t * 6.5 * aOrigin.w;
          p.xz += uWind * t * t * 7.0 + vec2(sin(aSeed.x * 40.0 + t * 4.0), cos(aSeed.x * 30.0 + t * 3.5)) * 0.35 * t;
          vec4 mv = viewMatrix * vec4(p, 1.0);
          vA = smoothstep(0.0, 0.1, t) * (1.0 - t) * 0.55;
          gl_PointSize = clamp((0.9 + t * 3.4) * aOrigin.w * uScale / max(-mv.z, 0.1), 1.0, 90.0);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform float uBright; uniform float uWarm; varying float vA; varying float vT;
        void main(){ float d = length(gl_PointCoord - 0.5) * 2.0; float a = smoothstep(1.0, 0.0, d) * vA; if (a < 0.01) discard;
          vec3 c = mix(vec3(0.82, 0.84, 0.9), vec3(0.55, 0.57, 0.66), vT) * (0.3 + 0.9 * uBright);
          c += vec3(1.0, 0.55, 0.2) * (1.0 - vT) * 0.35 * (1.0 - uBright) * 1.4;       // glow from the fire below
          gl_FragColor = vec4(c, a); }`,
    });
    this.mesh = null;
  }
  /** add a chimney emitter (world pos) — call build() once after all are added */
  add(x, y, z, scale = 1, n = 28) { this.emitters.push({ x, y, z, scale, n }); }
  build() {
    const total = this.emitters.reduce((s, e) => s + e.n, 0), org = new Float32Array(total * 4), seed = new Float32Array(total * 2), pos = new Float32Array(total * 3);
    const r = rng(5); let k = 0;
    for (const e of this.emitters) for (let i = 0; i < e.n; i++, k++) {
      org.set([e.x, e.y, e.z, e.scale], k * 4); seed.set([i / e.n + r() * 0.02, r()], k * 2);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("aOrigin", new THREE.BufferAttribute(org, 4));
    g.setAttribute("aSeed", new THREE.BufferAttribute(seed, 2));
    this.mesh = new THREE.Points(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = 15;
    this.scene.add(this.mesh);
  }
}

/* ──────────────────────────  FAIRY LIGHTS / GLOW POINTS  ──────────────────────────
 * Every string-light bulb, lamp glow and ornament sparkle in the town is one point in ONE draw call.
 * kind 0 = bulb (twinkles in a coloured chase), 1 = lamp/halo (steady), 2 = star/beacon (pulses). */
export class GlowPoints {
  constructor(scene) { this.scene = scene; this.pts = []; this.mesh = null; }
  add(x, y, z, color, size = 0.35, kind = 0) { const c = new THREE.Color(color); this.pts.push(x, y, z, c.r, c.g, c.b, size, kind, Math.random() * 6.28); }
  /** a string of bulbs along a curve (array of Vector3) */
  string(curvePoints, colors, spacing = 0.7, size = 0.3) {
    const curve = new THREE.CatmullRomCurve3(curvePoints), len = curve.getLength(), n = Math.max(2, Math.floor(len / spacing));
    for (let i = 0; i <= n; i++) { const p = curve.getPoint(i / n); this.add(p.x, p.y, p.z, colors[i % colors.length], size, 0); }
  }
  build() {
    const n = this.pts.length / 9, pos = new Float32Array(n * 3), col = new Float32Array(n * 3), meta = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const o = i * 9; pos.set([this.pts[o], this.pts[o + 1], this.pts[o + 2]], i * 3); col.set([this.pts[o + 3], this.pts[o + 4], this.pts[o + 5]], i * 3);
      meta.set([this.pts[o + 6], this.pts[o + 7], this.pts[o + 8]], i * 3);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("aColor", new THREE.BufferAttribute(col, 3)); g.setAttribute("aMeta", new THREE.BufferAttribute(meta, 3));
    this.mat = new THREE.ShaderMaterial({
      uniforms: { uTime: U.time, uBulbs: U.bulbs, uScale: U.vscale }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false,
      vertexShader: `
        attribute vec3 aColor; attribute vec3 aMeta; uniform float uTime, uBulbs, uScale; varying vec3 vC; varying float vK;
        void main(){
          float kind = aMeta.y, ph = aMeta.z;
          float tw = kind < 0.5 ? 0.62 + 0.38 * sin(uTime * (1.6 + fract(ph) * 1.6) + ph * 3.0) : (kind < 1.5 ? 1.0 : 0.7 + 0.3 * sin(uTime * 2.2 + ph));
          float day = kind < 0.5 ? 0.16 : 0.34;                                   // bulbs are faint in daylight, lamps stay a little warm
          float lit = mix(day, 1.0, clamp(uBulbs, 0.0, 1.0)) * (0.7 + 0.5 * clamp(uBulbs - 1.0, 0.0, 1.0));
          vC = aColor * tw * lit; vK = kind;
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          gl_PointSize = clamp(aMeta.x * (kind > 0.5 ? 1.0 : 1.0) * uScale / max(-mv.z, 0.1), 2.0, 120.0);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        varying vec3 vC; varying float vK;
        void main(){ float d = length(gl_PointCoord - 0.5) * 2.0; float core = smoothstep(0.34, 0.0, d); float halo = exp(-d * d * 5.0);
          float k = vK > 0.5 ? 0.62 : 0.5;
          vec3 c = vC * (halo * k + core * 1.4); if (max(c.r, max(c.g, c.b)) < 0.004) discard; gl_FragColor = vec4(c, 1.0); }`,
    });
    this.mesh = new THREE.Points(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = 18;
    this.scene.add(this.mesh);
  }
}

/* ──────────────────────────  FIREWORK / SPARKLE BURSTS  ──────────────────────────
 * A pool of particles whose entire trajectory is evaluated in the vertex shader from
 * (origin, velocity, birth time, life). burst() just writes a slice of the pool. */
export class Bursts {
  constructor(scene, max = 2600) {
    this.max = max; this.head = 0;
    this.org = new Float32Array(max * 3); this.vel = new Float32Array(max * 3); this.life = new Float32Array(max * 2); this.col = new Float32Array(max * 3); this.size = new Float32Array(max);
    this.life.fill(0); this.size.fill(1);
    this.g = new THREE.BufferGeometry();
    this.g.setAttribute("position", new THREE.BufferAttribute(this.org, 3)); this.g.setAttribute("aVel", new THREE.BufferAttribute(this.vel, 3));
    this.g.setAttribute("aLife", new THREE.BufferAttribute(this.life, 2)); this.g.setAttribute("aColor", new THREE.BufferAttribute(this.col, 3)); this.g.setAttribute("aSize", new THREE.BufferAttribute(this.size, 1));
    this.mat = new THREE.ShaderMaterial({
      uniforms: { uTime: U.time, uScale: U.vscale }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false,
      vertexShader: `
        attribute vec3 aVel; attribute vec2 aLife; attribute vec3 aColor; attribute float aSize; uniform float uTime, uScale; varying vec3 vC; varying float vA;
        void main(){
          float t = uTime - aLife.x; float k = t / aLife.y;
          if (t < 0.0 || k > 1.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); gl_PointSize = 0.0; vA = 0.0; return; }
          vec3 p = position + aVel * t * (1.0 - 0.35 * k) + vec3(0.0, -4.2 * t * t * 0.5, 0.0);      // drag + gravity
          vec4 mv = viewMatrix * vec4(p, 1.0);
          vA = (1.0 - k) * (0.6 + 0.4 * sin(t * 40.0 + aSize * 9.0)); vC = aColor;
          gl_PointSize = clamp(aSize * (1.0 - 0.5 * k) * uScale / max(-mv.z, 0.1), 1.0, 70.0);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `varying vec3 vC; varying float vA; void main(){ float d = length(gl_PointCoord - 0.5) * 2.0; float a = exp(-d * d * 4.0) * vA; if (a < 0.01) discard; gl_FragColor = vec4(vC * a * 1.6, 1.0); }`,
    });
    this.mesh = new THREE.Points(this.g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = 25;
    scene.add(this.mesh);
  }
  _put(o, v, c, life, size, t0) {
    const i = this.head; this.head = (this.head + 1) % this.max;
    this.org.set([o.x, o.y, o.z], i * 3); this.vel.set([v.x, v.y, v.z], i * 3); this.life.set([t0, life], i * 2); this.col.set([c.r, c.g, c.b], i * 3); this.size[i] = size;
  }
  _flush() { for (const k of ["position", "aVel", "aLife", "aColor", "aSize"]) this.g.attributes[k].needsUpdate = true; }
  /** spherical firework: n sparks in `colors`, radius ≈ speed*life */
  firework(origin, n = 220, colors = ["#ffd166", "#ff5d73", "#7cf5a8", "#7ad7ff", "#ffffff"], speed = 11, t0 = U.time.value) {
    const cs = colors.map((c) => new THREE.Color(c)), pick = cs[Math.floor(Math.random() * cs.length)], pick2 = cs[Math.floor(Math.random() * cs.length)];
    for (let i = 0; i < n; i++) {
      const u = Math.random() * 2 - 1, th = Math.random() * 6.283, s = Math.sqrt(1 - u * u), sp = speed * (0.55 + Math.random() * 0.5);
      this._put(origin, { x: Math.cos(th) * s * sp, y: u * sp, z: Math.sin(th) * s * sp }, Math.random() < 0.7 ? pick : pick2, 1.6 + Math.random() * 0.9, 0.55 + Math.random() * 0.5, t0);
    }
    this._flush();
  }
  /** small glittery puff (spawn poof, QA check, wrapping) */
  sparkle(origin, color = "#ffe9a8", n = 40, speed = 3, size = 0.35, t0 = U.time.value) {
    const c = new THREE.Color(color);
    for (let i = 0; i < n; i++) {
      const u = Math.random() * 2 - 1, th = Math.random() * 6.283, s = Math.sqrt(1 - u * u), sp = speed * (0.3 + Math.random() * 0.8);
      this._put(origin, { x: Math.cos(th) * s * sp, y: Math.abs(u) * sp + 0.6, z: Math.sin(th) * s * sp }, c, 0.7 + Math.random() * 0.6, size * (0.6 + Math.random() * 0.8), t0);
    }
    this._flush();
  }
  /** stream of embers/sparks for the sleigh trail */
  trail(origin, color = "#ffd166", n = 3) {
    const c = new THREE.Color(color);
    for (let i = 0; i < n; i++) this._put(origin, { x: (Math.random() - 0.5) * 1.5, y: (Math.random() - 0.7) * 1.2, z: (Math.random() - 0.5) * 1.5 }, c, 0.9 + Math.random() * 0.8, 0.5 + Math.random() * 0.4, U.time.value);
    this._flush();
  }
}

/* ──────────────────────────  FOOTPRINTS  ──────────────────────────
 * Instanced oval decals that fade out. Alpha is computed in the fragment shader from (now - birth). */
export class Footprints {
  constructor(scene, max = 420) {
    this.max = max; this.i = 0;
    const geo = new THREE.CircleGeometry(1, 10); geo.rotateX(-Math.PI / 2);
    this.birth = new Float32Array(max).fill(-999);
    geo.setAttribute("aBirth", new THREE.InstancedBufferAttribute(this.birth, 1));
    this.mat = new THREE.ShaderMaterial({
      uniforms: { uTime: U.time, uBright: U.bright, uLife: { value: 26 } }, transparent: true, depthWrite: false,
      polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
      vertexShader: `attribute float aBirth; varying float vAge; varying vec2 vUv; uniform float uTime;
        void main(){ vAge = uTime - aBirth; vUv = position.xz; gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform float uBright; uniform float uLife; varying float vAge; varying vec2 vUv;
        void main(){ float a = clamp(1.0 - vAge / uLife, 0.0, 1.0); if (a <= 0.0) discard; float e = smoothstep(1.0, 0.55, length(vUv));
          vec3 c = vec3(0.58, 0.67, 0.84) * (0.3 + 0.7 * uBright); gl_FragColor = vec4(c, 0.62 * a * e); }`,
    });
    this.mesh = new THREE.InstancedMesh(geo, this.mat, max);
    this.mesh.frustumCulled = false; this.mesh.renderOrder = 2;
    const z = new THREE.Matrix4().makeScale(0, 0, 0);
    for (let k = 0; k < max; k++) this.mesh.setMatrixAt(k, z);
    scene.add(this.mesh);
    this._m = new THREE.Matrix4(); this._q = new THREE.Quaternion(); this._s = new THREE.Vector3(0.13, 1, 0.22); this._p = new THREE.Vector3(); this._up = new THREE.Vector3(0, 1, 0);
  }
  stamp(x, z, yaw, side) {
    const i = this.i; this.i = (this.i + 1) % this.max;
    const ox = Math.cos(yaw) * 0.12 * side, oz = -Math.sin(yaw) * 0.12 * side;
    this._q.setFromAxisAngle(this._up, yaw); this._p.set(x + ox, 0.07, z + oz);
    this._m.compose(this._p, this._q, this._s); this.mesh.setMatrixAt(i, this._m); this.mesh.instanceMatrix.needsUpdate = true;
    this.birth[i] = U.time.value; this.mesh.geometry.attributes.aBirth.needsUpdate = true;
  }
}

/* ──────────────────────────  CANDY-CANE ENERGY ARC  ──────────────────────────
 * A twin-ribbon "tube" re-laid every frame along a quadratic Bezier between two agents.
 * The fragment shader scrolls red/white candy stripes with a gold core + travelling pulses. */
export class EnergyArc {
  constructor(scene, segs = 30) {
    this.segs = segs; const rings = segs + 1;
    this.pos = new Float32Array(rings * 4 * 3); const uv = new Float32Array(rings * 4 * 2), idx = [];
    for (let i = 0; i < rings; i++) for (let k = 0; k < 4; k++) uv.set([i / segs, k % 2], (i * 4 + k) * 2);
    for (let i = 0; i < segs; i++) for (const [a, b] of [[0, 1], [2, 3]]) {
      const v0 = i * 4 + a, v1 = i * 4 + b, v2 = (i + 1) * 4 + a, v3 = (i + 1) * 4 + b; idx.push(v0, v1, v2, v1, v3, v2);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(this.pos, 3)); g.setAttribute("uv", new THREE.BufferAttribute(uv, 2)); g.setIndex(idx);
    this.mat = new THREE.ShaderMaterial({
      uniforms: { uTime: U.time, uOp: { value: 0 }, uA: { value: new THREE.Color("#ff3b4e") }, uB: { value: new THREE.Color("#ffd166") } },
      transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, fog: false,
      vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform float uTime, uOp; uniform vec3 uA, uB; varying vec2 vUv;
        void main(){
          float stripe = step(0.5, fract(vUv.x * 16.0 - uTime * 2.4));
          vec3 c = mix(uA, vec3(1.0), stripe);
          float core = 1.0 - abs(vUv.y - 0.5) * 2.0;
          float pulse = pow(0.5 + 0.5 * sin(vUv.x * 30.0 - uTime * 9.0), 6.0);
          c = mix(c, uB, 0.35 + 0.65 * pulse) * (0.7 + 0.9 * core);
          float ends = smoothstep(0.0, 0.08, vUv.x) * smoothstep(1.0, 0.92, vUv.x);
          gl_FragColor = vec4(c * 1.5, uOp * ends); }`,
    });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = 30; this.mesh.visible = false;
    scene.add(this.mesh);
    this.a = new THREE.Vector3(); this.b = new THREE.Vector3(); this.c = new THREE.Vector3(); this.t = new THREE.Vector3(); this.s = new THREE.Vector3(); this.u = new THREE.Vector3(); this.p = new THREE.Vector3();
    this.op = 0; this.want = false;
  }
  set(from, to, on) {
    this.want = on;
    if (on) { this.a.copy(from); this.b.copy(to); }
  }
  update(dt) {
    this.op += ((this.want ? 1 : 0) - this.op) * (1 - Math.exp(-dt * 6));
    this.mat.uniforms.uOp.value = this.op; this.mesh.visible = this.op > 0.02;
    if (!this.mesh.visible) return;
    const dist = this.a.distanceTo(this.b);
    this.c.copy(this.a).add(this.b).multiplyScalar(0.5); this.c.y += 0.6 + dist * 0.28; // arch control point
    const w = 0.07, P = this.pos, n = this.segs;
    for (let i = 0; i <= n; i++) {
      const t = i / n, it = 1 - t;
      this.p.set(it * it * this.a.x + 2 * it * t * this.c.x + t * t * this.b.x, it * it * this.a.y + 2 * it * t * this.c.y + t * t * this.b.y, it * it * this.a.z + 2 * it * t * this.c.z + t * t * this.b.z);
      this.t.set(2 * it * (this.c.x - this.a.x) + 2 * t * (this.b.x - this.c.x), 2 * it * (this.c.y - this.a.y) + 2 * t * (this.b.y - this.c.y), 2 * it * (this.c.z - this.a.z) + 2 * t * (this.b.z - this.c.z)).normalize();
      this.s.set(0, 1, 0).cross(this.t); if (this.s.lengthSq() < 1e-4) this.s.set(1, 0, 0); this.s.normalize();
      this.u.copy(this.t).cross(this.s).normalize();
      const ww = w * (0.8 + 0.5 * Math.sin(t * Math.PI)), o = i * 12;
      P[o] = this.p.x + this.s.x * ww; P[o + 1] = this.p.y + this.s.y * ww; P[o + 2] = this.p.z + this.s.z * ww;
      P[o + 3] = this.p.x - this.s.x * ww; P[o + 4] = this.p.y - this.s.y * ww; P[o + 5] = this.p.z - this.s.z * ww;
      P[o + 6] = this.p.x + this.u.x * ww; P[o + 7] = this.p.y + this.u.y * ww; P[o + 8] = this.p.z + this.u.z * ww;
      P[o + 9] = this.p.x - this.u.x * ww; P[o + 10] = this.p.y - this.u.y * ww; P[o + 11] = this.p.z - this.u.z * ww;
    }
    this.mesh.geometry.attributes.position.needsUpdate = true;
  }
}

/* ──────────────────────────  HOLOGRAM MATERIAL  ──────────────────────────  */
export function hologramMaterial(color = "#7cf5d0") {
  return new THREE.ShaderMaterial({
    uniforms: { uTime: U.time, uColor: { value: new THREE.Color(color) } }, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, fog: false,
    vertexShader: `varying vec3 vN; varying vec3 vV; varying float vY; void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); vY = position.y; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform float uTime; uniform vec3 uColor; varying vec3 vN; varying vec3 vV; varying float vY;
      void main(){ float f = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), 2.0); float scan = 0.55 + 0.45 * sin(vY * 38.0 - uTime * 4.0);
        float flick = 0.92 + 0.08 * sin(uTime * 31.0); gl_FragColor = vec4(uColor * (0.25 + f * 1.6) * scan * flick, (0.12 + f * 0.7) * scan); }`,
  });
}
