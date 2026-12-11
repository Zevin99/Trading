#!/usr/bin/env python3
"""Evaluate the candidate(s) from the plateau the 100k search found, in dollars at 1 MNQ, by year, and on MFFU-25K-style prop rules.

    python backtest/candidate100k.py
CAP = skip a trade when ONE contract's stop would risk more than this many dollars (a 25K prop account cannot carry big stops).
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M

D = data1m.build(); P = M.prep(D); yrs = P["years"]; days = D["days"]
arr = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
S = len(yrs)
CANDS = {   # kind a1 W TF t0 t1 dmode fade kth filt skind stop_k target_r hold seed
    "A  gap-up ORB45, 5m close, to 12:30..14:00, stop 0.25 ATR, hold to close": [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0],
    "B  gap-up ORB45, 5m close, stop 0.40 ATR, hold to close":                   [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.40, 0, 0, 0],
    "C  gap-up ORB60, 15m close, stop 0.25 ATR, hold to close":                  [0, 0, 60, 15, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0],
    "D  gap-up ORB30, 5m close, stop 0.25 ATR, 3R target, hold to close":        [0, 0, 30, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 3, 0, 0],
    "E  overnight-up ORB45, 5m close, stop 0.25 ATR, hold to close":             [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 15, 0, 0.25, 0, 0, 0],
}


def run(p):
    R = np.full((1, S), np.nan); M.run_batch(np.array([p], float), *arr, np.ones((1, S)), R); return R[0]


def dollars(p, R, cap=None):
    sd = p[11] * P["atr"]                                   # stop distance in points (skind 0)
    usd = R * sd * 2.0                                      # net $ at 1 MNQ (fees and slippage are already inside R)
    risk = sd * 2.0
    if cap is not None: usd = np.where(risk <= cap, usd, np.nan)
    return usd, risk


def stats(x):
    x = x[~np.isnan(x)]
    if len(x) < 5: return None
    w = x[x > 0].sum(); l = -x[x < 0].sum(); eq = np.cumsum(x); dd = (np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max()
    return dict(n=len(x), net=x.sum(), avg=x.mean(), win=100 * (x > 0).mean(), pf=w / l if l else 9.9, dd=dd, worst=x.min(), t=x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if x.std() > 0 else 0)


def line(lab, s): return "  %-14s n=%4d  net $%7.0f  avg $%6.1f  win %4.1f%%  PF %.2f  t %.2f  maxDD $%6.0f  worst $%5.0f" % (lab, s["n"], s["net"], s["avg"], s["win"], s["pf"], s["t"], s["dd"], s["worst"]) if s else "  %-14s (too few trades)" % lab


# MFFU-25K-style prop sim on daily P&L (ASSUMED rules, see docs): eval +$1,250 / $1,000 trailing (locks at start); funded keeps the same trailing,
# withdraw everything each time profit reaches +$1,000, 90% split, $85 fee.  Daily granularity understates intraday trailing, so treat as a best case.
def life(v, i, k=1.0, target=1250.0, dd=1000.0, thresh=1000.0):
    bal = peak = 0.0; passed = False; wd = 0.0
    for j in range(i, len(v)):
        bal += v[j] * k; peak = max(peak, bal)
        if bal <= min(peak - dd, 0.0): return passed, wd
        if not passed and bal >= target: passed = True; bal = peak = 0.0
        elif passed and bal >= thresh: wd += bal; bal = peak = 0.0
    return passed, wd


def prop(v, lab):
    out = [life(v, i) for i in range(0, max(1, len(v) - 30))]
    net = np.array([wd * 0.9 - 85 for _, wd in out]); paid = np.array([wd > 0 for _, wd in out]); ps = np.array([p for p, _ in out])
    print("  %-14s eval pass %4.1f%% | per-account net payout median $%6.0f avg $%6.0f best10%% $%6.0f | ever paid %4.1f%%" % (lab, 100 * ps.mean(), np.median(net), net.mean(), np.percentile(net, 90), 100 * paid.mean()))


if __name__ == "__main__":
    for name, p in CANDS.items():
        R = run(p); print("\n#### " + name)
        for cap in (None, 250.0):
            usd, risk = dollars(p, R, cap)
            tag = "no cap" if cap is None else "skip if 1-contract stop risk > $%d" % cap
            print(" [%s]" % tag)
            for lab, m in (("train 16-20", yrs <= 2020), ("validate 21-23", (yrs >= 2021) & (yrs <= 2023)), ("HOLDOUT 24-26", yrs >= 2024), ("all", yrs > 0)):
                print(line(lab, stats(np.where(m, usd, np.nan))))
        usd, risk = dollars(p, R, None); tr = ~np.isnan(R)
        print(" per year (no cap, $ at 1 MNQ): " + "  ".join("%d:%+.0f(%d)" % (y, np.nansum(np.where(yrs == y, usd, 0)), int((tr & (yrs == y)).sum())) for y in np.unique(yrs)))
        print(" median stop risk per contract by period: train $%.0f  validate $%.0f  holdout $%.0f  latest $%.0f" % tuple([np.nanmedian(risk[tr & m]) for m in (yrs <= 2020, (yrs >= 2021) & (yrs <= 2023), yrs >= 2024)] + [risk[-1]]))
        ex26 = stats(np.where(yrs != 2026, usd, np.nan)); print(line("excluding 2026", ex26))
        for cap in (250.0,):
            u, _ = dollars(p, R, cap); v = pd.Series(u).groupby(days).sum(min_count=1).dropna().values
            print(" prop sim (assumed MFFU 25K rules; trades capped at $%d risk):" % cap)
            vv = pd.Series(np.where(yrs <= 2023, u, np.nan), index=days).groupby(level=0).sum(min_count=1).dropna().values; prop(vv, "train+validate")
            vh = pd.Series(np.where(yrs >= 2024, u, np.nan), index=days).groupby(level=0).sum(min_count=1).dropna().values; prop(vh, "holdout only")
