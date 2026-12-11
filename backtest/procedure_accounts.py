#!/usr/bin/env python3
"""The honest account-level test of 'run the search, trade the winner': every January Y (2019-2024) pick the top-K configs by t-stat on sessions < Y
(v1 grid), then live real MFFU 25K accounts (3 MNQ in the evaluation, 1 once funded, restart on breach) opened during Y, 2-year life."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner100k as M
from walkforward import build_R, stats
PL = np.array(X.PLANS["Rapid 25K (intraday funded)"], float)

def main(K=5, ce=3.0):
    D, P, arr = X.build(); S = len(P["years"]); yrs = P["years"]; cal = X.cal_days(D)
    cfgs = np.load("backtest/out/wf_cfgs.npy"); R = build_R(P, arr, cfgs, False, 1)
    szp = np.array([0.0, 30.0, ce, 1.0]); rows = []; rng = np.random.default_rng(1)
    for Y in range(2019, 2025):
        n, mean, t = stats(R, yrs < Y); ok = np.where((n >= 100) & (mean > 0) & (t >= 2.5))[0]
        picks = ok[np.argsort(-t[ok])[:K]]; rand = rng.choice(ok, K, replace=False)
        st = np.where(yrs == Y)[0][::5]
        for arm, ids in (("top-%d by t" % K, picks), ("random gated", rand)):
            for i in ids:
                has, pnl, nb, b, w = X.paths(cfgs[i], P, arr)
                for s in st:
                    bought, tot, npay, fp, fpay, stt, fees = X.life(int(s), int(min(s + 504, S)), PL, has, nb, b, w, pnl, cal, True, True, 109.0, np.ones(S), szp)
                    rows.append((Y, arm, i, tot, fees, (fpay - s) if fpay >= 0 else -1, fp >= 0))
    df = pd.DataFrame(rows, columns=["Y", "arm", "cfg", "pay", "fees", "t1", "passed"])
    df["paid"] = df.t1 >= 0; df["net"] = df.pay - df.fees
    print(df.groupby("arm").apply(lambda g: pd.Series(dict(accounts=len(g), paid=g.paid.mean(), paid_1y=((g.t1 >= 0) & (g.t1 <= 252)).mean(), med_wk=g[g.paid].t1.median() / 5, avg_pay=g.pay.mean(), avg_fees=g.fees.mean(), net=g.net.mean()))).round(2).to_string())
    print(df[df.arm.str.startswith("top")].groupby("Y").apply(lambda g: pd.Series(dict(accounts=len(g), paid=g.paid.mean(), net=g.net.mean()))).round(2).to_string())
    df.to_csv("backtest/out/procedure_accounts.csv", index=False)

if __name__ == "__main__":
    import sys as _s
    main(int(_s.argv[1]) if len(_s.argv) > 1 else 5, float(_s.argv[2]) if len(_s.argv) > 2 else 3.0)
