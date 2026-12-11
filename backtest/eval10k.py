#!/usr/bin/env python3
"""10,000 MNQ strategies, each run as a real MyFundedFutures 25K account: does it pass the eval, does it pay, and when?

Every strategy is simulated as a trader would live it, from many different start dates:
buy one Rapid 25K evaluation, trade 1 MNQ, pass or breach, then trade the funded account under the
INTRADAY trailing drawdown and take payouts once the $1,100 buffer clears.  The account machine is the one in
prop_mffu25.py (official rules read from MyFundedFutures' help centre, 18 hand-checked tests in test_prop_mffu25.py)
and the trade generator is the one in miner100k.py, so this script only drives them in parallel.

A paired RANDOM-DIRECTION control runs the same triggers, filters, stops and cadence with a coin-flip side each day.
Everything the real strategies achieve has to be read against what the control achieves, because picking the best of
10,000 anything produces impressive-looking winners even from noise.

    python backtest/eval10k.py --n 10000 --step 8
"""
import argparse, os, sys, time
import numpy as np, pandas as pd
import numba as nb
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M, prop_mffu25 as X

OUT = os.path.join(os.path.dirname(__file__), "out")
NB_ = X.NB
PLAN = "Rapid 25K (intraday funded)"
NCOL = 4                                   # per (config, start): status, trader payout $, sessions to pass, sessions to first payout


@nb.njit(parallel=True, cache=True)
def drive(P, O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, SG,
          starts, horizon, pl, cal, keep, risk1, szp, res, agg):
    """for each config: build its trades once, then live an account from every start date"""
    S = C.shape[0]
    ns = starts.shape[0]
    for i in nb.prange(P.shape[0]):
        has = np.zeros(S, np.bool_)
        pnl = np.zeros(S)
        nbars = np.zeros(S, np.int64)
        best = np.zeros((S, NB_))
        worst = np.zeros((S, NB_))
        X.trade_paths(P[i], O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, SG[i], has, pnl, nbars, best, worst)
        # trade-level summary (the strategy on its own, 1 MNQ, before any account rule)
        n = 0
        tot = 0.0
        win = 0.0
        los = 0.0
        sd = P[i, 11]
        for d in range(S):
            if has[d]:
                n += 1
                tot += pnl[d] / (sd * atr[d] * 2.0)        # net R
                if pnl[d] > 0:
                    win += pnl[d]
                else:
                    los -= pnl[d]
        agg[i, 0] = n
        agg[i, 1] = tot
        agg[i, 2] = win
        agg[i, 3] = los
        for j in range(ns):
            s0 = starts[j]
            dend = s0 + horizon
            if dend > S:
                dend = S
            st, pay, npay, dp, dfp, dstop = X.attempt(s0, dend, pl, has, nbars, best, worst, pnl, cal, keep, risk1, szp)
            res[i, j, 0] = st
            res[i, j, 1] = pay
            res[i, j, 2] = (dp - s0) if dp >= 0 else -1
            res[i, j, 3] = (dfp - s0) if dfp >= 0 else -1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10000)
    ap.add_argument("--step", type=int, default=8, help="one account start every N sessions")
    ap.add_argument("--horizon", type=int, default=504, help="sessions an account is allowed to run (504 = 2 years)")
    ap.add_argument("--seed", type=int, default=20261211)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()

    D, P_, arr = X.build()
    S = len(P_["years"])
    cal = X.cal_days(D)
    rng = np.random.default_rng(a.seed)
    n0 = int(a.n * 0.625); n1 = int(a.n * 0.2); n2 = a.n - n0 - n1      # same family mix as the 120k search
    cfg = M.sample_configs(n0, n1, n2, rng)
    starts = np.arange(0, S - a.horizon + 1, a.step, dtype=np.int64)
    pl = np.array(X.PLANS[PLAN], float)
    risk1 = np.ones(S)
    szp = np.array([0.0, 30.0])                                          # fixed 1 MNQ (the standing decision)
    print("configs %d | start dates per config %d | horizon %d sessions | accounts simulated %s"
          % (len(cfg), len(starts), a.horizon, format(len(cfg) * len(starts), ",")))

    out = {}
    for name, seeded in (("real", False), ("control", True)):
        SG = np.ones((len(cfg), S)) if not seeded else np.where(rng.random((len(cfg), S)) < 0.5, -1.0, 1.0)
        cf = cfg.copy()
        cf[:, 14] = 1.0 if seeded else 0.0                               # seed != 0 flips the side by SG inside the kernel
        res = np.zeros((len(cf), len(starts), NCOL), np.float32)
        agg = np.zeros((len(cf), 4))
        t0 = time.time()
        drive(cf, *arr, SG, starts, a.horizon, pl, cal, True, risk1, szp, res, agg)
        print("  %-8s %6.1f s | trades %s" % (name, time.time() - t0, format(int(agg[:, 0].sum()), ",")))
        out[name] = (res, agg)

    np.savez_compressed(os.path.join(OUT, "eval10k%s.npz" % a.tag), cfg=cfg, starts=starts, horizon=a.horizon,
                        years=P_["years"], real_res=out["real"][0], real_agg=out["real"][1],
                        ctrl_res=out["control"][0], ctrl_agg=out["control"][1])
    print("wrote", os.path.join(OUT, "eval10k%s.npz" % a.tag))


if __name__ == "__main__":
    main()
