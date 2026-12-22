// Prop Pimpin' mascot: an orange sparkle that walks over the Vest Markets chart, taps it, and says what the app sees.
// Injected by the Prop Pimpin' window into the built-in browser; does nothing on other sites. It only shows text the
// app pushes to it (window.__ppMascot(data)); it never reads or clicks anything on the page.
(function () {
  if (!/vestmarkets/i.test(location.host) || window.__ppMascotLoaded || window.top !== window) return;
  window.__ppMascotLoaded = true;
  var state = { lines: ["Hi! I'm reading the live chart."], i: 0, enabled: true, hidden: false };

  function boot() {
    if (!document.body) return setTimeout(boot, 300);
    var css = document.createElement("style");
    css.textContent =
      "#ppm{position:fixed;z-index:2147483646;width:74px;height:74px;left:60%;top:40%;transition:left 2.4s cubic-bezier(.45,.05,.3,1),top 2.4s cubic-bezier(.45,.05,.3,1);cursor:grab;pointer-events:auto;filter:drop-shadow(0 6px 12px rgba(0,0,0,.45))}" +
      "#ppm svg{width:74px;height:74px;animation:ppmBob 1.6s ease-in-out infinite}" +
      "#ppm .rays{transform-origin:50% 50%;animation:ppmPulse 2.8s ease-in-out infinite}" +
      "#ppm.tap svg{animation:ppmTap .5s ease-out}" +
      "#ppm .x{position:absolute;right:-6px;top:-6px;width:18px;height:18px;border-radius:50%;background:#1b1f27;color:#e6e9ee;font:700 11px/18px Segoe UI,sans-serif;text-align:center;display:none;cursor:pointer;border:1px solid #2b3340}" +
      "#ppm:hover .x{display:block}" +
      "#ppmb{position:fixed;z-index:2147483647;max-width:290px;background:#14110d;color:#f6efe7;border:1px solid #d97757;border-radius:12px;padding:9px 12px;font:12.5px/1.45 Segoe UI,Inter,sans-serif;box-shadow:0 10px 26px rgba(0,0,0,.5);opacity:0;transition:opacity .35s;pointer-events:none}" +
      "#ppmb b{color:#f0a37f}" +
      "#ppm.alert{filter:drop-shadow(0 0 14px rgba(74,222,128,.9))}#ppm.alert.sell{filter:drop-shadow(0 0 14px rgba(248,113,113,.95))}" +
      "#ppmb.sig{max-width:340px;border-width:2px;font-size:13px}#ppmb.sig.buy{border-color:#22c55e}#ppmb.sig.sell{border-color:#ef4444}" +
      "#ppmc{position:fixed;z-index:2147483646;width:380px;background:#0f1319;border:1px solid #d97757;border-radius:12px;box-shadow:0 12px 30px rgba(0,0,0,.55);font:12px Segoe UI,Inter,sans-serif;color:#e6e9ee;display:none;cursor:move}" +
      "#ppmc .h{display:flex;align-items:center;gap:6px;padding:7px 10px;border-bottom:1px solid #222a35}#ppmc .h b{color:#f0a37f;flex:1}#ppmc .h span{cursor:pointer;color:#8a94a3;font-weight:700;padding:0 4px}" +
      "#ppmc canvas{display:block;width:380px;height:230px}#ppmc .f{padding:6px 10px 8px;color:#a3acb9;font-size:11.5px}" +
      "#ppm .pin{position:absolute;left:-6px;top:-6px;width:20px;height:20px;border-radius:50%;background:#1b1f27;border:1px solid #2b3340;font-size:11px;line-height:19px;text-align:center;display:none;cursor:pointer}#ppm:hover .pin{display:block}" +
      "#ppms{position:fixed;z-index:2147483644;width:3px;pointer-events:none;opacity:0;background:linear-gradient(180deg,rgba(217,119,87,0),rgba(217,119,87,.95),rgba(217,119,87,0));box-shadow:0 0 18px 6px rgba(217,119,87,.35)}" +
      "#ppmr{position:fixed;z-index:2147483645;width:16px;height:16px;border-radius:50%;border:2px solid #d97757;opacity:0;pointer-events:none}" +
      "@keyframes ppmBob{0%,100%{transform:translateY(0)}50%{transform:translateY(-6px)}}" +
      "@keyframes ppmPulse{0%,100%{transform:rotate(0deg) scale(1)}50%{transform:rotate(8deg) scale(1.06)}}" +
      "@keyframes ppmTap{0%{transform:scale(1)}40%{transform:scale(.82) translateY(6px)}100%{transform:scale(1)}}" +
      "@keyframes ppmRing{0%{transform:scale(.4);opacity:.9}100%{transform:scale(3.2);opacity:0}}";
    document.head.appendChild(css);

    // an uneven starburst of tapered rays, no round body
    var spec = [[0, 30], [27, 22], [58, 27], [88, 19], [117, 29], [147, 23], [178, 28], [209, 20], [238, 30], [266, 22], [298, 27], [329, 21]];
    var rays = "";
    spec.forEach(function (s) {
      var ang = s[0] * Math.PI / 180, len = s[1], w = 4.6;
      var tipx = 37 + Math.sin(ang) * len, tipy = 37 - Math.cos(ang) * len;
      var px = Math.cos(ang) * w, py = Math.sin(ang) * w;
      var bx = 37 - Math.sin(ang) * 3, by = 37 + Math.cos(ang) * 3;        // rays overlap in the middle
      rays += '<path d="M' + (bx + px).toFixed(2) + ' ' + (by + py).toFixed(2) + ' L' + tipx.toFixed(2) + ' ' + tipy.toFixed(2) +
              ' L' + (bx - px).toFixed(2) + ' ' + (by - py).toFixed(2) + ' Z" fill="#d97757" stroke="#d97757" stroke-width="2.2" stroke-linejoin="round"/>';
    });
    var el = document.createElement("div");
    el.id = "ppm";
    el.title = "Prop Pimpin' assistant (drag me; x to hide)";
    el.innerHTML = '<svg viewBox="0 0 74 74"><g class="rays">' + rays + '</g>' +
      '<ellipse cx="33.2" cy="36" rx="1.9" ry="2.6" fill="#2a1a12"/><ellipse cx="40.8" cy="36" rx="1.9" ry="2.6" fill="#2a1a12"/>' +
      '<circle cx="33.8" cy="35.1" r="0.7" fill="#fff"/><circle cx="41.4" cy="35.1" r="0.7" fill="#fff"/></svg><div class="x">&times;</div>';
    document.body.appendChild(el);
    var bub = document.createElement("div"); bub.id = "ppmb"; document.body.appendChild(bub);
    var ring = document.createElement("div"); ring.id = "ppmr"; document.body.appendChild(ring);
    var beam = document.createElement("div"); beam.id = "ppms"; document.body.appendChild(beam);
    var pin = document.createElement("div"); pin.className = "pin"; pin.title = "Show where to buy and sell"; pin.innerHTML = "&#128205;"; el.appendChild(pin);
    var card = document.createElement("div"); card.id = "ppmc";
    card.innerHTML = '<div class="h"><b>Where to buy &amp; sell</b><span class="mkt"></span><span class="cl" title="Close">&times;</span></div><canvas width="760" height="460"></canvas><div class="f"></div>';
    document.body.appendChild(card);
    var cv = card.querySelector("canvas"), cx = cv.getContext("2d");
    card.querySelector(".cl").onclick = function (e) { e.stopPropagation(); card.style.display = "none"; state.cardClosed = Date.now(); };
    pin.onclick = function (e) { e.stopPropagation(); state.cardClosed = 0; showCard(true); };
    var cdrag = null;
    card.addEventListener("mousedown", function (e) { if (e.target.className === "cl") return; cdrag = { dx: e.clientX - card.offsetLeft, dy: e.clientY - card.offsetTop }; e.preventDefault(); });
    window.addEventListener("mousemove", function (e) { if (cdrag) { card.style.left = (e.clientX - cdrag.dx) + "px"; card.style.top = (e.clientY - cdrag.dy) + "px"; state.cardMoved = true; } });
    window.addEventListener("mouseup", function () { cdrag = null; });

    function fmt(v) { return v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
    function drawCard() {
      var d = state.chart; if (!d || !d.bars || !d.bars.length) return false;
      var W = 760, H = 460, L = 10, R = 118, T = 16, B = 30, n = d.bars.length, p = d.plan;
      var lo = Infinity, hi = -Infinity;
      d.bars.forEach(function (b) { lo = Math.min(lo, b[3]); hi = Math.max(hi, b[2]); });
      (d.zones || []).forEach(function (z) { lo = Math.min(lo, z.lo); hi = Math.max(hi, z.hi); });
      var all = (p ? [p] : []).concat(d.others || []);
      all.forEach(function (q) { lo = Math.min(lo, q.stop, q.entry, q === p ? q.target : q.entry); hi = Math.max(hi, q.stop, q.entry, q === p ? q.target : q.entry); });
      var pad = (hi - lo) * 0.06 || 1; lo -= pad; hi += pad;
      var y = function (v) { return T + (H - T - B) * (hi - v) / (hi - lo); }, bw = (W - L - R) / n, x = function (i) { return L + bw * i + bw / 2; };
      cx.clearRect(0, 0, W, H); cx.fillStyle = "#0f1319"; cx.fillRect(0, 0, W, H);
      cx.strokeStyle = "#1b222c"; cx.lineWidth = 1;
      for (var k = 0; k <= 4; k++) { var gy = T + (H - T - B) * k / 4; cx.beginPath(); cx.moveTo(L, gy); cx.lineTo(W - R, gy); cx.stroke(); cx.fillStyle = "#6b7480"; cx.font = "20px Segoe UI"; cx.fillText(fmt(hi - (hi - lo) * k / 4), W - R + 8, gy + 7); }
      (d.zones || []).forEach(function (z) {                    // live gap zones
        cx.fillStyle = z.side === 1 ? "rgba(34,197,94,.16)" : "rgba(239,68,68,.16)";
        cx.strokeStyle = z.side === 1 ? "rgba(34,197,94,.55)" : "rgba(239,68,68,.55)";
        cx.fillRect(L, y(z.hi), W - R - L, y(z.lo) - y(z.hi)); cx.strokeRect(L, y(z.hi), W - R - L, y(z.lo) - y(z.hi));
      });
      d.bars.forEach(function (b, i) {                           // candles
        var up = b[4] >= b[1]; cx.strokeStyle = cx.fillStyle = up ? "#26a69a" : "#ef5350";
        cx.beginPath(); cx.moveTo(x(i), y(b[2])); cx.lineTo(x(i), y(b[3])); cx.stroke();
        var top = y(Math.max(b[1], b[4])), h = Math.max(1.5, Math.abs(y(b[1]) - y(b[4])));
        cx.fillRect(x(i) - Math.max(1, bw * 0.32), top, Math.max(2, bw * 0.64), h);
      });
      function hline(v, color, dash, label, bold) {
        cx.save(); cx.strokeStyle = color; cx.lineWidth = bold ? 3 : 2; cx.setLineDash(dash || []);
        cx.beginPath(); cx.moveTo(L, y(v)); cx.lineTo(W - R, y(v)); cx.stroke(); cx.restore();
        cx.fillStyle = color; cx.fillRect(W - R + 2, y(v) - 14, R - 4, 28); cx.fillStyle = "#06100a"; cx.font = (bold ? "bold " : "") + "19px Segoe UI";
        cx.fillText(label, W - R + 8, y(v) + 7);
      }
      hline(d.px, "#9ca3af", [3, 4], fmt(d.px));
      (d.others || []).forEach(function (q) {                     // the other side: e.g. a SELL level above while the BUY is nearer
        var b2 = q.side === 1;
        hline(q.stop, "rgba(239,68,68,.7)", [4, 6], "stop");
        hline(q.entry, b2 ? "#4ade80" : "#f87171", [], b2 ? "BUY HERE" : "SELL HERE", true);
      });
      if (p) {
        var buy = p.side === 1;
        hline(p.stop, "#ef4444", [8, 6], "STOP");
        hline(p.target, "#22c55e", [8, 6], "TARGET");
        hline(p.entry, buy ? "#4ade80" : "#f87171", [], buy ? "BUY HERE" : "SELL HERE", true);
        cx.fillStyle = buy ? "#4ade80" : "#f87171"; cx.font = "bold 26px Segoe UI";
        cx.fillText((buy ? "\u25B2 " : "\u25BC ") + (p.kind === "signal" ? (buy ? "BUY NOW " : "SELL NOW ") : (buy ? "BUY ZONE " : "SELL ZONE ")) + fmt(p.entry), L + 10, Math.max(30, Math.min(H - B - 10, y(p.entry) + (buy ? 36 : -14))));
      }
      card.querySelector(".mkt").textContent = d.market + " \u00b7 " + d.via;
      card.querySelector(".f").innerHTML = p ? (p.kind === "signal"
        ? "<b style='color:" + (p.side === 1 ? "#4ade80" : "#f87171") + "'>" + (p.side === 1 ? "BUY" : "SELL") + " signal now</b> at " + fmt(p.entry) + " &middot; stop " + fmt(p.stop) + " &middot; target " + fmt(p.target) + ". Unvalidated rules: paper first."
        : (p.side === 1 ? "Buy only if a 1-minute candle dips into the green zone and closes back above " : "Sell only if a 1-minute candle pokes into the red zone and closes back below ") + fmt(p.entry) + ". Stop " + fmt(p.stop) + ", target " + fmt(p.target) + ". Unvalidated rules: paper first.")
        : "No live zone near price right now. Green boxes are buy zones, red boxes are sell zones.";
      if (p && (d.others || []).length) { var o = d.others[0]; card.querySelector(".f").innerHTML += "<br>" + (o.side === 1 ? "Also a BUY level at " : "Also a SELL level at ") + fmt(o.entry) + " (stop " + fmt(o.stop) + ")."; }
      return true;
    }
    state.drawCard = drawCard;
    function overlayOn() { var o = document.getElementById("ppx"); return o && o.style.display !== "none"; }
    function showCard(force) {
      if (overlayOn() && !force) return;            // the PAPER chart already shows zones, levels and markers
      if (!drawCard()) return;
      if (!force && state.cardClosed && Date.now() - state.cardClosed < 10 * 60000) return;
      if (!state.cardMoved) { var c = chartRect(); card.style.left = Math.max(8, c.left + c.width - 400) + "px"; card.style.top = Math.max(8, c.top + 12) + "px"; }
      card.style.display = "block";
      var p = state.chart && state.chart.plan;                   // the mascot points at the entry level
      if (p) {
        var r = card.getBoundingClientRect(), d = state.chart, lo = Infinity, hi = -Infinity;
        d.bars.forEach(function (b) { lo = Math.min(lo, b[3]); hi = Math.max(hi, b[2]); });
        (d.zones || []).forEach(function (z) { lo = Math.min(lo, z.lo); hi = Math.max(hi, z.hi); });
        [p].concat(d.others || []).forEach(function (q) { lo = Math.min(lo, q.stop, q.entry, q === p ? q.target : q.entry); hi = Math.max(hi, q.stop, q.entry, q === p ? q.target : q.entry); }); var pd = (hi - lo) * 0.06 || 1; lo -= pd; hi += pd;
        var yy = r.top + 34 + (230 - 8 - 15) * (hi - p.entry) / (hi - lo);
        el.style.left = (r.left - 80) + "px"; el.style.top = (yy - 37) + "px";
        setTimeout(function () { tap(); say("<b>" + (p.side === 1 ? "Buy" : "Sell") + " here: " + fmt(p.entry) + "</b><br>" + (p.kind === "signal" ? "The setup just triggered." : "Wait for the rejection candle first."), p.kind === "signal" ? (p.side === 1 ? "buy" : "sell") : ""); }, 2500);
        state.pause = Date.now() + 9000;
      }
    }
    el.querySelector(".x").onclick = function (e) { e.stopPropagation(); state.hidden = true; el.style.display = "none"; bub.style.opacity = 0; };

    // drag
    var drag = null;
    el.addEventListener("mousedown", function (e) { drag = { dx: e.clientX - el.offsetLeft, dy: e.clientY - el.offsetTop }; el.style.transition = "none"; el.style.cursor = "grabbing"; e.preventDefault(); });
    window.addEventListener("mousemove", function (e) { if (!drag) return; el.style.left = (e.clientX - drag.dx) + "px"; el.style.top = (e.clientY - drag.dy) + "px"; place(); });
    window.addEventListener("mouseup", function () { if (!drag) return; drag = null; el.style.cursor = "grab"; setTimeout(function () { el.style.transition = ""; }, 50); state.pause = Date.now() + 15000; });

    function chartRect() {             // the biggest chart-like thing on the page (TradingView iframe or canvas)
      var best = null, area = 0;
      document.querySelectorAll("iframe,canvas").forEach(function (n) {
        var r = n.getBoundingClientRect(); var a = r.width * r.height;
        if (r.width > 300 && r.height > 200 && a > area) { area = a; best = r; }
      });
      return best || { left: innerWidth * 0.2, top: innerHeight * 0.2, width: innerWidth * 0.55, height: innerHeight * 0.55 };
    }
    function place() {
      var r = el.getBoundingClientRect(), w = bub.offsetWidth || 290, h = bub.offsetHeight || 60;       // above him, whatever its size
      var x = Math.min(innerWidth - w - 8, Math.max(8, r.left + r.width / 2 - w / 2)), y = r.top - h - 8;
      if (y < 8) { y = 8; if (!drag && el.offsetTop < h + 16) el.style.top = (h + 18) + "px"; }      // no room: he steps down, the bubble stays above
      bub.style.left = x + "px"; bub.style.top = y + "px";
    }
    function say(html, kind) {
      bub.className = kind ? "sig " + kind : ""; bub.innerHTML = html; place(); bub.style.opacity = 1;
      clearTimeout(state.t); if (kind && state.signal && state.signal.now) return;      // LONG NOW / SHORT NOW stays up while it counts
      state.t = setTimeout(function () { bub.style.opacity = 0; }, kind ? 9000 : 7000);
    }
    function scan(then) {                // sweep a beam across the chart, riding on top of it
      var c = chartRect(), x0 = c.left, x1 = c.left + c.width - 10, y = c.top + 10, t0 = Date.now(), dur = 3200;
      beam.style.top = c.top + "px"; beam.style.height = c.height + "px"; beam.style.opacity = 1;
      el.style.transition = "none"; say("Scanning the chart&hellip;");
      (function step() {
        var f = Math.min(1, (Date.now() - t0) / dur), x = x0 + (x1 - x0) * f;
        beam.style.left = x + "px"; el.style.left = (x - 37) + "px"; el.style.top = (y - 70) + "px"; place();
        if (f < 1) requestAnimationFrame(step);
        else { beam.style.opacity = 0; setTimeout(function () { el.style.transition = ""; }, 50); tap(); if (then) then(); }
      })();
    }
    state.signalSay = function () {
      var s = state.signal; if (!s) return;
      var kind = s.side === "LONG" ? "buy" : s.side === "SHORT" ? "sell" : "";
      el.classList.toggle("alert", !!kind); el.classList.toggle("sell", kind === "sell");
      say(s.html, kind);
    };
    function tap() {
      var r = el.getBoundingClientRect();
      ring.style.left = (r.left + 29) + "px"; ring.style.top = (r.bottom - 4) + "px";
      ring.style.animation = "none"; void ring.offsetWidth; ring.style.animation = "ppmRing .9s ease-out";
      el.classList.remove("tap"); void el.offsetWidth; el.classList.add("tap");
    }
    function wander() {
      if (state.hidden || !state.enabled) return;
      if (state.pause && Date.now() < state.pause) return;
      var c = chartRect();
      var x = c.left + c.width * (0.1 + Math.random() * 0.75), y = c.top + c.height * (0.15 + Math.random() * 0.6);
      el.style.left = Math.round(x) + "px"; el.style.top = Math.round(y) + "px";
      setTimeout(function () {
        tap(); place();
        var live = state.signal && (state.signal.side === "LONG" || state.signal.side === "SHORT");
        if (live && state.i % 2 === 0) { state.i++; state.signalSay(); return; }   // an active BUY/SELL repeats often
        var line = state.lines[state.i % state.lines.length]; state.i++;
        if (line) say(line);
      }, 2500);
    }
    state.showCard = showCard;
    state.cycle = 0;
    function next() {
      if (state.hidden || !state.enabled) return;
      if (state.pause && Date.now() < state.pause) return;
      if (state.signal && state.signal.now) { state.signalSay(); return; }      // stand still and keep the call on screen
      state.cycle++;
      if (state.cycle % 3 === 0) scan(function () { var line = state.lines[0]; if (line) setTimeout(function () { say(line); }, 300); });
      else wander();
    }
    setInterval(function () { if (bub.style.opacity === "1") place(); }, 60);       // the bubble walks with him
    setInterval(next, 7500);
    setTimeout(next, 1200);
  }

  window.__ppMascot = function (data) {       // the app pushes its latest analysis here
    if (!data) return;
    state.enabled = data.enabled !== false;
    var el = document.getElementById("ppm");
    if (el && !state.hidden) el.style.display = state.enabled ? "" : "none";
    if (data.lines && data.lines.length) state.lines = data.lines;
    if (data.chart) {
      state.chart = data.chart;
      var card = document.getElementById("ppmc");
      if (card && card.style.display === "block") { if (state.drawCard) state.drawCard(); }
    }
    var s = data.signal || null, isNew = s && s.id !== state.sigId;
    state.signal = s;
    if (!s) { var e2 = document.getElementById("ppm"); if (e2) e2.classList.remove("alert", "sell"); }
    if (state.wasNow && !(s && s.now)) { var b2 = document.getElementById("ppmb"); if (b2) b2.style.opacity = 0; }
    state.wasNow = !!(s && s.now);
    if (isNew) { state.sigId = s.id; if (state.signalSay) { state.pause = 0; state.signalSay(); } }    // say a new signal right away
  };
  boot();
})();
