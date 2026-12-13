#!/usr/bin/env python3
"""How soon, how likely, and how much: the payout distribution for EXACTLY what the Pine script trades.

The Pine script (tradingview/candidate_a_mffu.pine) ends up at 1 micro on every trade, because a $1,000 cushion against a
~$325 worst-case loss buys one contract. So this models Candidate A at a fixed 1 MNQ through the whole MFFU 25K Builder
life: evaluation -> sim funded -> payouts, over a 2-year horizon, from many start dates. No re-buying after a breach -
one purchase, followed to its end, which is the question actually asked.
    python backtest/payout_odds.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X

A0 = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0]
HORIZON = 504            # ~2 years of sessions
BUILDER = np.array(X.PLANS["Builder 25K"], float)
SZP = np.array([0.0, 20.0, 1.0, 1.0, 0.0, 20.0])      # fixed 1 micro in the evaluation and funded, as the Pine script does


def pct(a, q):
    return np.percentile(a, q) if len(a) else np.nan


def main():
    D, P, arr = X.build(); S = len(P["years"]); cal = X.cal_days(D); yrs = P["years"]
    has, pnl, nb, best, worst = X.paths(A0, P, arr)
    risk1 = np.ones(S)
    for label, sel in (("2016-2023", (yrs >= 2016) & (yrs <= 2023)), ("2024 onward", yrs >= 2024)):
        starts = np.where(sel)[0][::2]
        dpass = []; dpay = []; amounts = []; npays = []; status = []
        for d0 in starts:
            dend = min(d0 + HORIZON, S)
            st, paid, npay, dp, dfp, dstop = X.attempt(int(d0), int(dend), BUILDER, has, nb, best, worst, pnl, cal, True, risk1, SZP)
            status.append(st)
            if dp >= 0: dpass.append(dp - d0 + 1)
            if dfp >= 0: dpay.append(dfp - d0 + 1)
            if paid > 0: amounts.append(paid)
            npays.append(npay)
        n = len(starts); st = np.array(status); npays = np.array(npays)
        passed = (st != 0).sum()
        print("\n=== %s  (%d simulated purchases, each followed for up to 2 years, 1 micro)" % (label, n))
        print("  passed the evaluation ......... %3.0f%%" % (100 * passed / n))
        if dpass:
            print("  sessions to pass .............. median %3.0f   25th %3.0f   75th %3.0f   (%.1f months at 21/month)"
                  % (np.median(dpass), pct(dpass, 25), pct(dpass, 75), np.median(dpass) / 21))
        print("  blew the account in the eval .. %3.0f%%" % (100 * (st == 0).sum() / n))
        print("  blew it once funded ........... %3.0f%%" % (100 * (st == 1).sum() / n))
        print("  GOT AT LEAST ONE PAYOUT ....... %3.0f%%" % (100 * (npays > 0).sum() / n))
        if dpay:
            print("  sessions to the first payout .. median %3.0f   25th %3.0f   75th %3.0f   (%.1f months)"
                  % (np.median(dpay), pct(dpay, 25), pct(dpay, 75), np.median(dpay) / 21))
        if amounts:
            a = np.array(amounts)
            print("  total paid TO YOU, when paid .. median $%4.0f   25th $%4.0f   75th $%4.0f   max $%4.0f"
                  % (np.median(a), pct(a, 25), pct(a, 75), a.max()))
            print("  number of payouts, when paid .. median %.0f of the 5 allowed" % np.median(npays[npays > 0]))
        tot = 0.0
        for d0 in starts:
            dend = min(d0 + HORIZON, S)
            r = X.attempt(int(d0), int(dend), BUILDER, has, nb, best, worst, pnl, cal, True, risk1, SZP)
            tot += r[1]
        print("  average $ to you per purchase . $%.0f" % (tot / n))


if __name__ == "__main__":
    main()
