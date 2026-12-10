// Bundles src/ (+ three.js) into ONE self-contained HTML file: dist/agent-town.html
// then copies it to jarvis/web/town.html (served by Jarvis at /town) .
//   node build.mjs            one-off build
//   node build.mjs --watch    rebuild on change (open dist/agent-town.html, refresh)
import { build, context } from "esbuild";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.join(here, "dist", "agent-town.html");
const jarvisCopy = path.join(here, "..", "..", "..", "jarvis", "web", "town.html");
const watch = process.argv.includes("--watch");

const opts = {
  entryPoints: [path.join(here, "src", "main.js")],
  bundle: true, minify: !watch, format: "iife", target: "es2020",
  write: false, legalComments: "none", logLevel: "warning",
  define: { "process.env.NODE_ENV": '"production"' },
};

function emit(js) {
  const tpl = fs.readFileSync(path.join(here, "template.html"), "utf8");
  // a literal "</script" inside the bundle would end the inline tag early
  const safe = js.replace(/<\/script/gi, "<\\/script").replace(/<!--/g, "<\\!--");
  const html = tpl.replace("/*__BUNDLE__*/", () => safe);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, html);
  try { fs.copyFileSync(out, jarvisCopy); } catch (e) { /* jarvis dir optional */ }
  console.log(`built ${path.relative(process.cwd(), out)}  ${(html.length / 1024).toFixed(0)} KB`);
}

if (watch) {
  const ctx = await context({ ...opts, plugins: [{ name: "emit", setup(b) {
    b.onEnd((r) => { if (r.outputFiles && r.outputFiles[0]) emit(r.outputFiles[0].text); });
  } }] });
  await ctx.watch();
  fs.watchFile(path.join(here, "template.html"), { interval: 500 }, async () => { await ctx.rebuild(); });
  console.log("watching src/ and template.html …");
} else {
  const r = await build(opts);
  emit(r.outputFiles[0].text);
}
