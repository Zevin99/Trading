#!/usr/bin/env python3
"""Risk-based sizing for candidate A: more contracts when the stop is tight, never fewer than 1 MNQ.

    contracts = clip(floor(RISK_BUDGET / one-contract stop risk), 1, 30)        (30 MNQ = the Rapid plan's 3-mini cap)

Step 1: is the edge per dollar risked the same on tight-stop trades as on wide-stop trades? (If not, sizing up on them is a bet on noise.)
Step 2: dollars and drawdown by budget, on train+validate vs the 2024+ holdout.
Step 3: the MFFU 25K account simulation under the OFFICIAL rules (prop_mffu25.py) for each budget.

    python backtest/sizing_mffu25.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X

A = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0]
BUDGETS = [0, 100, 150, 200, 250, 300, 400]            # 0 = fixed 1 MNQ


def contracts(P, budget):
    risk1 = A[11] * P["atr"] * 2.0 + 1.5
    if budget == 0: return np.ones(len(risk1))
    return np.clip(np.floor(budget / np.maximum(risk1, 1.0)), 1, 30)


def line(x):
    x = x[~np.isnan(x)]
    if len(x) < 5: return "n/a"
    w, l = x[x > 0].sum(), -x[x < 0].sum()
    eq = np.cumsum(x); dd = (np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max()
    return "n=%3d net $%7.0f avg $%6.1f PF %.2f maxDD $%6.0f worst trade $%6.0f" % (len(x), x.sum(), x.mean(), w / l if l else 9.9, dd, x.min())


def main():
    D, P, arr = X.build(); yrs = P["years"]; cal = X.cal_days(D); S = len(yrs)
    tpA = X.paths(A, P, arr); has, pnl, nbars, best, worst = tpA
    risk1 = A[11] * P["atr"] * 2.0 + 1.5
    R = np.where(has, pnl / (A[11] * P["atr"] * 2.0), np.nan)      # net R per trade (the miner's unit)
    trades = np.where(has)[0]

    print("==== 1. is the edge per dollar risked the same on tight-stop trades? (net R per trade by one-contract stop risk) ====")
    r = risk1[trades]; cuts = np.percentile(r, [0, 25, 50, 75, 100])
    print("  stop risk per contract   n    avg R   avg $ at 1 MNQ   win%   | train+validate avg R (n) | holdout avg R (n)")
    for lo, hi in zip(cuts[:-1], cuts[1:]):
        m = trades[(r >= lo) & (r <= hi)]; tv = m[yrs[m] <= 2023]; ho = m[yrs[m] >= 2024]
        print("  $%4.0f - $%4.0f        %4d  %+6.3f   $%7.1f        %4.1f%% | %+6.3f (%3d)          | %+6.3f (%3d)" % (
            lo, hi, len(m), np.nanmean(R[m]), pnl[m].mean(), 100 * (pnl[m] > 0).mean(), np.nanmean(R[tv]) if len(tv) else np.nan, len(tv), np.nanmean(R[ho]) if len(ho) else np.nan, len(ho)))
    for nm, m in (("stop < $150 (the ones you would size up)", trades[risk1[trades] < 150]), ("stop >= $150", trades[risk1[trades] >= 150])):
        tv = m[yrs[m] <= 2023]; ho = m[yrs[m] >= 2024]
        print("  %-42s n=%3d  avg R %+.3f  | train+validate %+.3f (%d) | holdout %+.3f (%d)" % (nm, len(m), np.nanmean(R[m]), np.nanmean(R[tv]), len(tv), np.nanmean(R[ho]) if len(ho) else np.nan, len(ho)))
    print("  share of trades with stop < $150 by year: " + "  ".join("%d:%d%%" % (y, 100 * np.mean(risk1[trades][yrs[trades] == y] < 150)) for y in sorted(set(yrs[trades]))))

    print("\n==== 2. dollars by risk budget (1 MNQ minimum) ====")
    for b in BUDGETS:
        c = contracts(P, b); u = np.where(has, pnl * c, np.nan); cm = c[has]
        print(" budget %-6s avg contracts %.2f (max %d)  " % ("fixed 1" if b == 0 else "$%d" % b, cm.mean(), cm.max()))
        for lab, m in (("train+validate", yrs <= 2023), ("HOLDOUT 24-26", yrs >= 2024)):
            print("     %-15s %s" % (lab, line(np.where(m, u, np.nan))))
        w_open = np.array([(worst[d, :nbars[d]].min() * c[d]) for d in trades]); print("     worst intraday open loss on one trade: $%.0f" % -w_open.min())

    section4(P, pnl, has, yrs)

    print("\n==== 3. MFFU Rapid 25K, OFFICIAL rules: payout per account (trader share, before the ~$109 fee) by risk budget ====")
    pl = X.PLANS["Rapid 25K (intraday funded)"]
    def periods(H):
        ix = np.where(np.arange(S) + H <= S)[0]
        return {"all start dates": ix, "train+validate starts": ix[yrs[ix] <= 2023], "HOLDOUT starts 2024+": ix[yrs[ix] >= 2024]}
    for H, hn in ((252, "1 year"), (504, "2 years"), (756, "3 years")):
        print(" -- horizon %s" % hn)
        for b in BUDGETS:
            tp = X.scaled(tpA, contracts(P, b))
            for per, st in periods(H).items():
                if len(st) < 30 or per.startswith("train"): continue
                print(X.fmt(X.summarize(X.run_plan(pl, tp, cal, st, H), "%s | %s" % ("fixed 1" if b == 0 else "budget $%d" % b, per), np.asarray(st))))


# ── Micro vs mini ────────────────────────────────────────────────────────────────────────────────────────────────
# 1 NQ mini = 10 MNQ micros = $20/point, so a size of k micro-equivalents can be filled as m = k//10 minis + k%10 micros.
# The POINTS are identical either way; only the commission differs: a mini round turn costs about $4.00 against $12.40
# for the ten micros it replaces, so every mini used saves about $8.40 per round trip.  MFFU caps both at the same place
# (3 minis OR 30 micros).  Minis also cost granularity: below 10 micro-equivalents a mini is simply too big.
RT_MICRO, RT_MINI = 1.24, 4.00                      # round-turn cost per contract ($); RT_MICRO matches the backtest's FEE_PTS


def mixed(k):
    m = int(k) // 10
    return m, int(k) - 10 * m


def micro_mini(P, pnl, has, c):
    """net $ for size c (in micro-equivalents) filled as micros only vs minis+micros"""
    gross = pnl / 2.0 + 0.62                                     # points per contract before cost (the backtest's fee added back)
    allmicro = gross * 2.0 * c - c * RT_MICRO
    m = np.floor(c / 10.0); r = c - 10 * m
    mix = gross * 2.0 * c - (m * RT_MINI + r * RT_MICRO)
    return np.where(has, allmicro, np.nan), np.where(has, mix, np.nan), m


def section4(P, pnl, has, yrs):
    print("\n==== 4. filling the size as minis + micros instead of all micros ====")
    print("   1 NQ mini = 10 MNQ micros, same points. Round turn $%.2f a mini vs $%.2f x 10 = $%.2f in micros -> $%.2f saved per mini." % (
        RT_MINI, RT_MICRO, 10 * RT_MICRO, 10 * RT_MICRO - RT_MINI))
    for b in BUDGETS:
        c = contracts(P, b)
        am, mx, m = micro_mini(P, pnl, has, c)
        use = (m[has] > 0)
        print("  budget %-8s avg size %.2f micro-eq (max %d) | trades able to use a mini: %3d of %d (%.0f%%) | minis used %3d"
              "  -> saves $%.0f over %d trades (all-micro net $%.0f, mixed $%.0f)" % (
            "fixed 1" if b == 0 else "$%d" % b, c[has].mean(), c[has].max(), use.sum(), has.sum(), 100 * use.mean(), m[has].sum(),
            np.nansum(mx) - np.nansum(am), has.sum(), np.nansum(am), np.nansum(mx)))
    print("  (every size below 10 micro-equivalents cannot use a mini at all: a mini IS 10 micros)")


if __name__ == "__main__":
    main()
