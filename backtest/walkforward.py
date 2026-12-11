#!/usr/bin/env python3
"""Walk-forward test of the MINING PROCEDURE: for each test year Y (2019-2026) choose the top-K configs using only sessions before Y,
then trade them in Y.  Pooled out-of-sample net R per trade, versus the same procedure on a coin-flip-direction control.
This gives eight out-of-sample years instead of one holdout, and it judges the procedure (what we would actually do each January)."""
import os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner100k as M

def build_R(P, arr, cfgs, control, seed, batch=5000):
    S = P["C"].shape[0]; R = np.full((len(cfgs), S), np.nan, np.float32); rng = np.random.default_rng(seed)
    for b0 in range(0, len(cfgs), batch):
        p = cfgs[b0:b0 + batch].copy(); SG = np.ones((len(p), S))
        if control:
            p[:, 14] = 1.0; SG = np.where(rng.random((len(p), S)) < .5, -1.0, 1.0)
        r = np.full((len(p), S), np.nan); M.run_batch(p, *arr, SG, r); R[b0:b0 + batch] = r
    return R

def stats(R, m, chunk=8000):
    """per-config n, mean, t over the sessions in mask m (chunked: R can be 150k x 2.8k)"""
    ns, ms, ts = [], [], []
    for b in range(0, len(R), chunk):
        X_ = R[b:b + chunk][:, m].astype(np.float64); ok = ~np.isnan(X_); n = ok.sum(1); Z = np.where(ok, X_, 0.0)
        mean = Z.sum(1) / np.maximum(n, 1); sd = np.sqrt((np.where(ok, X_ - mean[:, None], 0.0) ** 2).sum(1) / np.maximum(n - 1, 1))
        ns.append(n); ms.append(mean); ts.append(np.where(n > 2, mean / np.maximum(sd, 1e-9) * np.sqrt(n), 0.0))
    return np.concatenate(ns), np.concatenate(ms), np.concatenate(ts)

def wf(R, yrs, K, tmin, nmin, label):
    rows = []
    for Y in range(2019, 2027):
        tr = yrs < Y; te = yrs == Y
        n, mean, t = stats(R, tr); ok = (n >= nmin) & (mean > 0) & (t >= tmin)
        idx = np.where(ok)[0]
        if len(idx) == 0: rows.append((Y, 0, 0, np.nan, 0)); continue
        top = idx[np.argsort(-t[idx])[:K]]
        Xo = R[top][:, te].astype(np.float64); tot = np.nansum(Xo); cnt = (~np.isnan(Xo)).sum()
        rows.append((Y, len(idx), len(top), tot / max(cnt, 1), cnt))
    df = pd.DataFrame(rows, columns=["year", "gated", "picked", "oos_R_per_trade", "oos_trades"])
    w = df.dropna(); pooled = (w.oos_R_per_trade * w.oos_trades).sum() / w.oos_trades.sum()
    print("%s | K=%d t>=%.1f n>=%d | pooled OOS %.4f R/trade over %d trades; years positive %d/%d" % (label, K, tmin, nmin, pooled, w.oos_trades.sum(), (w.oos_R_per_trade > 0).sum(), len(w)))
    return df, pooled

def main():
    D, P, arr = X.build(); yrs = P["years"]
    cfgs = M.sample_configs(93750, 30000, 26250, np.random.default_rng(777))
    t0 = time.time(); R = build_R(P, arr, cfgs, False, 1); Rc = build_R(P, arr, cfgs, True, 2); print("built %.0fs" % (time.time() - t0))
    for K, tmin, nmin in ((10, 2.5, 100), (50, 2.5, 100), (50, 3.5, 100), (200, 2.0, 100)):
        d1, p1 = wf(R, yrs, K, tmin, nmin, "REAL   "); d2, p2 = wf(Rc, yrs, K, tmin, nmin, "CONTROL")
        if K == 50 and tmin == 2.5:
            print(pd.concat([d1.assign(arm="real"), d2.assign(arm="ctrl")]).round(4).to_string(index=False))
    np.save("backtest/out/wf_cfgs.npy", cfgs)

if __name__ == "__main__":
    main()
