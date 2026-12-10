// Agent sim smoke test: node test/agents.cjs [shotPrefix] [mode=day]
const { chromium } = require("playwright");
const path = require("path");
(async () => {
  const [prefix = "/tmp/agents", mode = "day"] = process.argv.slice(2);
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"] });
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  const logs = [];
  page.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !/GPU stall/.test(m.text())) logs.push(m.type() + ": " + m.text()); });
  page.on("pageerror", (e) => logs.push("PAGEERROR: " + e.message + "\n" + (e.stack || "").split("\n").slice(0, 5).join("\n")));
  await page.addInitScript(() => { window.__TOWN_MANUAL = true; });
  await page.goto("file://" + path.resolve(__dirname, "../dist/agent-town.html"));
  await page.waitForFunction(() => window.__town, null, { timeout: 60000 });
  const dump = () => page.evaluate(() => window.__town.agents.list.map((a) => `${a.k.padEnd(6)} ${a.state.padEnd(9)} ${a.mode.padEnd(6)} spot=${(a.spot && a.spot.id) || "-"} dest=${(a.dest && a.dest.id) || "-"} pos=(${a.pos.x.toFixed(1)},${a.pos.y.toFixed(2)},${a.pos.z.toFixed(1)}) in=${a.insideId || "-"}${isFinite(a.pos.x + a.pos.z) ? "" : " NaN!!"}`).join("\n"));
  await page.evaluate((mode) => { window.__town.lighting.setMode(mode, 0); window.__town.rig.snap("overview"); }, mode);
  console.log("── t=0\n" + await dump());
  await page.evaluate(() => window.__town.step(0.05, 40));
  console.log("── t=2s\n" + await dump());
  await page.screenshot({ path: prefix + "_overview.png" });
  await page.evaluate(() => { window.__town.rig.snap("hq"); window.__town.step(0.05, 3); });
  await page.screenshot({ path: prefix + "_hq.png" });
  console.log(logs.length ? logs.slice(0, 15).join("\n") : "(no console errors)");
  await browser.close();
})();
