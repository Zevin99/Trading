// All textures are drawn on <canvas> at load — zero external image URLs.
import * as THREE from "three";
import { rng } from "./util.js";

let _aniso = 4;
export const setAniso = (n) => { _aniso = n; };

function ctex(w, h, draw, { rep = null, srgb = true, seed = 1 } = {}) {
  const cv = document.createElement("canvas");
  cv.width = w; cv.height = h;
  const g = cv.getContext("2d");
  draw(g, w, h, rng(seed));
  const t = new THREE.CanvasTexture(cv);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = _aniso;
  if (rep) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rep[0], rep[1]); }
  return t;
}

export const brickTex = () => ctex(256, 256, (g, w, h, r) => {
  g.fillStyle = "#b9b6c4"; g.fillRect(0, 0, w, h); // mortar (cool grey so it reads against snow)
  const rows = 8, bw = 64, bh = h / rows;
  for (let y = 0; y < rows; y++) {
    const off = (y % 2) * (bw / 2);
    for (let x = -1; x < w / bw + 1; x++) {
      const lum = r.range(0, 1);
      g.fillStyle = `rgb(${150 + lum * 40 | 0},${72 + lum * 26 | 0},${58 + lum * 20 | 0})`;
      g.fillRect(x * bw + off + 2, y * bh + 2, bw - 4, bh - 4);
      g.fillStyle = "rgba(255,255,255,.08)"; g.fillRect(x * bw + off + 2, y * bh + 2, bw - 4, 3);
    }
  }
}, { rep: [1, 1], seed: 11 });

export const cobbleTex = () => ctex(512, 512, (g, w, h, r) => {
  g.fillStyle = "#6c7088"; g.fillRect(0, 0, w, h);
  const cx = w / 2, cy = h / 2;
  // concentric rings of stones
  for (let ring = 0; ring < 14; ring++) {
    const rad = 24 + ring * 17.2, n = Math.max(8, Math.floor(rad * Math.PI * 2 / 22));
    for (let i = 0; i < n; i++) {
      const a0 = (i / n) * Math.PI * 2, a1 = ((i + 0.92) / n) * Math.PI * 2;
      const l = r.range(0, 1);
      g.fillStyle = `rgb(${128 + l * 40 | 0},${130 + l * 38 | 0},${150 + l * 36 | 0})`;
      g.beginPath(); g.arc(cx, cy, rad, a0, a1); g.arc(cx, cy, rad + 14.5, a1, a0, true); g.closePath(); g.fill();
    }
  }
  g.fillStyle = "#9a2f3a"; g.beginPath(); g.arc(cx, cy, 22, 0, 7); g.fill(); // red centre medallion
  g.strokeStyle = "#f2f2f8"; g.lineWidth = 3; g.beginPath(); g.arc(cx, cy, 22, 0, 7); g.stroke();
  for (let i = 0; i < 12; i++) { // gold star spokes
    const a = (i / 12) * 7;
    g.strokeStyle = "rgba(255,214,120,.55)"; g.lineWidth = 2; g.beginPath();
    g.moveTo(cx + Math.cos(a) * 30, cy + Math.sin(a) * 30); g.lineTo(cx + Math.cos(a) * 58, cy + Math.sin(a) * 58); g.stroke();
  }
}, { seed: 12 });

export const plankTex = (base = [112, 78, 50]) => ctex(256, 256, (g, w, h, r) => {
  g.fillStyle = `rgb(${base})`; g.fillRect(0, 0, w, h);
  for (let y = 0; y < h; y += 32) {
    const k = r.range(-14, 14);
    g.fillStyle = `rgb(${base[0] + k | 0},${base[1] + k * 0.7 | 0},${base[2] + k * 0.5 | 0})`; g.fillRect(0, y, w, 30);
    g.strokeStyle = "rgba(24,12,4,.65)"; g.lineWidth = 2; g.beginPath(); g.moveTo(0, y + 31); g.lineTo(w, y + 31); g.stroke();
    for (let i = 0; i < 3; i++) {
      g.strokeStyle = "rgba(40,24,12,.22)"; g.lineWidth = 1; const yy = y + 5 + i * 9;
      g.beginPath(); g.moveTo(0, yy); g.bezierCurveTo(w * .3, yy - 2, w * .6, yy + 3, w, yy + 1); g.stroke();
    }
  }
}, { rep: [1, 1], seed: 13 });

