// Prop Pimpin' PAPER chart: a live copy of the Vest chart, drawn over it, with FVG zones, exact BUY/SELL markers and
// paper trading on the Vest $500 paper account. It only READS prices (the same candles Vest's own chart loads, or the
// app's data shifted to Vest's mid price); it never clicks or submits anything on Vest. Paper orders go to the app.
(function () {
  if (!/vestmarkets/i.test(location.host) || window.__ppPaperLoaded) return;
  window.__ppPaperLoaded = true;
  var TOP = window.top === window;        // inside Vest's chart frame we only pass candles up to the main page
  var P = { feed: null, bars: [], src: "", on: false, mid: null, last: 0 };
  var KLINE = /kline|candle|bars|history|ohlc/i;

  // ---- 1. learn where Vest's chart gets its candles (read-only): watch its own requests
  function parseBars(j) {
    var a = Array.isArray(j) ? j : (j && (j.data || j.result || j.candles || j.bars || j.klines)) || null;
    if (a && !Array.isArray(a) && typeof a === "object") a = a.candles || a.bars || a.list || null;
    if (!Array.isArray(a) || a.length < 5) return null;
    var out = [];
    for (var i = 0; i < a.length; i++) {
      var r = a[i], t, o, h, l, c;
      if (Array.isArray(r) && r.length >= 5) { t = +r[0]; o = +r[1]; h = +r[2]; l = +r[3]; c = +r[4]; }
      else if (r && typeof r === "object") {
        t = +(r.t || r.time || r.openTime || r.ts || r.timestamp); o = +(r.o || r.open); h = +(r.h || r.high); l = +(r.l || r.low); c = +(r.c || r.close);
      } else return null;
      if (!(h >= l) || !isFinite(o) || !isFinite(c)) return null;
      if (t < 1e11) t *= 1000;                 // seconds -> ms
      out.push([t, o, h, l, c]);
    }
    out.sort(function (x, y) { return x[0] - y[0]; });
    return out;
  }
  var SYM = { NAS100: /NDX|NAS100/i, BTC: /BTC/i, GOLD: /\bGC-|GOLD|XAU/i };       // Vest's own names for them
  function wantSymbol(url) { return SYM[mkt()].test(url); }
  function remember(url, body) {
    if (!TOP) { try { window.top.postMessage({ __ppBars: 1, url: url, body: typeof body === "string" ? body : JSON.stringify(body) }, "*"); } catch (e) {} return; }
    try {
      if (!KLINE.test(url) || !wantSymbol(url)) return;
      var bars = parseBars(typeof body === "string" ? JSON.parse(body) : body);
      if (bars && bars.length >= 5) {
        var step = bars[bars.length - 1][0] - bars[bars.length - 2][0];
        if (step > 0 && step <= 5 * 60000) { P.feed = url; P.bars = bars.slice(-240); P.src = "vest"; P.last = Date.now(); }
      }
    } catch (e) {}
  }
  var of = window.fetch;
  if (of) window.fetch = function (input, init) {
    var url = typeof input === "string" ? input : (input && input.url) || "";
    return of.apply(this, arguments).then(function (res) {
      try { if (KLINE.test(url)) res.clone().text().then(function (t) { remember(url, t); }); } catch (e) {}
      return res;
    });
  };
  var XO = XMLHttpRequest.prototype.open, XS = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m, u) { this.__ppu = u; return XO.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function () {
    var x = this; if (KLINE.test(x.__ppu || "")) x.addEventListener("load", function () { remember(x.__ppu, x.responseText); });
    return XS.apply(this, arguments);
  };
  function refresh() {                      // re-ask the same candle endpoint for the latest bars
    if (!P.feed) return;
    var u = P.feed.replace(/((?:end|to|endTime|until)=)(\d+)/i, function (all, k, v) { return k + (v.length > 11 ? Date.now() : Math.floor(Date.now() / 1000)); });
    of(u, { credentials: "omit" }).then(function (r) { return r.text(); }).then(function (t) {
      var b = parseBars(JSON.parse(t)); if (b && b.length) { P.bars = b.slice(-240); P.last = Date.now(); P.src = "vest"; draw(); }
    }).catch(function () {});
  }

  function mkt() { var p = location.pathname.toUpperCase(); return p.indexOf("BTC") >= 0 ? "BTC" : (p.indexOf("GOLD") >= 0 || p.indexOf("XAU") >= 0) ? "GOLD" : "NAS100"; }
  function lastFromApp() { if (P.app.market && SYM[mkt()].test(P.app.market) && /Vest live/.test(P.app.via || "")) P.live = P.app.px; }
  function readMid() {                      // the "Mid Price" Vest shows above its chart
    var best = null;
    document.querySelectorAll("div,span,p").forEach(function (n) {
      if (best || n.children.length > 2) return;
      var t = (n.textContent || "").trim();
      if (/^mid price$/i.test(t)) {
        var box = n.parentElement, m = box && box.textContent.replace(/,/g, "").match(/\$?\s*(\d+(?:\.\d+)?)/);
        if (m) best = parseFloat(m[1]);
      }
    });
    if (best) P.mid = best;
    return P.mid;
  }

  // ---- 2. zones and signals on these exact candles (same rules as the app's Zone Killer)
  function analyse(bars) {
    var px = bars[bars.length - 1][4], gap = px * 4 / 26800, pad = px * 0.5 / 26800, ef = 0.5, tries = 2, rr = 1.5;
    var b5 = [];
    bars.forEach(function (b) {
      var k = Math.floor(b[0] / 300000) * 300000, last = b5[b5.length - 1];
      if (!last || last.t !== k) b5.push({ t: k, o: b[1], h: b[2], l: b[3], c: b[4] });
      else { last.h = Math.max(last.h, b[2]); last.l = Math.min(last.l, b[3]); last.c = b[4]; }
    });
    var zones = [];
    for (var i = 2; i < b5.length; i++) {
      var born = b5[i].t + 300000;
      if (b5[i].l - b5[i - 2].h >= gap) zones.push({ side: 1, lo: b5[i - 2].h, hi: b5[i].l, born: born, alive: true, n: 0 });
      else if (b5[i - 2].l - b5[i].h >= gap) zones.push({ side: -1, lo: b5[i].h, hi: b5[i - 2].l, born: born, alive: true, n: 0 });
    }
    var sigs = [], open = null;
    bars.forEach(function (b, idx) {
      var t = b[0], o = b[1], h = b[2], l = b[3], c = b[4];
      if (open) {
        if ((open.side === 1 && l <= open.stop) || (open.side === -1 && h >= open.stop)) { open.result = "stop"; open = null; }
        else if ((open.side === 1 && h >= open.target) || (open.side === -1 && l <= open.target)) { open.result = "target"; open = null; }
      }
      zones.forEach(function (z) {
        if (!z.alive || t < z.born) return;
        if (z.side === 1) {
          if (c < z.lo - pad) { z.alive = false; return; }
          if (l <= z.hi) { z.n++; if (c >= z.hi - ef * (z.hi - z.lo) && c > o) { if (!open) { var st = z.lo - pad; open = { side: 1, i: idx, t: t, price: c, stop: st, target: c + rr * (c - st) }; sigs.push(open); } z.alive = false; } else if (z.n >= tries) z.alive = false; }
        } else {
          if (c > z.hi + pad) { z.alive = false; return; }
          if (h >= z.lo) { z.n++; if (c <= z.lo + ef * (z.hi - z.lo) && c < o) { if (!open) { var st2 = z.hi + pad; open = { side: -1, i: idx, t: t, price: c, stop: st2, target: c - rr * (st2 - c) }; sigs.push(open); } z.alive = false; } else if (z.n >= tries) z.alive = false; }
        }
      });
    });
    return { zones: zones.filter(function (z) { return z.alive; }), sigs: sigs, open: open };
  }

  // ---- 2b. your paper buys and sells on Vest's OWN chart (drawn on this screen only; nothing is saved or sent to Vest)
  var V = { win: null, key: "", ids: {}, lines: [], lineKey: "", busy: false };
  function chartApi() {
    var fr = document.querySelectorAll("iframe");
    for (var i = 0; i < fr.length; i++) { try { var w = fr[i].contentWindow; if (w && w.tradingViewApi && w.tradingViewApi.activeChart) return { win: w, chart: w.tradingViewApi.activeChart() }; } catch (e) {} }
    return null;
  }
  function gone(o) { try { o.remove(); } catch (e) {} }
  function clearMarks() { Object.keys(V.ids).forEach(function (k) { gone(V.ids[k]); }); V.lines.forEach(gone); V.ids = {}; V.lines = []; V.lineKey = ""; }
  async function markChart() {
    if (V.busy || !P.marks) return; V.busy = true;
    try {
      var a = chartApi(); if (!a) return;
      var c = a.chart, res = String(c.resolution()), key = c.symbol() + "|" + res + "|" + mkt();
      if (a.win !== V.win) { V.ids = {}; V.lines = []; V.lineKey = ""; V.win = a.win; V.key = key; }
      if (key !== V.key) { clearMarks(); V.key = key; }
      if (P.marketOf !== mkt() || !SYM[mkt()].test(c.symbol())) { clearMarks(); return; }
      var step = /^\d+$/.test(res) ? +res * 60 : 60, want = {};
      for (var i = 0; i < P.marks.marks.length; i++) {
        var m = P.marks.marks[i]; want[m.id] = 1; if (V.ids[m.id]) continue;
        var col = m.buy ? "#22c55e" : "#ef4444", e = await c.createExecutionShape({ disableUndo: true });
        V.ids[m.id] = e;
        e.setText((m.buy ? "BOUGHT " : "SOLD ") + fmt(m.fill) + (m.result ? "  " + m.result : "")).setTooltip("PAPER, " + m.text).setTextColor(col).setArrowColor(col)
          .setDirection(m.buy ? "buy" : "sell").setTime(Math.floor(m.t / step) * step).setPrice(m.price);
        try { e.setFont("bold 14px Arial").setArrowHeight(14).setArrowSpacing(3); } catch (x) {}
      }
      Object.keys(V.ids).forEach(function (k) { if (!want[k]) { gone(V.ids[k]); delete V.ids[k]; } });
      var pos = P.paper && P.paper.pos; if (pos && (pos.market || "NAS100") !== mkt()) pos = null;
      var lk = pos ? [pos.side, pos.entry, pos.stop, pos.target].join() : "";
      if (lk !== V.lineKey) {
        V.lines.forEach(gone); V.lines = []; V.lineKey = lk;
        var L = pos ? [["PAPER " + (pos.side > 0 ? "LONG" : "SHORT"), pos.entry, pos.side > 0 ? "#22c55e" : "#ef4444", 0], ["PAPER stop", pos.stop, "#ef4444", 2], ["PAPER target", pos.target, "#22c55e", 2]] : [];
        for (var j = 0; j < L.length; j++) if (L[j][1] != null) {
          var o = await c.createOrderLine({ disableUndo: true }); V.lines.push(o);
          o.setText(L[j][0]).setQuantity("").setPrice(L[j][1]).setLineColor(L[j][2]).setLineStyle(L[j][3]).setBodyBorderColor(L[j][2]).setBodyTextColor(L[j][2]).setBodyBackgroundColor("#0c1016").setEditable(false).setCancellable(false);
          try { o.setBodyFont("bold 12px Arial"); } catch (x) {}
        }
      }
    } catch (e) { P.markErr = String(e && e.message || e).slice(0, 120); } finally { V.busy = false; }
  }
  window.__ppMarks = function () { return { marks: Object.keys(V.ids).length, lines: V.lines.length, error: P.markErr || null }; };

  // ---- 3. the overlay
  var root, cv, cx, bar, info, toggleBtn, quick;
  function chartRect() {
    var best = null, area = 0;
    document.querySelectorAll("iframe,canvas").forEach(function (n) {
      if (n.closest && n.closest("#ppx")) return;
      var r = n.getBoundingClientRect(), a = r.width * r.height;
      if (r.width > 300 && r.height > 200 && a > area) { area = a; best = r; }
    });
    return best;
  }
  function build() {
    if (!document.body) return setTimeout(build, 300);
    var css = document.createElement("style");
    css.textContent = "#ppx{position:fixed;z-index:2147483600;background:#0c1016;border:1px solid #d97757;box-sizing:border-box;font:12px Segoe UI,Inter,sans-serif;color:#e6e9ee}" +
      "#ppx .tb{position:absolute;left:0;right:0;top:0;height:34px;display:flex;align-items:center;gap:6px;padding:0 8px;background:#11161dcc;border-bottom:1px solid #222a35}" +
      "#ppx .tb b{color:#f0a37f}#ppx .tb .sp{flex:1}#ppx button{height:24px;border-radius:5px;border:1px solid #2b3340;background:#161c25;color:#e6e9ee;font:600 11.5px Segoe UI,sans-serif;padding:0 10px;cursor:pointer}" +
      "#ppx button.buy{background:#15803d;border-color:#16a34a}#ppx button.sell{background:#b91c1c;border-color:#dc2626}#ppx .src{color:#8a94a3;font-size:11px}" +
      "#ppx canvas{position:absolute;left:0;top:34px}#ppx .info{position:absolute;left:8px;bottom:6px;color:#a3acb9;font-size:11.5px;pointer-events:none}" +
      "#ppq{position:fixed;z-index:2147483601;display:flex;align-items:center;gap:5px;background:#14110df2;border:1px solid #d97757;border-radius:7px;padding:3px 6px;font:600 11px Segoe UI,sans-serif;color:#e6e9ee;white-space:nowrap}#ppq b{color:#f0a37f}" +
      "#ppq button{height:22px;border-radius:5px;border:1px solid #2b3340;background:#161c25;color:#e6e9ee;font:600 11px Segoe UI,sans-serif;padding:0 8px;cursor:pointer}#ppq .buy{background:#15803d}#ppq .sell{background:#b91c1c}";
    document.head.appendChild(css);
    root = document.createElement("div"); root.id = "ppx";
    root.innerHTML = '<div class="tb"><b>PAPER</b><span>chart</span><span class="src"></span><span class="sp"></span>' +
      '<button class="buy">Buy</button><button class="sell">Sell</button><button class="flat">Flat</button><span class="acct src"></span></div><canvas></canvas><div class="info"></div>';
    document.body.appendChild(root);
    cv = root.querySelector("canvas"); cx = cv.getContext("2d"); info = root.querySelector(".info");
    quick = document.createElement("div"); quick.id = "ppq";
    quick.innerHTML = '<button class="t"></button><b>PAPER</b><button class="buy">Buy</button><button class="sell">Sell</button><button class="flat">Flat</button><span></span>';
    document.body.appendChild(quick); toggleBtn = quick.querySelector(".t");
    ["buy", "sell", "flat"].forEach(function (k) { quick.querySelector("." + k).onclick = function () { order(k === "flat" ? "flatten" : k); }; });
    toggleBtn.onclick = function () { P.on = !P.on; layout(); };
    function order(a) {
      var px = lastPrice(); if (!px) return;
      if (window.chrome && window.chrome.webview) window.chrome.webview.postMessage("paper:" + a + ":" + mkt() + ":" + px);
      flash(a === "flatten" ? "Paper position closed" : "Paper " + a.toUpperCase() + " sent to your Vest $500 PAPER account at " + fmt(px));
    }
    root.querySelector(".buy").onclick = function () { order("buy"); };
    root.querySelector(".sell").onclick = function () { order("sell"); };
    root.querySelector(".flat").onclick = function () { order("flatten"); };
    layout(); setInterval(layout, 1000); setInterval(tick, 4000); setTimeout(tick, 1500);
  }
  var flashT = null;
  function flash(t) { P.flash = t; setTimeout(layout, 0); clearTimeout(flashT); flashT = setTimeout(function () { P.flash = null; draw(); }, 4000); draw(); }
  function lastPrice() { var b = P.bars; return P.feed && b.length ? b[b.length - 1][4] : readMid() || P.live || (b.length ? b[b.length - 1][4] : null); }
  function fmt(v) { return (+v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function layout() {
    if (!root) return;
    var r = chartRect();
    if (!r) { root.style.display = "none"; quick.style.display = "none"; return; }
    quick.style.display = "flex"; quick.style.left = Math.max(4, Math.min(innerWidth - quick.offsetWidth - 4, r.left + 8)) + "px"; quick.style.top = Math.max(2, r.top + r.height - quick.offsetHeight - 34) + "px";
    toggleBtn.textContent = P.on ? "Show Vest chart" : "Show PAPER chart";
    var td = P.marks && P.marks.today;                       // today's tally of your own paper trades
    quick.querySelector("span").textContent = P.flash || (td ? "Today: " + td.n + " trade" + (td.n === 1 ? "" : "s") + ", " + td.won + " won, " + (td.usd >= 0 ? "+$" : "-$") + Math.abs(td.usd).toFixed(2) : "");
    root.style.display = P.on ? "block" : "none";
    var mc = document.getElementById("ppmc");                 // the mascot's card would cover the overlay's buttons
    if (P.on && mc) mc.style.display = "none";
    if (!P.on) return;
    root.style.left = r.left + "px"; root.style.top = r.top + "px"; root.style.width = r.width + "px"; root.style.height = r.height + "px";
    var w = Math.round(r.width), h = Math.round(r.height - 34), dpr = window.devicePixelRatio || 1;
    if (cv.width !== w * dpr || cv.height !== h * dpr) { cv.width = w * dpr; cv.height = h * dpr; cv.style.width = w + "px"; cv.style.height = h + "px"; cx.setTransform(dpr, 0, 0, dpr, 0, 0); draw(); }
  }
  function tick() {
    readMid();
    if (P.feed) refresh();
    else if (P.app && P.app.bars && P.app.bars.length) {        // fallback: the app's data shifted to Vest's mid price
      var shift = P.mid ? P.mid - P.app.px : 0, day = new Date().toDateString();
      P.bars = P.app.bars.map(function (b) { var hm = b[0].split(":"), d = new Date(day); d.setHours(+hm[0], +hm[1], 0, 0);
        return [d.getTime(), b[1] + shift, b[2] + shift, b[3] + shift, b[4] + shift]; });
      P.src = P.mid ? "app" : "app-raw";
    }
    var px = lastPrice();
    if (px && window.chrome && window.chrome.webview) window.chrome.webview.postMessage("vestpx:" + mkt() + ":" + (P.src === "vest" ? px : (P.mid || px)));
    draw();
  }

  function draw() {
    if (!cx || !P.on) return;
    var W = parseFloat(cv.style.width), H = parseFloat(cv.style.height), bars = P.bars;
    cx.fillStyle = "#0c1016"; cx.fillRect(0, 0, W, H);
    root.querySelector(".src").textContent = P.src === "vest" ? "\u00b7 Vest " + mkt() + " candles (exact, live)" :
      P.src === "app" ? "\u00b7 " + mkt() + " from the app's data, shifted to Vest's mid price" : P.src ? "\u00b7 app data" : "\u00b7 waiting for prices\u2026";
    var pp = P.paper;
    root.querySelector(".acct").textContent = pp ? "Vest $500 paper: $" + fmt(pp.capital) + " \u00b7 $" + fmt(pp.left) + " left" : "";
    if (!bars || bars.length < 5) { cx.fillStyle = "#8a94a3"; cx.font = "14px Segoe UI"; cx.fillText("Loading candles\u2026 (open the 1-minute chart on Vest)", 20, 40); return; }
    var A = analyse(bars), L = 8, R = 118, T = 12, B = 46, n = bars.length;
    var lo = Infinity, hi = -Infinity;
    bars.forEach(function (b) { lo = Math.min(lo, b[3]); hi = Math.max(hi, b[2]); });
    var pos = pp && pp.pos;
    if (pos && (pos.market || "NAS100") !== mkt()) pos = null;   // only this market's position
    if (pos) { [pos.entry, pos.stop, pos.target].forEach(function (v) { if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }); }
    var padv = (hi - lo) * 0.06 || 1; lo -= padv; hi += padv;
    var y = function (v) { return T + (H - T - B) * (hi - v) / (hi - lo); }, bw = (W - L - R) / n, x = function (i) { return L + bw * i + bw / 2; };
    cx.strokeStyle = "#161d26"; cx.lineWidth = 1; cx.font = "11px Segoe UI";
    for (var k = 0; k <= 5; k++) { var gy = T + (H - T - B) * k / 5; cx.beginPath(); cx.moveTo(L, gy); cx.lineTo(W - R, gy); cx.stroke(); cx.fillStyle = "#6b7480"; cx.fillText(fmt(hi - (hi - lo) * k / 5), W - R + 6, gy + 4); }
    for (var q = 0; q < n; q += Math.max(1, Math.round(n / 6))) { var d = new Date(bars[q][0]); cx.fillStyle = "#6b7480"; cx.fillText(("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2), x(q) - 14, H - B + 16); }
    A.zones.forEach(function (z) {
      cx.fillStyle = z.side === 1 ? "rgba(34,197,94,.13)" : "rgba(239,68,68,.13)"; cx.strokeStyle = z.side === 1 ? "rgba(34,197,94,.5)" : "rgba(239,68,68,.5)";
      cx.fillRect(L, y(z.hi), W - R - L, y(z.lo) - y(z.hi)); cx.strokeRect(L, y(z.hi), W - R - L, y(z.lo) - y(z.hi));
      cx.fillStyle = z.side === 1 ? "#4ade80" : "#f87171"; cx.font = "bold 11px Segoe UI";
      cx.fillText(z.side === 1 ? "BUY ZONE" : "SELL ZONE", L + 6, z.side === 1 ? y(z.lo) - 4 : y(z.hi) + 12);
    });
    bars.forEach(function (b, i) {
      var up = b[4] >= b[1]; cx.strokeStyle = cx.fillStyle = up ? "#26a69a" : "#ef5350";
      cx.beginPath(); cx.moveTo(x(i), y(b[2])); cx.lineTo(x(i), y(b[3])); cx.stroke();
      cx.fillRect(x(i) - Math.max(1, bw * 0.33), y(Math.max(b[1], b[4])), Math.max(2, bw * 0.66), Math.max(1, Math.abs(y(b[1]) - y(b[4]))));
    });
    // exact BUY / SELL markers on the candle where each setup triggered
    A.sigs.forEach(function (s) {
      var buy = s.side === 1, xx = x(s.i), yy = buy ? y(bars[s.i][3]) + 8 : y(bars[s.i][2]) - 8;
      cx.fillStyle = buy ? "#22c55e" : "#ef4444"; cx.beginPath();
      if (buy) { cx.moveTo(xx, yy); cx.lineTo(xx - 8, yy + 12); cx.lineTo(xx + 8, yy + 12); } else { cx.moveTo(xx, yy); cx.lineTo(xx - 8, yy - 12); cx.lineTo(xx + 8, yy - 12); }
      cx.fill();
      var d = new Date(s.t), lab = (buy ? "BUY " : "SELL ") + fmt(s.price) + " " + ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2) + (s.result ? " \u2192 " + s.result : s === A.open ? " (live)" : "");
      cx.font = "bold 11px Segoe UI"; var tw = cx.measureText(lab).width;
      var lx = Math.min(W - R - tw - 8, Math.max(L, xx - tw / 2)), ly = buy ? yy + 26 : yy - 18;
      cx.fillStyle = "rgba(10,14,19,.85)"; cx.fillRect(lx - 3, ly - 11, tw + 6, 15); cx.fillStyle = buy ? "#4ade80" : "#f87171"; cx.fillText(lab, lx, ly);
      if (s === A.open) {                                    // live setup: entry / stop / target lines
        line(s.stop, "#ef4444", [6, 5], "stop"); line(s.target, "#22c55e", [6, 5], "target");
      }
    });
    function line(v, col, dash, lab) {
      cx.save(); cx.strokeStyle = col; cx.setLineDash(dash || []); cx.lineWidth = 1.5; cx.beginPath(); cx.moveTo(L, y(v)); cx.lineTo(W - R, y(v)); cx.stroke(); cx.restore();
      cx.fillStyle = col; cx.fillRect(W - R + 1, y(v) - 9, R - 2, 18); cx.fillStyle = "#06100a"; cx.font = "bold 11px Segoe UI"; cx.fillText(lab + " " + fmt(v), W - R + 4, y(v) + 4);
    }
    if (P.marks && P.marketOf === mkt()) P.marks.marks.forEach(function (m) {                // where YOU bought and sold
      var i = -1; for (var q2 = 0; q2 < n; q2++) if (bars[q2][0] <= m.t * 1000) i = q2; if (i < 0 || i === 0 && m.t * 1000 < bars[0][0]) return;
      var xx = x(i), yy = y(m.price), s = m.buy ? 1 : -1, col = m.buy ? "#22c55e" : "#ef4444", lab = (m.buy ? "YOU BOUGHT " : "YOU SOLD ") + fmt(m.fill) + (m.result ? "  " + m.result : "");
      cx.fillStyle = col; cx.strokeStyle = "#fff"; cx.lineWidth = 1.5; cx.beginPath(); cx.moveTo(xx, yy); cx.lineTo(xx - 7, yy + 13 * s); cx.lineTo(xx + 7, yy + 13 * s); cx.closePath(); cx.fill(); cx.stroke();
      cx.font = "bold 12px Segoe UI"; var tw = cx.measureText(lab).width, lx = Math.min(W - R - tw - 8, Math.max(L, xx - tw / 2)), ly = yy + (m.buy ? 28 : -19);
      cx.fillStyle = col; cx.fillRect(lx - 4, ly - 12, tw + 8, 17); cx.fillStyle = "#06100a"; cx.fillText(lab, lx, ly);
    });
    var px = bars[n - 1][4];
    line(px, "#9ca3af", [2, 3], "now");
    if (pos) {                                                 // your paper position
      var bl = pos.side > 0;
      line(pos.entry, bl ? "#4ade80" : "#f87171", [], bl ? "LONG" : "SHORT");
      if (pos.stop != null) line(pos.stop, "#ef4444", [6, 5], "stop");
      if (pos.target != null) line(pos.target, "#22c55e", [6, 5], "target");
    }
    var last = A.sigs[A.sigs.length - 1];
    info.innerHTML = (P.flash ? "<b style='color:#f0a37f'>" + P.flash + "</b> &middot; " : "") +
      (A.open ? "<b style='color:" + (A.open.side > 0 ? "#4ade80" : "#f87171") + "'>" + (A.open.side > 0 ? "BUY" : "SELL") + " setup live</b> from " + fmt(A.open.price) + ", stop " + fmt(A.open.stop) + ", target " + fmt(A.open.target) + ". "
        : last ? "Last setup: " + (last.side > 0 ? "BUY" : "SELL") + " " + fmt(last.price) + (last.result ? " \u2192 " + last.result : "") + ". " : "No setup yet in this window. ") +
      (pos ? "Paper " + (pos.side > 0 ? "LONG" : "SHORT") + " " + (+pos.qty).toFixed(3) + " @ " + fmt(pos.entry) + " (" + (pos.unreal_usd >= 0 ? "+$" : "-$") + Math.abs(pos.unreal_usd).toFixed(2) + "). " : "") +
      "Unvalidated rules: paper only.";
  }

  if (!TOP) return;                        // frames stop here: hooks only
  window.addEventListener("message", function (e) { var d = e.data; if (d && d.__ppBars && typeof d.url === "string") remember(d.url, d.body); });
  window.__ppPaper = function (d) { if (!d) return; P.app = d.chart || P.app; P.paper = d.paper || P.paper;
    if (d.marks) { P.marks = d.marks; P.marketOf = d.market || mkt(); } if (!P.feed && P.app) lastFromApp(); layout(); draw(); markChart(); };
  setInterval(markChart, 4000);
  var prevMascot = window.__ppMascot;
  window.__ppMascot = function (d) { if (prevMascot) prevMascot(d); window.__ppPaper(d); };
  build();
})();
