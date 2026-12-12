"use strict";

/*
 * Service worker. Everything that touches the network or the screenshot lives here:
 *   (chrome.tabs.captureVisibleTab only works with the <all_urls> permission, or with activeTab, which Chrome grants
 *    on a toolbar click or shortcut but not for the page's own Scan Now button or auto-scan. Hence <all_urls>,
 *    guarded below so a screenshot is only ever taken of a tradingview.com tab.)
 *   - the page (content.js) asks for a scan over a port,
 *   - this worker captures the visible tab, sends the image to the Anthropic Messages API,
 *     validates the JSON that comes back and saves the history,
 *   - the API key is read from chrome.storage.local here and never leaves this worker.
 */

const MODEL = "claude-sonnet-5-5";
const API_URL = "https://api.anthropic.com/v1/messages";
const API_VERSION = "2023-06-01";
const MAX_TOKENS = 600;
const EFFORT = "medium";

const REQUEST_TIMEOUT_MS = 45000;
const BRIDGE_TIMEOUT_MS = 130000;  // the Python bridge waits for the Claude Code command, which is slower than the API
const DEFAULT_BRIDGE = "http://127.0.0.1:8765";
const MIN_GAP_MS = 3000;          // minimum time between two scans of the same tab
const MAX_IMAGE_EDGE = 1920;      // longest side sent to Claude; percentages survive uniform scaling
const MAX_B64_CHARS = 4500000;    // stay under the 5 MB image limit of the API
const HISTORY_LIMIT = 5;
const MAX_REASON_WORDS = 18;

/* Keep the API key out of reach of content scripts (they run next to web page code). */
try {
  chrome.storage.local.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" });
} catch (err) {
  console.warn("[tv-mascot] could not restrict storage access:", err);
}

/* ------------------------------------------------------------------ prompt */

const SYSTEM_PROMPT = [
  "You are a price-action analyst reading ONE screenshot of a TradingView chart.",
  "The trader day-trades NQ and MNQ (Nasdaq-100 E-mini / Micro futures) intraday.",
  "",
  "WHAT TO LOOK FOR (only what is actually visible in the image):",
  "- Swing highs and swing lows: clear local pivots.",
  "- Liquidity sweeps: a wick that pokes through an obvious prior swing high/low, session high/low or equal highs/lows and then closes back inside.",
  "  Sell-side sweep = takes out lows. Buy-side sweep = takes out highs.",
  "- Fair Value Gaps / imbalances: three candles where the wicks of candle 1 and candle 3 do not overlap, leaving a gap across candle 2.",
  "  Bullish FVG: candle 1 high is below candle 3 low. Bearish FVG: candle 1 low is above candle 3 high. Shaded FVG boxes from an indicator count too.",
  "- Session highs/lows: Asia, London, premarket, prior-day high/low lines that are labelled or obvious.",
  "- The 9:30 AM New York open: the cash-open candle, the opening range, an open-price line or a session break.",
  "  Only mention the open if the time axis or an indicator makes 09:30 New York identifiable. The chart time zone may not be New York, so never assume it.",
  "",
  "COORDINATES (critical):",
  "x_pct and y_pct locate the exact thing you point at as a percentage of the WHOLE IMAGE.",
  "x_pct 0 = left edge of the image, 100 = right edge. y_pct 0 = top edge of the image, 100 = bottom edge.",
  "The image includes TradingView's toolbars, legend, the price scale on the right and the time axis at the bottom, so the candles only fill part of the image.",
  "Measure against the whole image, never against the plot area.",
  "Where to point: sweep = the tip of the wick that took the level; FVG = the middle of the gap between the two wicks;",
  "session or swing level = the level line at the horizontal position of the candle that interacted with it.",
  "Use one decimal place at most.",
  "",
  "STATE RULES:",
  "- \"alert\": ONLY when a clear sweep, FVG or key-level interaction is visible among the most recent candles (the right edge of the chart) right now.",
  "  Setups far to the left that already played out are not alerts.",
  "- \"watching\": the chart is readable and is an index future, structure is forming or levels are nearby, but nothing is triggering right now.",
  "- \"invalidated\": there is no valid setup. Use it when the chart is blank, loading or unreadable, when it is not a price chart,",
  "  when the symbol is clearly not an index future (NQ, MNQ, ES, MES, YM, RTY and similar are fine) - say so in reason - or when the setup you can see has clearly failed.",
  "- When unsure between \"alert\" and \"watching\", choose \"watching\". A false alert costs the trader money; a missed one costs nothing.",
  "- When state is not \"alert\", set x_pct and y_pct to 50.",
  "",
  "OTHER RULES:",
  "- If several charts are shown, analyse the largest one but still measure coordinates against the whole image.",
  "- Read the symbol and timeframe from the chart legend or header (for example \"NQ1!\" and \"5m\"). Use \"unknown\" if you cannot read them.",
  "- Use only prices you can actually read in the image. Never invent numbers.",
  "- Describe, do not advise: no entries, targets, stops or buy/sell instructions.",
  "- pattern: a short label such as \"Sell-side Liquidity Sweep + Bullish FVG\". For watching or invalidated, name the structure or write \"No setup\".",
  "- confidence: \"high\" only if the evidence is unambiguous at this zoom level, \"medium\" if reasonable, \"low\" if it is a stretch.",
  "- reason: at most 18 words naming the exact candle or level.",
  "",
  "OUTPUT: respond with ONLY one raw JSON object. No markdown, no code fences, no text before or after it.",
  "{",
  "  \"state\": \"alert\" | \"watching\" | \"invalidated\",",
  "  \"ticker\": \"string\",",
  "  \"timeframe\": \"string\",",
  "  \"pattern\": \"string\",",
  "  \"x_pct\": number between 0 and 100,",
  "  \"y_pct\": number between 0 and 100,",
  "  \"confidence\": \"high\" | \"medium\" | \"low\",",
  "  \"reason\": \"max 18 words explaining the exact candle/level\"",
  "}"
].join("\n");

