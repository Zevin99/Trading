// Day / Golden Hour / Cozy Christmas Night — sky dome, stars, sun+moon, hemisphere light,
// point-light + emissive registries, and smooth transitions between the three presets.
import * as THREE from "three";
import { lerp, smoothstep, rng } from "./util.js";
import { glowTex } from "./textures.js";

// uniforms shared with every custom shader (snow, smoke, fairy lights, footprints …)
export const U = {
  time: { value: 0 },
  bulbs: { value: 1 },
  bright: { value: 1 },     // scene brightness 1=day … 0.25=night (for unlit particles)
  vscale: { value: 700 },   // pixel scale for perspective-correct point sizes
  tint: { value: new THREE.Color(1, 1, 1) },
};

export const MODES = {
  day: {
    label: "Day", skyTop: "#1f6fd6", skyMid: "#5aa6ea", skyBot: "#b9d9f5", fog: "#bcd8f2", fogNear: 110, fogFar: 330,
    sunColor: "#fff1da", sunInt: 3.1, sunDir: [-0.55, 0.78, 0.3], hemiSky: "#c7e1ff", hemiGround: "#e1e9f6", hemiInt: 1.15,
    exposure: 0.92, windowGlow: 0.04, bulbs: 0.1, point: 0.0, stars: 0, bloomStr: 0.1, bloomThr: 1.25, env: 0.55,
    disc: "#fff6d0", discSize: 54, bright: 1.0, snowTint: "#ffffff", glowDisc: 0.9,
  },
  golden: {
    label: "Golden Hour", skyTop: "#2a3a8f", skyMid: "#e0703f", skyBot: "#f3b27a", fog: "#e8a97a", fogNear: 90, fogFar: 300,
    sunColor: "#ffb067", sunInt: 3.0, sunDir: [-0.92, 0.26, 0.38], hemiSky: "#ffd2a6", hemiGround: "#8190bd", hemiInt: 0.85,
    exposure: 0.95, windowGlow: 0.7, bulbs: 0.65, point: 0.5, stars: 0.05, bloomStr: 0.34, bloomThr: 0.95, env: 0.5,
    disc: "#ffb775", discSize: 78, bright: 0.78, snowTint: "#ffe9d2", glowDisc: 1.0,
  },
  night: {
    label: "Cozy Night", skyTop: "#050a1d", skyMid: "#0e1b45", skyBot: "#27407f", fog: "#142347", fogNear: 70, fogFar: 270,
    sunColor: "#9db9ff", sunInt: 1.15, sunDir: [0.42, 0.72, -0.52], hemiSky: "#3b4f93", hemiGround: "#10152e", hemiInt: 0.62,
    exposure: 1.0, windowGlow: 1.15, bulbs: 0.85, point: 0.8, stars: 1, bloomStr: 0.5, bloomThr: 0.78, env: 0.32,
    disc: "#dfe9ff", discSize: 40, bright: 0.3, snowTint: "#a9c2ff", glowDisc: 0.8,
  },
};

const COLOR_KEYS = ["skyTop", "skyMid", "skyBot", "fog", "sunColor", "hemiSky", "hemiGround", "disc", "snowTint"];
const NUM_KEYS = ["fogNear", "fogFar", "sunInt", "hemiInt", "exposure", "windowGlow", "bulbs", "point", "stars", "bloomStr", "bloomThr", "env", "discSize", "bright", "glowDisc"];

function makeState(m) {
  const s = { sunDir: new THREE.Vector3(...m.sunDir).normalize() };
  COLOR_KEYS.forEach((k) => (s[k] = new THREE.Color(m[k])));
  NUM_KEYS.forEach((k) => (s[k] = m[k]));
  return s;
}

const skyVS = `varying vec3 vDir; void main(){ vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`;
const skyFS = `
uniform vec3 uTop, uMid, uBot, uGlow; uniform vec3 uSunDir; uniform float uGlowK;
varying vec3 vDir;
void main(){
  float h = vDir.y;
  vec3 c = mix(uBot, uMid, smoothstep(-0.12, 0.30, h));
  c = mix(c, uTop, smoothstep(0.18, 0.95, h));
  c = mix(uBot * 0.55, c, smoothstep(-0.7, -0.05, h));          // deep haze under the island
  float s = max(dot(normalize(vDir), uSunDir), 0.0);
  c += uGlow * (pow(s, 6.0) * 0.28 + pow(s, 90.0) * 0.9) * uGlowK;
  gl_FragColor = vec4(c, 1.0);
}`;

