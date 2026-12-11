#!/usr/bin/env python3
"""Check that the parallel driver in eval10k.py reproduces, exactly, the single-account path in prop_mffu25.py
(which carries the 18 hand-checked rule tests in test_prop_mffu25.py).

    python backtest/test_eval10k.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, eval10k as E

z = np.load(os.path.join(os.path.dirname(__file__), "out", "eval10k_pilot.npz"))
cfg, starts, horizon = z["cfg"], z["starts"], int(z["horizon"])
res, agg = z["real_res"], z["real_agg"]

D, P, arr = X.build()
S = len(P["years"]); cal = X.cal_days(D)
pl = np.array(X.PLANS["Rapid 25K (intraday funded)"], float)
risk1 = np.ones(S); szp = np.array([0.0, 30.0])

rng = np.random.default_rng(7)
pick = rng.choice(len(cfg), 12, replace=False)
bad = acc = 0
for i in pick:
    p = cfg[i]
    has, pnl, nbars, best, worst = X.paths(p, P, arr)          # the single-config path used by prop_mffu25
    if has.sum() != agg[i, 0]:
        print("trade count mismatch cfg %d: driver %d single %d" % (i, agg[i, 0], has.sum())); bad += 1
    for j, s0 in enumerate(starts):
        st, pay, npay, dp, dfp, dstop = X.attempt(int(s0), min(int(s0) + horizon, S), pl,
                                                  has, nbars, best, worst, pnl, cal, True, risk1, szp)
        want = (st, round(pay, 3), dp - s0 if dp >= 0 else -1, dfp - s0 if dfp >= 0 else -1)
        got = (int(res[i, j, 0]), round(float(res[i, j, 1]), 3), int(res[i, j, 2]), int(res[i, j, 3]))
        acc += 1
        if want != got:
            print("MISMATCH cfg %d start %d: driver %r single %r" % (i, s0, got, want)); bad += 1
            if bad > 5: sys.exit(1)
print("%d configs x %d start dates = %d accounts re-simulated one at a time; mismatches: %d"
      % (len(pick), len(starts), acc, bad))
print("ALL MATCH" if bad == 0 else "FAILED")
sys.exit(1 if bad else 0)
