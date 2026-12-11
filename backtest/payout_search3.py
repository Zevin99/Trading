#!/usr/bin/env python3
"""Stage 3 of the v2 search: top configs by in-sample payout -> accounts opened 2024+ and ES x4 confirmation."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M, prop_mffu25 as X, eval10k as E
from run100k import split_stats
OUT = os.path.join(os.path.dirname(__file__), "out")
PLAN = np.array(X.PLANS["Rapid 25K (intraday funded)"], float)


def main(top=300):
    z = np.load(os.path.join(OUT, "payout_search.npz"), allow_pickle=True)
    cfgs = z["cfgs"]; real = pd.DataFrame(z["real"], columns=list(z["real_cols"])); ctrl = pd.DataFrame(z["ctrl"], columns=list(z["ctrl_cols"]))
    st_ho = z["st_ho"]
    D, P, arr = X.build(); S = len(P["years"]); cal = X.cal_days(D)
    real = real[(real.n_all >= 300)].sort_values("avg_pay", ascending=False).head(top).reset_index(drop=True)
    print("control best-of-N: top avg_pay", ctrl.sort_values("avg_pay", ascending=False).avg_pay.head(5).round(0).tolist(),
          "| real top", real.avg_pay.head(5).round(0).tolist())
    idx = real.i.astype(int).to_numpy(); q = cfgs[idx]
    res = np.zeros((len(q), len(st_ho), E.NCOL), np.float32); agg = np.zeros((len(q), 4))
    E.drive(q, *arr, np.ones((len(q), S)), st_ho, 504, PLAN, cal, True, np.ones(S), np.array([0.0, 30.0]), res, agg)
    pay = res[:, :, 1]
    real["ho_paid"] = (pay > 0).mean(1); real["ho_avg"] = pay.mean(1); real["ho_pass"] = (res[:, :, 2] >= 0).mean(1); real["ho_fblown"] = (res[:, :, 0] == 1).mean(1)
    # ES x4
    De = data1m.build(path="data/ES_1m.parquet", cache="backtest/out/es1m_x4_sessions.npz", scale=4.0)
    Pe = M.prep(De); ye = Pe["years"]; Se = len(ye)
    arre = [Pe[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
    R = np.full((len(q), Se), np.nan); M.run_batch(q.copy(), *arre, np.ones((len(q), Se)), R)
    for nm, m in (("tv", ye <= 2023), ("ho", ye >= 2024), ("all", ye >= 0)):
        n, mean, t, pf = split_stats(R, m); real["es_n_" + nm] = n; real["es_mean_" + nm] = mean; real["es_pf_" + nm] = pf
    real["desc"] = [M.describe(c) for c in q]
    real.to_csv(os.path.join(OUT, "payout_search_top.csv"), index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 120)
    print(real[["i", "avg_pay", "paid", "ho_avg", "ho_paid", "es_mean_tv", "es_mean_ho", "n_all", "desc"]].head(40).to_string())
    ok = real[(real.ho_avg > 0) & (real.es_mean_tv > 0) & (real.es_mean_ho > 0)]
    print("\nsurvive holdout payout>0 and ES positive both periods: %d of %d" % (len(ok), len(real)))
    print(ok[["i", "avg_pay", "paid", "ho_avg", "ho_paid", "es_mean_tv", "es_mean_ho", "n_all", "desc"]].head(25).to_string())


if __name__ == "__main__":
    main()
