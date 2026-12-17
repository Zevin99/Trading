// Prop Pimpin' mascot: an orange sparkle that walks over the Vest Markets chart, taps it, and says what the app sees.
// Injected by the Prop Pimpin' window into the built-in browser; does nothing on other sites. It only shows text the
// app pushes to it (window.__ppMascot(data)); it never reads or clicks anything on the page.
(function () {
  if (!/vestmarkets/i.test(location.host) || window.__ppMascotLoaded) return;
  window.__ppMascotLoaded = true;
  var state = { lines: ["Hi! I'm watching NQ for you."], i: 0, enabled: true, hidden: false };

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
      var r = el.getBoundingClientRect();
      var x = Math.min(innerWidth - 300, Math.max(8, r.left - 110)), y = r.top - 64;
      if (y < 8) y = r.bottom + 8;
      bub.style.left = x + "px"; bub.style.top = y + "px";
    }
    function say(html, kind) {
      bub.className = kind ? "sig " + kind : ""; bub.innerHTML = html; place(); bub.style.opacity = 1;
      clearTimeout(state.t); state.t = setTimeout(function () { bub.style.opacity = 0; }, kind ? 9000 : 5200);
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
    state.cycle = 0;
    function next() {
      if (state.hidden || !state.enabled) return;
      if (state.pause && Date.now() < state.pause) return;
      state.cycle++;
      if (state.cycle % 3 === 0) scan(function () { var line = state.lines[0]; if (line) setTimeout(function () { say(line); }, 300); });
      else wander();
    }
    setInterval(next, 7500);
    setTimeout(next, 1200);
  }

  window.__ppMascot = function (data) {       // the app pushes its latest analysis here
    if (!data) return;
    state.enabled = data.enabled !== false;
    var el = document.getElementById("ppm");
    if (el && !state.hidden) el.style.display = state.enabled ? "" : "none";
    if (data.lines && data.lines.length) state.lines = data.lines;
    var s = data.signal || null, isNew = s && s.id !== state.sigId;
    state.signal = s;
    if (!s) { var e2 = document.getElementById("ppm"); if (e2) e2.classList.remove("alert", "sell"); }
    if (isNew) { state.sigId = s.id; if (state.signalSay) { state.pause = 0; state.signalSay(); } }    // say a new signal right away
  };
  boot();
})();
