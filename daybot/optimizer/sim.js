/* MFFU $25K Builder simulator on REAL MNQ trade sequences (daybot/trade_log.json). Works in the browser and in node.
   Rules: eval target 1,500 / EOD trailing floor -1,000 locking at +100 / soft pause -600 per day / max 20 micros / no eval consistency.
   Funded: same floor, payout when balance >= 1,100 buffer + 250, 2 trading days per cycle, best day <= 50% of cycle profit, max 1,000 per payout, 80% to you, 5 payouts max. */
(function (root) {
  "use strict";
  const PAUSE = 600, MLL = 1000, LOCK = 100, TARGET = 1500, BUF = 1100, NET = 250, CAPPAY = 1000, SPLIT = 0.8, PCONS = 0.5, MINDAYS = 2, MAXPAY = 5, KMAX = 20, WORST = 1.3;
  const HORIZON = 504, STEP = 3;

  const DEFAULTS = {
    dir: "L", gap: 0.0015, atrMax: null, atrMode: "scale",        // atrMax in stop points (0.25 ATR); null = no ceiling
    g1frac: 0.6, g1max: 10, g2pct: 0.4, g2max: 6,
    comm: 1.24, slipTicks: 1, doubleHighAtr: true, highAtr: 1.25, slipMult: 1,
    sub: 150, activation: 0, giveUp: 126, horizon: HORIZON, winMinus: 0
  };

  function hash(i) { let x = (i + 1) * 2654435761 >>> 0; x ^= x >>> 15; x = Math.imul(x, 2246822519) >>> 0; x ^= x >>> 13; return (x >>> 0) / 4294967296; }

  function variantKey(c) {
    const cap = c.atrMax && c.atrMode === "scale" ? c.atrMax : "none";
    return c.dir + "|" + (c.dir === "SYM" || c.dir === "FSYM" ? "na" : c.gap.toFixed(4)) + "|" + cap;
  }

  /* trades for a config, all money per ONE micro contract */
  function buildTrades(log, c) {
    const v = log.variants[variantKey(c)];
    if (!v) throw new Error("no variant " + variantKey(c));
    const n = v.day.length, day = [], pnl = [], risk = [], mae = [], side = [];
    for (let i = 0; i < n; i++) {
      if (c.atrMax && c.atrMode === "gate" && v.sdr[i] / 4 > c.atrMax) continue;
      const hi = c.doubleHighAtr && v.rel[i] / 100 > c.highAtr ? 2 : 1;
      const slip = c.slipTicks * 0.25 * hi * c.slipMult;
      const net = v.g[i] / 4 - 2 * slip - c.comm / 2;                      // points per contract after both slips and the commission
      const rk = (v.sd[i] / 4) * 2 + 4 * slip + c.comm;                    // dollars lost at the stop, costs included
      let m = v.mae[i] / 4 + (slip - 0.25) + (c.comm / 2 - 0.62) / 2;
      m = Math.max(m, -net);
      day.push(v.day[i]); pnl.push(net * 2); risk.push(rk); mae.push(m * 2); side.push(v.side[i]);
    }
    let wins = 0, lossSum = 0, losses = 0;
    for (let i = 0; i < pnl.length; i++) { if (pnl[i] > 0) wins++; else { losses++; lossSum += -pnl[i] / risk[i]; } }
    const winRate = pnl.length ? wins / pnl.length : 0, avgLossR = losses ? lossSum / losses : 0.9;
    if (c.winMinus > 0 && winRate > 0) {                                  // stress: turn a share of winners into average losers (nested: more stress flips a superset)
      const q = (c.winMinus / 100) / winRate;
      for (let i = 0; i < pnl.length; i++) if (pnl[i] > 0 && hash(i) < q) { pnl[i] = -avgLossR * risk[i]; mae[i] = Math.max(mae[i], -pnl[i]); }
    }
    return { day: Int32Array.from(day), pnl: Float64Array.from(pnl), risk: Float64Array.from(risk), mae: Float64Array.from(mae), n: day.length, winRate, side };
  }

  function firstIndex(T, S) {                                             // first trade at session >= d
    const f = new Int32Array(S + 2); let j = 0;
    for (let d = 0; d <= S + 1; d++) { while (j < T.n && T.day[j] < d) j++; f[d] = j; }
    return f;
  }

  function dayResult(bal, floor, c, T, j) {
    const m = c * T.mae[j], cushion = bal - floor;
    if (cushion <= PAUSE) { if (m >= cushion) return null; }
    else if (m >= PAUSE) return -PAUSE;
    return c * T.pnl[j];
  }

  function attempt(T, first, S, d0, c) {
    const dend = Math.min(d0 + c.horizon, S), giveEnd = Math.min(d0 + c.giveUp, dend);
    const r = { status: "open", passSess: -1, evSess: 0, paid: 0, payouts: 0, fundBlown: false, pays: [], cost: 0, censored: d0 + c.horizon > S };
    let bal = 0, peak = 0, floor = -MLL, j = first[d0];
    let endEval = giveEnd - d0;
    for (; j < T.n && T.day[j] < giveEnd; j++) {
      const cushion = bal - floor;
      const k = Math.min(c.g1max, KMAX, Math.floor(Math.min(c.g1frac * cushion, 540) / (WORST * T.risk[j])));
      if (k < 1) continue;
      const pl = dayResult(bal, floor, k, T, j);
      if (pl === null) { r.status = "blown"; endEval = T.day[j] - d0 + 1; break; }
      bal += pl;
      if (bal > peak) { peak = bal; floor = Math.min(peak - MLL, LOCK); }
      if (bal >= TARGET) { r.status = "pass"; r.passSess = T.day[j] - d0 + 1; endEval = r.passSess; j++; break; }
    }
    if (r.status === "open" && giveEnd < dend) r.status = "gaveUp";
    r.evSess = endEval;
    r.cost = c.activation + c.sub * Math.max(1, Math.ceil(endEval / 21));
    if (r.status !== "pass") return r;
    bal = 0; peak = 0; floor = -MLL; let cycP = 0, cycB = 0, cycD = 0, after = 0;
    for (; j < T.n && T.day[j] < dend; j++) {
      const cushion = bal - floor;
      let k = Math.floor((c.g2pct * cushion) / (WORST * T.risk[j]));
      if (k < 1 && cushion > WORST * T.risk[j]) k = 1;                    // one worst-case loss can never reach the floor: allow the minimum size
      k = Math.min(k, c.g2max, KMAX);
      if (k < 1) continue;
      const pl = dayResult(bal, floor, k, T, j);
      if (pl === null) { r.fundBlown = true; return r; }
      bal += pl; cycP += pl; cycD++; if (pl > cycB) cycB = pl;
      if (bal > peak) { peak = bal; floor = Math.min(peak - MLL, LOCK); }
      const avail = bal - BUF, need = r.payouts === 0 ? avail : bal - after;
      if (avail >= NET && need >= NET && cycD >= MINDAYS && cycP > 0 && cycB <= PCONS * cycP) {
        const pay = Math.min(avail, CAPPAY); bal -= pay; after = bal; r.paid += pay * SPLIT; r.payouts++; r.pays.push([T.day[j], Math.round(pay), Math.round(pay * SPLIT)]); cycP = 0; cycB = 0; cycD = 0;
        if (r.payouts >= MAXPAY) return r;
      }
    }
    return r;
  }

  function eras(log) {
    const days = log.days, S = days.length, idx = (d) => { let i = 0; while (i < S && days[i] < d) i++; return i; };
    const a = idx("2024-01-01"), b = idx("2025-12-01");
    return { S, is: [0, a], reg: [a, b], hold: [b, S - 21], all: [0, b] };
  }

  function evaluate(T, first, S, range, c, step) {
    const res = []; step = step || STEP;
    for (let d0 = range[0]; d0 < range[1]; d0 += step) res.push(attempt(T, first, S, d0, c));
    return summarize(res);
  }

  function summarize(res) {
    const n = res.length; if (!n) return { n: 0, ev: 0, pass: 0, blown: 0, medPass: NaN, fundBlow: 0, paidOfPass: 0, censored: 0, payouts: 0, gaveUp: 0 };
    let pass = 0, blown = 0, gave = 0, paid = 0, cost = 0, fb = 0, paidAny = 0, cens = 0, pay = 0; const ps = [];
    for (const r of res) {
      cost += r.cost; paid += r.paid; pay += r.payouts; if (r.censored) cens++;
      if (r.status === "pass") { pass++; ps.push(r.passSess); if (r.fundBlown) fb++; if (r.payouts > 0) paidAny++; } else if (r.status === "blown") blown++; else if (r.status === "gaveUp") gave++;
    }
    ps.sort((a, b) => a - b);
    return { n, ev: (paid - cost) / n, pass: pass / n, blown: blown / n, gaveUp: gave / n, medPass: ps.length ? ps[Math.floor(ps.length / 2)] : NaN, fundBlow: pass ? fb / pass : 0, paidOfPass: pass ? paidAny / pass : 0, censored: cens / n, payouts: pass ? pay / pass : 0, avgCost: cost / n, avgPaid: paid / n };
  }

  function runConfig(log, c0, e) {
    const c = Object.assign({}, DEFAULTS, c0), E = e || eras(log), T = buildTrades(log, c), first = firstIndex(T, E.S);
    return { is: evaluate(T, first, E.S, E.is, c), reg: evaluate(T, first, E.S, E.reg, c), hold: evaluate(T, first, E.S, E.hold, c), trades: T.n, winRate: T.winRate };
  }

  function evOn(log, c0, range, E) {
    const c = Object.assign({}, DEFAULTS, c0), T = buildTrades(log, c), first = firstIndex(T, E.S);
    return evaluate(T, first, E.S, range, c, 3);
  }

  /* overfit verdict: out-of-sample EV more than 30% below in-sample EV */
  function verdict(isEv, oosEv) {
    if (isEv <= 0) return oosEv > 0 ? "ok" : "weak";
    return oosEv < 0.7 * isEv ? "overfit" : "ok";
  }

  const GRID = (function () {
    const g = [], combos = [];
    for (const dir of ["L", "LS"]) for (const gap of [0.0005, 0.001, 0.0015, 0.0025]) combos.push([dir, gap]);
    combos.push(["SYM", 0]);
    for (const [dir, gap] of combos)
      for (const [atrMax, atrMode] of [[null, "scale"], [125, "gate"], [125, "scale"], [100, "gate"], [100, "scale"]])
        for (const g1frac of [0.4, 0.6, 0.8, 1.0]) for (const g2pct of [0.25, 0.4, 0.6]) g.push({ dir, gap, atrMax, atrMode, g1frac, g2pct, g1max: 20 });
    return g;
  })();

  const tick = () => new Promise((r) => setTimeout(r, 0));

  /* Walk-forward: for each test year, choose the config on the 3 prior years of start dates only (score = the worse of base and stressed EV), then test it on the test year. The holdout is never read. */
  async function walkForward(log, base, onProgress) {
    const E = eras(log), days = log.days, S = E.S, yr = (y) => { let i = 0; while (i < S && days[i] < y + "-01-01") i++; return i; };
    const folds = []; const cache = new Map();
    const getT = (cfg) => { const k = JSON.stringify(cfg); if (!cache.has(k)) { const c = Object.assign({}, DEFAULTS, base, cfg), T = buildTrades(log, c), s = Object.assign({}, c, { winMinus: 5, slipMult: 2 * c.slipMult }), Ts = buildTrades(log, s); cache.set(k, { c, T, first: firstIndex(T, S), s, Ts, firstS: firstIndex(Ts, S) }); } return cache.get(k); };
    const years = [2019, 2020, 2021, 2022, 2023, 2024, 2025];
    for (let fi = 0; fi < years.length; fi++) {
      const y = years[fi], tr = [yr(y - 3), yr(y)], te = [yr(y), Math.min(yr(y + 1), E.hold[0])];
      let best = null;
      for (let gi = 0; gi < GRID.length; gi++) {
        const o = getT(GRID[gi]);
        const a = evaluate(o.T, o.first, S, tr, o.c, 6), s = evaluate(o.Ts, o.firstS, S, tr, o.s, 6), score = Math.min(a.ev, s.ev);
        if (!best || score > best.score) best = { cfg: GRID[gi], score, isEv: a.ev, stressEv: s.ev, is: a };
        if (gi % 40 === 39) { if (onProgress) onProgress((fi + gi / GRID.length) / years.length); await tick(); }
      }
      const o = getT(best.cfg), oos = evaluate(o.T, o.first, S, te, o.c, 3);
      folds.push({ year: y, cfg: best.cfg, isEv: best.isEv, stressEv: best.stressEv, oosEv: oos.ev, oos, verdict: verdict(best.isEv, oos.ev) });
    }
    if (onProgress) onProgress(1);
    const mIs = folds.reduce((s, f) => s + f.isEv, 0) / folds.length, mOos = folds.reduce((s, f) => s + f.oosEv, 0) / folds.length;
    // final pick: the same search over the last three years before the locked holdout
    let fin = null; const tr = [yr(2022) + 0, E.hold[0]];
    for (const cfg of GRID) { const o = getT(cfg), a = evaluate(o.T, o.first, S, tr, o.c, 6), s = evaluate(o.Ts, o.firstS, S, tr, o.s, 6), sc = Math.min(a.ev, s.ev); if (!fin || sc > fin.score) fin = { cfg, score: sc, isEv: a.ev, stressEv: s.ev }; }
    const stable = new Set(folds.map((f) => JSON.stringify(f.cfg))).size;
    return { folds, meanIs: mIs, meanOos: mOos, verdict: verdict(mIs, mOos), final: fin, distinctChoices: stable, gridSize: GRID.length };
  }

  const api = { DEFAULTS, GRID, buildTrades, firstIndex, attempt, evaluate, runConfig, evOn, eras, verdict, walkForward, variantKey, summarize };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.BSIM = api;
})(typeof self !== "undefined" ? self : this);