const USER_PROMPT = "Analyze this TradingView screenshot using the rules in your instructions. Reply with only the JSON object.";

/* ------------------------------------------------------------------ errors */

class ScanError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}

/* ------------------------------------------------------------------ helpers */

function clamp(n, lo, hi) {
  return Math.min(hi, Math.max(lo, n));
}

function cleanText(value, maxLen) {
  return String(value == null ? "" : value).replace(/\s+/g, " ").trim().slice(0, maxLen);
}

function limitWords(text, maxWords) {
  const words = cleanText(text, 600).split(" ").filter(Boolean);
  return words.slice(0, maxWords).join(" ");
}

/* Pull the first complete JSON object out of the reply, even if Claude wrapped it in fences or prose. */
function extractJson(text) {
  const t = String(text || "").replace(/```(?:json)?/gi, "").trim();
  const start = t.indexOf("{");
  if (start < 0) {
    throw new ScanError("parse", "Claude's reply had no JSON object: " + cleanText(t, 120));
  }
  let depth = 0;
  let inString = false;
  let escaped = false;
  for (let i = start; i < t.length; i++) {
    const ch = t[i];
    if (inString) {
      if (escaped) escaped = false;
      else if (ch === "\\") escaped = true;
      else if (ch === "\"") inString = false;
      continue;
    }
    if (ch === "\"") inString = true;
    else if (ch === "{") depth++;
    else if (ch === "}") {
      depth--;
      if (depth === 0) {
        try {
          return JSON.parse(t.slice(start, i + 1));
        } catch (err) {
          throw new ScanError("parse", "Claude's JSON was malformed: " + cleanText(t.slice(start, start + 120), 120));
        }
      }
    }
  }
  throw new ScanError("parse", "Claude's JSON was cut off: " + cleanText(t.slice(start, start + 120), 120));
}

/* Turn whatever Claude returned into exactly the shape the page expects. */
function normalizeResult(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new ScanError("parse", "Claude's reply was not a JSON object.");
  }
  const state = String(raw.state || "").toLowerCase().trim();
  if (state !== "alert" && state !== "watching" && state !== "invalidated") {
    throw new ScanError("parse", "Claude returned an unknown state: " + cleanText(raw.state, 30));
  }

  let x = Number(raw.x_pct);
  let y = Number(raw.y_pct);
  const hasXY = Number.isFinite(x) && Number.isFinite(y);
  if (hasXY && x <= 1 && y <= 1 && (x % 1 !== 0 || y % 1 !== 0)) {
    x *= 100; // Claude answered with fractions (0.42) instead of percentages (42)
    y *= 100;
  }

  const confidenceRaw = String(raw.confidence || "").toLowerCase().trim();
  const confidence = confidenceRaw === "high" || confidenceRaw === "medium" || confidenceRaw === "low" ? confidenceRaw : "low";

  const result = {
    state,
    ticker: cleanText(raw.ticker, 24) || "unknown",
    timeframe: cleanText(raw.timeframe, 12) || "unknown",
    pattern: cleanText(raw.pattern, 80) || (state === "alert" ? "Level interaction" : "No setup"),
    x_pct: hasXY ? Math.round(clamp(x, 0, 100) * 100) / 100 : 50,
    y_pct: hasXY ? Math.round(clamp(y, 0, 100) * 100) / 100 : 50,
    confidence,
    reason: limitWords(raw.reason, MAX_REASON_WORDS)
  };

  if (state === "alert" && !hasXY) {
    result.state = "watching";
    result.reason = "Alert dropped: Claude gave no usable coordinates.";
  }
  if (!result.reason) {
    result.reason = state === "alert" ? "Level interaction on the latest candles." : "No reason given.";
  }
  return result;
}

function bufferToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

/* Downscale very large screenshots (4K / retina) so the request stays fast and under the image size limit. */
async function prepareImage(dataUrl) {
  const comma = dataUrl.indexOf(",");
  const original = comma >= 0 ? dataUrl.slice(comma + 1) : dataUrl;
  try {
    const blob = await (await fetch(dataUrl)).blob();
    const bitmap = await createImageBitmap(blob);
    const longest = Math.max(bitmap.width, bitmap.height);
    if (longest <= MAX_IMAGE_EDGE && original.length <= MAX_B64_CHARS) {
      bitmap.close();
      return original;
    }
    const scale = Math.min(1, MAX_IMAGE_EDGE / longest);
    const w = Math.max(1, Math.round(bitmap.width * scale));
    const h = Math.max(1, Math.round(bitmap.height * scale));
    const canvas = new OffscreenCanvas(w, h);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, w, h);
    bitmap.close();
    for (const quality of [0.85, 0.7, 0.55]) {
      const out = await canvas.convertToBlob({ type: "image/jpeg", quality });
      const b64 = bufferToBase64(await out.arrayBuffer());
      if (b64.length <= MAX_B64_CHARS) return b64;
    }
    throw new ScanError("image", "The screenshot is too large to send, even after shrinking it.");
  } catch (err) {
    if (err instanceof ScanError) throw err;
    if (original.length <= MAX_B64_CHARS) return original; // could not resize, but the original fits
    throw new ScanError("image", "The screenshot is too large to send and could not be resized.");
  }
}

function httpError(status, bodyText) {
  let detail = "";
  try {
    const parsed = JSON.parse(bodyText);
    detail = (parsed.error && (parsed.error.message || parsed.error.type)) || "";
  } catch (err) {
    detail = cleanText(bodyText, 160);
  }
  detail = cleanText(detail, 200);
  if (status === 401) return new ScanError("auth", "Anthropic rejected the API key (401). Re-enter it in the extension popup.");
  if (status === 403) return new ScanError("auth", "This API key is not allowed to use that model (403). " + detail);
  if (status === 429) return new ScanError("rate_limit", "Rate limited by Anthropic (429). Lower the auto-scan frequency. " + detail);
  if (status === 529 || status === 503) return new ScanError("overloaded", "Anthropic is overloaded (" + status + "). Try again in a minute.");
  if (status === 400) return new ScanError("bad_request", "Anthropic rejected the request (400): " + detail);
  return new ScanError("http", "Anthropic API error " + status + ": " + detail);
}

/* ------------------------------------------------------------------ Anthropic call */

async function askClaude(apiKey, base64Jpeg, signal) {
  const body = {
    model: MODEL,
    max_tokens: MAX_TOKENS,
    output_config: { effort: EFFORT },
    system: SYSTEM_PROMPT,
    messages: [
      {
        role: "user",
        content: [
          { type: "image", source: { type: "base64", media_type: "image/jpeg", data: base64Jpeg } },
          { type: "text", text: USER_PROMPT }
        ]
      }
    ]
  };

  let response;
  try {
    response = await fetch(API_URL, {
      method: "POST",
      headers: {
        "x-api-key": apiKey,
        "anthropic-version": API_VERSION,
        "content-type": "application/json",
        "anthropic-dangerous-direct-browser-access": "true"
      },
      body: JSON.stringify(body),
      signal
    });
  } catch (err) {
    if (err && err.name === "AbortError") throw new ScanError("timeout", "Claude did not answer within " + REQUEST_TIMEOUT_MS / 1000 + " s.");
    throw new ScanError("network", "Could not reach api.anthropic.com. Check your connection.");
  }

  const text = await response.text();
  if (!response.ok) throw httpError(response.status, text);

  let data;
  try {
    data = JSON.parse(text);
  } catch (err) {
    throw new ScanError("parse", "Anthropic returned a response that is not JSON.");
  }

  const blocks = Array.isArray(data.content) ? data.content : [];
  const reply = blocks.filter((b) => b && b.type === "text").map((b) => b.text).join("\n").trim();

  if (!reply) {
    if (data.stop_reason === "max_tokens") {
      throw new ScanError("truncated", "Claude used all " + MAX_TOKENS + " tokens before answering. Scan again.");
    }
    if (data.stop_reason === "refusal") {
      throw new ScanError("refusal", "Claude declined to analyse this screenshot.");
    }
    throw new ScanError("parse", "Claude's reply was empty.");
  }
  return normalizeResult(extractJson(reply));
}

/* ------------------------------------------------------------------ Python bridge (no API key) */

/* The bridge is the helper program chart_bridge.py running on this computer. Only loopback addresses are allowed, so a
   screenshot of your screen can never be sent to some other server by a mistyped or tampered setting. */
function bridgeBase(rawUrl) {
  let u;
  try {
    u = new URL(String(rawUrl || DEFAULT_BRIDGE).trim());
  } catch (err) {
    throw new ScanError("bridge_url", "The Python bridge address is not a valid URL.");
  }
  if (u.protocol !== "http:" || !["127.0.0.1", "localhost", "[::1]"].includes(u.hostname)) {
    throw new ScanError("bridge_url", "The Python bridge must run on this computer (http://127.0.0.1:PORT).");
  }
  return u.origin;
}

async function askBridge(rawUrl, token, pngBase64, signal) {
  const base = bridgeBase(rawUrl);
  const bytes = Uint8Array.from(atob(pngBase64), (c) => c.charCodeAt(0));
  let response;
  try {
    response = await fetch(base + "/analyze", {
      method: "POST",
      headers: { "content-type": "image/png", "x-bridge-token": token },
      body: bytes,
      signal
    });
  } catch (err) {
    if (err && err.name === "AbortError") throw new ScanError("timeout", "The Python bridge did not answer within " + BRIDGE_TIMEOUT_MS / 1000 + " s.");
    throw new ScanError("bridge_down", "Cannot reach the Python bridge at " + base + ". Start it with: python chart_bridge.py --serve");
  }
  let data = null;
  try {
    data = await response.json();
  } catch (err) {
    data = null;
  }
  if (response.status === 401) throw new ScanError("auth", "The bridge rejected the token. Paste the token the bridge printed into the popup.");
  if (response.status === 409) throw new ScanError("busy", "The bridge is still reading the previous screenshot.");
  if (response.status === 429) throw new ScanError("throttled", (data && data.error) || "The bridge says that was too soon after the last reading.");
  if (!response.ok || !data || !data.ok || !data.result) {
    throw new ScanError("bridge", (data && data.error) || "The Python bridge returned an error (HTTP " + response.status + ").");
  }
  return normalizeResult(data.result);
}

/* ------------------------------------------------------------------ history */

let historyQueue = Promise.resolve();

function pushHistory(entry) {
  historyQueue = historyQueue.then(async () => {
    const stored = await chrome.storage.local.get("history");
    const history = Array.isArray(stored.history) ? stored.history : [];
    history.unshift(entry);
    await chrome.storage.local.set({ history: history.slice(0, HISTORY_LIMIT) });
  }).catch((err) => console.error("[tv-mascot] history write failed:", err));
  return historyQueue;
}

/* ------------------------------------------------------------------ scans */

const busy = new Map();       // tabId -> AbortController of the scan in flight
const lastFinished = new Map(); // tabId -> timestamp

/* Guards + screenshot, shared by the API scan (JPEG, quality 80) and manual mode (lossless PNG). */
async function captureTab(tab, format) {
  const fresh = await chrome.tabs.get(tab.id);
  /* captureVisibleTab needs the broad <all_urls> permission, so refuse everything that is not TradingView here. */
  let host = "";
  try {
    host = new URL(fresh.url || "").hostname;
  } catch (err) {
    host = "";
  }
  if (!/(^|\.)tradingview\.com$/i.test(host)) {
    throw new ScanError("wrong_site", "Screenshots are only taken on tradingview.com tabs.");
  }
  if (!fresh.active) {
    throw new ScanError("hidden", "This tab is not the visible tab, so Chrome cannot screenshot it.");
  }
  const options = format === "png" ? { format: "png" } : { format: "jpeg", quality: 80 };
  try {
    return await chrome.tabs.captureVisibleTab(tab.windowId != null ? tab.windowId : null, options);
  } catch (err) {
    throw new ScanError("capture", "Chrome blocked the screenshot: " + cleanText(err && err.message, 140));
  }
}

async function runScan(tab, send, controller, cfg) {
  if (cfg.bridgeOn) {
    const stored = await chrome.storage.local.get("bridgeToken");
    const token = String(stored.bridgeToken || "").trim();
    if (!token) throw new ScanError("auth", "Paste the bridge token into the extension popup (Python bridge section) first.");
    bridgeBase(cfg.bridgeUrl); // refuse a non-local address before anything is captured
    const png = await runCapture(tab, send);
    return askBridge(cfg.bridgeUrl, token, png, controller.signal);
  }

  const stored = await chrome.storage.local.get("apiKey");
  const apiKey = String(stored.apiKey || "").trim();
  if (!apiKey) throw new ScanError("no_key", "No API key saved. Add one in the extension popup, or use Manual mode or the Python bridge there.");

  const dataUrl = await captureTab(tab, "jpeg");
  send({ type: "captured" });

  const base64 = await prepareImage(dataUrl);
  const result = await askClaude(apiKey, base64, controller.signal);
  return result;
}

/* Manual mode: a lossless PNG for the clipboard, no key and no API call. */
async function runCapture(tab, send) {
  const dataUrl = await captureTab(tab, "png");
  send({ type: "captured" });
  const comma = dataUrl.indexOf(",");
  const original = comma >= 0 ? dataUrl.slice(comma + 1) : dataUrl;
  try {
    const bitmap = await createImageBitmap(await (await fetch(dataUrl)).blob());
    const longest = Math.max(bitmap.width, bitmap.height);
    if (longest <= MAX_IMAGE_EDGE) {
      bitmap.close();
      return original;
    }
    const scale = MAX_IMAGE_EDGE / longest;
    const canvas = new OffscreenCanvas(Math.round(bitmap.width * scale), Math.round(bitmap.height * scale));
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    return bufferToBase64(await (await canvas.convertToBlob({ type: "image/png" })).arrayBuffer());
  } catch (err) {
    return original;
  }
}

chrome.runtime.onConnect.addListener((port) => {
  if (port.name !== "tvm-scan") return;
  const tab = port.sender && port.sender.tab;
  let connected = true;

  const send = (message) => {
    if (!connected) return;
    try {
      port.postMessage(message);
    } catch (err) {
      connected = false;
    }
  };

  const controller = new AbortController();
  let owns = false;

  port.onDisconnect.addListener(() => {
    connected = false;
    if (owns) controller.abort();
  });

  port.onMessage.addListener(async (message) => {
    if (!message || (message.type !== "scan" && message.type !== "capture")) return;
    const manual = message.type === "capture";
    if (!tab || tab.id == null) {
      send({ type: "error", code: "no_tab", error: "This scan did not come from a browser tab." });
      return;
    }
    if (busy.has(tab.id)) {
      send({ type: "error", code: "busy", error: "A scan is already running on this tab." });
      return;
    }
    const wait = MIN_GAP_MS - (Date.now() - (lastFinished.get(tab.id) || 0));
    if (wait > 0 && !manual) {
      send({ type: "error", code: "throttled", error: "Please wait " + Math.ceil(wait / 1000) + " s between scans." });
      return;
    }

    busy.set(tab.id, controller);
    owns = true;
    let timer = null;
    try {
      const cfg = await chrome.storage.sync.get({ bridgeOn: false, bridgeUrl: DEFAULT_BRIDGE });
      timer = setTimeout(() => controller.abort(), cfg.bridgeOn && !manual ? BRIDGE_TIMEOUT_MS : REQUEST_TIMEOUT_MS);
      if (manual) {
        const png = await runCapture(tab, send);
        send({ type: "png", png });
      } else {
        const result = await runScan(tab, send, controller, cfg);
        const ts = Date.now();
        await pushHistory({ ts, state: result.state, ticker: result.ticker, timeframe: result.timeframe, pattern: result.pattern, confidence: result.confidence, reason: result.reason });
        send({ type: "result", result, ts });
      }
    } catch (err) {
      const code = err instanceof ScanError ? err.code : "unexpected";
      const text = err instanceof ScanError ? err.message : "Unexpected error: " + cleanText(err && err.message, 160);
      if (!(err instanceof ScanError)) console.error("[tv-mascot]", err);
      if (code !== "no_key" && !manual) {
        await pushHistory({ ts: Date.now(), state: "error", ticker: "", timeframe: "", pattern: "Scan failed", confidence: "", reason: text });
      }
      send({ type: "error", code, error: text });
    } finally {
      if (timer) clearTimeout(timer);
      busy.delete(tab.id);
      lastFinished.set(tab.id, Date.now());
      owns = false;
    }
  });
});

/* ------------------------------------------------------------------ manual mode: the prompt and Claude's pasted reply */

const MANUAL_INTRO = [
  "I will send you screenshots of my TradingView chart, one at a time. For every screenshot, follow the rules below",
  "and reply with ONLY the JSON object they describe: no greeting, no explanation, no markdown fences.",
  "",
  SYSTEM_PROMPT,
  "",
  "Reply \"Ready\" to this message. After that, answer each screenshot I send with only the JSON object."
].join("\n");

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message) return false;
  if (message.type === "get-manual-prompt") {
    sendResponse({ ok: true, text: MANUAL_INTRO });
    return false;
  }
  if (message.type === "parse-reply") {
    (async () => {
      try {
        const result = normalizeResult(extractJson(String(message.text || "")));
        const ts = Date.now();
        await pushHistory({ ts, state: result.state, ticker: result.ticker, timeframe: result.timeframe, pattern: result.pattern, confidence: result.confidence, reason: result.reason, source: "manual" });
        sendResponse({ ok: true, result, ts });
      } catch (err) {
        sendResponse({ ok: false, error: err instanceof ScanError ? err.message : "Could not read that reply: " + cleanText(err && err.message, 120) });
      }
    })();
    return true; // answer asynchronously
  }
  return false;
});

/* ------------------------------------------------------------------ keyboard shortcut */

chrome.commands.onCommand.addListener(async (command) => {
  if (command !== "scan-chart") return;
  try {
    const tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
    const tab = tabs[0];
    if (!tab || tab.id == null) return;
    await chrome.tabs.sendMessage(tab.id, { type: "scan-now", source: "shortcut" });
  } catch (err) {
    // The active tab is not a TradingView tab (no content script there): nothing to do.
  }
});

/* ------------------------------------------------------------------ first run + toolbar icon */

chrome.runtime.onInstalled.addListener(async () => {
  const current = await chrome.storage.sync.get({ autoScanSec: null, lastAutoSec: null });
  const defaults = {};
  if (current.autoScanSec === null) defaults.autoScanSec = 0;
  if (current.lastAutoSec === null) defaults.lastAutoSec = 30;
  if (Object.keys(defaults).length) await chrome.storage.sync.set(defaults);
});

/* The toolbar icon is drawn here from a 16x16 pixel grid, so the extension ships no image files. */
const ICON_RECTS = [
  [5, 3, 6, 1, "#ff8a1f"], [3, 4, 10, 1, "#ff8a1f"], [2, 5, 12, 6, "#ff8a1f"], [3, 11, 10, 1, "#ff8a1f"],
  [0, 6, 2, 2, "#ff8a1f"], [14, 6, 2, 2, "#ff8a1f"],
  [3, 10, 10, 1, "#d96a0b"], [4, 11, 8, 1, "#d96a0b"],
  [5, 6, 2, 2, "#2b1708"], [9, 6, 2, 2, "#2b1708"],
  [4, 12, 2, 3, "#d96a0b"], [7, 12, 2, 2, "#d96a0b"], [10, 12, 2, 3, "#d96a0b"]
];

function drawIcon(size) {
  const canvas = new OffscreenCanvas(size, size);
  const ctx = canvas.getContext("2d");
  const unit = size / 16;
  ctx.imageSmoothingEnabled = false;
  for (const [x, y, w, h, color] of ICON_RECTS) {
    ctx.fillStyle = color;
    ctx.fillRect(Math.round(x * unit), Math.round(y * unit), Math.round(w * unit), Math.round(h * unit));
  }
  return ctx.getImageData(0, 0, size, size);
}

try {
  chrome.action.setIcon({ imageData: { 16: drawIcon(16), 32: drawIcon(32), 48: drawIcon(48), 128: drawIcon(128) } });
} catch (err) {
  console.warn("[tv-mascot] could not draw the toolbar icon:", err);
}
