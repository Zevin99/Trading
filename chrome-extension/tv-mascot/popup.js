"use strict";

const keyInput = document.getElementById("key");
const toggleBtn = document.getElementById("toggle");
const saveBtn = document.getElementById("save");
const clearBtn = document.getElementById("clear");
const keyNote = document.getElementById("keyNote");
const scanBtn = document.getElementById("scan");
const scanNote = document.getElementById("scanNote");
const autoSelect = document.getElementById("auto");
const shortcutEl = document.getElementById("shortcut");
const shortcutBtn = document.getElementById("shortcutBtn");
const historyList = document.getElementById("history");
const historyEmpty = document.getElementById("historyEmpty");
const manualBox = document.getElementById("manual");
const copyPromptBtn = document.getElementById("copyPrompt");
const replyBox = document.getElementById("reply");
const applyBtn = document.getElementById("apply");
const manualNote = document.getElementById("manualNote");
const bridgeOn = document.getElementById("bridgeOn");
const bridgeUrl = document.getElementById("bridgeUrl");
const bridgeToken = document.getElementById("bridgeToken");
const bridgeSave = document.getElementById("bridgeSave");
const bridgeTest = document.getElementById("bridgeTest");
const bridgeNote = document.getElementById("bridgeNote");
const DEFAULT_BRIDGE = "http://127.0.0.1:8765";

const TV_URL = /^https:\/\/([a-z0-9-]+\.)*tradingview\.com\//i;
let manualMode = false;

/* ------------------------------------------------------------------ logo (the same pixel head as the toolbar icon) */

(function drawLogo() {
  const ctx = document.getElementById("logo").getContext("2d");
  const rects = [
    [5, 3, 6, 1, "#ff8a1f"], [3, 4, 10, 1, "#ff8a1f"], [2, 5, 12, 6, "#ff8a1f"], [3, 11, 10, 1, "#ff8a1f"],
    [0, 6, 2, 2, "#ff8a1f"], [14, 6, 2, 2, "#ff8a1f"],
    [3, 10, 10, 1, "#d96a0b"], [4, 11, 8, 1, "#d96a0b"],
    [5, 6, 2, 2, "#2b1708"], [9, 6, 2, 2, "#2b1708"],
    [4, 12, 2, 3, "#d96a0b"], [7, 12, 2, 2, "#d96a0b"], [10, 12, 2, 3, "#d96a0b"]
  ];
  for (const [x, y, w, h, color] of rects) {
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w, h);
  }
})();

/* ------------------------------------------------------------------ API key */

function maskKey(key) {
  if (key.length <= 12) return "saved (" + key.length + " characters)";
  return key.slice(0, 7) + "..." + key.slice(-4);
}

function setNote(node, text, kind) {
  node.textContent = text;
  node.className = "note" + (kind ? " " + kind : "");
}

async function renderKey() {
  const { apiKey } = await chrome.storage.local.get("apiKey");
  if (apiKey) setNote(keyNote, "Key saved: " + maskKey(apiKey), "ok");
  else setNote(keyNote, "No key saved. Add one, or use the Python bridge or Manual mode below instead.", "bad");
  clearBtn.disabled = !apiKey;
}

toggleBtn.addEventListener("click", () => {
  const show = keyInput.type === "password";
  keyInput.type = show ? "text" : "password";
  toggleBtn.textContent = show ? "Hide" : "Show";
});

saveBtn.addEventListener("click", async () => {
  const key = keyInput.value.trim();
  if (!key) {
    setNote(keyNote, "Paste your API key first.", "bad");
    return;
  }
  if (/\s/.test(key)) {
    setNote(keyNote, "That does not look like a key: it contains spaces.", "bad");
    return;
  }
  await chrome.storage.local.set({ apiKey: key });
  keyInput.value = "";
  keyInput.type = "password";
  toggleBtn.textContent = "Show";
  await renderKey();
  if (!key.startsWith("sk-ant-")) {
    setNote(keyNote, "Saved, but Anthropic keys normally start with sk-ant-. Key: " + maskKey(key), "bad");
  }
});

keyInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") saveBtn.click();
});

clearBtn.addEventListener("click", async () => {
  await chrome.storage.local.remove("apiKey");
  await renderKey();
});

/* ------------------------------------------------------------------ scan + auto-scan + shortcut */

async function activeTab() {
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
  return tabs[0] || null;
}

scanBtn.addEventListener("click", async () => {
  scanBtn.disabled = true;
  try {
    const tab = await activeTab();
    if (!tab || tab.id == null || !tab.url || !TV_URL.test(tab.url)) {
      setNote(scanNote, "Switch to a tradingview.com chart tab first.", "bad");
      return;
    }
    let reply;
    try {
      reply = await chrome.tabs.sendMessage(tab.id, { type: "scan-now", source: "popup" });
    } catch (err) {
      setNote(scanNote, "The mascot is not loaded on this tab yet. Reload the TradingView tab and try again.", "bad");
      return;
    }
    if (reply && reply.ok) {
      setNote(scanNote, manualMode ? "Copying the chart. Paste it into your Claude chat when the pill says Copied." : "Scanning the chart. The mascot will move when Claude answers.", "ok");
    }
    else setNote(scanNote, (reply && reply.error) || "The scan did not start.", "bad");
  } finally {
    setTimeout(() => { scanBtn.disabled = false; }, 1200);
  }
});

