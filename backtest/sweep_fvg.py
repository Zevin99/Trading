#!/usr/bin/env python3
"""Does "sell-side liquidity sweep + bullish fair value gap" (the pattern the chart mascot is told to find) have an edge on NQ?

The video behind this ("First Claude to bottom tick NQ") gives no rules, so this tests the CONCEPT it sells, with rules
fixed in advance from the usual definitions, on 5-minute bars built from the 1-minute history:

  level      prior-day low, overnight low, or the session low so far (not counting the last 3 bars)
  sweep      a 5-minute bar whose low is BELOW the level and whose close is back ABOVE it
  bullish FVG  three consecutive bars where high[k-2] < low[k]   (a gap the middle bar left behind)
  trigger    an FVG completes within `WAIT` bars after the sweep bar (09:45-15:00 ET)
  entry      next minute's open + 1 tick, long    stop  sweep low - 1 tick   exit  target R or 15:55
  costs      1 tick each way + $1.24 round turn on 1 MNQ ($2 / point); stops fill a tick worse and win same-minute ties

Controls on the same days: the sweep WITHOUT the gap, and a long at a random minute with the same stop distance.
Plus "bottom-tick accuracy": how often the swept low turns out to be the low of the day, against the base rate.
    python backtest/sweep_fvg.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import data1m, prop_mffu25 as X, miner100k as M

TICK, SLIP, FEE = 0.25, 0.25, 0.62
WAIT = 3                      # bars after the sweep within which the FVG must complete
LAST_ENTRY = 270              # minutes after 09:30 (14:00)
FIRST_BAR = 3                 # no sweep before 09:45
END = 385
MAXSTOP_ATR = 1.0
MINSTOP = 2.0


def bars5(P, d):
    o = P["O"][d].reshape(78, 5); h = P["H"][d].reshape(78, 5); l = P["L"][d].reshape(78, 5); c = P["C"][d].reshape(78, 5)
    return o[:, 0], h.max(1), l.min(1), c[:, -1]


def exit_trade(P, d, f, ent, stop, tgt):
    """1-minute exit from minute f. returns net points"""
    O, H, L = P["O"][d], P["H"][d], P["L"][d]
    for j in range(f, END):
        if L[j] <= stop:
            return (min(stop, O[j]) - SLIP) - ent - FEE
        if tgt is not None and H[j] >= tgt:
            return tgt - ent - FEE
    return (O[END] - SLIP) - ent - FEE


def day_trades(P, d, need_fvg=True, rng=None, rand_entry=False):
    """one long trade per day at most: the first qualifying (sweep [+ FVG]) setup. returns (trade dict) or None"""
    atr = P["atr"][d]
    if not P["valid"][d] or not np.isfinite(atr) or atr <= 1:
        return None
    o, h, l, c = bars5(P, d)
    levels_static = [x for x in (P["pdl"][d], P["on_l"][d]) if np.isfinite(x)]
    for i in range(FIRST_BAR, 78):
        if i * 5 > LAST_ENTRY:
            break
        lv = list(levels_static)
        if i > 3:
            lv.append(l[:i - 3].min())                        # session low so far, excluding the last 3 bars
        hit = [v for v in lv if l[i] < v and c[i] > v]
        if not hit:
            continue
        sweep_low = l[i]
        k_end = i
        if need_fvg:
            k_end = None
            for k in range(i + 1, min(i + WAIT, 77) + 1):
                if k - 2 >= 0 and h[k - 2] < l[k]:           # bullish gap completes on bar k
                    k_end = k
                    break
            if k_end is None:
                continue
        f = (k_end + 1) * 5                                    # next minute after the signal bar closes
        if f >= END - 5 or f > LAST_ENTRY + 5:
            continue
        ent = P["O"][d][f] + SLIP
        if rand_entry:                                         # control: same stop distance, random minute
            f = int(rng.integers(50, LAST_ENTRY + 1)); ent = P["O"][d][f] + SLIP
        stop = sweep_low - TICK if not rand_entry else ent - max(ent - (sweep_low - TICK), MINSTOP)
        sd = ent - stop
        if sd < MINSTOP or sd > MAXSTOP_ATR * atr:
            continue
        return dict(d=d, f=f, ent=ent, stop=stop, sd=sd, sweep_low=sweep_low, sweep_bar=i)
    return None


def stats(R, usd):
    R, usd = np.asarray(R), np.asarray(usd)
    if len(R) == 0:
        return "no trades"
    pf = usd[usd > 0].sum() / max(-usd[usd < 0].sum(), 1e-9)
    return "n %4d | avg %+.3f R | PF %.2f | win %2.0f%% | net $%7.0f" % (len(R), R.mean(), pf, 100 * (R > 0).mean(), usd.sum())


def run(name, P, tgts=(None, 1.0, 2.0)):
    yrs = P["years"]; S = len(yrs)
    print("\n" + "=" * 112)
    print(name)
    print("=" * 112)
    rng = np.random.default_rng(11)
    arms = {"sweep + bullish FVG (the pattern)": dict(need_fvg=True), "sweep only (no gap), control": dict(need_fvg=False),
            "same stop, RANDOM entry minute, control": dict(need_fvg=True, rand_entry=True)}
    store = {}
    for label, kw in arms.items():
        trades = [t for t in (day_trades(P, d, rng=rng, **kw) for d in range(S)) if t]
        store[label] = trades
    for tgt_r in tgts:
        print("\n  exit: %s" % ("hold to 15:55 (stop only)" if tgt_r is None else "%.0fR target or the stop" % tgt_r))
        for label, trades in store.items():
            R, U = [], []
            for t in trades:
                tgt = None if tgt_r is None else t["ent"] + tgt_r * t["sd"]
                pts = exit_trade(P, t["d"], t["f"], t["ent"], t["stop"], tgt)
                R.append(pts / t["sd"]); U.append(pts * 2.0)
            R, U = np.array(R), np.array(U); y = np.array([yrs[t["d"]] for t in trades])
            print("    %-42s %s" % (label, stats(R, U)))
            if label.startswith("sweep + bullish") and len(R):
                for nm, m in (("2016-20", y <= 2020), ("2021-23", (y >= 2021) & (y <= 2023)), ("2024-26", y >= 2024)):
                    print("       %-40s %s" % (nm, stats(R[m], U[m])))
    # bottom-tick accuracy: is the swept low the low of the day (or close to it)?
    tr = store["sweep + bullish FVG (the pattern)"]
    if tr:
        gaps = []
        for t in tr:
            d = t["d"]; dlow = P["L"][d][:END].min(); gaps.append((t["sweep_low"] - dlow) / P["atr"][d])
        gaps = np.array(gaps)
        # base rate: a random 5-minute bar's low vs the day's low, same window
        base = []
        for t in tr:
            d = t["d"]; o, h, l, c = bars5(P, d); b = int(rng.integers(FIRST_BAR, 54)); base.append((l[b] - P["L"][d][:END].min()) / P["atr"][d])
        base = np.array(base)
        print("\n  'bottom tick' accuracy over %d signals (swept low vs the day's final low, in units of daily ATR):" % len(tr))
        exact = np.mean([(t["sweep_low"] - P["L"][t["d"]][:END].min()) <= TICK for t in tr])
        base_exact = np.mean([(b * P["atr"][t["d"]]) <= TICK for b, t in zip(base, tr)])
        print("    swept low IS the day's low (within 1 tick)  : %4.1f%%   random 5-min bar's low: %4.1f%%" % (100 * exact, 100 * base_exact))
        for q in (0.05, 0.10, 0.25):
            print("    within %.2f ATR of the day's low            : %4.1f%%   random 5-min bar's low: %4.1f%%" % (q, 100 * (gaps <= q).mean(), 100 * (base <= q).mean()))
        print("    median distance to the day's low            : %.2f ATR  (random bar: %.2f ATR)" % (np.median(gaps), np.median(base)))


def main():
    D, P, arr = X.build()
    run("NQ (MNQ price), 2016-2026, 5-minute bars, 1-minute exits", P)
    De = data1m.build(path="data/ES_1m.parquet", cache="backtest/out/es1m_x4_sessions.npz", scale=4.0)
    run("ES x4 (a second market, same rules), 2016-2026", M.prep(De))


if __name__ == "__main__":
    main()
