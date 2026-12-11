#!/usr/bin/env python3
"""Two checks on candidate A suggested by awesome-claude-trading (docs/external/awesome-claude-trading):

1. BETA / TIMING (backtesting/pitfalls.md #11 "hidden leverage and beta"): A only buys, in a bull decade. How much of its profit
   is just being long Nasdaq on gap-up days, and how much is the breakout timing?  Baselines use the SAME days, stop (0.25 ATR),
   exit (15:55) and costs; only the entry rule changes.
2. TREND FILTER (strategies/multi-asset/trend-filter-asset-allocation.md, time-series-momentum.md): take A's trades only while NQ is in
   an uptrend. Three rules, all fixed in advance from those pages (no tuning): prior close above its 10-month (210-session) average,
   above its 200-day average, or above its close 12 months (252 sessions) ago.
    python backtest/beta_trend.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M, prop_mffu25 as X

A = np.array([0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0], float)
W, TF, T1, SK = 45, 5, 270, 0.25
PL = np.array(X.PLANS["Rapid 25K (intraday funded)"], float)


def trade_from(P, d, f):
    """long 1 MNQ entered at the open of minute f, stop 0.25 ATR, exit 15:55 - the same fills and costs as the miner. returns ($, R)"""
    O, L = P["O"], P["L"]; sd = SK * P["atr"][d]
    ent = O[d, f] + M.SLIP; stop = ent - sd; ex = None
    for j in range(f, M.SLOT_END):
        if L[d, j] <= stop: ex = min(stop, O[d, j]) - M.SLIP; break
    if ex is None: ex = O[d, M.SLOT_END] - M.SLIP
    pts = (ex - ent) - M.FEE_PTS
    return pts * 2.0, pts / sd


def a_trades(P):
    """A's trades re-derived with their entry minute (checked against the numba simulator on every trade)"""
    H, C, F = P["H"], P["C"], P["F"]; out = {}
    for d in range(len(P["atr"])):
        if not F[1, d] or SK * P["atr"][d] < 2.0: continue
        hi = H[d, :W].max(); m = TF * ((W + TF) // TF)
        while m <= T1 and m - 1 < M.SLOT_END - 6:
            if C[d, m - 1] > hi: out[d] = m; break
            m += TF
    return out


def stats(usd, R):
    usd, R = np.asarray(usd), np.asarray(R)
    if len(usd) == 0: return dict(n=0, usd=0.0, R=np.nan, pf=np.nan)
    return dict(n=len(usd), usd=usd.sum(), R=R.mean(), pf=usd[usd > 0].sum() / max(-usd[usd < 0].sum(), 1e-9))


def part1(D, P, arr):
    yrs = P["years"]; S = len(yrs)
    has, pnl = X.paths(A, P, arr)[:2]
    at = a_trades(P)
    assert sorted(at) == list(np.where(has)[0]), "entry days differ from the simulator"
    rows = {d: trade_from(P, d, f) for d, f in at.items()}
    assert all(abs(rows[d][0] - pnl[d]) < 1e-6 for d in rows), "A's re-derived trades differ from the simulator"
    days = np.array(sorted(at)); a_usd = np.array([rows[d][0] for d in days]); a_R = np.array([rows[d][1] for d in days])
    gap = P["F"][1] & (SK * P["atr"] >= 2.0)
    gdays = np.where(gap)[0]
    every = np.where(P["F"][0] & (SK * P["atr"] >= 2.0))[0]
    b1 = [trade_from(P, d, 50) for d in gdays]                                         # 10:20 on every gap-up day
    b3 = [trade_from(P, d, 50) for d in every]                                         # 10:20 on every day
    # FAIR timing baseline (no future information): every gap-up day, a random entry minute inside A's window (10:20-14:00), 300 draws.
    # (A's own days are NOT a fair sample: whether a day breaks out is only known later that day.)
    rng = np.random.default_rng(7); draws = []
    for _ in range(300):
        x = [trade_from(P, d, int(rng.integers(50, T1 + 1))) for d in gdays]
        u = np.array([v[0] for v in x]); r = np.array([v[1] for v in x])
        draws.append((u.sum(), r.mean()))
    draws = np.array(draws)
    print("=" * 100); print("1. BETA / TIMING CHECK  (same stop 0.25 ATR, exit 15:55, costs; only the entry rule differs)"); print("=" * 100)
    tab = [("A (break of the 45-min high, gap-up days)", stats(a_usd, a_R)),
           ("buy 10:20 on EVERY gap-up day", stats(*zip(*b1))),
           ("buy 10:20 on every day (pure long exposure)", stats(*zip(*b3)))]
    for name, s_ in tab:
        print("  %-50s trades %4d  net $%7.0f  avg %+.3f R  PF %.2f" % (name, s_["n"], s_["usd"], s_["R"], s_["pf"]))
    print("  %-50s trades %4d  net $%7.0f  avg %+.3f R   (300 draws; best draw %+.3f R)" % (
        "random entry minute, every gap-up day (10:20-14:00)", len(gdays), draws[:, 0].mean(), draws[:, 1].mean(), draws[:, 1].max()))
    print("  A's edge per trade over the best fair baseline: %+.3f R; A beats %.0f%% of the random-timing draws on R per trade" % (
        a_R.mean() - max(draws[:, 1].mean(), stats(*zip(*b1))["R"]), 100 * (draws[:, 1] < a_R.mean()).mean()))
    for nm, lo, hi in (("2016-20", 0, 2020), ("2021-23", 2021, 2023), ("2024-26", 2024, 2100)):
        ma = (yrs[days] >= lo) & (yrs[days] <= hi); mg = (yrs[gdays] >= lo) & (yrs[gdays] <= hi); me = (yrs[every] >= lo) & (yrs[every] <= hi)
        print("  %s: A %+.3f R (n=%d) | 10:20 every gap-up day %+.3f R (n=%d) | 10:20 every day %+.3f R" % (
            nm, a_R[ma].mean(), ma.sum(), np.mean([b1[i][1] for i in np.where(mg)[0]]), mg.sum(), np.mean([b3[i][1] for i in np.where(me)[0]])))
    O = P["O"]; up = np.array([(O[d, M.SLOT_END] - O[d, 0]) > 0 for d in days])
    print("  note: %.0f%% of A's days closed above the open (54%% of all gap-up days) - by construction, since A needs the price to rise first;" % (100 * up.mean()))
    print("        so a regression of A on the same day's move says nothing about edge. The fair test is the baselines above.")
    return days


def trend_rows(D, P):
    c = pd.Series(D["d_close"]); pc = P["pc"]
    sma210 = c.rolling(210).mean().shift(1).to_numpy(); sma200 = c.rolling(200).mean().shift(1).to_numpy(); c252 = c.shift(253).to_numpy()
    with np.errstate(invalid="ignore"):
        return {"no filter (A as is)": np.ones(len(pc), bool), "prior close > 10-month (210d) average": pc > sma210,
                "prior close > 200-day average": pc > sma200, "12-month momentum > 0 (close > close 252d ago)": pc > c252}


def part2(D, P, arr, mkt="NQ"):
    yrs = P["years"]; S = len(yrs); cal = X.cal_days(D) if mkt == "NQ" else None
    tr = trend_rows(D, P); names = list(tr)
    F2 = np.vstack([P["F"][1] & tr[k] for k in names] + [P["F"][1] & ~tr[k] for k in names[1:]])
    arr2 = list(arr); arr2[-1] = F2
    print("\n" + "=" * 100); print("2. TREND FILTER on %s  (rules fixed in advance from the repo's trend pages; nothing tuned)" % mkt); print("=" * 100)
    s24 = int(np.argmax(yrs >= 2024)); st_all = np.arange(0, S - 504 + 1, 5); st24 = np.arange(s24, S - 504 + 1, 5)
    out = {}
    for i, k in enumerate(names + ["  removed by: " + n for n in names[1:]]):
        p = A.copy(); p[9] = i
        has, pnl, nb, b, w = X.paths(p, P, arr2)
        with np.errstate(invalid="ignore", divide="ignore"):
            R = np.where(has, pnl / (SK * P["atr"] * 2.0), np.nan)
        line = "  %-52s" % k
        for nm, m in (("16-20", yrs <= 2020), ("21-23", (yrs >= 2021) & (yrs <= 2023)), ("24-26", yrs >= 2024)):
            x = R[m & has]; line += " | %s n%3d %+.3fR" % (nm, len(x), x.mean() if len(x) else np.nan)
        d = np.where(has, pnl, 0.0); eq = np.cumsum(d); dd = (np.maximum.accumulate(eq) - eq).max()
        line += " | $%6.0f DD $%4.0f" % (d.sum(), dd)
        if mkt == "NQ" and not k.startswith("  removed"):
            acc = []
            for st in (st_all, st24):
                r = np.array([(x[1], x[6], x[4] >= 0, (x[4] - s) if x[4] >= 0 else -1) for s in st
                              for x in [X.life(int(s), int(min(s + 504, S)), PL, has, nb, b, w, pnl, cal, True, True, 109.0, np.ones(S), np.array([0., 30., 3., 1.]))]], float)
                acc.append((r[:, 2].mean(), ((r[:, 3] >= 0) & (r[:, 3] <= 252)).mean(), (r[:, 0] - r[:, 1]).mean()))
            line += " | accts all: paid %3.0f%% 1y %3.0f%% net $%5.0f | 2024+: paid %3.0f%% net $%5.0f" % (100 * acc[0][0], 100 * acc[0][1], acc[0][2], 100 * acc[1][0], acc[1][2])
        print(line)
        out[k] = has
    off = {k: (~tr[k] & P["F"][1]).sum() for k in names[1:]}
    print("  gap-up days the filters switch off: " + ", ".join("%s %d" % (k.split(" (")[0].split(">")[-1].strip()[:22], v) for k, v in off.items()))
    return out


def main():
    D, P, arr = X.build()
    part1(D, P, arr)
    part2(D, P, arr, "NQ")
    De = data1m.build(path="data/ES_1m.parquet", cache="backtest/out/es1m_x4_sessions.npz", scale=4.0); Pe = M.prep(De)
    arre = [Pe[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
    part2(De, Pe, arre, "ES x4")


if __name__ == "__main__":
    main()
