#!/usr/bin/env python3
"""Search v2: pick strategies by what they would PAY on a real MFFU 25K account, not by per-trade edge.

Stage 1  every config (new random draw) -> per-trade stats on 2016-20 / 2021-23, loose gate (positive both, t>=2).
Stage 2  gated configs are lived as Rapid 25K accounts (prop_mffu25.attempt) from start dates whose whole 2-year
         run ends before 2024.  Score = mean trader payout per account.  The identical pipeline runs on a
         coin-flip-direction control, so the best-of-N the NOISE reaches is measured.
Stage 3  the top configs get: accounts opened 2024+ (holdout, 2-year runs), and the same trades on ES x4 (a second market).
    python backtest/payout_search.py --n 120000
"""
import argparse, os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M, prop_mffu25 as X, eval10k as E
from run100k import split_stats

OUT = os.path.join(os.path.dirname(__file__), "out")
PLAN = np.array(X.PLANS["Rapid 25K (intraday funded)"], float)
HOR = 504


def stage12(P, arr, cal, cfgs, control, starts, rngseed, batch=4000):
    S = P["C"].shape[0]; yrs = P["years"]
    mtr = (yrs <= 2020); mva = (yrs >= 2021) & (yrs <= 2023)
    rows = []
    rng = np.random.default_rng(rngseed)
    for b0 in range(0, len(cfgs), batch):
        p = cfgs[b0:b0 + batch].copy()
        SG = np.ones((len(p), S))
        if control:
            p[:, 14] = 1.0
            SG = np.where(rng.random((len(p), S)) < 0.5, -1.0, 1.0)
        R = np.full((len(p), S), np.nan)
        M.run_batch(p, *arr, SG, R)
        ntr, mtr_, ttr, pftr = split_stats(R, mtr); nva, mva_, tva, pfva = split_stats(R, mva)
        tv = (mtr | mva); ntv, mtv, ttv, pftv = split_stats(R, tv)
        g = (ntr >= 80) & (nva >= 50) & (mtr_ > 0) & (mva_ > 0) & (ttv >= 2.0)
        idx = np.where(g)[0]
        if len(idx):
            q = p[idx]; sg = SG[idx]
            res = np.zeros((len(q), len(starts), E.NCOL), np.float32); agg = np.zeros((len(q), 4))
            E.drive(q, *arr, sg, starts, HOR, PLAN, cal, True, np.ones(S), np.array([0.0, 30.0]), res, agg)
            pay = res[:, :, 1]
            for k, i in enumerate(idx):
                rows.append((b0 + i, ntr[i], mtr_[i], nva[i], mva_[i], ttv[i], agg[k, 0], float((res[k, :, 0] <= 1.5).mean() if False else (res[k, :, 2] >= 0).mean()),
                             float((pay[k] > 0).mean()), float(pay[k].mean()), float((res[k, :, 0] == 1).mean())))
        print("  batch %d/%d  gated so far %d" % (b0 + len(p), len(cfgs), len(rows)), flush=True)
    df = pd.DataFrame(rows, columns=["i", "n_tr", "mean_tr", "n_va", "mean_va", "t_tv", "n_all", "pass", "paid", "avg_pay", "fblown"])
    return df


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=120000); ap.add_argument("--seed", type=int, default=424242)
    ap.add_argument("--step", type=int, default=5); a = ap.parse_args()
    D, P, arr = X.build(); S = len(P["years"]); yrs = P["years"]; cal = X.cal_days(D)
    s_in = int((yrs <= 2023).sum()); s24 = int(np.argmax(yrs >= 2024))
    st_in = np.arange(0, s_in - HOR + 1, a.step, dtype=np.int64)
    st_ho = np.arange(s24, S - HOR + 1, a.step, dtype=np.int64)
    print("sessions %d | in-sample starts %d | holdout starts %d (first %s)" % (S, len(st_in), len(st_ho), D["days"][s24]))
    rng = np.random.default_rng(a.seed)
    cfgs = M.sample_configs(int(a.n * .625), int(a.n * .2), a.n - int(a.n * .625) - int(a.n * .2), rng)
    t0 = time.time()
    M.run_batch(cfgs[:4], *arr, np.ones((4, S)), np.full((4, S), np.nan))           # compile
    print("REAL", flush=True); real = stage12(P, arr, cal, cfgs, False, st_in, 1); print("  %.0fs, gated %d" % (time.time() - t0, len(real)))
    t0 = time.time(); print("CONTROL", flush=True); ctrl = stage12(P, arr, cal, cfgs, True, st_in, 7); print("  %.0fs, gated %d" % (time.time() - t0, len(ctrl)))
    np.savez_compressed(os.path.join(OUT, "payout_search.npz"), cfgs=cfgs, real=real.to_numpy(), real_cols=np.array(real.columns), ctrl=ctrl.to_numpy(), ctrl_cols=np.array(ctrl.columns),
                        st_in=st_in, st_ho=st_ho)
    for nm, df in (("REAL", real), ("CONTROL", ctrl)):
        print(nm, "gated %d | avg_pay mean %.0f | p99 %.0f | max %.0f | paid>=60%%: %d" % (len(df), df.avg_pay.mean(), df.avg_pay.quantile(.99), df.avg_pay.max(), (df.paid >= .6).sum()))


if __name__ == "__main__":
    main()
