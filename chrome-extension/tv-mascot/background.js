"use strict";
importScripts("signal.js");

/*
 * Service worker. The extension takes no screenshots and calls no API. You take a screenshot yourself, ask Claude about it
 * (the popup copies the instructions to give Claude), and paste Claude's JSON reply into the popup. This worker reads that reply,
 * checks it against the schema, keeps the last five readings, and the page moves the mascot.
 */

const HISTORY_LIMIT = 5;
const MAX_REASON_WORDS = 18;

/* ------------------------------------------------------------------ prompt (given to Claude by the popup's "Copy instructions") */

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

/* ------------------------------------------------------------------ the popup's requests */

const MANUAL_INTRO = [
  "I will send you screenshots of my TradingView chart, one at a time. For every screenshot, follow the rules below",
  "and reply with ONLY the JSON object they describe: no greeting, no explanation, no markdown fences.",
  "",
  SYSTEM_PROMPT,
  "",
  "Reply \"Ready\" to this message. After that, answer each screenshot I send with only the JSON object."
].join("\n");

/* Built-in indicator: free delayed 5-minute bars from Yahoo Finance, read here in the background, cached for 30 s per symbol. */
const sigCache = new Map();
async function getSignal(ticker) {
  const sym = self.TVM_SIGNAL.yahooSymbol(ticker);
  if (!sym) return { ok: false, error: "No price source for " + (ticker || "this symbol") + " (works for NQ, MNQ, ES, MES, YM, RTY)." };
  const hit = sigCache.get(sym);
  if (hit && Date.now() - hit.at < 30000) return hit.out;
  const res = await fetch("https://query1.finance.yahoo.com/v8/finance/chart/" + encodeURIComponent(sym) + "?interval=5m&range=1mo", { cache: "no-store" });
  if (!res.ok) return { ok: false, error: "Price source answered " + res.status + "." };
  const bars = self.TVM_SIGNAL.parseYahoo(await res.json());
  const out = { ok: true, symbol: sym, signal: self.TVM_SIGNAL.computeSignal(bars, Date.now()) };
  sigCache.set(sym, { at: Date.now(), out });
  return out;
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message) return false;
  if (message.type === "get-manual-prompt") {
    sendResponse({ ok: true, text: MANUAL_INTRO });
    return false;
  }
  if (message.type === "get-signal") {
    getSignal(String(message.ticker || "")).then(sendResponse, () => sendResponse({ ok: false, error: "Could not read prices." }));
    return true;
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

/* Earlier versions kept an API key and a bridge token. Nothing uses them any more, so remove them when this version installs. */
chrome.runtime.onInstalled.addListener(async () => {
  try {
    await chrome.storage.local.remove(["apiKey", "bridgeToken"]);
    await chrome.storage.sync.remove(["manualMode", "autoScanSec", "lastAutoSec", "bridgeOn", "bridgeUrl"]);
  } catch (err) {
    console.warn("[tv-mascot] could not clean up old settings:", err);
  }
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
