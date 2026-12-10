// node test/closeup.cjs <out.png> <agent> [mode=golden] [dist=5] [state=] [steps=60]
const { chromium } = require("playwright"); const path = require("path");
(async () => {
  const [out, key = "jarvis", mode = "golden", dist = "5", state = "", steps = "60"] = process.argv.slice(2);
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"] });
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } }); const logs = [];
  page.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !/GPU stall/.test(m.text())) logs.push(m.text()); }); page.on("pageerror", (e) => logs.push("PAGEERROR " + e.message));
  await page.addInitScript(() => { window.__TOWN_MANUAL = true; });
  await page.goto("file://" + path.resolve(__dirname, "../dist/agent-town.html")); await page.waitForFunction(() => window.__town);
  await page.evaluate(({ mode, key, dist, state, steps }) => {
    const T = window.__town; T.lighting.setMode(mode, 0); T.agents.autoDrift = false; document.body.classList.add("clean");
    const a = T.agents.byKey[key]; if (state) { const [st, loc] = state.split(":"); T.agents.setState(a, st, { targetBuilding: loc || undefined, instant: true }); }
    T.step(0.05, +steps);
    const d = +dist, p = a.pos, yaw = a.yaw + 0.7;
    T.camera.position.set(p.x + Math.sin(yaw) * d, p.y + d * 0.45 + 0.9, p.z + Math.cos(yaw) * d); T.controls.target.set(p.x, p.y + 1.0, p.z); T.controls.update();
    T.step(0.02, 3);
  }, { mode, key, dist, state, steps });
  await page.screenshot({ path: out }); console.log("saved", out, logs.length ? logs.join("\n") : "(no console errors)"); await browser.close();
})();
