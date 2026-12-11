// Christmas Agent Town — bootstrap + render loop.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { Lighting, U } from "./lighting.js";
import { initMaterials } from "./materials.js";
import { Snow, Smoke, GlowPoints, Bursts, Footprints, EnergyArc } from "./fx.js";
import { buildWorld } from "./world.js";
import { buildSquare } from "./square.js";
import { buildBuildings } from "./buildings.js";
import { CAMERA_PRESETS } from "./config.js";
import { Bus } from "./util.js";
import { Agents } from "./agents.js";
import { CameraRig } from "./camera.js";
import { Workflow } from "./workflow.js";
import { createData } from "./data.js";
import { installHooks } from "./hooks.js";
import { initHUD } from "./hud.js";
import { createDesk } from "./desk.js";
import { createDuties } from "./duties.js";

const canvas = document.getElementById("stage");
let renderer;
try { renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: "high-performance" }); }
catch (e) { document.body.classList.add("nogl"); console.warn("WebGL unavailable:", e && e.message); throw e; }
const DPR = Math.min(window.devicePixelRatio || 1, 1.75);
renderer.setPixelRatio(DPR);
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(42, 1, 0.5, 1500);
const lighting = new Lighting(scene, renderer);
initMaterials(lighting, renderer);

const fx = { glow: new GlowPoints(scene), smoke: new Smoke(scene), bursts: new Bursts(scene), snow: new Snow(scene), steps: new Footprints(scene), arc: new EnergyArc(scene) };
const ctx = { scene, renderer, camera, lighting, fx };
ctx.world = buildWorld(ctx);
ctx.square = buildSquare({ ...ctx, world: ctx.world });
ctx.town = buildBuildings(ctx);
fx.glow.build(); fx.smoke.build();

const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true; controls.dampingFactor = 0.07; controls.maxPolarAngle = Math.PI * 0.49; controls.minDistance = 4; controls.maxDistance = 190;
const P = CAMERA_PRESETS.overview; camera.position.set(...P.pos); controls.target.set(...P.target); controls.update();

const bus = new Bus(); ctx.bus = bus;
const agents = new Agents(ctx, bus); ctx.agents = agents;
const rig = new CameraRig(camera, controls, ctx, agents, bus); ctx.rig = rig;
const wf = new Workflow(ctx, agents, rig, bus); ctx.wf = wf;
const sim = { speed: 1 }; ctx.sim = sim;
ctx.fxState = { bloom: true };

const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4 }));
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.5, 0.65, 0.8); composer.addPass(bloom);
composer.addPass(new OutputPass());

let W = 1, H = 1;
// Fit the scene into the area the HUD panels leave free: shift the principal point to the centre of the free
// rectangle and zoom out just enough that the island isn't hidden behind the side panels.
function fitView() {
  let x0 = 0, x1 = W, y0 = 0, y1 = H;
  for (const id of ["left", "right"]) {
    const el = document.getElementById(id); if (!el || document.body.classList.contains("clean")) continue;
    const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2 || getComputedStyle(el).display === "none") continue;
    if (r.width > W * 0.6) { if (r.top > H / 2) y1 = Math.min(y1, r.top); else y0 = Math.max(y0, r.bottom); }
    else if (r.left < W / 2) x0 = Math.max(x0, r.right); else x1 = Math.min(x1, r.left);
  }
  const fw = Math.max(200, x1 - x0), fh = Math.max(200, y1 - y0), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  const zoom = Math.max(0.5, Math.min(1, Math.min(fw / W, fh / H) * 1.18));
  camera.zoom = zoom; camera.setViewOffset(W, H, Math.round(W / 2 - cx), Math.round(H / 2 - cy), W, H); camera.updateProjectionMatrix();
  U.vscale.value = ((H * DPR) / (2 * Math.tan((camera.fov * Math.PI) / 360))) * zoom;
}
function resize() {
  W = window.innerWidth; H = window.innerHeight;
  renderer.setSize(W, H, false); composer.setPixelRatio(DPR); composer.setSize(W, H);
  camera.aspect = W / H; fitView();
}
window.addEventListener("resize", resize); resize();
ctx.fitView = fitView; setInterval(fitView, 700); // panels can be hidden / re-opened at any time

// click an agent in the 3D view to inspect it (a drag is an orbit, not a click)
let down = null;
canvas.addEventListener("pointerdown", (e) => (down = { x: e.clientX, y: e.clientY, t: performance.now() }));
canvas.addEventListener("pointerup", (e) => {
  if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5 || performance.now() - down.t > 450) return;
  const a = agents.pickAt(e.clientX, e.clientY, camera, W, H); if (a) bus.emit("select", a.k);
});

// data layer (farm link / brain / feed), window hooks, HUD
const S = createData(ctx); ctx.data = S;
const hooks = installHooks(ctx, S);
initHUD(ctx, S, hooks);
ctx.desk = createDesk(ctx, S, hooks);
ctx.duties = S.duties = createDuties(ctx, S, hooks); // the agents' standing jobs, run for real by `jarvis.py duties`
if (!window.__TOWN_MANUAL) S.boot(); else S.changed();

let time = 0;
function frame(dt) {
  time += dt;
  lighting.update(dt, time, camera);
  bloom.strength = ctx.fxState.bloom ? lighting.cur.bloomStr : 0; bloom.threshold = lighting.cur.bloomThr; bloom.radius = 0.55;
  ctx.world.update(dt, time); ctx.square.update(dt, time);
  // simulation runs on scaled time (1x / 2x / 5x), in small fixed steps so walking stays stable at 5x
  let sdt = dt * sim.speed; const n = Math.max(1, Math.ceil(sdt / 0.045)); sdt /= n;
  for (let i = 0; i < n; i++) { agents.update(sdt, time); wf.update(sdt); ctx.desk.update(sdt); ctx.duties.update(sdt); ctx.town.update(sdt, time, agents.list); }
  fx.snow.update(dt, controls.target, lighting.cur.snowTint);
  rig.update(sdt * n, dt, time);
  agents.project(camera, W, H, dt);
  composer.render();
  bus.emit("frame", { dt, time });
}
let last = performance.now();
function loop(now) { const dt = Math.min(0.05, (now - last) / 1000); last = now; frame(dt); requestAnimationFrame(loop); }
if (!window.__TOWN_MANUAL) requestAnimationFrame(loop);

window.__town = { ctx, scene, camera, controls, lighting, composer, bloom, frame, agents, rig, wf, bus, sim, CAMERA_PRESETS,
  step(dt = 0.05, n = 1) { for (let i = 0; i < n; i++) frame(dt); } };
