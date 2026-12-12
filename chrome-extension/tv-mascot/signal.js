/* Built-in indicator: the 45-minute opening-range breakout on the NY cash session (9:30 to 10:15 New York time).
   BUY  = the latest 5-minute bar closed ABOVE the opening-range high.
   SELL = the latest 5-minute bar closed BELOW the opening-range low.
   WAIT = inside the range, or the range is still being built.  FLAT = after 15:55, the session is over.
   It is a plain rule read from free delayed bars. It is not advice and it does not know your account. */
(function (root) {
  "use strict";

  const SYMBOLS = { "MNQ1!": "MNQ=F", "NQ1!": "NQ=F", "MES1!": "MES=F", "ES1!": "ES=F", "YM1!": "YM=F", "MYM1!": "MYM=F", "RTY1!": "RTY=F", "M2K1!": "M2K=F" };
  const OR_START = 9 * 60 + 30, OR_END = 10 * 60 + 15, FLAT_AT = 15 * 60 + 55, CLOSE_AT = 16 * 60;
  const LIVE_MS = 25 * 60 * 1000;

  function yahooSymbol(ticker) {
    const t = String(ticker || "").toUpperCase().replace(/^[A-Z_]+:/, "");
    if (SYMBOLS[t]) return SYMBOLS[t];
    const m = t.match(/^(MNQ|NQ|MES|ES|YM|MYM|RTY|M2K)[FGHJKMNQUVXZ]\d{1,4}!?$/);   // a dated contract such as MNQZ2026
    return m ? SYMBOLS[m[1] + "1!"] : null;
  }

  const fmt = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  function nyParts(tsSec) {
    const o = {};
    for (const p of fmt.formatToParts(new Date(tsSec * 1000))) o[p.type] = p.value;
    return { day: o.year + "-" + o.month + "-" + o.day, min: Number(o.hour) * 60 + Number(o.minute), hm: o.hour + ":" + o.minute };
  }

  const price = (n) => n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  /* bars: [{t: unix seconds, o, h, l, c}] oldest first.  nowMs: current time.  Returns a plain object, never throws on odd data. */
  function computeSignal(bars, nowMs) {
    const rth = [];
    for (const b of bars || []) {
      if (!b || [b.o, b.h, b.l, b.c].some((v) => typeof v !== "number" || !isFinite(v))) continue;
      const p = nyParts(b.t);
      if (p.min >= OR_START && p.min < CLOSE_AT) rth.push({ b, day: p.day, min: p.min, hm: p.hm });
    }
    if (!rth.length) return { side: "none", live: false, text: "No cash-session bars found yet." };
    const day = rth[rth.length - 1].day;
    const today = rth.filter((x) => x.day === day);
    const last = today[today.length - 1];
    const live = nowMs - (last.b.t + 300) * 1000 < LIVE_MS;
    const orBars = today.filter((x) => x.min < OR_END);
    const base = { day, live, last: last.b.c, lastTime: last.hm };
    if (last.min < OR_END - 5) {
      const hi = Math.max(...orBars.map((x) => x.b.h)), lo = Math.min(...orBars.map((x) => x.b.l));
      return { ...base, side: "building", orHigh: hi, orLow: lo, text: "Opening range still forming (" + price(lo) + " to " + price(hi) + ")." };
    }
    if (orBars.length < 6) return { ...base, side: "none", text: "Not enough opening bars on the last session to build the range." };
    const orHigh = Math.max(...orBars.map((x) => x.b.h)), orLow = Math.min(...orBars.map((x) => x.b.l));
    const after = today.filter((x) => x.min >= OR_END);
    const state = (c) => (c > orHigh ? "buy" : c < orLow ? "sell" : "wait");
    if (!after.length) return { ...base, side: "wait", orHigh, orLow, since: null, text: "Range set: " + price(orLow) + " to " + price(orHigh) + ". No bar has closed outside it yet." };
    const cur = state(last.b.c);
    let i = after.length - 1;
    while (i > 0 && state(after[i - 1].b.c) === cur) i--;
    const since = after[i].hm;
    if (last.min >= FLAT_AT - 5) return { ...base, side: "flat", orHigh, orLow, since, text: "Session over (flat by 15:55). Last read: " + cur.toUpperCase() + " side of the range." };
    const text = cur === "buy" ? "Closed above the opening-range high " + price(orHigh) + " since " + since + "."
      : cur === "sell" ? "Closed below the opening-range low " + price(orLow) + " since " + since + "."
      : "Inside the opening range " + price(orLow) + " to " + price(orHigh) + ".";
    return { ...base, side: cur, orHigh, orLow, since, text };
  }

  function parseYahoo(json) {
    const r = json && json.chart && json.chart.result && json.chart.result[0];
    if (!r || !r.timestamp || !r.indicators || !r.indicators.quote || !r.indicators.quote[0]) return [];
    const q = r.indicators.quote[0];
    return r.timestamp.map((t, i) => ({ t, o: q.open[i], h: q.high[i], l: q.low[i], c: q.close[i] }));
  }

  const api = { yahooSymbol, computeSignal, parseYahoo, nyParts };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.TVM_SIGNAL = api;
})(typeof self !== "undefined" ? self : this);
