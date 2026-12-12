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

/* ------------------------------------------------------------------ logo (the same pixel head as the toolbar icon) */

(function drawLogo() {
  const ctx = document.getElementById("logo").getContext("2d");
  const rects = [
    [5, 3, 6, 1, "#e8923a"], [3, 4, 10, 1, "#e8923a"], [2, 5, 12, 6, "#e8923a"], [3, 11, 10, 1, "#e8923a"],
    [0, 6, 2, 2, "#e8923a"], [14, 6, 2, 2, "#e8923a"],
    [3, 10, 10, 1, "#c4722a"], [4, 11, 8, 1, "#c4722a"],
    [5, 6, 2, 2, "#2b1708"], [9, 6, 2, 2, "#2b1708"],
    [4, 12, 2, 3, "#c4722a"], [7, 12, 2, 2, "#c4722a"], [10, 12, 2, 3, "#c4722a"]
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
  else setNote(keyNote, "No key saved. Scans will not run until you add one.", "bad");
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
    if (!tab || tab.id == null || !tab.url || !/^https:\/\/([a-z0-9-]+\.)*tradingview\.com\//i.test(tab.url)) {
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
    if (reply && reply.ok) setNote(scanNote, "Scanning the chart. The mascot will move when Claude answers.", "ok");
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

    const meta = [item.state === "alert" ? "ALERT" : item.state === "watching" ? "watching" : item.state === "invalidated" ? "no setup" : "", item.ticker, item.timeframe]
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
});

renderKey();
renderAuto();
renderShortcut();
renderHistory();
