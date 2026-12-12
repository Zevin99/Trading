// Direct test of background.js prepareImage(): a retina / 4K capture must be shrunk (aspect ratio kept) before it is sent,
// a normal capture must pass through untouched, and the result must be a valid JPEG under the API's 5 MB image limit.
const { chromium } = require("playwright"); const fs = require("fs"), os = require("os"), path = require("path");
const EXT = path.resolve(__dirname, "../tv-mascot");
let fails = 0; const ok = (n, c, e = "") => { console.log((c ? "PASS " : "FAIL ") + n + (e ? "   " + e : "")); if (!c) fails++; };
(async () => {
  const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "img-")), { channel: "chromium", headless: true, args: ["--disable-extensions-except=" + EXT, "--load-extension=" + EXT] });
  let [sw] = ctx.serviceWorkers(); if (!sw) sw = await ctx.waitForEvent("serviceworker");
  const run = (w, h) => sw.evaluate(async ([w, h]) => {
    // a noisy image so the JPEG is realistically large
    const c = new OffscreenCanvas(w, h), g = c.getContext("2d");
    for (let y = 0; y < h; y += 8) for (let x = 0; x < w; x += 8) { g.fillStyle = "hsl(" + ((x * 7 + y * 13) % 360) + ",60%," + (20 + ((x ^ y) % 50)) + "%)"; g.fillRect(x, y, 8, 8); }
    const blob = await c.convertToBlob({ type: "image/jpeg", quality: 0.95 });
    const buf = new Uint8Array(await blob.arrayBuffer()); let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
    const dataUrl = "data:image/jpeg;base64," + btoa(bin);
    const t0 = Date.now(); const out = await prepareImage(dataUrl);
    const bmp = await createImageBitmap(await (await fetch("data:image/jpeg;base64," + out)).blob());
    const head = atob(out.slice(0, 8)).charCodeAt(0).toString(16) + atob(out.slice(0, 8)).charCodeAt(1).toString(16);
    return { inW: w, inH: h, inChars: dataUrl.length, outW: bmp.width, outH: bmp.height, outChars: out.length, head, ms: Date.now() - t0 };
  }, [w, h]);
  for (const [w, h, shrink] of [[1440, 860, false], [2880, 1720, true], [5120, 2880, true], [7680, 2000, true]]) {
    const r = await run(w, h);
    const ratioOk = Math.abs(r.outW / r.outH - w / h) < 0.01;
    ok(w + "x" + h + (shrink ? " is shrunk to <= 1920 px, aspect kept" : " passes through unchanged"),
      ratioOk && r.head === "ffd8" && r.outChars <= 4500000 && (shrink ? Math.max(r.outW, r.outH) <= 1920 && r.outW < w : r.outW === w && r.outH === h),
      "-> " + r.outW + "x" + r.outH + ", " + (r.outChars / 1e3).toFixed(0) + " k chars (input " + (r.inChars / 1e3).toFixed(0) + " k), " + r.ms + " ms");
  }
  await ctx.close(); console.log(fails ? fails + " FAILED" : "ALL PASSED"); process.exit(fails ? 1 : 0);
})().catch((e) => { console.error("HARNESS ERROR", e); process.exit(2); });
