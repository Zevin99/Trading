#!/usr/bin/env python3
"""Search for a strategy that PASSES FAST and CONVERTS TO A PAYOUT, using two-stage sizing on the MFFU 25K Builder plan.

What changed vs earlier searches: the evaluation and the funded account are sized separately (only $150 is at risk in an
evaluation, so it is sized aggressively; the funded account is sized to survive). Configs are scored on what the user
actually wants - the chance of a first payout inside ~3 months, net of every evaluation fee - not on dollars per trade.
Frequency is the lever the arithmetic points at, so configs trading fewer than 1 session in 3 are skipped.
Selection uses starts whose window ends before 2024. 2024+ and a coin-flip-direction control are read afterwards.
    python backtest/speed_search.py --n1 12000 --n3 12000
"""
import argparse, os, sys, time
import numpy as np, numba as nb
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner100k as M, miner_v3 as V

OUT = os.path.join(os.path.dirname(__file__), "out")
# (eval cushion fraction, funded cushion fraction) - the two-stage policies worth testing
POL = np.array([[0.8, 0.5], [1.0, 0.5], [1.3, 0.5], [1.3, 0.3], [2.0, 0.5]], float)
HP = 63          # payout horizon: ~3 months
FEE = 150.0
MINTR = 900      # at least ~1 session in 3 over 2770 sessions


@nb.njit(cache=True)
def score(has, nbars, best, worst, pnl, cal, pl, starts, risk1, out, k0):
    S = has.shape[0]
    for z in range(POL.shape[0]):
        szp = np.array([POL[z, 0], 20.0, 1.0, 1.0, POL[z, 1], 20.0])
        paid = 0.0; passed = 0.0; net = 0.0; sump = 0.0; npas = 0.0
        for s in starts:
            r = X.life(s, min(s + HP, S), pl, has, nbars, best, worst, pnl, cal, True, True, FEE, risk1, szp)
            if r[4] >= 0: paid += 1.0
            if r[3] >= 0:
                passed += 1.0; sump += r[3] - s + 1; npas += 1.0
            net += r[1] - r[6]
        m = starts.shape[0]
        out[z, k0] = paid / m
        out[z, k0 + 1] = net / m
        out[z, k0 + 2] = sump / npas if npas > 0 else 999.0
        out[z, k0 + 3] = passed / m


@nb.njit(parallel=True, cache=True)
def drive1(P, O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, SG, cal, pl, st_in, st_ho, risk1, res, ntr):
    S = C.shape[0]
    for i in nb.prange(P.shape[0]):
        has = np.zeros(S, np.bool_); pnl = np.zeros(S); nbars = np.zeros(S, np.int64)
        best = np.zeros((S, X.NB)); worst = np.zeros((S, X.NB))
        X.trade_paths(P[i], O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, SG[i], has, pnl, nbars, best, worst)
        ntr[i] = has.sum()
        if ntr[i] < MINTR: continue
        r1 = np.minimum(P[i, 11] * atr, 125.0) * 2.0
        for j in range(S):
            if r1[j] <= 0: r1[j] = 1e9
        score(has, nbars, best, worst, pnl, cal, pl, st_in, r1, res[i], 0)
        score(has, nbars, best, worst, pnl, cal, pl, st_ho, r1, res[i], 4)


@nb.njit(parallel=True, cache=True)
def drive3(P, O, H, L, C, VW, atr, d_open, F, SG, cal, pl, st_in, st_ho, res, ntr):
    S = C.shape[0]
    for i in nb.prange(P.shape[0]):
        R = np.zeros(S); pnl = np.zeros(S); N = np.zeros(S, np.int64); nbars = np.zeros(S, np.int64)
        best = np.zeros((S, V.NB)); worst = np.zeros((S, V.NB))
        V.run3(P[i], O, H, L, C, VW, atr, d_open, F, SG[i], R, pnl, N, nbars, best, worst, True)
        has = N > 0
        ntr[i] = has.sum()
        if ntr[i] < MINTR: continue
        r1 = np.minimum(P[i, 11] * atr, 125.0) * 2.0 if P.shape[1] > 11 else atr * 0 + 250.0
        for j in range(S):
            if r1[j] <= 0: r1[j] = 1e9
        score(has, nbars, best, worst, pnl, cal, pl, st_in, r1, res[i], 0)
        score(has, nbars, best, worst, pnl, cal, pl, st_ho, r1, res[i], 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n1", type=int, default=12000); ap.add_argument("--n3", type=int, default=12000)
    ap.add_argument("--seed", type=int, default=77); ap.add_argument("--step", type=int, default=4)
    a = ap.parse_args()
    t0 = time.time()
    D, P, arr = X.build(); yrs = P["years"]; S = len(yrs); cal = X.cal_days(D)
    pl = np.array(X.PLANS["Builder 25K"], float)
    s24 = int(np.argmax(yrs >= 2024))
    st_in = np.arange(0, s24 - HP, a.step, dtype=np.int64); st_ho = np.arange(s24, S - HP, a.step, dtype=np.int64)
    rng = np.random.default_rng(a.seed)
    c1 = M.sample_configs(int(a.n1 * .6), int(a.n1 * .2), a.n1 - int(a.n1 * .6) - int(a.n1 * .2), rng)
    c3 = V.sample3(a.n3, rng)
    arr3 = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "F")]
    print("%d one-entry + %d multi-entry configs | %d in-sample starts, %d hold-out | policies %s"
          % (len(c1), len(c3), len(st_in), len(st_ho), POL.tolist()), flush=True)
    res = {}; ntr = {}
    for tag, cfg in (("real", 1), ("ctrl", 0)):
        # the kernels only consult sg when the config's seed field is non-zero (miner100k index 14, miner_v3 index 15).
        # Leaving it at 0 silently disables the control, so set it here.
        c1 = c1.copy(); c3 = c3.copy()
        c1[:, 14] = 0.0 if cfg else 1.0
        c3[:, 15] = 0.0 if cfg else 1.0
        sg1 = np.ones((len(c1), S)) if cfg else rng.choice(np.array([-1.0, 1.0]), size=(len(c1), S))
        sg3 = np.ones((len(c3), S)) if cfg else rng.choice(np.array([-1.0, 1.0]), size=(len(c3), S))
        r1 = np.zeros((len(c1), POL.shape[0], 8)); n1 = np.zeros(len(c1), np.int64)
        drive1(c1, *arr, sg1, cal, pl, st_in, st_ho, np.ones(S), r1, n1)
        print("  %s one-entry done %.0fs" % (tag, time.time() - t0), flush=True)
        r3 = np.zeros((len(c3), POL.shape[0], 8)); n3 = np.zeros(len(c3), np.int64)
        drive3(c3, *arr3, sg3, cal, pl, st_in, st_ho, r3, n3)
        print("  %s multi-entry done %.0fs" % (tag, time.time() - t0), flush=True)
        res[tag] = (r1, r3); ntr[tag] = (n1, n3)
    os.makedirs(OUT, exist_ok=True)
    np.savez_compressed(os.path.join(OUT, "speed_search.npz"), c1=c1, c3=c3, pol=POL,
                        real1=res["real"][0], real3=res["real"][1], ctrl1=res["ctrl"][0], ctrl3=res["ctrl"][1],
                        ntr1=ntr["real"][0], ntr3=ntr["real"][1], cn1=ntr["ctrl"][0], cn3=ntr["ctrl"][1],
                        st_in=st_in, st_ho=st_ho)
    print("saved backtest/out/speed_search.npz in %.0fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
