(() => {
  "use strict";

  if (window.__tvmMascotLoaded) return;
  window.__tvmMascotLoaded = true;

  /* ---------------------------------------------------------------- constants */

  const PX = 3;                       // CSS pixels per sprite pixel
  const SPRITE = 32 * PX;             // 96 px sprite box
  const TIP_Y = 14.5 * PX;            // height of the pointing fingertip inside the sprite
  const TIP_GAP = 10;                 // space between the fingertip and the target
  const EDGE = 8;                     // keep bubbles this far from the viewport edge
  const STALE_MS = 90 * 1000;         // an alert older than this no longer matches the chart
  const SCAN_TIMEOUT_MS = 150 * 1000;   // the background always answers sooner (45 s API, 130 s Python bridge)
  const NOTE_MS = 9000;               // how long a "watching" / "no setup" bubble stays up
  const DEFAULT_AUTO_SEC = 30;

  const STATUS = {
    watching: "Watching",
    scanning: "Scanning...",
    alert: "Alert",
    invalid: "No setup",
    error: "Error",
    copied: "Copied"
  };

  /* ---------------------------------------------------------------- tiny DOM helpers */

  const SVG_NS = "http://www.w3.org/2000/svg";

  function el(tag, props, kids) {
    const node = document.createElement(tag);
    if (props) {
      for (const key of Object.keys(props)) {
        if (key === "class") node.className = props[key];
        else if (key === "text") node.textContent = props[key];
        else node.setAttribute(key, props[key]);
      }
    }
    (kids || []).forEach((kid) => node.appendChild(kid));
    return node;
  }

  function svg(tag, attrs, kids) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const key of Object.keys(attrs || {})) node.setAttribute(key, attrs[key]);
    (kids || []).forEach((kid) => node.appendChild(kid));
    return node;
  }

  const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const nextFrame = () => new Promise((resolve) => requestAnimationFrame(() => resolve()));

  function extensionAlive() {
    try {
      return !!(chrome.runtime && chrome.runtime.id);
    } catch (err) {
      return false;
    }
  }

  /* ---------------------------------------------------------------- the sprite (32 x 32 pixel grid, built as SVG rects) */

  /*
   * The mascot is a chunky space-invader blob: a stepped dome, two square eyes, side nubs for arms and four stubby legs.
   * Colours come from CSS (peach when idle, orange while scanning, amber on an alert, grey when there is no setup).
   */
  function px(x, y, w, h, cls) {
    return svg("rect", { x: x, y: y, width: w, height: h, "class": cls });
  }

  function group(cls, kids) {
    return svg("g", { "class": cls }, kids);
  }

  function buildSprite() {
    const root = svg("svg", {
      "class": "tvm-sprite is-watching",
      viewBox: "0 0 32 32",
      width: String(SPRITE),
      height: String(SPRITE),
      "shape-rendering": "crispEdges",
      "aria-hidden": "true"
    });

    // soft shadow bar under the feet
    root.appendChild(px(8, 30, 16, 1, "tvm-shadow"));

    // legs: two frames that swap to make it skitter
    root.appendChild(group("tvm-legsA", [px(8, 24, 2, 4, "tvm-shade"), px(11, 24, 2, 3, "tvm-shade"), px(19, 24, 2, 3, "tvm-shade"), px(22, 24, 2, 4, "tvm-shade")]));
    root.appendChild(group("tvm-legsB", [px(8, 24, 2, 3, "tvm-shade"), px(11, 24, 2, 4, "tvm-shade"), px(19, 24, 2, 4, "tvm-shade"), px(22, 24, 2, 3, "tvm-shade")]));

    // arms (drawn before the body so they tuck behind it)
    root.appendChild(group("tvm-nubs", [px(2, 13, 3, 3, "tvm-fill"), px(27, 13, 3, 3, "tvm-fill")]));
    root.appendChild(group("tvm-armL", [px(2, 13, 3, 3, "tvm-fill")]));
    root.appendChild(group("tvm-armR-point", [px(27, 13, 5, 3, "tvm-fill"), px(27, 15, 5, 1, "tvm-shade"), px(30, 13, 2, 1, "tvm-hi")]));
    root.appendChild(group("tvm-shrug", [
      px(1, 8, 3, 8, "tvm-fill"), px(1, 8, 3, 1, "tvm-hi"), px(3, 15, 3, 2, "tvm-fill"),
      px(28, 8, 3, 8, "tvm-fill"), px(28, 8, 3, 1, "tvm-hi"), px(26, 15, 3, 2, "tvm-fill")
    ]));

    // body: stepped dome, full middle, rounded underside, shaded belly, highlight on the top-left
    root.appendChild(group("tvm-body", [
      px(11, 8, 10, 1, "tvm-fill"), px(9, 9, 14, 1, "tvm-fill"), px(7, 10, 18, 1, "tvm-fill"),
      px(5, 11, 22, 11, "tvm-fill"), px(6, 22, 20, 1, "tvm-fill"), px(7, 23, 18, 1, "tvm-fill"),
      px(6, 21, 20, 1, "tvm-shade"), px(6, 22, 20, 1, "tvm-shade"), px(7, 23, 18, 1, "tvm-shade"),
      px(11, 8, 4, 1, "tvm-hi"), px(9, 9, 3, 1, "tvm-hi"), px(7, 10, 2, 1, "tvm-hi")
    ]));

    // eyes: open squares, wide squares (alert), flat lines (blink / no setup)
    root.appendChild(group("tvm-eyes", [
      group("tvm-eyes-open", [px(10, 13, 3, 3, "tvm-eye"), px(19, 13, 3, 3, "tvm-eye")]),
      group("tvm-eyes-wide", [px(10, 12, 3, 4, "tvm-eye"), px(19, 12, 3, 4, "tvm-eye")]),
      group("tvm-eyes-closed", [px(10, 15, 3, 1, "tvm-eye"), px(19, 15, 3, 1, "tvm-eye")])
    ]));

    // glyphs over the head: "!" for an alert, "?" for no setup
    root.appendChild(group("tvm-bang", [px(15, 0, 2, 5, "tvm-glyph"), px(15, 6, 2, 2, "tvm-glyph")]));
    root.appendChild(group("tvm-ques", [
      px(14, 0, 4, 1, "tvm-glyph"), px(13, 1, 2, 1, "tvm-glyph"), px(17, 1, 2, 2, "tvm-glyph"),
      px(16, 3, 2, 1, "tvm-glyph"), px(15, 4, 2, 2, "tvm-glyph"), px(15, 7, 2, 1, "tvm-glyph")
    ]));

    return root;
  }

  /* ---------------------------------------------------------------- build the overlay */

  const sprite = buildSprite();
  const bubbleTitle = el("span", { class: "tvm-b-title" });
  const bubbleChip = el("span", { class: "tvm-chip" });
  const bubbleReason = el("div", { class: "tvm-b-reason" });
  const bubbleMeta = el("div", { class: "tvm-b-meta" });
  const bubble = el("div", { class: "tvm-bubble", role: "status" }, [
    el("div", { class: "tvm-b-head" }, [bubbleTitle, bubbleChip]),
    bubbleReason,
    bubbleMeta
  ]);

  const actor = el("div", { id: "tvm-actor", "data-mode": "dock", "data-side": "left", "data-kind": "watching" }, [
    el("div", { class: "tvm-ring" }),
    el("div", { class: "tvm-dot" }),
    el("div", { class: "tvm-flip" }, [el("div", { class: "tvm-bob" }, [sprite])]),
    bubble
  ]);

  const statusDot = el("span", { class: "tvm-status-dot" });
  const statusText = el("span", { class: "tvm-status-text", text: STATUS.watching });
  const scanBtn = el("button", { class: "tvm-btn", type: "button", "data-act": "scan", "aria-label": "Scan the chart now", text: "Scan Now" });
  const autoInput = el("input", { type: "checkbox", "aria-label": "Auto-scan" });
  const autoLabel = el("span", { class: "tvm-sw-label", text: "Auto-Scan" });
  const hideBtn = el("button", { class: "tvm-btn tvm-mini", type: "button", "data-act": "hide", title: "Hide the mascot", "aria-label": "Hide the mascot", text: "Hide" });

  const autoSwitch = el("label", { class: "tvm-switch", title: "Scan the chart automatically" }, [autoInput, el("span", { class: "tvm-slider" }), autoLabel]);

  const pill = el("div", { id: "tvm-pill", role: "toolbar", "aria-label": "Chart mascot controls", "data-st": "watching" }, [
    el("span", { class: "tvm-grip", title: "Drag to move" }),
    el("span", { class: "tvm-status" }, [statusDot, statusText]),
    scanBtn,
    autoSwitch,
    hideBtn
  ]);

  const root = el("div", { id: "tvm-root" }, [actor, pill]);
  document.documentElement.appendChild(root);

  /* ---------------------------------------------------------------- state */

  const settings = { autoScanSec: 0, lastAutoSec: DEFAULT_AUTO_SEC, pillPos: null, manualMode: false };
  const view = { kind: "watching", mode: "dock", side: "left", x: 0, y: 0 };
  let scanning = false;
  let mascotHidden = false;
  let staleTimer = 0;
  let noteTimer = 0;
  let autoTimer = 0;
  let autoPausedUntil = 0;
  let lastBubble = null;

  /* ---------------------------------------------------------------- where is the chart? */

  function isChartPage() {
    if (/^\/chart(\/|$)/.test(location.pathname)) return true;
    return !!document.querySelector(".chart-container, .chart-markup-table");
  }

  function chartRect() {
    const node = document.querySelector(".layout__area--center") || document.querySelector(".chart-container") || document.querySelector(".chart-markup-table");
    if (node) {
      const r = node.getBoundingClientRect();
      if (r.width > 300 && r.height > 200) return { left: r.left, top: r.top, right: r.right, bottom: r.bottom };
    }
    return { left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight };
  }

  const keepOnScreen = (x, y) => ({
    x: clamp(x, SPRITE / 2 + EDGE, window.innerWidth - SPRITE / 2 - EDGE),
    y: clamp(y, SPRITE / 2 + EDGE, window.innerHeight - SPRITE / 2 - EDGE)
  });

  /* watching: top-right of the chart, next to the right edge; invalidated: the bottom-right corner of the chart */
  function dockPoint(kind) {
    const r = chartRect();
    return kind === "invalid"
      ? keepOnScreen(r.right - 120, r.bottom - 100)
      : keepOnScreen(r.right - 120, r.top + 110);
  }

  /* ---------------------------------------------------------------- layout */

  function layoutBubble() {
    const bw = bubble.offsetWidth;
    const bh = bubble.offsetHeight;
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    let spriteLeft;
    let spriteTop;
    if (view.mode === "point") {
      spriteTop = view.y - TIP_Y;
      spriteLeft = view.side === "left" ? view.x - TIP_GAP - SPRITE : view.x + TIP_GAP;
    } else {
      spriteTop = view.y - SPRITE / 2;
      spriteLeft = view.x - SPRITE / 2;
    }
    const centerX = spriteLeft + SPRITE / 2;
    const bx = clamp(centerX - bw / 2, EDGE, Math.max(EDGE, vw - EDGE - bw));
    let by = spriteTop - bh - 12;
    let below = false;
    if (by < EDGE) {
      by = spriteTop + SPRITE + 12;
      below = true;
    }
    if (by + bh > vh - EDGE) by = Math.max(EDGE, vh - EDGE - bh);

    bubble.style.left = Math.round(bx - view.x) + "px";
    bubble.style.top = Math.round(by - view.y) + "px";
    bubble.style.setProperty("--tail-x", Math.round(clamp(centerX - bx, 14, Math.max(14, bw - 14))) + "px");
    bubble.classList.toggle("is-below", below);
  }

  function applyView() {
    if (view.kind === "watching" || view.kind === "invalid") {
      const p = dockPoint(view.kind);
      view.x = p.x;
      view.y = p.y;
    }
    actor.style.left = Math.round(view.x) + "px";
    actor.style.top = Math.round(view.y) + "px";
    actor.dataset.mode = view.mode;
    actor.dataset.side = view.side;
    actor.dataset.kind = view.kind;
    layoutBubble();
  }

  function setSpritePose(kind) {
    sprite.setAttribute("class", "tvm-sprite is-" + kind);
  }

  function setStatus(key, detail) {
    pill.dataset.st = key;
    statusText.textContent = STATUS[key] || key;
    pill.title = detail || "";
  }

  /* ---------------------------------------------------------------- bubble */

  function showBubble(opts) {
    clearTimeout(noteTimer);
    lastBubble = opts;
    bubble.classList.toggle("is-error", !!opts.error);
    bubbleTitle.textContent = opts.title;
    bubbleChip.textContent = opts.chip || "";
    bubbleChip.className = "tvm-chip" + (opts.chip ? " is-" + opts.chipClass : "");
    bubbleChip.style.display = opts.chip ? "" : "none";
    bubbleReason.textContent = opts.reason;
    bubbleMeta.textContent = opts.meta || "";
    bubbleMeta.style.display = opts.meta ? "" : "none";
    layoutBubble();
    bubble.classList.add("is-on");
    if (opts.fadeMs) noteTimer = setTimeout(hideBubble, opts.fadeMs);
  }

  function hideBubble() {
    clearTimeout(noteTimer);
    bubble.classList.remove("is-on");
  }

  const clockTime = (ts) => new Date(ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });

  /* ---------------------------------------------------------------- states */

  function goWatching(reasonNote) {
    clearTimeout(staleTimer);
    view.kind = "watching";
    view.mode = "dock";
    view.side = "left";
    setSpritePose("watching");
    setStatus("watching", reasonNote ? reasonNote.reason : "");
    applyView();
  }

  function goScanning() {
    clearTimeout(staleTimer);
    hideBubble();
    // keep the current spot (even if it is the last alert's target) and just switch the pose
    view.kind = "scanning";
    setSpritePose("scanning");
    setStatus("scanning");
    actor.dataset.kind = "scanning";
  }

  function goAlert(result, ts) {
    const x = (result.x_pct / 100) * window.innerWidth;
    const y = (result.y_pct / 100) * window.innerHeight;
    const side = x > window.innerWidth / 2 ? "left" : "right";
    // if the preferred side has no room for the sprite, use the other one
    const room = side === "left" ? x - TIP_GAP - SPRITE : window.innerWidth - x - TIP_GAP - SPRITE;
    view.side = room < 0 ? (side === "left" ? "right" : "left") : side;
    view.kind = "alert";
    view.mode = "point";
    view.x = x;
    view.y = y;
    setSpritePose("alert");
    setStatus("alert", result.pattern + " - " + result.reason);
    applyView();
    showBubble({
      title: result.pattern,
      chip: result.confidence,
      chipClass: result.confidence,
      reason: result.reason,
      meta: [result.ticker, result.timeframe, clockTime(ts)].filter((s) => s && s !== "unknown").join(" · ")
    });
    clearTimeout(staleTimer);
    staleTimer = setTimeout(() => {
      goWatching({ reason: "Last alert expired - scan again." });
      setStatus("watching", "Last alert expired - scan again.");
      hideBubble();
    }, STALE_MS);
  }

  function goInvalid(result, ts) {
    clearTimeout(staleTimer);
    view.kind = "invalid";
    view.mode = "dock";
    view.side = "left";
    setSpritePose("invalid");
    setStatus("invalid", result.pattern + " - " + result.reason);
    applyView();
    showBubble({
      title: result.pattern || "No setup",
      chip: result.confidence,
      chipClass: result.confidence,
      reason: result.reason,
      meta: [result.ticker, result.timeframe, clockTime(ts)].filter((s) => s && s !== "unknown").join(" · "),
      fadeMs: NOTE_MS
    });
  }

  function goWatchingWithNote(result, ts) {
    goWatching(result);
    showBubble({
      title: result.pattern || "Watching",
      chip: result.confidence,
      chipClass: result.confidence,
      reason: result.reason,
      meta: [result.ticker, result.timeframe, clockTime(ts)].filter((s) => s && s !== "unknown").join(" · "),
      fadeMs: NOTE_MS
    });
  }

  function goError(message) {
    clearTimeout(staleTimer);
    view.kind = "invalid";
    view.mode = "dock";
    view.side = "left";
    setSpritePose("invalid");
    setStatus("error", message);
    applyView();
    showBubble({ title: "Scan failed", reason: message, error: true, fadeMs: 14000 });
  }

  function applyResult(result, ts) {
    if (result.state === "alert") goAlert(result, ts);
    else if (result.state === "invalidated") goInvalid(result, ts);
    else goWatchingWithNote(result, ts);
  }

  /* ---------------------------------------------------------------- manual mode (no API key) */

  /* Put the screenshot on the clipboard as a PNG; if Chrome refuses (for example after the keyboard shortcut,
     which is not a click on the page), save it to Downloads instead. */
  async function copyPng(base64) {
    const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
    const blob = new Blob([bytes], { type: "image/png" });
    try {
      await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
      return "clipboard";
    } catch (err) {
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "tradingview-chart-" + Date.now() + ".png";
      link.style.display = "none";
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
      return "download";
    }
  }

  function goCopied(how) {
    clearTimeout(staleTimer);
    view.kind = "watching";
    view.mode = "dock";
    view.side = "left";
    setSpritePose("watching");
    const copied = how === "clipboard";
    setStatus("copied", copied ? "Chart copied to the clipboard." : "Chart saved to Downloads.");
    applyView();
    showBubble({
      title: copied ? "Chart copied" : "Chart saved",
      reason: copied
        ? "Paste it into your Claude chat with Ctrl+V (Cmd+V on a Mac), then paste Claude's JSON reply into this extension's popup."
        : "Chrome would not allow clipboard access, so the chart was saved to your Downloads folder. Drag that file into your Claude chat.",
      fadeMs: 16000
    });
  }

  function renderMode() {
    scanBtn.textContent = settings.manualMode ? "Copy Chart" : "Scan Now";
    const label = settings.manualMode ? "Copy a screenshot of the chart for Claude" : "Scan the chart now";
    scanBtn.setAttribute("aria-label", label);
    scanBtn.title = label;
    autoSwitch.style.display = settings.manualMode ? "none" : "";
  }

  /* ---------------------------------------------------------------- scanning */

  function requestScan(source, onCaptured, kind) {
    return new Promise((resolve, reject) => {
      let port;
      try {
        port = chrome.runtime.connect({ name: "tvm-scan" });
      } catch (err) {
        reject(Object.assign(new Error("The extension was reloaded. Refresh this tab."), { code: "reloaded" }));
        return;
      }
      const timer = setTimeout(() => {
        try { port.disconnect(); } catch (err) { /* already closed */ }
        reject(Object.assign(new Error(kind === "capture" ? "Timed out taking the screenshot." : "Timed out waiting for Claude."), { code: "timeout" }));
      }, SCAN_TIMEOUT_MS);

      port.onMessage.addListener((message) => {
        if (message.type === "captured") {
          onCaptured();
        } else if (message.type === "result" || message.type === "png") {
          clearTimeout(timer);
          resolve(message);
          try { port.disconnect(); } catch (err) { /* already closed */ }
        } else if (message.type === "error") {
          clearTimeout(timer);
          reject(Object.assign(new Error(message.error), { code: message.code }));
          try { port.disconnect(); } catch (err) { /* already closed */ }
        }
      });
      port.onDisconnect.addListener(() => {
        clearTimeout(timer);
        reject(Object.assign(new Error("Lost the connection to the extension. Refresh this tab."), { code: "disconnected" }));
      });
      port.postMessage({ type: kind === "capture" ? "capture" : "scan", source: source });
    });
  }

  async function runScan(source) {
    if (scanning) return { ok: false, error: "A scan is already running." };
    if (!extensionAlive()) {
      showOrphanNotice();
      return { ok: false, error: "The extension was reloaded. Refresh this tab." };
    }
    if (!isChartPage()) return { ok: false, error: "Open a TradingView chart (tradingview.com/chart) first." };
    if (document.hidden) return { ok: false, error: "This tab is in the background; Chrome can only screenshot the visible tab." };

    scanning = true;
    scanBtn.disabled = true;
    const watchdog = setTimeout(() => root.classList.remove("tvm-capturing"), 8000); // never leave the overlay hidden
    // hide the mascot and the pill so they are not in the screenshot, and let the browser paint that
    root.classList.add("tvm-capturing");
    await nextFrame();
    await nextFrame();
    await sleep(120);

    try {
      const manual = settings.manualMode;
      const message = await requestScan(source, () => {
        root.classList.remove("tvm-capturing");
        goScanning();
      }, manual ? "capture" : "scan");
      root.classList.remove("tvm-capturing");
      if (manual) {
        goCopied(await copyPng(message.png));
        return { ok: true, state: "copied" };
      }
      applyResult(message.result, message.ts);
      return { ok: true, state: message.result.state };
    } catch (err) {
      root.classList.remove("tvm-capturing");
      goError(err.message);
      if (err.code === "no_key" || err.code === "auth") {
        // scanning again every few seconds would only repeat the same failure
        setAutoScan(0);
      } else if (err.code === "rate_limit") {
        autoPausedUntil = Date.now() + 60000;
      }
      return { ok: false, error: err.message, code: err.code };
    } finally {
      clearTimeout(watchdog);
      root.classList.remove("tvm-capturing");
      scanning = false;
      scanBtn.disabled = false;
    }
  }

  /* ---------------------------------------------------------------- auto-scan */

  function scheduleAuto() {
    clearTimeout(autoTimer);
    if (!settings.autoScanSec || settings.manualMode || !extensionAlive()) return;
    const delay = Math.max(settings.autoScanSec * 1000, autoPausedUntil - Date.now());
    autoTimer = setTimeout(async () => {
      if (!document.hidden && !scanning && isChartPage() && !root.classList.contains("tvm-off")) {
        await runScan("auto");
      }
      scheduleAuto();
    }, delay);
  }

  function setAutoScan(seconds) {
    const previous = settings.autoScanSec;
    const patch = { autoScanSec: seconds };
    if (seconds === 0 && previous > 0) patch.lastAutoSec = previous;
    settings.autoScanSec = seconds;
    if (seconds > 0) settings.lastAutoSec = seconds;
    renderAuto();
    scheduleAuto();
    try {
      chrome.storage.sync.set(patch);
    } catch (err) { /* extension reloaded: the toggle still works for this page view */ }
  }

  function renderAuto() {
    autoInput.checked = settings.autoScanSec > 0;
    autoLabel.textContent = settings.autoScanSec > 0 ? "Auto " + settings.autoScanSec + "s" : "Auto-Scan";
  }

  autoInput.addEventListener("change", () => {
    setAutoScan(autoInput.checked ? settings.lastAutoSec || DEFAULT_AUTO_SEC : 0);
  });

  scanBtn.addEventListener("click", () => {
    runScan("manual");
  });

  hideBtn.addEventListener("click", () => {
    mascotHidden = !mascotHidden;
    root.classList.toggle("tvm-mascot-hidden", mascotHidden);
    hideBtn.textContent = mascotHidden ? "Show" : "Hide";
    hideBtn.title = mascotHidden ? "Show the mascot" : "Hide the mascot";
    hideBtn.setAttribute("aria-label", hideBtn.title);
  });

  /* ---------------------------------------------------------------- draggable pill */

  function placePill(left, top) {
    const w = pill.offsetWidth;
    const h = pill.offsetHeight;
    pill.style.left = Math.round(clamp(left, 4, Math.max(4, window.innerWidth - w - 4))) + "px";
    pill.style.top = Math.round(clamp(top, 4, Math.max(4, window.innerHeight - h - 4))) + "px";
    pill.style.bottom = "auto";
  }

  function placePillFromSaved() {
    const pos = settings.pillPos;
    if (!pos || typeof pos.fx !== "number" || typeof pos.fy !== "number") return;
    placePill(pos.fx * (window.innerWidth - pill.offsetWidth), pos.fy * (window.innerHeight - pill.offsetHeight));
  }

  let drag = null;

  pill.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || event.target.closest("button, label, input")) return;
    const rect = pill.getBoundingClientRect();
    drag = { dx: event.clientX - rect.left, dy: event.clientY - rect.top };
    pill.setPointerCapture(event.pointerId);
    pill.classList.add("is-dragging");
    event.preventDefault();
  });

  pill.addEventListener("pointermove", (event) => {
    if (drag) placePill(event.clientX - drag.dx, event.clientY - drag.dy);
  });

  function endDrag() {
    if (!drag) return;
    drag = null;
    pill.classList.remove("is-dragging");
    const rect = pill.getBoundingClientRect();
    const fx = clamp(rect.left / Math.max(1, window.innerWidth - rect.width), 0, 1);
    const fy = clamp(rect.top / Math.max(1, window.innerHeight - rect.height), 0, 1);
    settings.pillPos = { fx: fx, fy: fy };
    try {
      chrome.storage.sync.set({ pillPos: settings.pillPos });
    } catch (err) { /* extension reloaded */ }
  }
  pill.addEventListener("pointerup", endDrag);
  pill.addEventListener("pointercancel", endDrag);

  /* ---------------------------------------------------------------- settings, messages, lifecycle */

  function loadSettings() {
    try {
      chrome.storage.sync.get({ autoScanSec: 0, lastAutoSec: DEFAULT_AUTO_SEC, pillPos: null, manualMode: false }, (stored) => {
        if (chrome.runtime.lastError) return;
        settings.autoScanSec = Number(stored.autoScanSec) || 0;
        settings.lastAutoSec = Number(stored.lastAutoSec) || DEFAULT_AUTO_SEC;
        settings.pillPos = stored.pillPos;
        settings.manualMode = !!stored.manualMode;
        renderMode();
        renderAuto();
        placePillFromSaved();
        scheduleAuto();
      });
    } catch (err) { /* extension reloaded */ }
  }

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== "sync") return;
    if (changes.autoScanSec) {
      settings.autoScanSec = Number(changes.autoScanSec.newValue) || 0;
      if (settings.autoScanSec > 0) settings.lastAutoSec = settings.autoScanSec;
      renderAuto();
      scheduleAuto();
    }
    if (changes.lastAutoSec && Number(changes.lastAutoSec.newValue)) settings.lastAutoSec = Number(changes.lastAutoSec.newValue);
    if (changes.manualMode) {
      settings.manualMode = !!changes.manualMode.newValue;
      renderMode();
      scheduleAuto();
    }
  });

  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message && message.type === "apply-result") {
      if (!isChartPage()) {
        sendResponse({ ok: false, error: "Open a TradingView chart (tradingview.com/chart) first." });
      } else {
        applyResult(message.result, message.ts || Date.now());
        sendResponse({ ok: true });
      }
      return false;
    }
    if (message && message.type === "scan-now") {
      if (scanning) {
        sendResponse({ ok: false, error: "A scan is already running." });
      } else if (!isChartPage()) {
        sendResponse({ ok: false, error: "Open a TradingView chart (tradingview.com/chart) first." });
      } else {
        runScan(message.source || "manual");
        sendResponse({ ok: true, started: true });
      }
    }
    return false;
  });

  /* After the extension is reloaded or updated, this page's copy of the script is cut off from it. Say so, with a way out. */
  function showOrphanNotice() {
    clearTimeout(autoTimer);
    clearTimeout(staleTimer);
    clearTimeout(noteTimer);
    clearInterval(tick);
    root.classList.remove("tvm-capturing");
    root.classList.remove("tvm-off");
    actor.style.display = "none";
    pill.textContent = "";
    pill.dataset.st = "error";
    const refresh = el("button", { class: "tvm-btn", type: "button", text: "Refresh page", "aria-label": "Refresh this page" });
    refresh.addEventListener("click", () => location.reload());
    pill.appendChild(el("span", { class: "tvm-status" }, [el("span", { class: "tvm-status-dot" }), el("span", { class: "tvm-status-text", text: "Extension was updated" })]));
    pill.appendChild(refresh);
    pill.style.maxWidth = "none";
  }

  function onResize() {
    applyView();
    if (pill.style.top) placePillFromSaved();
  }
  window.addEventListener("resize", onResize);

  /* every 1.5 s: follow the chart layout, hide on non-chart pages, notice a reloaded extension */
  var tick = setInterval(() => {
    if (!extensionAlive()) {
      showOrphanNotice();
      return;
    }
    root.classList.toggle("tvm-off", !isChartPage());
    if (!scanning && (view.kind === "watching" || view.kind === "invalid")) applyView();
  }, 1500);

  /* ---------------------------------------------------------------- start */

  renderMode();
  renderAuto();
  setSpritePose("watching");
  setStatus("watching");
  root.classList.toggle("tvm-off", !isChartPage());
  // first placement without a slide-in from the corner
  actor.style.transition = "none";
  applyView();
  requestAnimationFrame(() => requestAnimationFrame(() => { actor.style.transition = ""; }));
  loadSettings();
})();
