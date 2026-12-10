// Screenshot harness: node test/shot.cjs <out.png> [mode=night] [preset=overview] [steps=0] [w=1280] [h=720]
const { chromium } = require("playwright");
const path = require("path");
(async () => {
  const [out = "shot.png", mode = "night", preset = "overview", steps = "0", W = "1280", H = "720"] = process.argv.slice(2);
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"] });
  const page = await browser.newPage({ viewport: { width: +W, height: +H } });
  const logs = [];
  page.on("console", (m) => { if (["error", "warning"].includes(m.type())) logs.push(m.type() + ": " + m.text()); });
  page.on("pageerror", (e) => logs.push("PAGEERROR: " + e.message + "\n" + (e.stack || "").split("\n").slice(0, 4).join("\n")));
  await page.addInitScript(() => { window.__TOWN_MANUAL = true; });
  await page.goto("file://" + path.resolve(__dirname, "../dist/agent-town.html"));
  await page.waitForFunction(() => window.__town, null, { timeout: 60000 }).catch(() => {});
  const ok = await page.evaluate(() => !!window.__town);
  if (!ok) { console.log("NO __town\n" + logs.join("\n")); await browser.close(); process.exit(1); }
  await page.evaluate(({ mode, preset, steps }) => {
    const t = window.__town; t.lighting.setMode(mode, 0);
    const p = t.CAMERA_PRESETS[preset]; if (p) { t.camera.position.set(...p.pos); t.controls.target.set(...p.target); t.controls.update(); }
    if (t.ctx.hud && t.ctx.hud.focusInstant) t.ctx.hud.focusInstant(preset);
    t.step(0.05, +steps || 1);
  }, { mode, preset, steps });
  await page.evaluate(() => window.__town.step(0.016, 2));
  await page.screenshot({ path: out });
  console.log("saved", out, logs.length ? "\n" + logs.slice(0, 12).join("\n") : "(no console errors)");
  await browser.close();
})();
