// Interaction smoke test: HUD buttons, window hooks, camera modes, picking. Prints PASS/FAIL lines.
const { chromium } = require("playwright"); const path = require("path");
(async () => {
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 860 } }); const logs = [];
  page.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !/GPU stall/.test(m.text())) logs.push(m.text()); }); page.on("pageerror", (e) => logs.push("PAGEERROR " + e.message + "\n" + (e.stack || "").split("\n").slice(0, 4).join("\n")));
  await page.addInitScript(() => { window.__TOWN_MANUAL = true; });
  await page.goto("file://" + path.resolve(__dirname, "../dist/agent-town.html")); await page.waitForFunction(() => window.__town);
  let fails = 0; const ok = (name, cond, extra = "") => { console.log((cond ? "PASS " : "FAIL ") + name + (extra ? "  " + extra : "")); if (!cond) fails++; };
  const ev = (fn, arg) => page.evaluate(fn, arg);
  // fast stepping without rendering
  await ev(() => { const T = window.__town; T.agents.autoDrift = false; T.sim.speed = 5; window.__r = T.composer.render.bind(T.composer); T.composer.render = () => {}; window.__run = (s) => { for (let i = 0; i < s * 4; i++) T.step(0.05, 1); }; });
  // 1) manual state trigger via the inspector buttons
  await page.click('#ichips [data-k="jarvis"]'); await page.click('#i-states [data-state="collab"]'); await ev(() => window.__run(40));
  ok("collab button sends Jarvis to a holo-table seat", await ev(() => /^hq\.meet\d$/.test((window.__town.agents.byKey.jarvis.spot || {}).id || "")), await ev(() => (window.__town.agents.byKey.jarvis.spot || {}).id));
  const partner = await ev(() => { const j = window.__town.agents.byKey.jarvis; return j.partner && j.partner.k; });
  ok("a partner was paired and is seated opposite", !!partner && await ev((k) => /^hq\.meet\d$/.test((window.__town.agents.byKey[k].spot || {}).id || ""), partner), "partner=" + partner);
  await ev(() => { window.__town.composer.render = window.__r; window.__town.step(0.02, 3); window.__town.composer.render = () => {}; });
  ok("energy arc is on between the pair", await ev(() => window.__town.agents.arcs[0].op > 0.3 || window.__town.agents.arcs.some((a) => a.op > 0.3)));
  await page.screenshot({ path: process.argv[2] ? process.argv[2] + "_collab.png" : "/tmp/ui_collab.png" });
  // 2) window.updateAgentState with targetBuilding
  await ev(() => window.updateAgentState("sam", { state: "Idle", task: "cocoa break", message: "Cocoa time!", targetBuilding: "cafe" })); await ev(() => window.__run(30));
  ok("asking for an Idle break at the café turns into a standing duty (no breaks in this town)", await ev(() => { const s = window.__town.agents.byKey.sam; return s.state !== "idle" && s.isDuty && !/^cafe\./.test((s.spot || {}).id || "") && s.task !== "cocoa break"; }), await ev(() => window.__town.agents.byKey.sam.task));
  await ev(() => window.updateAgentState("sam", { state: "Working", task: "cocoa run", targetBuilding: "cafe" })); await ev(() => window.__run(60));
  ok("an explicit Working task at the café still walks Sam there", await ev(() => /^cafe\./.test((window.__town.agents.byKey.sam.spot || {}).id || "")), await ev(() => (window.__town.agents.byKey.sam.spot || {}).id));
  ok("task text and state landed", await ev(() => { const s = window.__town.agents.byKey.sam; return s.state === "working" && s.task === "cocoa run"; }));
  ok("speech bubble posted to the feed", await ev(() => window.__town.ctx.data.D.feed.some((m) => m.k === "sam" && /Cocoa time/.test(m.t))));
  // thinking + working + location select
  await ev(() => window.updateAgentState("mia", { state: "Thinking" })); await ev(() => window.__run(30)); // inside the 40-70 s hold
  ok("Thinking sends Mia to the whiteboard or a fire", await ev(() => /board|fire|bench/.test((window.__town.agents.byKey.mia.spot || {}).id || "")), await ev(() => (window.__town.agents.byKey.mia.spot || {}).id));
  await ev(() => window.updateAgentState("max", { state: "Working", targetBuilding: "studio" })); await ev(() => window.__run(70));
  ok("Working at another building uses a desk there", await ev(() => /^studio\./.test((window.__town.agents.byKey.max.spot || {}).id || "")), await ev(() => (window.__town.agents.byKey.max.spot || {}).id));
  await ev(() => window.updateAgentState("rudy", { state: "Working", task: "riding to the deck", targetBuilding: "deck" })); await ev(() => window.__run(60));
  ok("Rudy rides the lift to the sleigh deck", await ev(() => (window.__town.agents.byKey.rudy.spot || {}).id === "tower.deck" && window.__town.agents.byKey.rudy.pos.y > 10), await ev(() => window.__town.agents.byKey.rudy.pos.y.toFixed(1)));
  await ev(() => window.updateAgentState("rudy", { state: "Working", task: "down to the square", targetBuilding: "square" })); await ev(() => window.__run(70));
  ok("…and back down again", await ev(() => window.__town.agents.byKey.rudy.pos.y < 1 && /^square\./.test((window.__town.agents.byKey.rudy.spot || {}).id || "")), await ev(() => (window.__town.agents.byKey.rudy.spot || {}).id));
  // 3) workflow events
  ok("triggerWorkflowEvent sleigh launches the sleigh", await ev(() => { window.triggerWorkflowEvent({ type: "sleigh", seconds: 12 }); window.__run(2); return window.__town.ctx.town.sleigh.flying; }));
  await ev(() => window.__run(16)); ok("sleigh lands back on the deck", await ev(() => !window.__town.ctx.town.sleigh.flying));
  ok("handoff event links two agents", await ev(() => { const r = window.triggerWorkflowEvent({ type: "handoff", from: "iris", to: "jarvis", message: "floors ok" }); return r && window.__town.agents.links.length === 1; }));
  // 4) camera modes
  await ev(() => window.__town.rig.followAgent("max")); await ev(() => window.__run(8));
  ok("Follow Agent mode engages", await ev(() => window.__town.rig.mode === "follow"));
  await ev(() => window.__town.rig.sleighRide(true)); await ev(() => window.__run(6));
  ok("Sleigh Ride mode engages and sleigh flies", await ev(() => window.__town.rig.mode === "sleigh" && window.__town.ctx.town.sleigh.flying));
  await ev(() => window.__town.rig.sleighRide(false)); await ev(() => window.__run(5));
  await page.click('[data-cam="square"]'); await ev(() => window.__run(4));
  ok("preset buttons tween the camera", await ev(() => window.__town.rig.preset === "square"));
  // 5) town controls
  await page.click('[data-light="night"]'); await page.click('[data-snow="blizzard"]'); await page.click('[data-speed="2"]');
  ok("lighting / snow / speed controls", await ev(() => window.__town.lighting.mode === "night" && window.__town.ctx.fx.snow.preset === "blizzard" && window.__town.sim.speed === 2));
  // 6) picking an agent in the 3D view selects it in the inspector
  await ev(() => { const T = window.__town; T.rig.tw = null; T.rig.snap("overview"); T.composer.render = window.__r; T.step(0.02, 2); });
  // click the agent whose chest is clear of every other agent and of any nameplate/panel (positions are random)
  const pt = await ev(() => { const T = window.__town, W = innerWidth, H = innerHeight, pts = T.agents.list.map((a) => { const v = a.pos.clone(); v.y += a.av.pelvis.position.y + 0.9; v.project(T.camera); return { k: a.k, name: a.name, x: (v.x * 0.5 + 0.5) * W, y: (-v.y * 0.5 + 0.5) * H }; });
    for (const p of pts) { const el = document.elementFromPoint(p.x, p.y); if (!el || el.id !== "stage") continue; if (pts.every((q) => q === p || Math.hypot(q.x - p.x, q.y - p.y) > 70)) return p; } return null; });
  if (!pt) ok("clicking an agent in 3D selects it (skipped: every agent is crowded or covered this run)", true);
  else { await page.mouse.click(pt.x, pt.y); await ev(() => window.__town.step(0.02, 1)); ok("clicking an agent in 3D selects it", (await page.textContent("#i-name")) === pt.name, pt.name + " -> " + (await page.textContent("#i-name"))); }
  // 7) hide panels
  await page.click("#hide"); ok("Hide panels hides both panels", await ev(() => getComputedStyle(document.getElementById("left")).display === "none" && getComputedStyle(document.getElementById("right")).display === "none"));
  console.log(logs.length ? "console:\n" + logs.slice(0, 12).join("\n") : "(no console errors)"); console.log(fails ? fails + " FAILED" : "ALL PASSED");
  await browser.close(); process.exit(fails ? 1 : 0);
})();
