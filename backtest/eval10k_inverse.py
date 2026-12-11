#!/usr/bin/env python3
"""Do the opposite: take the SAME 10,000 strategies and flip the side of every trade, then run the same accounts.

Where the original goes long, this goes short, at the same minute, with the same stop distance, the same target and the
same exit. Nothing else changes, so this is a paired test: same configs (same seed), same start dates, same account rules.

Why it is worth running: if a strategy loses g per trade gross and pays c in costs, its net is (g - c) and the flipped
version's net is (-g - c). Flipping a loser therefore only wins if it was losing by MORE THAN TWICE the cost - otherwise
you just pay the spread in the other direction. This measures which it is.

    python backtest/eval10k_inverse.py
"""
import os, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import miner100k as M, prop_mffu25 as X, eval10k as E

SEED, STEP, HOR = 20261211, 5, 504          # identical to the main run, so the configs are the same draw


def main():
    D, P, arr = X.build()
    S = len(P["years"]); cal = X.cal_days(D)
    rng = np.random.default_rng(SEED)
    cfg = M.sample_configs(6250, 2000, 1750, rng)
    starts = np.arange(0, S - HOR + 1, STEP, dtype=np.int64)
    pl = np.array(X.PLANS["Rapid 25K (intraday funded)"], float)
    risk1 = np.ones(S); szp = np.array([0.0, 30.0])

    z = np.load(os.path.join(os.path.dirname(__file__), "out", "eval10k.npz"))
    assert np.array_equal(z["cfg"], cfg), "config draw does not match the main run"
    assert np.array_equal(z["starts"], starts)
    print("paired with the main run: same %d configs, same %d start dates" % (len(cfg), len(starts)))

    cf = cfg.copy(); cf[:, 14] = 1.0                      # seed != 0 makes the kernel multiply the side by SG
    SG = -np.ones((len(cf), S))                           # ... and SG is -1 everywhere: every trade inverted
    res = np.zeros((len(cf), len(starts), E.NCOL), np.float32)
    agg = np.zeros((len(cf), 4))
    t0 = time.time()
    E.drive(cf, *arr, SG, starts, HOR, pl, cal, True, risk1, szp, res, agg)
    print("inverse %6.1f s | trades %s" % (time.time() - t0, format(int(agg[:, 0].sum()), ",")))
    np.savez_compressed(os.path.join(os.path.dirname(__file__), "out", "eval10k_inv.npz"), inv_res=res, inv_agg=agg)
    print("wrote out/eval10k_inv.npz")


if __name__ == "__main__":
    main()
