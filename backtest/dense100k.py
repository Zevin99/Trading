#!/usr/bin/env python3
"""Dense local grid around the level-break pattern the 100k search found, to separate a plateau from a spike and from plain drift.
Marginal means over the whole grid are reported per parameter (time frame, opening-range window, entry cutoff, filter, stop, target, hold),
plus mirrored short-side grids and 'always long on the same days' baselines."""
import itertools, sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M
from run100k import run_all, TRAIN, VAL, HOLD

D = data1m.build(); P = M.prep(D); yrs = P["years"]
masks = {"tr": (yrs >= TRAIN[0]) & (yrs <= TRAIN[1]), "va": (yrs >= VAL[0]) & (yrs <= VAL[1]), "ho": (yrs >= HOLD[0]) & (yrs <= HOLD[1])}; masks["tv"] = masks["tr"] | masks["va"]
STOPS = [0.15, 0.25, 0.4, 0.6, 1.0, 1.5]; TGTS = [0, 1, 2, 3]; HOLDS = [0, 120]


def grid(dmode, filters, Ws=(15, 30, 45, 60, 90), TFs=(1, 5, 15, 30), t1s=(120, 180, 270), a1=0):
    rows = []
    for W, TF, t1, f, sk, tg, h in itertools.product(Ws, TFs, t1s, filters, STOPS, TGTS, HOLDS):
        if t1 <= W + TF: continue
        rows.append([0, a1, W, TF, 0, t1, dmode, 0, 0.0, f, 0, sk, tg, h, 0])
    return np.array(rows, float)


def marg(df, col, fmt=None):
    t = df.groupby(col).agg(configs=("mean_ho", "size"), R_train=("mean_tr", "mean"), R_validate=("mean_va", "mean"), R_holdout=("mean_ho", "mean"),
                            pct_prof_all3=("allprof", lambda x: 100 * x.mean()), trades_ho=("n_ho", "mean")).round(4)
    if fmt: t.index = [fmt(i) for i in t.index]
    print(t.to_string())


def show(name, cfg):
    df, _ = run_all(P, cfg, masks)
    meta = pd.DataFrame(cfg, columns=["kind", "a1", "W", "TF", "t0", "t1", "dmode", "fade", "kth", "filt", "skind", "stop_k", "target_r", "hold", "seed"])
    df = pd.concat([meta, df], axis=1); df["allprof"] = (df.mean_tr > 0) & (df.mean_va > 0) & (df.mean_ho > 0)
    print("\n================ %s: %d configs | profitable in train+validate+holdout: %.1f%% | mean R/trade train %+.3f validate %+.3f holdout %+.3f" % (name, len(df), 100 * df.allprof.mean(), df.mean_tr.mean(), df.mean_va.mean(), df.mean_ho.mean()))
    return df


if __name__ == "__main__":
    FN = M.FILTERS
    L = show("LONG breaks of the opening range (follow)", grid(0, [0, 1, 15, 3, 5]))
    for col, nm in (("filt", "filter"), ("W", "opening-range minutes"), ("TF", "bar time frame (min)"), ("t1", "last entry (min since open)"), ("stop_k", "stop (ATR)"), ("target_r", "target (R, 0 none)"), ("hold", "hold (0 = to 15:55)")):
        print("\n-- marginal by %s" % nm); marg(L, col, (lambda i: FN[int(i)]) if col == "filt" else ((lambda i: "%02d:%02d" % divmod(570 + int(i), 60)) if col == "t1" else None))
    L.to_parquet("backtest/out/dense_long.parquet")
    S = show("SHORT breaks of the opening range (follow) on down days", grid(1, [0, 2, 16, 6]))
    for col, nm in (("filt", "filter"), ("W", "opening-range minutes"), ("TF", "bar time frame (min)")):
        print("\n-- marginal by %s" % nm); marg(S, col, (lambda i: FN[int(i)]) if col == "filt" else None)
    S.to_parquet("backtest/out/dense_short.parquet")
    # baselines: always long (or short) at fixed minutes, same filters, held to the close, wide stop, no target
    rows = [[1, 0, 0, 1, T, 0, 2, 0, 0.0, f, 0, 1.5, 0, 0, 0] for T in (30, 60, 90, 120, 180) for f in (0, 1, 15, 3, 5)]
    B = show("BASELINE always-long at a fixed time, held to 15:55, 1.5 ATR stop (no breakout needed)", np.array(rows, float))
    print(B.assign(time=B.t0.map(lambda i: "%02d:%02d" % divmod(570 + int(i), 60)), filt=B.filt.map(lambda i: FN[int(i)]))[["time", "filt", "n_tr", "mean_tr", "mean_va", "mean_ho", "n_ho"]].round(3).to_string(index=False))