autoSelect.addEventListener("change", async () => {
  const seconds = Number(autoSelect.value) || 0;
  const patch = { autoScanSec: seconds };
  if (seconds > 0) patch.lastAutoSec = seconds;
  await chrome.storage.sync.set(patch);
});

async function renderAuto() {
  const { autoScanSec } = await chrome.storage.sync.get({ autoScanSec: 0 });
  const value = String(Number(autoScanSec) || 0);
  if (![...autoSelect.options].some((o) => o.value === value)) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = "Every " + value + " s";
    autoSelect.appendChild(option);
  }
  autoSelect.value = value;
}

async function renderShortcut() {
  try {
    const commands = await chrome.commands.getAll();
    const scan = commands.find((c) => c.name === "scan-chart");
    shortcutEl.textContent = scan && scan.shortcut ? scan.shortcut : "not set";
  } catch (err) {
    shortcutEl.textContent = "not set";
  }
}

shortcutBtn.addEventListener("click", () => {
  chrome.tabs.create({ url: "chrome://extensions/shortcuts" });
});

/* ------------------------------------------------------------------ manual mode (no API key) */

/* The popup normally sits over the chart tab; if it was opened in its own tab, fall back to the newest TradingView tab. */
async function chartTab() {
  const active = await activeTab();
  if (active && active.url && TV_URL.test(active.url)) return active;
  const tabs = (await chrome.tabs.query({ url: ["https://*.tradingview.com/*"] })).filter((t) => t.url && TV_URL.test(t.url));
  tabs.sort((a, b) => (b.lastAccessed || 0) - (a.lastAccessed || 0));
  return tabs[0] || null;
}

function renderMode() {
  manualBox.checked = manualMode;
  scanBtn.textContent = manualMode ? "Copy Chart for Claude" : "Scan Chart";
  autoSelect.disabled = manualMode;
  setNote(scanNote, manualMode ? "Manual mode: Copy Chart puts a screenshot on your clipboard. Auto-scan is off." : "Open a chart on tradingview.com, then press Scan Chart.", "");
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch (err) {
    const box = document.createElement("textarea");
    box.value = text;
    box.style.position = "fixed";
    box.style.opacity = "0";
    document.body.appendChild(box);
    box.select();
    const ok = document.execCommand("copy");
    box.remove();
    if (!ok) throw err;
  }
}

manualBox.addEventListener("change", async () => {
  manualMode = manualBox.checked;
  await chrome.storage.sync.set({ manualMode });
  renderMode();
});

copyPromptBtn.addEventListener("click", async () => {
  try {
    const reply = await chrome.runtime.sendMessage({ type: "get-manual-prompt" });
    await copyText(reply.text);
    setNote(manualNote, "Instructions copied. Paste them as your first message in a Claude chat, then paste a chart image.", "ok");
  } catch (err) {
    setNote(manualNote, "Could not copy to the clipboard: " + (err && err.message ? err.message : "unknown error"), "bad");
  }
});

applyBtn.addEventListener("click", async () => {
  const text = replyBox.value.trim();
  if (!text) {
    setNote(manualNote, "Paste Claude's JSON reply into the box first.", "bad");
    return;
  }
  const parsed = await chrome.runtime.sendMessage({ type: "parse-reply", text });
  if (!parsed || !parsed.ok) {
    setNote(manualNote, (parsed && parsed.error) || "Could not read that reply.", "bad");
    return;
  }
  const tab = await chartTab();
  if (!tab) {
    setNote(manualNote, "Open a chart on tradingview.com first, then press Show on chart again.", "bad");
    return;
  }
  let answer;
  try {
    answer = await chrome.tabs.sendMessage(tab.id, { type: "apply-result", result: parsed.result, ts: parsed.ts });
  } catch (err) {
    setNote(manualNote, "The mascot is not loaded on that tab. Reload the TradingView tab and try again.", "bad");
    return;
  }
  if (answer && answer.ok) {
    replyBox.value = "";
    const r = parsed.result;
    setNote(manualNote, "Shown on the chart: " + (r.state === "alert" ? "ALERT - " : r.state === "invalidated" ? "no setup - " : "watching - ") + r.pattern + ".", "ok");
  } else {
    setNote(manualNote, (answer && answer.error) || "The chart tab did not accept the reply.", "bad");
  }
});

async function loadMode() {
  const stored = await chrome.storage.sync.get({ manualMode: false });
  manualMode = !!stored.manualMode;
  renderMode();
}

/* ------------------------------------------------------------------ Python bridge */

function bridgeBase() {
  let u;
  try {
    u = new URL((bridgeUrl.value || DEFAULT_BRIDGE).trim());
  } catch (err) {
    return null;
  }
  return u.protocol === "http:" && ["127.0.0.1", "localhost", "[::1]"].includes(u.hostname) ? u.origin : null;
}

