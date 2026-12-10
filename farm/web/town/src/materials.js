// Shared materials (created once, registered with the lighting system where they glow).
import * as THREE from "three";
import * as TX from "./textures.js";

export const M = {};

export function initMaterials(lighting, renderer) {
  TX.setAniso(Math.min(8, renderer.capabilities.getMaxAnisotropy()));
  const std = (o) => new THREE.MeshStandardMaterial(o);
  const win = TX.windowTextures();

  M.snow = std({ color: 0xf6f9ff, roughness: 0.92, flatShading: true });
  M.snowBlue = std({ color: 0xdbe7fa, roughness: 0.95, flatShading: true });
  M.snowSmooth = std({ color: 0xf6f9ff, roughness: 0.9 });
  M.wood = std({ map: TX.plankTex([116, 80, 52]), roughness: 0.82 });
  M.woodDark = std({ map: TX.plankTex([70, 48, 32]), roughness: 0.85 });
  M.woodPale = std({ map: TX.plankTex([168, 132, 96]), roughness: 0.8 });
  M.plain = (c, r = 0.8, m = 0) => std({ color: c, roughness: r, metalness: m });
  M.stone = std({ map: TX.stoneTex(), roughness: 0.92 });
  M.stoneWarm = std({ map: TX.stoneTex([168, 150, 140]), roughness: 0.92 });
  M.brick = std({ map: TX.brickTex(), roughness: 0.88 });
  M.cobble = std({ map: TX.cobbleTex(), roughness: 0.9 });
  M.floor = std({ map: TX.floorTex(), roughness: 0.75 });
  M.rug = std({ map: TX.rugTex(), roughness: 0.95 });
  M.candy = std({ map: TX.candyTex(), roughness: 0.4 });
  M.belt = std({ map: TX.beltTex(), roughness: 0.8 });
  M.metal = std({ color: 0x8c93a8, roughness: 0.35, metalness: 0.85 });
  M.darkMetal = std({ color: 0x2a2d3a, roughness: 0.5, metalness: 0.7 });
  M.gold = std({ color: 0xffc94d, roughness: 0.28, metalness: 0.85, emissive: 0xff9a1a, emissiveIntensity: 0.15 });
  M.red = std({ color: 0xc8242f, roughness: 0.55 });
  M.green = std({ color: 0x1f6d42, roughness: 0.8, flatShading: true });
  M.white = std({ color: 0xf5f5f8, roughness: 0.7 });
  M.skin = std({ color: 0xf2c9a2, roughness: 0.65 });
  M.black = std({ color: 0x16131a, roughness: 0.6 });
  M.glass = new THREE.MeshPhysicalMaterial({ color: 0xbfe6ff, roughness: 0.05, metalness: 0.0, transparent: true, opacity: 0.2, depthWrite: false, envMapIntensity: 1.4, clearcoat: 1 });
  M.glassTint = new THREE.MeshPhysicalMaterial({ color: 0x9fd2ff, roughness: 0.08, metalness: 0.1, transparent: true, opacity: 0.28, depthWrite: false, envMapIntensity: 1.6, clearcoat: 1 });

  // frosted window: warm light behind frosted glass; glows according to the lighting mode
  M.window = std({ map: win.map, emissiveMap: win.emi, emissive: 0xffffff, emissiveIntensity: 1, roughness: 0.45 });
  lighting.addEmissive(M.window, 1.0, "window");

  // ice for the frozen pond
  M.ice = new THREE.MeshPhysicalMaterial({
    map: TX.iceTex(), color: 0xe6f4ff, roughness: 0.1, metalness: 0.0, clearcoat: 1, clearcoatRoughness: 0.06,
    envMapIntensity: 2.2, reflectivity: 0.9, bumpMap: TX.iceTex(), bumpScale: 0.6,
  });

  // emissive helpers
  M.lamp = lighting.addEmissive(std({ color: 0xffe9b8, emissive: 0xffc46b, emissiveIntensity: 1, roughness: 0.4 }), 2.4, "bulb");
  M.fireOrange = std({ color: 0xff8a1f, emissive: 0xff6a00, emissiveIntensity: 2.4, roughness: 0.6, transparent: true, opacity: 0.92 });
  M.fireYellow = std({ color: 0xffd34d, emissive: 0xffc01f, emissiveIntensity: 3, roughness: 0.6, transparent: true, opacity: 0.95 });
  M.starGold = std({ color: 0xffe08a, emissive: 0xffc040, emissiveIntensity: 2.2, roughness: 0.3 });
  M.screen = (hue, variant = 0) => {
    const t = TX.screenTex(hue, variant);
    return std({ map: t, emissiveMap: t, emissive: 0xffffff, emissiveIntensity: 1.1, roughness: 0.5 });
  };
  M.glowDisc = TX.glowTex();
  return M;
}

export const shingle = (c1, c2) => {
  const t = TX.shingleTex(c1, c2); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(5, 3);
  return new THREE.MeshStandardMaterial({ map: t, roughness: 0.85 });
};