export const stoneTex = (tint = [150, 152, 170]) => ctex(256, 256, (g, w, h, r) => {
  g.fillStyle = "#4b4d5e"; g.fillRect(0, 0, w, h);
  const rows = 6, bh = h / rows;
  for (let y = 0; y < rows; y++) {
    let x = -r.range(0, 40);
    while (x < w) {
      const bw = r.range(44, 90), l = r.range(-18, 18);
      g.fillStyle = `rgb(${tint[0] + l | 0},${tint[1] + l | 0},${tint[2] + l | 0})`;
      g.fillRect(x + 2, y * bh + 2, bw - 4, bh - 4);
      g.fillStyle = "rgba(255,255,255,.07)"; g.fillRect(x + 2, y * bh + 2, bw - 4, 3);
      x += bw;
    }
  }
}, { rep: [1, 1], seed: 14 });

export const shingleTex = (c1, c2) => ctex(256, 256, (g, w, h, r) => {
  g.fillStyle = c2; g.fillRect(0, 0, w, h);
  const rows = 8, bh = h / rows, bw = 32;
  for (let y = 0; y < rows; y++) {
    for (let x = -1; x < w / bw + 1; x++) {
      const off = (y % 2) * (bw / 2);
      g.fillStyle = c1; g.globalAlpha = 0.8 + r.range(0, 0.2);
      g.beginPath(); g.moveTo(x * bw + off, y * bh); g.lineTo(x * bw + off + bw, y * bh);
      g.lineTo(x * bw + off + bw, y * bh + bh * 0.62);
      g.quadraticCurveTo(x * bw + off + bw / 2, y * bh + bh * 1.2, x * bw + off, y * bh + bh * 0.62); g.closePath(); g.fill();
      g.globalAlpha = 1; g.strokeStyle = "rgba(0,0,0,.28)"; g.lineWidth = 1.5; g.stroke();
    }
  }
}, { rep: [1, 1], seed: 15 });

// frosted window: colour map (cold frosted glass + mullions) and warm emissive map (the lit room behind it)
export function windowTextures() {
  const map = ctex(128, 128, (g, w, h, r) => {
    g.fillStyle = "#c8d9ee"; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 260; i++) { g.fillStyle = `rgba(255,255,255,${r.range(0.06, 0.28)})`; g.fillRect(r.range(0, w), r.range(0, h), r.range(1, 5), 1.4); }
    g.strokeStyle = "#241c14"; g.lineWidth = 8; g.strokeRect(2, 2, w - 4, h - 4);
    g.beginPath(); g.moveTo(w / 2, 0); g.lineTo(w / 2, h); g.moveTo(0, h / 2); g.lineTo(w, h / 2); g.stroke();
  }, { seed: 16 });
  const emi = ctex(128, 128, (g, w, h, r) => {
    const gr = g.createRadialGradient(w / 2, h * 0.6, 4, w / 2, h / 2, w * 0.75);
    gr.addColorStop(0, "#fff0b8"); gr.addColorStop(0.55, "#ffb347"); gr.addColorStop(1, "#d9731a");
    g.fillStyle = gr; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 120; i++) { g.fillStyle = `rgba(255,255,255,${r.range(0.04, 0.16)})`; g.fillRect(r.range(0, w), r.range(0, h), r.range(1, 4), 1.2); }
    g.strokeStyle = "#000"; g.lineWidth = 9; g.strokeRect(2, 2, w - 4, h - 4);
    g.beginPath(); g.moveTo(w / 2, 0); g.lineTo(w / 2, h); g.moveTo(0, h / 2); g.lineTo(w, h / 2); g.stroke();
  }, { seed: 17 });
  return { map, emi };
}

export const iceTex = () => ctex(512, 512, (g, w, h, r) => {
  const gr = g.createLinearGradient(0, 0, w, h);
  gr.addColorStop(0, "#9fd2f2"); gr.addColorStop(0.5, "#cfeaff"); gr.addColorStop(1, "#8cc4ec");
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
  g.lineCap = "round";
  for (let i = 0; i < 46; i++) { // cracks
    let x = r.range(0, w), y = r.range(0, h), a = r.range(0, 6.28);
    g.strokeStyle = `rgba(255,255,255,${r.range(0.25, 0.7)})`; g.lineWidth = r.range(0.6, 1.8);
    g.beginPath(); g.moveTo(x, y);
    for (let s = 0; s < 6; s++) { a += r.range(-0.7, 0.7); x += Math.cos(a) * r.range(10, 34); y += Math.sin(a) * r.range(10, 34); g.lineTo(x, y); }
    g.stroke();
  }
  for (let i = 0; i < 3; i++) { // skate scratches (long swooshes)
    g.strokeStyle = "rgba(255,255,255,.35)"; g.lineWidth = 1.4; g.beginPath();
    g.ellipse(w / 2 + r.range(-40, 40), h / 2 + r.range(-30, 30), r.range(120, 220), r.range(60, 140), r.range(0, 3), 0.2, 4.6); g.stroke();
  }
}, { seed: 18 });

