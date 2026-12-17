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
      "#ppm .rays{transform-origin:50% 50%;animation:ppmSpin 9s linear infinite}" +
      "#ppm.tap svg{animation:ppmTap .5s ease-out}" +
      "#ppm .x{position:absolute;right:-6px;top:-6px;width:18px;height:18px;border-radius:50%;background:#1b1f27;color:#e6e9ee;font:700 11px/18px Segoe UI,sans-serif;text-align:center;display:none;cursor:pointer;border:1px solid #2b3340}" +
      "#ppm:hover .x{display:block}" +
      "#ppmb{position:fixed;z-index:2147483647;max-width:290px;background:#14110d;color:#f6efe7;border:1px solid #d97757;border-radius:12px;padding:9px 12px;font:12.5px/1.45 Segoe UI,Inter,sans-serif;box-shadow:0 10px 26px rgba(0,0,0,.5);opacity:0;transition:opacity .35s;pointer-events:none}" +
      "#ppmb b{color:#f0a37f}" +
      "#ppmr{position:fixed;z-index:2147483645;width:16px;height:16px;border-radius:50%;border:2px solid #d97757;opacity:0;pointer-events:none}" +
      "@keyframes ppmBob{0%,100%{transform:translateY(0)}50%{transform:translateY(-6px)}}" +
      "@keyframes ppmSpin{to{transform:rotate(360deg)}}" +
      "@keyframes ppmTap{0%{transform:scale(1)}40%{transform:scale(.82) translateY(6px)}100%{transform:scale(1)}}" +
      "@keyframes ppmRing{0%{transform:scale(.4);opacity:.9}100%{transform:scale(3.2);opacity:0}}";
    document.head.appendChild(css);

    var rays = "";
    for (var k = 0; k < 12; k++) {
      var len = k % 2 ? 20 : 27;
      rays += '<rect x="34.5" y="' + (37 - len) + '" width="5" height="' + len + '" rx="2.5" fill="#d97757" transform="rotate(' + (k * 30) + ' 37 37)"/>';
    }
    var el = document.createElement("div");
    el.id = "ppm";
    el.title = "Prop Pimpin' assistant (drag me; x to hide)";
    el.innerHTML = '<svg viewBox="0 0 74 74"><g class="rays">' + rays + '</g>' +
      '<circle cx="37" cy="37" r="15" fill="#e8895f"/>' +
      '<ellipse cx="31.5" cy="35" rx="2.6" ry="3.4" fill="#2a1a12"/><ellipse cx="42.5" cy="35" rx="2.6" ry="3.4" fill="#2a1a12"/>' +
      '<circle cx="32.4" cy="33.8" r="0.9" fill="#fff"/><circle cx="43.4" cy="33.8" r="0.9" fill="#fff"/>' +
      '<path d="M31 42 Q37 47 43 42" stroke="#2a1a12" stroke-width="2.2" fill="none" stroke-linecap="round"/></svg><div class="x">&times;</div>';
    document.body.appendChild(el);
    var bub = document.createElement("div"); bub.id = "ppmb"; document.body.appendChild(bub);
    var ring = document.createElement("div"); ring.id = "ppmr"; document.body.appendChild(ring);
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
    function say(html) { bub.innerHTML = html; place(); bub.style.opacity = 1; clearTimeout(state.t); state.t = setTimeout(function () { bub.style.opacity = 0; }, 5200); }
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
        var line = state.lines[state.i % state.lines.length]; state.i++;
        if (line) say(line);
      }, 2500);
    }
    setInterval(wander, 7500);
    setTimeout(wander, 1200);
  }

  window.__ppMascot = function (data) {       // the app pushes its latest analysis here
    if (!data) return;
    state.enabled = data.enabled !== false;
    var el = document.getElementById("ppm");
    if (el && !state.hidden) el.style.display = state.enabled ? "" : "none";
    if (data.lines && data.lines.length) state.lines = data.lines;
  };
  boot();
})();
