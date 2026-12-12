"use strict";

const copyPromptBtn = document.getElementById("copyPrompt");
const replyBox = document.getElementById("reply");
const applyBtn = document.getElementById("apply");
const manualNote = document.getElementById("manualNote");
const historyList = document.getElementById("history");
const historyEmpty = document.getElementById("historyEmpty");

const TV_URL = /^https:\/\/([a-z0-9-]+\.)*tradingview\.com\//i;

function setNote(node, text, kind) {
  node.textContent = text;
  node.className = "note" + (kind ? " " + kind : "");
}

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

/* ------------------------------------------------------------------ the instructions for Claude, and Claude's pasted reply */

/* The popup normally sits over the chart tab; if it was opened in its own tab, fall back to the newest TradingView tab. */
async function chartTab() {
  const [active] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (active && active.url && TV_URL.test(active.url)) return active;
  const tabs = (await chrome.tabs.query({ url: ["https://*.tradingview.com/*"] })).filter((t) => t.url && TV_URL.test(t.url));
  tabs.sort((a, b) => (b.lastAccessed || 0) - (a.lastAccessed || 0));
  return tabs[0] || null;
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

copyPromptBtn.addEventListener("click", async () => {
  try {
    const reply = await chrome.runtime.sendMessage({ type: "get-manual-prompt" });
    await copyText(reply.text);
    setNote(manualNote, "Instructions copied. Paste them as your first message in a Claude chat, then send a chart screenshot.", "ok");
  } catch (err) {
    setNote(manualNote, "Could not copy to the clipboard: " + (err && err.message ? err.message : "unknown error"), "bad");
  }
});

applyBtn.addEventListener("click", async () => {
  const text = replyBox.value.trim();
  if (!text) {
    setNote(manualNote, "Paste Claude's reply into the box first.", "bad");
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
    setNote(manualNote, "The mascot is not loaded on that tab. Refresh the TradingView tab and try again.", "bad");
    return;
  }
  if (answer && answer.ok) {
    replyBox.value = "";
    const r = parsed.result;
    setNote(manualNote, "Shown on the chart: " + (r.state === "alert" ? "ALERT - " : r.state === "invalidated" ? "no setup - " : "watching - ") + r.pattern + ".", "ok");
  } else {
    setNote(manualNote, (answer && answer.error) || "The chart tab did not accept the reading.", "bad");
  }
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
});

renderHistory();