export const candyTex = () => ctex(64, 128, (g, w, h) => {
  g.fillStyle = "#f6f2f2"; g.fillRect(0, 0, w, h);
  g.fillStyle = "#d1232e";
  for (let i = -2; i < 6; i++) { g.beginPath(); g.moveTo(0, i * 32); g.lineTo(w, i * 32 - 22); g.lineTo(w, i * 32 - 22 + 16); g.lineTo(0, i * 32 + 16); g.closePath(); g.fill(); }
}, { rep: [1, 4], seed: 19 });

export const beltTex = () => ctex(64, 128, (g, w, h) => {
  g.fillStyle = "#2a2d3a"; g.fillRect(0, 0, w, h);
  g.strokeStyle = "#ffd36b"; g.lineWidth = 4; g.lineJoin = "round";
  for (let y = 8; y < h; y += 32) { g.beginPath(); g.moveTo(10, y + 14); g.lineTo(w / 2, y); g.lineTo(w - 10, y + 14); g.stroke(); }
}, { seed: 20 });

export const screenTex = (hue, variant = 0) => ctex(160, 112, (g, w, h, r) => {
  g.fillStyle = "#0b1020"; g.fillRect(0, 0, w, h);
  g.fillStyle = hue; g.fillRect(0, 0, w, 14);
  if (variant === 0) { // code
    for (let i = 0; i < 9; i++) {
      const ind = (i % 3) * 8 + (i > 5 ? 8 : 0);
      g.fillStyle = [hue, "#3ecf8e", "#c8b6ff", "#ffd36b"][i % 4];
      g.fillRect(8 + ind, 22 + i * 10, r.range(24, 80), 5);
    }
  } else if (variant === 1) { // chart
    g.strokeStyle = hue; g.lineWidth = 2; g.beginPath(); g.moveTo(8, 90);
    for (let i = 1; i < 12; i++) g.lineTo(8 + i * 12, 90 - r.range(10, 62)); g.stroke();
    for (let i = 0; i < 7; i++) { g.fillStyle = i % 2 ? "#3ecf8e" : "#f87171"; g.fillRect(14 + i * 20, 98 - r.range(6, 22), 10, r.range(6, 22)); }
  } else { // terminal
    g.fillStyle = "#3ecf8e";
    for (let i = 0; i < 8; i++) g.fillRect(8, 22 + i * 11, r.range(30, 120), 4);
    g.fillStyle = "#fff"; g.fillRect(8, 22 + 8 * 11, 8, 6);
  }
}, { seed: 21 + variant });

export const holoGridTex = () => ctex(128, 128, (g, w, h) => {
  g.fillStyle = "rgba(0,0,0,0)"; g.clearRect(0, 0, w, h);
  g.strokeStyle = "rgba(160,255,230,.9)"; g.lineWidth = 2;
  for (let i = 0; i <= 8; i++) { g.beginPath(); g.moveTo(i * 16, 0); g.lineTo(i * 16, h); g.moveTo(0, i * 16); g.lineTo(w, i * 16); g.stroke(); }
}, { seed: 25 });

export const glowTex = () => ctex(128, 128, (g, w, h) => {
  const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(0.22, "rgba(255,255,255,.6)"); r.addColorStop(0.55, "rgba(255,255,255,.16)"); r.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = r; g.fillRect(0, 0, w, h);
}, { srgb: false });

export const bumpNoiseTex = () => ctex(256, 256, (g, w, h, r) => {
  g.fillStyle = "#808080"; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 4000; i++) { const v = r.range(90, 170) | 0; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(r.range(0, w), r.range(0, h), r.range(1, 5), r.range(1, 5)); }
}, { rep: [24, 24], srgb: false, seed: 26 });

export const rugTex = () => ctex(128, 128, (g, w, h, r) => {
  g.fillStyle = "#a83a3a"; g.fillRect(0, 0, w, h);
  g.strokeStyle = "#e9c46a"; g.lineWidth = 6; g.strokeRect(9, 9, w - 18, h - 18);
  g.strokeStyle = "#2f6d4a"; g.lineWidth = 3; g.strokeRect(22, 22, w - 44, h - 44);
  for (let i = 0; i < 10; i++) { g.fillStyle = "#f5e6c8"; g.beginPath(); g.arc(r.range(28, w - 28), r.range(28, h - 28), 3, 0, 7); g.fill(); }
}, { seed: 27 });

export const floorTex = () => ctex(256, 256, (g, w, h, r) => {
  g.fillStyle = "#7a5a3c"; g.fillRect(0, 0, w, h);
  for (let y = 0; y < h; y += 16) for (let x = 0; x < w; x += 64) {
    const k = r.range(-12, 12); g.fillStyle = `rgb(${122 + k | 0},${90 + k | 0},${60 + k | 0})`;
    g.fillRect(x + ((y / 16) % 2) * 32 - 32, y, 62, 14);
  }
}, { rep: [3, 3], seed: 28 });
