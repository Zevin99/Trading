#!/usr/bin/env python3
"""Is risking the evaluation fee a GOOD bet? Not a moral question - an expected-value one.

Buying an evaluation is a wager: you stake the fee for a shot at a funded account. That is a fine thing to do if what
you win beats what you pay. This prices both sides for each evaluation sizing, over two years, re-buying after every
breach, and reports the only number that settles it: dollars in your pocket per dollar of fees.
    python backtest/is_it_worth_it.py [fee]
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X

A0 = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0]
BUILDER = np.array(X.PLANS["Builder 25K"], float)
H = 504                      # two years


def main():
    fee = float(sys.argv[1]) if len(sys.argv) > 1 else 150.0
    D, P, arr = X.build(); S = len(P["years"]); cal = X.cal_days(D); yrs = P["years"]
    has, pnl, nb, best, worst = X.paths(A0, P, arr)
    risk1 = np.minimum(0.25 * P["atr"], 125.0) * 2.0
    risk1 = np.where(risk1 > 0, risk1, 1e9)
    print("Two years, re-buying a $%.0f evaluation after every breach. Funded always sized conservatively (0.20 cushion).\n" % fee)
    print("%-34s %7s %8s %9s %9s %9s %8s" % ("evaluation sizing", "passed", "med sess", "evals", "fees", "paid you", "NET"))
    for ef, label in [(0.0, "1 micro (slowest, safest)"), (0.35, "0.35 cushion"), (0.6, "0.6 cushion (older setting)"),
                      (1.0, "1.0 cushion"), (1.3, "1.3 cushion (the fast gamble)"), (2.0, "2.0 cushion (max speed)")]:
        szp = np.array([ef, 20.0, 1.0, 1.0, 0.20, 20.0])
        for era, sel in (("2016-23", yrs <= 2023), ("2024+", yrs >= 2024)):
            starts = np.where(sel)[0][::3]
            fees = paid = 0.0; passed = 0; pd_ = []
            for d0 in starts:
                dend = min(d0 + H, S)
                bought, tot, npay, fpass, fpay, st, f = X.life(int(d0), int(dend), BUILDER, has, nb, best, worst, pnl, cal, True, True, fee, risk1, szp)
                fees += f; paid += tot
                if fpass >= 0: passed += 1; pd_.append(fpass - d0 + 1)
            n = len(starts)
            print("%-34s %6.0f%% %8s %9.1f %9.0f %9.0f %8.0f" % (
                "%s  %s" % (label, era), 100 * passed / n, ("%.0f" % np.median(pd_)) if pd_ else "-",
                fees / n / fee, fees / n, paid / n, (paid - fees) / n))
    print("\nThe test: 'paid you' must beat 'fees'. Risking money is fine - risking it at a loss is not.")


if __name__ == "__main__":
    main()
