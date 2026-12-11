#!/usr/bin/env python3
"""v3 search: sample N configs from miner_v3, compute per-day R for the real arm and a coin-flip control, then
  (a) WALK-FORWARD of the selection procedure (each year Y 2019-26: pick top K by t-stat on sessions < Y, trade Y)
  (b) the usual train(<=2020)/validate(2021-23)/holdout(2024+) gate with holdout read once for survivors
Saves R matrices (float32) for later stages.   python backtest/search_v3.py --n 200000 --seed 1"""
import argparse, os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner_v3 as V
from walkforward import stats, wf
OUT = os.path.join(os.path.dirname(__file__), "out")

def build(P, cfgs, control, seed, batch=4000):
    arr = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "F")]; S = P["C"].shape[0]
    R = np.full((len(cfgs), S), np.nan, np.float32); N = np.zeros((len(cfgs), S), np.int8); rng = np.random.default_rng(seed)
    for b0 in range(0, len(cfgs), batch):
        p = cfgs[b0:b0 + batch].copy(); SG = np.ones((len(p), S))
        if control: p[:, 15] = 1.0; SG = np.where(rng.random((len(p), S)) < .5, -1.0, 1.0)
        r = np.full((len(p), S), np.nan); n = np.zeros((len(p), S), np.int64); V.run_batch3(p, *arr, SG, r, n)
        R[b0:b0 + batch] = r; N[b0:b0 + batch] = n
    return R, N

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=200000); ap.add_argument("--seed", type=int, default=1); a = ap.parse_args()
    D, P, arr = X.build(); yrs = P["years"]
    cfgs = V.sample3(a.n, np.random.default_rng(a.seed))
    V.run_batch3(cfgs[:4].copy(), *[P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "F")], np.ones((4, len(yrs))), np.full((4, len(yrs)), np.nan), np.zeros((4, len(yrs)), np.int64))
    t0 = time.time(); R, N = build(P, cfgs, False, 1); print("real built %.0fs, trades %s" % (time.time() - t0, format(int(N.sum()), ",")), flush=True)
    t0 = time.time(); Rc, Nc = build(P, cfgs, True, 2); print("control built %.0fs, trades %s" % (time.time() - t0, format(int(Nc.sum()), ",")), flush=True)
    np.savez_compressed(os.path.join(OUT, "v3_s%d.npz" % a.seed), cfgs=cfgs, R=R, N=N, Rc=Rc, Nc=Nc)
    for K, tmin, nmin in ((10, 2.5, 100), (50, 2.5, 100), (50, 3.5, 100), (200, 2.0, 100)):
        d1, p1 = wf(R, yrs, K, tmin, nmin, "V3 REAL   "); d2, p2 = wf(Rc, yrs, K, tmin, nmin, "V3 CONTROL")
        if K == 50 and tmin == 2.5: print(pd.concat([d1.assign(arm="real"), d2.assign(arm="ctrl")]).round(4).to_string(index=False))
    print("trades per day active: mean entries %.2f" % (N[N > 0].mean()))

if __name__ == "__main__":
    main()
