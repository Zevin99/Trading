#!/usr/bin/env python3
"""Read backtest/out/fast_payout.npz: which (strategy, size) gets paid within a month most often on accounts opened 2016-2023,
how that compares with the coin-flip control's best, and what the picks do on accounts opened 2024+ (read once) and on ES x4."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M, miner_v3 as V
from run100k import split_stats

def table(z, arm):
    rows = []
    for grid in ("v1", "v3"):
        res = z["%s_%s_res" % (arm, grid)]; ntr = z["%s_%s_ntr" % (arm, grid)]; cf = z["c1" if grid == "v1" else "c3"]
        for i in np.where(~np.isnan(res[:, 0, 0]))[0]:
            for k, (ce, cfd) in enumerate(z["sizes"]):
                r = res[i, k]; rows.append((grid, i, int(ce), int(cfd), ntr[i], r[0], r[1], r[2], r[3], r[4], r[5]))
    return pd.DataFrame(rows, columns=["grid", "i", "eval_x", "fund_x", "trades", "p1m_in", "net6_in", "fees1m_in", "p1m_ho", "net6_ho", "fees1m_ho"])

def es_R(cfgs_by_grid):
    De = data1m.build(path="data/ES_1m.parquet", cache="backtest/out/es1m_x4_sessions.npz", scale=4.0); Pe = M.prep(De); y = Pe["years"]; S = len(y)
    out = {}
    for grid, idx, cf in cfgs_by_grid:
        q = cf[idx].copy()
        if grid == "v1":
            arr = [Pe[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
            R = np.full((len(q), S), np.nan); M.run_batch(q, *arr, np.ones((len(q), S)), R)
        else:
            arr = [Pe[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "F")]
            R = np.full((len(q), S), np.nan); N = np.zeros((len(q), S), np.int64); V.run_batch3(q, *arr, np.ones((len(q), S)), R, N)
        for nm, m in (("tv", y <= 2023), ("ho", y >= 2024)):
            n, mean, t, pf = split_stats(R, m)
            for j, i in enumerate(idx): out.setdefault((grid, i), {})["es_" + nm] = mean[j]
    return out

def main(fn="backtest/out/fast_payout.npz", top=25):
    z = np.load(fn)
    real, ctrl = table(z, "real"), table(z, "ctrl")
    for nm, df in (("REAL", real), ("CONTROL", ctrl)):
        ok = df[df.net6_in >= 0]
        print("%-7s pairs scored %6d | best P(paid within a month) %.1f%% | 99th pct %.1f%% | with 6-month net >= 0: %d pairs, best %.1f%%" % (
            nm, len(df), 100 * df.p1m_in.max(), 100 * df.p1m_in.quantile(.99), len(ok), 100 * ok.p1m_in.max() if len(ok) else 0))
    ceil = ctrl[ctrl.net6_in >= 0].p1m_in.max()
    pick = real[(real.net6_in >= 0)].sort_values("p1m_in", ascending=False).drop_duplicates(["grid", "i"]).head(top).copy()
    es = es_R([(g, pick[pick.grid == g].i.to_numpy(), z["c1" if g == "v1" else "c3"]) for g in ("v1", "v3")])
    pick["es_tv"] = [es[(g, i)]["es_tv"] for g, i in zip(pick.grid, pick.i)]; pick["es_ho"] = [es[(g, i)]["es_ho"] for g, i in zip(pick.grid, pick.i)]
    pick["desc"] = [M.describe(z["c1"][i]) if g == "v1" else V.describe3(z["c3"][i]) for g, i in zip(pick.grid, pick.i)]
    pd.set_option("display.width", 260); pd.set_option("display.max_colwidth", 120)
    print("\ncontrol ceiling (best coin-flip P(paid<=1 month) with 6-month net >= 0): %.1f%%" % (100 * ceil))
    print(pick[["grid", "i", "eval_x", "fund_x", "trades", "p1m_in", "net6_in", "fees1m_in", "p1m_ho", "net6_ho", "es_tv", "es_ho", "desc"]].round(3).to_string(index=False))
    pick.to_csv("backtest/out/fast_payout_top.csv", index=False)
    print("\nby size (real, all scored pairs): mean P(paid<=1 month) in-sample / holdout and mean 6-month net")
    print(real.groupby(["eval_x", "fund_x"]).agg(p1m_in=("p1m_in", "mean"), p1m_ho=("p1m_ho", "mean"), net6_in=("net6_in", "mean"), best_in=("p1m_in", "max")).round(3).to_string())

if __name__ == "__main__":
    main(*sys.argv[1:2])
