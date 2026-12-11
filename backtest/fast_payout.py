#!/usr/bin/env python3
"""Search for strategies that reach a FIRST PAYOUT within a month (21 sessions) of buying an MFFU Rapid 25K evaluation.

Each (strategy, size) is lived from many start dates: buy an eval, trade `ce` MNQ until it passes, then `cf` MNQ funded, buy a new eval
($109) after any breach, stop at 21 sessions -> paid within a month? fees spent?  The same policy over 126 sessions (6 months) gives the
longer-run net, so a strategy that 'pays fast' by burning evals is visible.  Selection uses accounts opened 2016-2023 only (their 6-month
window ends before 2024); 2024+ and ES x4 are read afterwards; a coin-flip-direction control runs the identical pipeline.
Strategy grids: miner100k (one entry a day) and miner_v3 (up to 3 entries a day, trailing exits) - both verified kernels.
    python backtest/fast_payout.py --n1 20000 --n3 20000
"""
import argparse, os, sys, time
import numpy as np, numba as nb
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner100k as M, miner_v3 as V

OUT = os.path.join(os.path.dirname(__file__), "out")
SIZES = np.array([[3, 1], [5, 2], [8, 3], [10, 4], [15, 5], [20, 8]], float)
H1, H6 = 21, 126


@nb.njit(cache=True)
def score(has, nbars, best, worst, pnl, cal, pl, starts, sizes, out, k0):
    S = has.shape[0]; one = np.ones(S)
    for z in range(sizes.shape[0]):
        szp = np.array([0.0, 30.0, sizes[z, 0], sizes[z, 1]])
        p1 = 0.0; n6 = 0.0; f1 = 0.0
        for s in starts:
            r = X.life(s, min(s + H1, S), pl, has, nbars, best, worst, pnl, cal, True, True, 109.0, one, szp)
            if r[4] >= 0: p1 += 1.0
            f1 += r[6]
            r6 = X.life(s, min(s + H6, S), pl, has, nbars, best, worst, pnl, cal, True, True, 109.0, one, szp)
            n6 += r6[1] - r6[6]
        m = starts.shape[0]
        out[z, k0] = p1 / m; out[z, k0 + 1] = n6 / m; out[z, k0 + 2] = f1 / m


@nb.njit(parallel=True, cache=True)
def drive1(P, O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, SG, cal, pl, st_in, st_ho, sizes, res, ntr):
    S = C.shape[0]
    for i in nb.prange(P.shape[0]):
        has = np.zeros(S, np.bool_); pnl = np.zeros(S); nbars = np.zeros(S, np.int64)
        best = np.zeros((S, X.NB)); worst = np.zeros((S, X.NB))
        X.trade_paths(P[i], O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, SG[i], has, pnl, nbars, best, worst)
        ntr[i] = has.sum()
        if ntr[i] < 300: continue                       # fewer than ~28 trading days a year cannot pay inside a month
        score(has, nbars, best, worst, pnl, cal, pl, st_in, sizes, res[i], 0)
        score(has, nbars, best, worst, pnl, cal, pl, st_ho, sizes, res[i], 3)


@nb.njit(parallel=True, cache=True)
def drive3(P, O, H, L, C, VW, atr, d_open, F, SG, cal, pl, st_in, st_ho, sizes, res, ntr):
    S = C.shape[0]
    for i in nb.prange(P.shape[0]):
        R = np.zeros(S); pnl = np.zeros(S); N = np.zeros(S, np.int64); nbars = np.zeros(S, np.int64)
        best = np.zeros((S, V.NB)); worst = np.zeros((S, V.NB))
        V.run3(P[i], O, H, L, C, VW, atr, d_open, F, SG[i], R, pnl, N, nbars, best, worst, True)
        has = N > 0
        ntr[i] = has.sum()
        if ntr[i] < 300: continue
        score(has, nbars, best, worst, pnl, cal, pl, st_in, sizes, res[i], 0)
        score(has, nbars, best, worst, pnl, cal, pl, st_ho, sizes, res[i], 3)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n1", type=int, default=20000); ap.add_argument("--n3", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=31); ap.add_argument("--step", type=int, default=3); ap.add_argument("--tag", default=""); ap.add_argument("--plan", default="Rapid 25K (intraday funded)")
    a = ap.parse_args()
    D, P, arr = X.build(); yrs = P["years"]; S = len(yrs); cal = X.cal_days(D); pl = np.array(X.PLANS[a.plan], float); print("plan:", a.plan)
    s24 = int(np.argmax(yrs >= 2024))
    st_in = np.arange(0, s24 - H6, a.step, dtype=np.int64); st_ho = np.arange(s24, S - H6, a.step, dtype=np.int64)
    rng = np.random.default_rng(a.seed)
    c1 = M.sample_configs(int(a.n1 * .625), int(a.n1 * .2), a.n1 - int(a.n1 * .625) - int(a.n1 * .2), rng); c3 = V.sample3(a.n3, rng)
    arr3 = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "F")]
    print("starts: %d in-sample (6-month window ends before 2024), %d holdout | sizes %s" % (len(st_in), len(st_ho), SIZES.astype(int).tolist()), flush=True)
    out = {}
    for arm in ("real", "ctrl"):
        for grid, cf in (("v1", c1), ("v3", c3)):
            p = cf.copy(); SG = np.ones((len(p), S))
            if arm == "ctrl":
                SG = np.where(rng.random((len(p), S)) < .5, -1.0, 1.0)
                if grid == "v1": p[:, 14] = 1.0
                else: p[:, 15] = 1.0
            res = np.full((len(p), len(SIZES), 6), np.nan); ntr = np.zeros(len(p), np.int64); t0 = time.time()
            if grid == "v1": drive1(p, *arr, SG, cal, pl, st_in, st_ho, SIZES, res, ntr)
            else: drive3(p, *arr3, SG, cal, pl, st_in, st_ho, SIZES, res, ntr)
            ok = ~np.isnan(res[:, 0, 0])
            print("  %-4s %s: %6.0fs | configs scored %d of %d | best P(paid<=1 month) in-sample %.1f%%" % (arm, grid, time.time() - t0, ok.sum(), len(p), 100 * np.nanmax(res[:, :, 0])), flush=True)
            out[arm + "_" + grid] = (res, ntr)
    np.savez_compressed(os.path.join(OUT, "fast_payout%s.npz" % a.tag), c1=c1, c3=c3, sizes=SIZES, st_in=st_in, st_ho=st_ho,
                        **{k + "_res": v[0] for k, v in out.items()}, **{k + "_ntr": v[1] for k, v in out.items()})
    print("saved")


if __name__ == "__main__":
    main()
