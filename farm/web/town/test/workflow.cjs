// Runs the whole Santa's Pipeline on the simulation clock and screenshots key moments.
// node test/workflow.cjs <outPrefix> [mode=golden] [speed=5]
const { chromium } = require("playwright");
const path = require("path");
(async () => {
  const [prefix = "/tmp/wf", mode = "golden", speed = "5"] = process.argv.slice(2);
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 860 } });
  const logs = [];
  page.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !/GPU stall/.test(m.text())) logs.push(m.type() + ": " + m.text()); });
  page.on("pageerror", (e) => logs.push("PAGEERROR: " + e.message + "\n" + (e.stack || "").split("\n").slice(0, 5).join("\n")));
  await page.addInitScript(() => { window.__TOWN_MANUAL = true; });
  await page.goto("file://" + path.resolve(__dirname, "../dist/agent-town.html"));
  await page.waitForFunction(() => window.__town, null, { timeout: 60000 });
  await page.evaluate(({ mode, speed }) => {
    const t = window.__town; t.lighting.setMode(mode, 0); t.sim.speed = +speed; t.agents.autoDrift = false;
    window.__log = []; t.bus.on("wf", (e) => window.__log.push(`[sim ${t.wf.time.toFixed(0)}s] wf step=${e.step} running=${e.running} ${e.title} ${e.done ? "DONE ok=" + e.ok : ""}`));
    window.__render = t.composer.render.bind(t.composer); t.composer.render = () => {};
    t.agents.list.forEach((a) => a.av.update(0.05, 0));
    t.wf.run({ task: "Holiday Edge Report" });
  }, { mode, speed });
  let shot = 0; const want = [ [1, "dispatch"], [2, "research"], [3, "build"], [4, "qa"], [5, "ship"] ]; const taken = {};
  let t = 0, last = "";
  for (let i = 0; i < 4000; i++) {
    const info = await page.evaluate(() => { const T = window.__town; T.step(0.05, 6); return { step: T.wf.stepIdx, running: T.wf.running, sim: T.wf.time, pos: T.agents.list.map((a) => `${a.k}:${a.mode[0]}${a.state[0]}(${a.pos.x.toFixed(0)},${a.pos.z.toFixed(0)})${isFinite(a.pos.x + a.pos.z) ? "" : "NaN"}`).join(" ") }; });
    if (i % 40 === 0) console.log(`sim=${info.sim.toFixed(0)}s step=${info.step} ${info.pos}`);
    // screenshot some seconds into each step
    for (const [s] of want) if (info.step === s - 1 && !taken[s] && info.running) { const el = await page.evaluate(() => window.__town.wf.time); if (!taken["t" + s]) taken["t" + s] = el; if (el - taken["t" + s] > 9) { taken[s] = 1; await page.evaluate(() => { const T = window.__town; T.composer.render = window.__render; T.step(0.02, 1); T.composer.render = () => {}; }); await page.screenshot({ path: `${prefix}_step${s}.png` }); console.log("shot step", s); } }
    if (!info.running && i > 5) break;
  }
  console.log((await page.evaluate(() => window.__log.join("\n"))));
  console.log(await page.evaluate(() => window.__town.agents.list.map((a) => `${a.k} ${a.state} ${a.mode} ${(a.spot && a.spot.id) || "-"} locked=${a.locked}`).join("\n")));
  console.log(logs.length ? logs.slice(0, 15).join("\n") : "(no console errors)");
  await browser.close();
})();