function makeSkyMaterial() {
  return new THREE.ShaderMaterial({
    vertexShader: skyVS, fragmentShader: skyFS, side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: {
      uTop: { value: new THREE.Color() }, uMid: { value: new THREE.Color() }, uBot: { value: new THREE.Color() },
      uGlow: { value: new THREE.Color() }, uSunDir: { value: new THREE.Vector3(0, 1, 0) }, uGlowK: { value: 1 },
    },
  });
}
function applySky(mat, s) {
  mat.uniforms.uTop.value.copy(s.skyTop); mat.uniforms.uMid.value.copy(s.skyMid); mat.uniforms.uBot.value.copy(s.skyBot);
  mat.uniforms.uGlow.value.copy(s.disc); mat.uniforms.uSunDir.value.copy(s.sunDir); mat.uniforms.uGlowK.value = s.glowDisc;
}

export class Lighting {
  constructor(scene, renderer) {
    this.scene = scene; this.renderer = renderer;
    this.points = []; this.emissives = [];
    this.mode = "night"; this.cur = makeState(MODES.night); this.from = null; this.to = null; this.t = 1; this.dur = 2;

    // sky dome follows the camera
    this.skyMat = makeSkyMaterial();
    this.sky = new THREE.Mesh(new THREE.SphereGeometry(600, 32, 20), this.skyMat);
    this.sky.renderOrder = -100; this.sky.frustumCulled = false; scene.add(this.sky);

    // stars (twinkling points, upper hemisphere)
    const r = rng(7), n = 1800, pos = new Float32Array(n * 3), seed = new Float32Array(n), sz = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const u = r(), v = r() * 0.97 + 0.03, th = u * Math.PI * 2, ph = Math.acos(v), R = 520;
      pos[i * 3] = R * Math.sin(ph) * Math.cos(th); pos[i * 3 + 1] = R * Math.cos(ph); pos[i * 3 + 2] = R * Math.sin(ph) * Math.sin(th);
      seed[i] = r() * 100; sz[i] = 1.2 + r() * r() * 3.2;
    }
    const sg = new THREE.BufferGeometry();
    sg.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    sg.setAttribute("aSeed", new THREE.BufferAttribute(seed, 1));
    sg.setAttribute("aSize", new THREE.BufferAttribute(sz, 1));
    this.starMat = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false,
      uniforms: { uTime: U.time, uOp: { value: 1 }, uPx: { value: Math.min(devicePixelRatio || 1, 2) } },
      vertexShader: `attribute float aSeed; attribute float aSize; uniform float uTime; uniform float uPx; varying float vT;
        void main(){ vT = 0.55 + 0.45*sin(uTime*(0.8+fract(aSeed)*1.6)+aSeed*13.0);
          gl_PointSize = aSize*uPx*(0.7+0.5*vT); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
      fragmentShader: `uniform float uOp; varying float vT; void main(){ float d=length(gl_PointCoord-0.5)*2.0; float a=smoothstep(1.0,0.0,d); gl_FragColor=vec4(vec3(0.85,0.9,1.0)*a*vT*uOp, a*uOp); }`,
    });
    this.stars = new THREE.Points(sg, this.starMat); this.stars.frustumCulled = false; this.stars.renderOrder = -90; scene.add(this.stars);

    // sun / moon disc + halo
    const tex = glowTex();
    this.halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, blending: THREE.AdditiveBlending, depthWrite: false, fog: false, transparent: true }));
    this.core = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, blending: THREE.AdditiveBlending, depthWrite: false, fog: false, transparent: true }));
    [this.halo, this.core].forEach((s) => { s.renderOrder = -80; scene.add(s); });

    // lights
    this.hemi = new THREE.HemisphereLight(0xffffff, 0x222244, 1);
    scene.add(this.hemi);
    this.sun = new THREE.DirectionalLight(0xffffff, 1);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    const sc = this.sun.shadow.camera;
    sc.left = -66; sc.right = 66; sc.top = 66; sc.bottom = -66; sc.near = 20; sc.far = 260;
    this.sun.shadow.bias = -0.0005; this.sun.shadow.normalBias = 0.05;
    scene.add(this.sun, this.sun.target);
    scene.fog = new THREE.Fog(0x000000, 100, 300);

    // pre-baked environment maps (ice / glass reflections) for the 3 modes
    const pm = new THREE.PMREMGenerator(renderer);
    this.env = {};
    for (const k of Object.keys(MODES)) {
      const es = new THREE.Scene(), em = makeSkyMaterial(); applySky(em, makeState(MODES[k]));
      es.add(new THREE.Mesh(new THREE.SphereGeometry(100, 24, 16), em));
      const lamp = new THREE.Mesh(new THREE.SphereGeometry(8, 8, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(MODES[k].disc).multiplyScalar(6) }));
      lamp.position.copy(new THREE.Vector3(...MODES[k].sunDir).normalize().multiplyScalar(80)); es.add(lamp);
      this.env[k] = pm.fromScene(es, 0.02).texture;
    }
    pm.dispose();
    scene.environment = this.env[this.mode];
    this._apply(0, 0);
  }

  /** hook up a PointLight (intensity scales with the mode's `point` value; optional flicker) */
  addPoint(light, base, flicker = 0) { this.points.push({ light, base, flicker, ph: Math.random() * 10 }); this.scene.add(light); return light; }
  /** emissive material whose intensity follows the mode: key = window | bulb | const */
  addEmissive(mat, base, key = "window") { this.emissives.push({ mat, base, key }); return mat; }

  setMode(name, dur = 2.2) {
    if (!MODES[name] || name === this.mode && this.t >= 1) return;
    this.from = makeState(MODES.night); // snapshot of current values
    COLOR_KEYS.forEach((k) => this.from[k].copy(this.cur[k]));
    NUM_KEYS.forEach((k) => (this.from[k] = this.cur[k]));
    this.from.sunDir.copy(this.cur.sunDir);
    this.to = makeState(MODES[name]);
    this.mode = name; this.t = 0; this.dur = Math.max(0.01, dur); this._envSwapped = false;
    if (dur < 0.05) { this.t = 1; this._finish(); }
  }

  _finish() {
    if (!this.to) return;
    COLOR_KEYS.forEach((k) => this.cur[k].copy(this.to[k]));
    NUM_KEYS.forEach((k) => (this.cur[k] = this.to[k]));
    this.cur.sunDir.copy(this.to.sunDir);
    this.scene.environment = this.env[this.mode];
  }

  update(dt, time, camera) {
    U.time.value = time;
    if (this.t < 1) {
      this.t = Math.min(1, this.t + dt / this.dur);
      const e = this.t * this.t * (3 - 2 * this.t);
      COLOR_KEYS.forEach((k) => this.cur[k].copy(this.from[k]).lerp(this.to[k], e));
      NUM_KEYS.forEach((k) => (this.cur[k] = lerp(this.from[k], this.to[k], e)));
      this.cur.sunDir.copy(this.from.sunDir).lerp(this.to.sunDir, e).normalize();
      if (!this._envSwapped && e > 0.5) { this.scene.environment = this.env[this.mode]; this._envSwapped = true; }
      if (this.t >= 1) this._finish();
    }
    this._apply(time, dt, camera);
  }

  _apply(time, dt, camera) {
    const c = this.cur, s = this.scene;
    applySky(this.skyMat, c);
    s.fog.color.copy(c.skyBot).lerp(c.fog, 0.8); s.fog.near = c.fogNear; s.fog.far = c.fogFar;
    this.hemi.color.copy(c.hemiSky); this.hemi.groundColor.copy(c.hemiGround); this.hemi.intensity = c.hemiInt;
    this.sun.color.copy(c.sunColor); this.sun.intensity = c.sunInt;
    this.sun.position.copy(c.sunDir).multiplyScalar(110); this.sun.target.position.set(0, 0, 0);
    s.environmentIntensity = c.env;
    this.renderer.toneMappingExposure = c.exposure;
    this.starMat.uniforms.uOp.value = c.stars;
    this.stars.visible = c.stars > 0.01;
    U.bulbs.value = c.bulbs; U.bright.value = c.bright; U.tint.value.copy(c.snowTint);
    for (const p of this.points) {
      const f = p.flicker ? 1 + p.flicker * (Math.sin(time * 9 + p.ph) * 0.5 + Math.sin(time * 23.7 + p.ph * 2) * 0.5) : 1;
      p.light.intensity = p.base * c.point * f;
      p.light.visible = p.light.intensity > 0.01;
    }
    for (const e of this.emissives) {
      e.mat.emissiveIntensity = e.base * (e.key === "window" ? c.windowGlow : e.key === "bulb" ? c.bulbs : 1);
    }
    if (camera) {
      this.sky.position.copy(camera.position); this.stars.position.copy(camera.position);
      const d = c.sunDir.clone().multiplyScalar(430).add(camera.position);
      this.halo.position.copy(d); this.core.position.copy(d);
      const up = smoothstep(-0.12, 0.08, c.sunDir.y);
      this.halo.scale.setScalar(c.discSize * 5.2); this.core.scale.setScalar(c.discSize * 1.5);
      this.halo.material.color.copy(c.disc); this.halo.material.opacity = 0.42 * up;
      this.core.material.color.copy(c.disc).multiplyScalar(1.3); this.core.material.opacity = 0.95 * up;
      U.vscale.value = this._vscale || U.vscale.value;
    }
  }
}
