// Reads the account numbers SHOWN on the user's own Tradovate page: Equity, Open P/L and the last 4 characters of the account name.
// Read only: it never clicks, types, sends an order, or looks at the login boxes, cookies, tokens or network traffic.
(function () {
  if (location.host !== "trader.tradovate.com") return "";
  var EQ = /^(equity|net liq|net liquidity|net liquidation)$/i, OP = /^(open p\/l|open p&l|open p\/l, \$)$/i, ANY = /^(equity|net liq|net liquidity|net liquidation|open p\/l|open p&l|open p\/l, \$|total p\/l|day p\/l|realized p\/l|week p\/l|cash|available margin|used margin|margin|buying power|balance)$/i;
  var seen = function (e) { return e.getClientRects().length > 0; }, txt = function (e) { return (e.innerText || "").replace(/\s+/g, " ").trim(); };
  function num(t) {
    var m = t.match(/[-\u2212(]?\s*\$?\s*[-\u2212]?\s*\d[\d,]*(?:\.\d+)?\)?/g); if (!m || m.length !== 1) return null;       // more than one number: not sure, so no guess
    var v = parseFloat(m[0].replace(/[^\d.]/g, "")); return isFinite(v) ? (/[-\u2212(]/.test(m[0]) ? -v : v) : null;
  }
  var labels = [], w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), n, k = 0;
  while ((n = w.nextNode()) && k++ < 60000) {
    var s = n.nodeValue.replace(/\s+/g, " ").trim().replace(/:$/, ""); if (!s || s.length > 24 || !ANY.test(s)) continue;
    var p = n.parentElement; if (p && !p.closest("input,textarea,script,style,select") && seen(p)) labels.push({ s: s, e: p });
  }
  function value(L) {                                                             // the number that shares the label's own small box
    for (var a = L.e, i = 0; a && i < 4; a = a.parentElement, i++) {
      if (labels.filter(function (x) { return a.contains(x.e); }).length > 1) return null;
      var t = txt(a), at = t.toLowerCase().indexOf(L.s.toLowerCase()); if (at >= 0) t = t.slice(0, at) + " " + t.slice(at + L.s.length);
      if (/\d/.test(t)) return num(t);
    }
    return null;
  }
  var hit = function (rx) { return labels.filter(function (x) { return rx.test(x.s); }).map(function (x) { return { e: x.e, v: value(x) }; }).filter(function (x) { return x.v !== null; }); };
  var eq = hit(EQ), op = hit(OP), best = null;
  eq.forEach(function (q) {                                                       // the Equity and Open P/L that sit closest together
    if (!op.length) { if (!best) best = { d: 99, q: q.v, o: null }; return; }
    op.forEach(function (o) { var d = 0, a = q.e; while (a && !a.contains(o.e)) { a = a.parentElement; d++; } if (!best || d < best.d) best = { d: d, q: q.v, o: o.v }; });
  });
  var ac = null, sel = document.querySelectorAll('.account-selector,[class*="account-selector"]');
  for (var j = 0; j < sel.length && !ac; j++) if (seen(sel[j])) { var m = txt(sel[j]).match(/[A-Za-z0-9_-]*\d[A-Za-z0-9_-]{4,}/); if (m) ac = m[0].slice(-4); }
  var pw = document.querySelector('input[type="password"]');
  return JSON.stringify({ login: !!(pw && seen(pw)), equity: best ? best.q : null, open: best ? best.o : null, acct: ac || "" });
})()
