#!/usr/bin/env python3
"""Is "flip the losers" implementable? Pick the losing strategies using 2016-2023 only, invert them, and judge them on 2024-26."""
import sys, os, time
import numpy as np, numba as nb
sys.path.insert(0, os.path.dirname(__file__))
import miner100k as M, prop_mffu25 as X
NB_ = X.NB


@nb.njit(parallel=True, cache=True)
def periodR(P, O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, SG, yrs, out):
    """mean net R per trade, split in-sample (<=2023) / holdout (2024+)"""
    S = C.shape[0]
    for i in nb.prange(P.shape[0]):
        has = np.zeros(S, np.bool_); pnl = np.zeros(S); nbz = np.zeros(S, np.int64)
        best = np.zeros((S, NB_)); worst = np.zeros((S, NB_))
        X.trade_paths(P[i], O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, SG[i], has, pnl, nbz, best, worst)
        a = 0.0; na = 0; b = 0.0; nb2 = 0
        for d in range(S):
            if has[d]:
                r = pnl[d] / (P[i, 11] * atr[d] * 2.0)
                if yrs[d] <= 2023:
                    a += r; na += 1
                else:
                    b += r; nb2 += 1
        out[i, 0] = a / na if na > 0 else np.nan
        out[i, 1] = na
        out[i, 2] = b / nb2 if nb2 > 0 else np.nan
        out[i, 3] = nb2


def main():
    D, P, arr = X.build(); S = len(P["years"]); yrs = P["years"].astype(np.int64)
    rng = np.random.default_rng(20261211); cfg = M.sample_configs(6250, 2000, 1750, rng)
    z = np.load(os.path.join(os.path.dirname(__file__), "out", "eval10k.npz")); assert np.array_equal(z["cfg"], cfg)
    zi = np.load(os.path.join(os.path.dirname(__file__), "out", "eval10k_inv.npz"))
    R, I = z["real_res"], zi["inv_res"]; ho = yrs[z["starts"]] >= 2024
    o = np.zeros((len(cfg), 4)); oi = np.zeros((len(cfg), 4)); ci = cfg.copy(); ci[:, 14] = 1.0
    t = time.time()
    periodR(cfg, *arr, np.ones((len(cfg), S)), yrs, o)
    periodR(ci, *arr, -np.ones((len(cfg), S)), yrs, oi)
    print("per-period edges computed in %.0f s\n" % (time.time() - t))
    tr_o, ho_o, tr_i, ho_i = o[:, 0], o[:, 2], oi[:, 0], oi[:, 2]
    ok = ~np.isnan(tr_o) & ~np.isnan(ho_o) & ~np.isnan(tr_i) & ~np.isnan(ho_i) & (o[:, 1] >= 100) & (o[:, 3] >= 40)
    print("==== pick the losers using 2016-2023 ONLY, flip them, judge on 2024-26 (%d strategies qualify) ====\n" % ok.sum())
    for thr, lab in [(0.0, "lost anything"), (0.0315, "lost more than the 0.0315R round-trip cost"),
                     (0.05, "lost more than 0.05R"), (0.10, "lost more than 0.10R")]:
        sel = ok & (tr_o < -thr)
        if sel.sum() < 20: continue
        print("   selected: %s  (n=%d)" % (lab, sel.sum()))
        print("      2024-26 traded as is : %+.4f R | accounts paid %5.2f%% | avg payout $%4.0f"
              % (np.mean(ho_o[sel]), 100 * (R[sel][:, ho, 3] >= 0).mean(), R[sel][:, ho, 1].mean()))
        print("      2024-26 FLIPPED      : %+.4f R | accounts paid %5.2f%% | avg payout $%4.0f | %.1f%% of them profitable\n"
              % (np.mean(ho_i[sel]), 100 * (I[sel][:, ho, 3] >= 0).mean(), I[sel][:, ho, 1].mean(), 100 * np.mean(ho_i[sel] > 0)))
    print("   reference, ALL %d: 2024-26 as is %+.4f R (paid %.2f%%) | flipped %+.4f R (paid %.2f%%)"
          % (ok.sum(), np.mean(ho_o[ok]), 100 * (R[ok][:, ho, 3] >= 0).mean(), np.mean(ho_i[ok]), 100 * (I[ok][:, ho, 3] >= 0).mean()))
    print("\n==== does the in-sample edge predict the out-of-sample edge at all? ====")
    print("   correlation of 2016-23 edge with 2024-26 edge: r = %+.3f" % np.corrcoef(tr_o[ok], ho_o[ok])[0, 1])
    q = np.percentile(tr_o[ok], [0, 20, 40, 60, 80, 100])
    for lo, hi in zip(q[:-1], q[1:]):
        m = ok & (tr_o >= lo) & (tr_o <= hi)
        print("   2016-23 edge %+.3f..%+.3f (n=%4d) -> 2024-26: as is %+.4f | flipped %+.4f" % (lo, hi, m.sum(), np.mean(ho_o[m]), np.mean(ho_i[m])))
    np.savez_compressed(os.path.join(os.path.dirname(__file__), "out", "eval10k_periods.npz"),
                        tr_o=tr_o, ho_o=ho_o, tr_i=tr_i, ho_i=ho_i, ok=ok)


if __name__ == "__main__":
    main()
