/* Built-in indicator: "Candidate A", the kept gap-up opening-range long (daybot/RULES.md). Read from free delayed 5-minute bars.
   1. GAP: today's 9:30 open must be more than 0.15% above yesterday's 16:00 close, otherwise the rule does not trade today (SKIP).
   2. RANGE: the high of the first 45 minutes (9:30 to 10:15 New York time).
   3. BUY: a 5-minute bar CLOSES above that high, with the close between 10:20 and 14:00. One trade a day.
      Stop = 0.25 x the 14-day average daily range (ATR), at most 125 points below the entry. No target. Out at 15:55.
   Long only. It never shows SELL. It is a plain rule, not advice, and it does not know your account. */
(function (root) {
  "use strict";

  const SYMBOLS = { "MNQ1!": "MNQ=F", "NQ1!": "NQ=F", "MES1!": "MES=F", "ES1!": "ES=F", "YM1!": "YM=F", "MYM1!": "MYM=F", "RTY1!": "RTY=F", "M2K1!": "M2K=F" };
  const OR_START = 9 * 60 + 30, OR_END = 10 * 60 + 15, LAST_ENTRY = 14 * 60, FLAT_AT = 15 * 60 + 55, CLOSE_AT = 16 * 60;
  const GAP_MIN = 0.0015, ATR_MULT = 0.25, STOP_CAP = 125, ATR_N = 14;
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

  /* bars: [{t: unix seconds, o, h, l, c}] oldest first (about a month of 5-minute bars).  nowMs: current time.  Never throws on odd data. */
  function computeSignal(bars, nowMs) {
    const rth = [];
    for (const b of bars || []) {
      if (!b || [b.o, b.h, b.l, b.c].some((v) => typeof v !== "number" || !isFinite(v))) continue;
      const p = nyParts(b.t);
      if (p.min >= OR_START && p.min < CLOSE_AT) rth.push({ b, day: p.day, min: p.min, hm: p.hm });
    }
    if (!rth.length) return { side: "none", live: false, text: "No cash-session bars found yet." };
    const byDay = new Map();
    for (const x of rth) { if (!byDay.has(x.day)) byDay.set(x.day, []); byDay.get(x.day).push(x); }
    const days = [...byDay.keys()].sort();
    const day = days[days.length - 1], today = byDay.get(day), last = today[today.length - 1];
    const live = nowMs - (last.b.t + 300) * 1000 < LIVE_MS;
    const base = { day, live, last: last.b.c, lastTime: last.hm };
    const prior = days.slice(0, -1).map((d) => {
      const r = byDay.get(d);
      return { h: Math.max(...r.map((x) => x.b.h)), l: Math.min(...r.map((x) => x.b.l)), c: r[r.length - 1].b.c };
    });
    if (prior.length < ATR_N + 1) return { ...base, side: "none", text: "Needs about " + (ATR_N + 1) + " earlier sessions of bars to size the stop; only " + prior.length + " found." };
    const pc = prior[prior.length - 1].c;
    const tr = prior.slice(1).map((d, k) => Math.max(d.h - d.l, Math.abs(d.h - prior[k].c), Math.abs(d.l - prior[k].c)));
    const atr = tr.slice(-ATR_N).reduce((a, v) => a + v, 0) / ATR_N;
    const open = today[0].b.o, gap = (open - pc) / pc;
    base.gap = gap; base.atr = atr;
    const pct = (gap * 100).toFixed(2) + "%";
    if (gap <= GAP_MIN) return { ...base, side: "skip", text: "No trade today: the open is " + pct + " versus yesterday's close, and the rule needs a gap up of more than 0.15%." };
    const orBars = today.filter((x) => x.min < OR_END);
    const orHigh = Math.max(...orBars.map((x) => x.b.h));
    if (last.min < OR_END - 5) return { ...base, side: "building", orHigh, text: "Gap up " + pct + ". Opening range still forming (high so far " + price(orHigh) + ")." };
    if (orBars.length < 6) return { ...base, side: "none", text: "Not enough opening bars on the last session to build the range." };
    const stopPts = Math.min(ATR_MULT * atr, STOP_CAP);
    const after = today.filter((x) => x.min >= OR_END);
    const trig = after.find((x) => x.min + 5 >= 10 * 60 + 20 && x.min + 5 <= LAST_ENTRY && x.b.c > orHigh);   // the bar's CLOSE time is min + 5
    if (trig) {
      const entry = trig.b.c, stop = entry - stopPts, cm = trig.min + 5, at = String(Math.floor(cm / 60)).padStart(2, "0") + ":" + String(cm % 60).padStart(2, "0");   // the bar closed 5 minutes after it started
      const out = after.find((x) => x.min > trig.min && x.b.l <= stop);
      if (last.min >= FLAT_AT - 5) return { ...base, side: "flat", orHigh, entry, stop, text: "Session over (out at 15:55). Today's long came in at " + price(entry) + " at " + at + (out ? " and was stopped at " + price(stop) + "." : ".") };
      if (out) return { ...base, side: "skip", orHigh, entry, stop, text: "Stopped out: price hit " + price(stop) + " at " + out.hm + ". One trade a day, so the rule is done." };
      return { ...base, side: "buy", orHigh, entry, stop, since: at, text: "Gap up " + pct + ". Closed above the opening-range high " + price(orHigh) + " at " + at + ". Entry about " + price(entry) + ", stop " + price(stop) + " (" + stopPts.toFixed(1) + " pts), out at 15:55. No target." };
    }
    if (last.min + 5 > LAST_ENTRY) return { ...base, side: "skip", orHigh, text: "No entry today: no 5-minute close above " + price(orHigh) + " before 14:00." };
    return { ...base, side: "wait", orHigh, text: "Gap up " + pct + ". Waiting for a 5-minute close above the opening-range high " + price(orHigh) + " (until 14:00)." };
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