async function loadBridge() {
  const sync = await chrome.storage.sync.get({ bridgeOn: false, bridgeUrl: DEFAULT_BRIDGE });
  const local = await chrome.storage.local.get("bridgeToken");
  bridgeOn.checked = !!sync.bridgeOn;
  bridgeUrl.value = sync.bridgeUrl || DEFAULT_BRIDGE;
  bridgeToken.value = "";
  bridgeToken.placeholder = local.bridgeToken ? "token saved (" + String(local.bridgeToken).slice(0, 4) + "...)  paste a new one to replace it" : "paste the token here";
}

bridgeSave.addEventListener("click", async () => {
  const base = bridgeBase();
  if (!base) {
    setNote(bridgeNote, "The bridge address must be on this computer, like http://127.0.0.1:8765.", "bad");
    return;
  }
  const token = bridgeToken.value.trim();
  await chrome.storage.sync.set({ bridgeOn: bridgeOn.checked, bridgeUrl: base });
  if (token) await chrome.storage.local.set({ bridgeToken: token });
  bridgeToken.value = "";
  await loadBridge();
  const saved = (await chrome.storage.local.get("bridgeToken")).bridgeToken;
  if (bridgeOn.checked && !saved) setNote(bridgeNote, "Saved, but there is no token yet. Paste the token the bridge printed and press Save again.", "bad");
  else setNote(bridgeNote, bridgeOn.checked ? "Saved. Scan Now will use the bridge. Press Test connection to check it." : "Saved. The bridge is switched off.", "ok");
});

bridgeTest.addEventListener("click", async () => {
  const base = bridgeBase();
  if (!base) {
    setNote(bridgeNote, "The bridge address must be on this computer, like http://127.0.0.1:8765.", "bad");
    return;
  }
  setNote(bridgeNote, "Testing...", "");
  let health;
  try {
    health = await (await fetch(base + "/health", { cache: "no-store" })).json();
  } catch (err) {
    setNote(bridgeNote, "Cannot reach " + base + ". Start it with: python chart_bridge.py --serve", "bad");
    return;
  }
  const token = ((await chrome.storage.local.get("bridgeToken")).bridgeToken || "").trim();
  let pong = null;
  try {
    pong = await fetch(base + "/ping", { headers: { "x-bridge-token": token }, cache: "no-store" });
  } catch (err) {
    pong = null;
  }
  if (!pong || pong.status === 401) setNote(bridgeNote, "The bridge is running, but the token is missing or wrong. Paste the token it printed and press Save.", "bad");
  else if (!health.backend_ready) setNote(bridgeNote, "The bridge is running, but its Claude backend is not ready" + (health.backend === "cli" ? ": Claude Code was not found. Install it and run `claude` once." : ": set ANTHROPIC_API_KEY."), "bad");
  else setNote(bridgeNote, "Bridge OK (backend: " + health.backend + ", " + health.readings + " readings so far). Press Scan Now on the chart.", "ok");
});

/* ------------------------------------------------------------------ history */

function formatTime(ts) {
  const d = new Date(ts);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

async function renderHistory() {
  const { history } = await chrome.storage.local.get("history");
  const rows = Array.isArray(history) ? history.slice(0, 5) : [];
  historyList.textContent = "";
  historyEmpty.style.display = rows.length ? "none" : "block";

  for (const item of rows) {
    const li = document.createElement("li");

    const top = document.createElement("div");
    top.className = "h-top";
    const time = document.createElement("span");
    time.className = "h-time";
    time.textContent = formatTime(item.ts);
    const pattern = document.createElement("span");
    pattern.className = "h-pattern";
    pattern.textContent = item.pattern || "No setup";
    const badge = document.createElement("span");
    const isError = item.state === "error";
    badge.className = "badge " + (isError ? "err" : item.confidence || "");
    badge.textContent = isError ? "error" : item.confidence || "n/a";
    top.append(time, pattern, badge);

    const reason = document.createElement("div");
    reason.className = "h-reason";
    reason.textContent = item.reason || "";

    li.append(top, reason);

    const meta = [item.source === "manual" ? "manual" : "", item.state === "alert" ? "ALERT" : item.state === "watching" ? "watching" : item.state === "invalidated" ? "no setup" : "", item.ticker, item.timeframe]
      .filter((s) => s && s !== "unknown")
      .join(" · ");
    if (meta) {
      const m = document.createElement("div");
      m.className = "h-meta";
      m.textContent = meta;
      li.append(m);
    }
    historyList.append(li);
  }
}

/* ------------------------------------------------------------------ live updates */

chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes.history) renderHistory();
  if (area === "local" && changes.apiKey) renderKey();
  if (area === "sync" && changes.autoScanSec) renderAuto();
  if (area === "sync" && changes.manualMode) { manualMode = !!changes.manualMode.newValue; renderMode(); }
});

renderKey();
loadMode();
loadBridge();
renderAuto();
renderShortcut();
renderHistory();
