#!/usr/bin/env python3
"""Run the 100k+ MNQ search (miner100k.py), calibrate it with a paired random-direction control, then read the HOLDOUT once.

    python backtest/run100k.py --n0 75000 --n1 25000 --n2 20000
Writes backtest/out/miner100k_stats.parquet (every config) and backtest/finalists_100k.csv (diverse, gate-passing, holdout-read).
"""
import argparse, os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M

TRAIN = (2016, 2020); VAL = (2021, 2023); HOLD = (2024, 2026)


def split_stats(R, m):
    X = R[:, m]; ok = ~np.isnan(X); n = ok.sum(1); Z = np.where(ok, X, 0.0)
    mean = Z.sum(1) / np.maximum(n, 1); dev = np.where(ok, X - mean[:, None], 0.0)
    sd = np.sqrt((dev ** 2).sum(1) / np.maximum(n - 1, 1)); pos = np.where(Z > 0, Z, 0).sum(1); neg = -np.where(Z < 0, Z, 0).sum(1)
    return n, mean, np.where(n > 2, mean / np.maximum(sd, 1e-9) * np.sqrt(n), 0.0), np.where(neg > 0, pos / np.maximum(neg, 1e-9), np.where(pos > 0, 9.0, 0.0))


def run_all(P, cfgs, masks, batch=3000, seed_null=False, keep=None):
    arr = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
    S = P["C"].shape[0]; cols = {}
    kept = {}
    for b0 in range(0, len(cfgs), batch):
        p = cfgs[b0:b0 + batch].copy()
        if seed_null:
            p[:, 14] = 1.0
            SG = np.where(np.random.default_rng(977 + b0).random((len(p), S)) < 0.5, -1.0, 1.0)   # independent coin flip per config and day
        else:
            SG = np.ones((len(p), S))
        R = np.full((len(p), S), np.nan)
        M.run_batch(p, *arr, SG, R)
        for name, m in masks.items():
            n, mean, t, pf = split_stats(R, m)
            for nm, v in (("n", n), ("mean", mean), ("t", t), ("pf", pf)):
                cols.setdefault(f"{nm}_{name}", []).append(v)
        if keep is not None:
            for i in range(len(p)):
                if (b0 + i) in keep: kept[b0 + i] = R[i].copy()
    return pd.DataFrame({k: np.concatenate(v) for k, v in cols.items()}), kept


def gate(df):
    return ((df.n_tr >= 100) & (df.n_va >= 60) & (df.mean_tr > 0) & (df.mean_va > 0) & (df.pf_tr >= 1.15) & (df.pf_va >= 1.15) & (df.t_tv >= 2.5))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n0", type=int, default=75000); ap.add_argument("--n1", type=int, default=25000); ap.add_argument("--n2", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=100); ap.add_argument("--out", default="backtest/out/miner100k_stats.parquet"); a = ap.parse_args()
    t0 = time.time(); D = data1m.build(); P = M.prep(D); yrs = P["years"]
    masks = {"tr": (yrs >= TRAIN[0]) & (yrs <= TRAIN[1]), "va": (yrs >= VAL[0]) & (yrs <= VAL[1]), "ho": (yrs >= HOLD[0]) & (yrs <= HOLD[1])}
    masks["tv"] = masks["tr"] | masks["va"]
    print("sessions tradable: %d (train %d, validate %d, holdout %d)  thresholds %s" % (P["valid"].sum(), (masks["tr"] & P["valid"]).sum(), (masks["va"] & P["valid"]).sum(), (masks["ho"] & P["valid"]).sum(), P["thr"]))
    rng = np.random.default_rng(a.seed); cfgs = M.sample_configs(a.n0, a.n1, a.n2, rng); N = len(cfgs)
    print("configs:", N, " (K0 %d, K1 %d, K2 %d)" % (a.n0, a.n1, a.n2))
    # compile once on a few configs (numba) so the timings below are real
    run_all(P, cfgs[:8], masks, batch=8)
    t1 = time.time(); df, _ = run_all(P, cfgs, masks); print("real search: %.0fs" % (time.time() - t1))
    t1 = time.time(); nd, _ = run_all(P, cfgs, masks, seed_null=True); print("random-direction control (same triggers, coin-flip side per day): %.0fs" % (time.time() - t1))
    meta = pd.DataFrame(cfgs, columns=["kind", "a1", "W", "TF", "t0", "t1", "dmode", "fade", "kth", "filt", "skind", "stop_k", "target_r", "hold", "seed"])
    df = pd.concat([meta, df], axis=1); nd = pd.concat([meta, nd], axis=1)
    df["gate"] = gate(df).to_numpy(); nd["gate"] = gate(nd).to_numpy()
    df["desc"] = [M.describe(p) for p in cfgs]
    print("\n=== gate (train+validate only): n>=100/60, mean R>0 and PF>=1.15 in BOTH, pooled t>=2.5 ===")
    print("real configs passing: %d of %d (%.2f%%)" % (df.gate.sum(), N, 100 * df.gate.mean()))
    print("random-direction control passing: %d of %d (%.2f%%)  -> chance alone gives ~%.0f of the real passers" % (nd.gate.sum(), N, 100 * nd.gate.mean(), nd.gate.mean() * N))
    # holdout: read ONLY for gate passers
    pr = df[df.gate]; pn = nd[nd.gate]
    def ho(x): return dict(n=len(x), prof=100 * float((x.mean_ho > 0).mean()) if len(x) else 0, pf115=100 * float(((x.pf_ho >= 1.15) & (x.mean_ho > 0)).mean()) if len(x) else 0,
                           t165=int((x.t_ho >= 1.65).sum()), t2=int((x.t_ho >= 2.0).sum()), avgR=float(x.mean_ho.mean()) if len(x) else 0)
    hr, hn = ho(pr), ho(pn)
    print("\n=== HOLDOUT 2024-2026, read once, gate passers only ===")
    print("real passers:    n=%d  profitable on holdout %.1f%%  PF>=1.15 %.1f%%  one-sided t>=1.65: %d  t>=2.0: %d  mean R/trade %+.3f" % (hr["n"], hr["prof"], hr["pf115"], hr["t165"], hr["t2"], hr["avgR"]))
    print("control passers: n=%d  profitable on holdout %.1f%%  PF>=1.15 %.1f%%  one-sided t>=1.65: %d  t>=2.0: %d  mean R/trade %+.3f" % (hn["n"], hn["prof"], hn["pf115"], hn["t165"], hn["t2"], hn["avgR"]))
    cols = ["desc", "n_tr", "mean_tr", "pf_tr", "n_va", "mean_va", "pf_va", "t_tv", "n_ho", "mean_ho", "pf_ho", "t_ho"]
    fin = pr.sort_values("t_tv", ascending=False)[cols].round(3); fin.to_csv(os.path.join(os.path.dirname(__file__), "finalists_100k.csv"), index=False)
    print("wrote backtest/finalists_100k.csv (%d gate passers, selected on train+validate only; holdout columns are for checking, not selection)" % len(fin))
    os.makedirs(os.path.dirname(a.out), exist_ok=True); df.to_parquet(a.out); nd.to_parquet(a.out.replace(".parquet", "_null.parquet"))
    print("wrote", a.out, " total %.0fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
