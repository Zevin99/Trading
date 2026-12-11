# Christmas Agent Town 🎄

A floating low-poly winter island where your AI agents live, commute and work — built on the
**Agent Office** (same HUD, same five farm agents, same farm/brain wiring) with a sixth agent, Rudy the
sleigh dispatcher. Pure Three.js, **everything procedural** (geometry, canvas textures, shaders) —
no glb files, no image URLs. The build output is one self-contained HTML file (~800 KB).

```bash
cd farm/web/town
npm install            # three + esbuild (playwright is only used by the tests, installed globally)
npm run build          # → dist/agent-town.html  (also copied to jarvis/web/town.html → served at /town)
npm run dev            # esbuild --watch
npm test               # headless smoke test + full pipeline run
```

Open `dist/agent-town.html` directly, or run `jarvis serve` and visit <http://127.0.0.1:8788/town>.
`?mode=day|golden|night` picks the starting light; `?ws=wss://…` / `?sse=https://…` connect a live feed.

## Scene architecture

```
scene
├─ Lighting      sky-dome gradient shader · twinkling stars · sun/moon sprite · hemisphere + shadow-casting
│                directional light · PMREM env map per mode · tweened Day / Golden Hour / Cozy Night presets
│                (registries: point lights, emissive materials → window / bulb / constant glow keys)
├─ World         flat-shaded vertex-coloured island (noisy rim, hanging rock, icicles) · floating rocks/islets
│                frozen pond (MeshPhysical ice + canvas bump) · brick walkways · instanced pines & snowdrifts
│                candy-cane lamps + garlands · snowmen
├─ Square        giant tree (ornaments, garland, spiral fairy lights, rotating extruded star) · fire pit with
│                animated flames + sparks · benches · stroll ring
├─ Buildings     North Pole HQ · Archive Library · Toy/Code Foundry · Design & Wrapping Studio · Cocoa Café ·
│                Sleigh Dispatch Tower (glass lift, deck, beacon, sleigh + reindeer)
│                Building class = walls / windows / double doors that swing open / ghosting roofs / chimneys
│                / `spot()` registry (where agents can sit, stand, pace, skate…)
├─ Conveyor      belt polyline that rises into an overpass gantry over the Studio walkway → QA scanner pad
├─ Agents        Avatar (2-bone IK arms, hinged legs, Santa hat / elf cap / beanie + scarf) · controller
│                (state machine, routes, avoidance, footprints, rings) · A* nav grid
└─ FX            Snow · Smoke · GlowPoints · Bursts · Footprints · EnergyArc · hologram shader
```

Render path: `RenderPass` (4× MSAA, half-float target) → `UnrealBloomPass` → `OutputPass` (ACES + sRGB).
Coordinates: x east, z south, y up. A building's local +z is its front (toward the plaza).

### Shader / particle setup (all GPU-side)

| System | How |
|---|---|
| **Snow** | one `Points` draw. Flake position is a pure function of time in the vertex shader: a box that wraps around the camera target, per-flake random phase/size, wind + sway uniforms, `aRand.x < uIntensity` culls flakes → the Clear / Light Flurries / Blizzard presets and the intensity + wind sliders only change uniforms. |
| **Chimney smoke** | `Points`; each puff rises, expands, drifts and fades in the vertex shader from `(time + aSeed)`. |
| **GlowPoints** | every fairy-light bulb, lamp halo and the beacon in **one** draw call; twinkle phase per bulb, brightness driven by the lighting mode through `U.bulbs`. |
| **Bursts** | fireworks / sparkles / sleigh trail: a ring-buffer pool with ballistic motion (`p = p0 + v·t + ½g·t²`) evaluated in the shader — spawning a firework is just writing 300 rows. |
| **Footprints** | one `InstancedMesh` of decals, birth time per instance, fade shader (26 s). |
| **EnergyArc** | candy-cane/gold twin-ribbon tube re-laid every frame along a quadratic Bézier between two agents; the fragment shader scrolls red/white stripes with gold travelling pulses. |
| **Hologram** | fresnel + scanline shader (conference table, whiteboard). |
| **Server racks** | blinking LED matrix in a tiny fragment shader. |

## Agents

Edit the array at the top of **`src/config.js`** (`AGENTS`) to add / rename / re-colour agents:

