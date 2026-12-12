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
    const NOTE_MS = 9000;               // how long a "watching" / "no setup" bubble stays up
  
  const STATUS = {
    watching: "Watching",
    alert: "Alert",
    invalid: "No setup",
    error: "Error"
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
   * Colours come from CSS (orange when watching, golden on an alert, muted tan when there is no setup).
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
  const hideBtn = el("button", { class: "tvm-btn tvm-mini", type: "button", "data-act": "hide", title: "Hide the mascot", "aria-label": "Hide the mascot", text: "Hide" });


  const sigBadge = el("button", { class: "tvm-sig", type: "button", "data-side": "none", title: "Built-in gap-up opening-range indicator", text: "Signal..." });

  const pill = el("div", { id: "tvm-pill", role: "toolbar", "aria-label": "Chart mascot controls", "data-st": "watching" }, [
    el("span", { class: "tvm-grip", title: "Drag to move" }),
    el("span", { class: "tvm-status" }, [statusDot, statusText]),
    sigBadge,
    hideBtn
  ]);

  const root = el("div", { id: "tvm-root" }, [actor, pill]);
  document.documentElement.appendChild(root);

  /* ---------------------------------------------------------------- state */

  const settings = { pillPos: null };
  const view = { kind: "watching", mode: "dock", side: "left", x: 0, y: 0, roam: null };
  let mascotHidden = false;
  let staleTimer = 0;
  let noteTimer = 0;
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
    if (view.kind === "watching" && view.roam) {
      const p = keepOnScreen(view.roam.x, view.roam.y);
      view.x = p.x;
      view.y = p.y;
    } else if (view.kind === "watching" || view.kind === "invalid") {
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

  function goAlert(result, ts) {
    view.roam = null;
    actor.classList.remove("tvm-roaming");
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
    view.roam = null;
    actor.classList.remove("tvm-roaming");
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

  /* ---------------------------------------------------------------- roaming: while watching, the mascot wanders over the chart */

  function roamStep() {
    if (view.kind !== "watching" || mascotHidden || document.hidden || !isChartPage() || drag) return;
    const r = chartRect();
    const padX = SPRITE / 2 + 24, padTop = SPRITE / 2 + 90, padBottom = SPRITE / 2 + 40;   // room for the bubble above him
    const x = r.left + padX + Math.random() * Math.max(10, r.right - r.left - 2 * padX);
    const y = r.top + padTop + Math.random() * Math.max(10, r.bottom - r.top - padTop - padBottom);
    const from = view.roam ? view.roam.x : view.x;
    actor.dataset.face = x >= from ? "right" : "left";
    actor.classList.add("tvm-roaming");
    view.roam = { x, y };
    applyView();
  }

  /* ---------------------------------------------------------------- built-in BUY / SELL / WAIT indicator */

  const SIDE_LABEL = { buy: "BUY", sell: "SELL", wait: "WAIT", skip: "SKIP", flat: "FLAT", building: "RANGE", none: "--" };
  let lastSide = null;
  let lastSignalText = "Reading prices...";
  let poseTimer = 0;

  function chartTicker() {
    const fromUrl = new URLSearchParams(location.search).get("symbol");
    const t = (document.title.split(/\s+/)[0] || "").trim();
    return /^[A-Z0-9_!.:-]{2,}$/i.test(t) ? t : fromUrl || "";
  }

  function onSignal(res) {
    if (!res || !res.ok) {
      sigBadge.dataset.side = "none";
      sigBadge.textContent = "--";
      lastSignalText = (res && res.error) || "No signal.";
      sigBadge.title = lastSignalText;
      return;
    }
    const s = res.signal;
    sigBadge.dataset.side = s.side;
    sigBadge.textContent = (SIDE_LABEL[s.side] || "--") + (s.live || s.side === "none" ? "" : " (last)");
    lastSignalText = s.text + (s.live ? "" : " Market is closed - this is the last session.");
    sigBadge.title = lastSignalText;
    if ((s.side === "buy" || s.side === "sell") && s.live && s.side !== lastSide && view.kind !== "alert" && !mascotHidden) {
      showBubble({ title: s.side === "buy" ? "BUY signal" : "SELL signal", chip: SIDE_LABEL[s.side], chipClass: s.side, reason: s.text, meta: [res.symbol, "5m", "gap-up opening-range long"].join(" · "), fadeMs: 14000 });
      setSpritePose("alert");
      clearTimeout(poseTimer);
      poseTimer = setTimeout(() => { if (view.kind === "watching") setSpritePose("watching"); }, 14000);
    }
    lastSide = s.side;
  }

  function pollSignal() {
    if (!extensionAlive() || !isChartPage() || document.hidden) return;
    try {
      chrome.runtime.sendMessage({ type: "get-signal", ticker: chartTicker() }, (res) => {
        if (chrome.runtime.lastError) return;
        onSignal(res);
      });
    } catch (err) { /* extension reloaded */ }
  }

  sigBadge.addEventListener("click", () => {
    showBubble({ title: "Gap-up opening-range indicator", chip: SIDE_LABEL[sigBadge.dataset.side] || "--", chipClass: sigBadge.dataset.side, reason: lastSignalText, meta: "Long only: gap up > 0.15%, then BUY on a 5m close above the 9:30-10:15 high (10:20-14:00). A rule, not advice.", fadeMs: 12000 });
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
      chrome.storage.sync.get({ pillPos: null }, (stored) => {
        if (chrome.runtime.lastError) return;
        settings.pillPos = stored.pillPos;
        placePillFromSaved();
      });
    } catch (err) { /* extension reloaded */ }
  }

  /* The popup parses a reading Claude gave you and hands it to the page here. */
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message && message.type === "apply-result") {
      if (!isChartPage()) {
        sendResponse({ ok: false, error: "Open a TradingView chart (tradingview.com/chart) first." });
      } else {
        applyResult(message.result, message.ts || Date.now());
        sendResponse({ ok: true });
      }
    }
    return false;
  });

  /* After the extension is reloaded or updated, this page's copy of the script is cut off from it. Say so, with a way out. */
  function showOrphanNotice() {
    clearTimeout(staleTimer);
    clearTimeout(noteTimer);
    clearInterval(tick);
    clearInterval(roamTimer);
    clearInterval(signalTimer);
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
    if (view.kind === "watching" || view.kind === "invalid") applyView();
  }, 1500);

  var roamTimer = setInterval(roamStep, 6500);
  var signalTimer = setInterval(pollSignal, 30000);
  setTimeout(roamStep, 1200);
  setTimeout(pollSignal, 1500);

  /* ---------------------------------------------------------------- start */

  setSpritePose("watching");
  setStatus("watching");
  root.classList.toggle("tvm-off", !isChartPage());
  // first placement without a slide-in from the corner
  actor.style.transition = "none";
  applyView();
  requestAnimationFrame(() => requestAnimationFrame(() => { actor.style.transition = ""; }));
  loadSettings();
})();
