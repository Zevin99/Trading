#!/usr/bin/env python3
"""The MFFU 25K floor is $1,000 TRAILING, so what binds is smoothness, not average profit.  Rank every config by 2016-23 profit / max closed-P&L drawdown
(1 MNQ, dollars), keep the smooth ones (DD <= $800), then read 2024-26 (and ES x4).  Same ranking on the coin-flip control."""
import os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M, prop_mffu25 as X
OUT = os.path.join(os.path.dirname(__file__), "out")

def dd(eq):
    return (np.maximum.accumulate(eq, axis=1) - eq).max(1)

def stats(P, cfgs, control, seed, batch=3000):
    S = P["C"].shape[0]; yrs = P["years"]; arr = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
    tv = yrs <= 2023; ho = yrs >= 2024; rng = np.random.default_rng(seed); rows = []
    for b0 in range(0, len(cfgs), batch):
        p = cfgs[b0:b0 + batch].copy(); SG = np.ones((len(p), S))
        if control: p[:, 14] = 1.0; SG = np.where(rng.random((len(p), S)) < .5, -1.0, 1.0)
        R = np.full((len(p), S), np.nan); M.run_batch(p, *arr, SG, R)
        usd = np.where(np.isnan(R), 0.0, R * (p[:, 11:12] * P["atr"][None, :] * 2.0))          # net $ at 1 MNQ (skind 0 stops; range-stop configs approximated by sk*atr)
        n_tv = (~np.isnan(R[:, tv])).sum(1); n_ho = (~np.isnan(R[:, ho])).sum(1)
        e_tv = np.cumsum(usd[:, tv], 1); e_ho = np.cumsum(usd[:, ho], 1)
        for i in range(len(p)):
            rows.append((b0 + i, n_tv[i], e_tv[i, -1], dd(e_tv[i:i + 1])[0], n_ho[i], e_ho[i, -1], dd(e_ho[i:i + 1])[0]))
    return pd.DataFrame(rows, columns=["i", "n_tv", "usd_tv", "dd_tv", "n_ho", "usd_ho", "dd_ho"])

def main():
    D, P, arr = X.build(); z = np.load(os.path.join(OUT, "payout_search.npz"), allow_pickle=True); cfgs = z["cfgs"]
    skind0 = cfgs[:, 10] == 0; idx = np.where(skind0)[0]; cf = cfgs[idx]
    t0 = time.time(); real = stats(P, cf, False, 1); real["i"] = idx[real.i.to_numpy()]; ctrl = stats(P, cf, True, 2); ctrl["i"] = idx[ctrl.i.to_numpy()]; print("computed %.0fs" % (time.time() - t0))
    for nm, df in (("real", real), ("ctrl", ctrl)):
        g = df[(df.n_tv >= 150) & (df.usd_tv > 0) & (df.dd_tv <= 800)].copy(); g["calmar"] = g.usd_tv / np.maximum(g.dd_tv, 300)
        print("%s: smooth (DD<=800, n>=150, profit>0) %d | with 2024-26 profit>0: %d (%.0f%%)" % (nm, len(g), (g.usd_ho > 0).sum(), 100 * (g.usd_ho > 0).mean() if len(g) else 0))
        df.attrs["g"] = g
    g = real.attrs["g"].sort_values("calmar", ascending=False)
    g.to_csv(os.path.join(OUT, "dd_search_smooth.csv"), index=False)
    gc = ctrl.attrs["g"]; print("control best calmar %.1f vs real best %.1f" % (gc.calmar.max() if len(gc) else 0, g.calmar.max()))
    top = g.head(40).copy(); top["desc"] = [M.describe(cfgs[int(i)]) for i in top.i]
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 105)
    print(top[["i", "n_tv", "usd_tv", "dd_tv", "usd_ho", "dd_ho", "calmar", "desc"]].round(0).to_string(index=False))

if __name__ == "__main__":
    main()
