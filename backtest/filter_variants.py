#!/usr/bin/env python3
"""A = 45-minute opening-range long break on gap-up days. Does a looser day filter (more trades a year) keep the edge?
Same trigger/stop/exit, different daily filters; judged on 2016-20 / 2021-23 / 2024+ and on ES x4."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M

A = np.array([0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0], float)

def filters(D, P):
    gap = (D["d_open"] - D["pc"]) / D["pc"]; valid = P["valid"]; on_up = D["on_c"] - D["on_o"] > 0
    out = {}
    for th in (0.0, 0.0005, 0.001, 0.0015, 0.003, 0.005): out["gap > %.2f%%" % (th * 100)] = gap > th
    out["on_up (overnight rose)"] = on_up
    out["gap>0.15% OR on_up"] = (gap > 0.0015) | on_up
    out["gap>0 AND on_up"] = (gap > 0) & on_up
    out["gap>0.15% OR open>sma20"] = (gap > 0.0015) | (D["d_open"] > D["sma20"])
    out["open>sma50 AND gap>0"] = (D["d_open"] > D["sma50"]) & (gap > 0)
    out["every day"] = np.ones_like(valid)
    return {k: v & valid for k, v in out.items()}

def run(path, cache, scale):
    D = data1m.build(path=path, cache=cache, scale=scale); P = M.prep(D); yrs = P["years"]; S = len(yrs)
    fl = filters(D, P); names = list(fl)
    F = np.vstack([fl[k] for k in names]); arr = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl")]
    P_ = np.tile(A, (len(names), 1)); P_[:, 9] = np.arange(len(names))
    R = np.full((len(names), S), np.nan); M.run_batch(P_, *arr, F, np.ones((len(names), S)), R)
    rows = []
    for i, k in enumerate(names):
        r = R[i]; row = {"filter": k}
        for nm, m in (("tr", yrs <= 2020), ("va", (yrs >= 2021) & (yrs <= 2023)), ("ho", yrs >= 2024), ("all", yrs >= 0)):
            x = r[m]; x = x[~np.isnan(x)]; row["n_" + nm] = len(x); row["R_" + nm] = x.mean() if len(x) else np.nan
        row["per_year"] = row["n_all"] / (len(set(yrs)) - 0.08)
        rows.append(row)
    return pd.DataFrame(rows)

if __name__ == "__main__":
    pd.set_option("display.width", 220)
    for nm, a in (("NQ", ("data/NQ_1m.parquet", "backtest/out/nq1m_sessions.npz", 1.0)), ("ES x4", ("data/ES_1m.parquet", "backtest/out/es1m_x4_sessions.npz", 4.0))):
        print("\n", nm); print(run(*a).round(3).to_string(index=False))