```js
{ k: "max", name: "Max", role: "Coder", duty: "Executor — runs the MNQ eval bot", col: 0x60a5fa, css: "#60a5fa",
  hat: "scarf",            // santa | elf | scarf
  home: "foundry", desk: 0, // building id + desk index
  pipeline: "coder", sub: "MNQ eval on the sim", status: "Working" }
```

Three states, **no idle and no breaks**: **Working** (seated, typing, green ring, glass speech bubble) ·
**Collaborating** (pair at the holographic table, candy-cane/gold energy arc, ends after ~30-40 s) · **Thinking**
(pace at the holo whiteboard, `…` bubble). When no real task is in front of an agent it works a **standing duty** of
its role (`DUTIES` in `src/config.js`: routine chores of that role, shown as labels only - nothing runs behind them; e.g. Iris "checking the trailing-drawdown floor",
Sam "refreshing the 1-minute NQ bars"), rotating every 30-50 s and sometimes walking to another building. In live mode the
real farm status rides on the same line ("... · DOWN · offline"), so nothing is hidden. Asking for `Idle` (hook, UI, desk
release) gives the next duty. A real desk run (the only actual work) still takes over its agents and hands them back to a duty. Test: `test/duty.cjs`.
Movement is grid A\* (brick paths are cheaper than snow, string-pulled), agents sidestep each other, leave
temporary footprints in untouched snow and the doors swing open as they arrive.

### Santa's Pipeline — “Run Holiday Workflow”

1. **Orchestrator** dispatches the task from HQ (arc to the Researcher)
2. **Researcher** gathers context in the Archive
3. **Coder + Writer** collaborate — the gift rides the conveyor over the Studio walkway, gets its bow under the gantry
4. **QA** inspects it with the green check-beam
5. **Dispatcher** takes the lift up, loads the sleigh → launch, drone chase-cam, fireworks over the town

`src/workflow.js` is a plain async script on a simulation clock, so the **1× / 2× / 5×** switch speeds up
walking, waiting, the belt and the sleigh together. Each step can also be run on its own.

## Live hooks

```js
window.updateAgentState("max", { state: "Working", task: "Compiling gift #1042",
                                 message: "On it!", targetBuilding: "foundry" });
window.triggerWorkflowEvent({ type: "run", task: "Ship the Q4 report" });
window.triggerWorkflowEvent({ type: "step", step: "qa" });            // dispatch | research | build | qa | ship
window.triggerWorkflowEvent({ type: "handoff", from: "sam", to: "max", message: "Context packet ready" });
window.triggerWorkflowEvent({ type: "sleigh" }); // also: firework · complete · cancel · log
```

`targetBuilding`: `hq archive foundry studio cafe tower deck square pond firepit board` (or the building's name).
`src/hooks.js` contains a commented **WebSocket / SSE** stub — or just open the page with `?ws=wss://host/path`
or `?sse=https://host/stream`; messages are `{type:"agent",id,state,task,message,targetBuilding}` /
`{type:"workflow",event,…}` (arrays allowed).

### Data modes

* **live** — served by Jarvis (`/api/status` answers): real farm state drives the agents, real events
  (component up/down, kill switch, booked payouts → the sleigh goes out) appear in the feed. Nothing is invented.
* **demo** — published artifact: reads the farm's localStorage snapshot, uses `window.claude.use` for the brain
  when available, agents drift between states on their own (toggle in *Town controls*), chatter is simulated and
  labelled **demo**.

Everything here is paper / sim only — the town never places a trade.

## Files

```
src/config.js     agents, buildings, paths, camera presets      src/avatar.js   avatar rig + poses + IK
src/lighting.js   sky, light modes, point/emissive registries    src/agents.js   controller + state machine
src/fx.js         snow, smoke, glow, bursts, footprints, arcs    src/nav.js      A* grid
src/world.js      island, pond, pines, drifts, lamps             src/workflow.js Santa's Pipeline
src/square.js     tree, fire pit, benches                        src/camera.js   presets / follow / sleigh ride
src/b_*.js        the six buildings                              src/data.js     farm link + brain (from the Office)
src/buildings.js  assembly, conveyor, gift, QA scanner           src/hud.js      panels, inspector, controls
src/bcore.js      Building class + shared props                  src/hooks.js    window.* hooks + ws/sse stub
template.html     HUD markup + CSS (Agent Office look)           build.mjs       esbuild → one HTML file
```
