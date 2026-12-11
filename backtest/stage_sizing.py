#!/usr/bin/env python3
"""Does trading bigger while still in the EVALUATION (cheap to fail: ~$109) and 1 MNQ once funded get the first payout sooner?
Life = buy an eval, restart after any breach (fee each), 2-year horizon. Candidate A or any config vector."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X
PL = np.array(X.PLANS["Rapid 25K (intraday funded)"], float)
A = np.array([0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0], float)

def run(p, ce, cf, starts, H=504, fee=109.0, restart=True):
    D, P, arr = X.build(); S = len(P["years"]); cal = X.cal_days(D)
    has, pnl, nb, b, w = X.paths(p, P, arr)
    szp = np.array([0.0, 30.0, ce, cf]); rows = []
    for s in starts:
        bought, tot, npay, fp, fpay, st, fees = X.life(int(s), int(min(s + H, S)), PL, has, nb, b, w, pnl, cal, True, restart, fee, np.ones(S), szp)
        rows.append((bought, tot, npay, fpay - s if fpay >= 0 else -1, fees))
    return np.array(rows, float)

def summ(r):
    paid = r[:, 3] >= 0; t = r[paid, 3]
    return dict(paid=paid.mean(), p1y=((r[:, 3] >= 0) & (r[:, 3] <= 252)).mean(), med=np.median(t) if len(t) else np.nan, p25=np.percentile(t, 25) if len(t) else np.nan,
                avg=r[:, 1].mean(), fees=r[:, 4].mean(), net=(r[:, 1] - r[:, 4]).mean(), evals=r[:, 0].mean())

def main():
    D, P, arr = X.build(); S = len(P["years"]); yrs = P["years"]; s24 = int(np.argmax(yrs >= 2024))
    for nm, st in (("all starts 2016-26", np.arange(0, S - 504 + 1, 5)), ("starts 2024+", np.arange(s24, S - 504 + 1, 5))):
        print("\n%s  (restart after breach, $109/eval, 2-year life)" % nm)
        print("  eval x / funded x | paid by 1y | paid by 2y | median sessions to 1st payout (weeks) | avg payouts | avg fees | NET | evals bought")
        for ce, cf in ((1, 1), (2, 1), (3, 1), (4, 1), (2, 2), (3, 2), (5, 1)):
            s = summ(run(A, ce, cf, st))
            print("  %d / %d            | %4.0f%%     | %4.0f%%     | %5.0f (%4.0f wk)  p25 %4.0f | $%6.0f | $%4.0f | $%6.0f | %.1f" % (ce, cf, 100 * s["p1y"], 100 * s["paid"], s["med"], s["med"] / 5, s["p25"], s["avg"], s["fees"], s["net"], s["evals"]))

if __name__ == "__main__":
    main()
