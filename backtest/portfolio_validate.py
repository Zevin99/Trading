#!/usr/bin/env python3
"""Validate the winning portfolio setting on a SECOND MARKET (ES x4) and at the 6-week payout horizon.

The NQ 2024+ hold-out has been read many times while tuning the risk cap and the two sizing stages, so it is no longer a
clean test. ES x4 is a different instrument the components were never chosen on: the same 19 NQ-picked configs are run on
ES bars, unchanged. Also reports the user's real target - a first payout inside ~6 weeks (32 sessions).
    python backtest/portfolio_validate.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner100k as M, data1m
from portfolio_v2 import combine, A
from portfolio_speed import pick_components, BUILDER, FEE

CAP, EF, FF = 150.0, 0.35, 0.20


def build_market(path, cache, scale):
    D = data1m.build(path=path, cache=cache, scale=scale)
    P = M.prep(D)
    arr = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
    return D, P, arr


def run(name, comps, D, P, arr, horizons=(32, 63)):
    S = len(P["years"]); yrs = P["years"]; cal = X.cal_days(D)
    trs = []; risks = []
    for p in comps:
        tp = X.paths(p, P, arr); trs.append(tp)
        risks.append(np.where(tp[0], (p[11] if p[10] == 0 else 0.75) * P["atr"] * 2.0 + 1.5, 0.0))
    has, pnl, nb, best, worst = combine(trs, S, risks, cap=CAP)
    rk = np.where(has, np.maximum(-worst.min(axis=1), 1.0), 1e9)
    szp = np.array([EF, 20.0, 1.0, 1.0, FF, 20.0])
    print("\n%s: %.2f trades/session, $%.2f per session" % (name, has.sum() / S, pnl[has].mean() * 2 * has.sum() / S))
    for H in horizons:
        for lab, sel in (("2016-2023", (yrs >= 2016) & (yrs <= 2023)), ("2024+", yrs >= 2024)):
            starts = np.where(sel)[0][::3]
            paid = passed = 0; net = 0.0; nev = 0.0; pd_ = []
            for d0 in starts:
                dend = min(d0 + H, S)
                bought, tot, npay, fpass, fpay, st, fees = X.life(int(d0), int(dend), BUILDER, has, nb, best, worst, pnl, cal, True, True, FEE, rk, szp)
                if fpass >= 0: passed += 1; pd_.append(fpass - d0 + 1)
                if fpay >= 0: paid += 1
                net += tot - fees; nev += bought
            n = len(starts)
            print("  %2d sessions (%.1f wks) %-10s passed %3.0f%% | PAID %3.0f%% | med pass %4s | evals %.1f | net $%5.0f"
                  % (H, H / 5, lab, 100 * passed / n, 100 * paid / n, ("%.0f" % np.median(pd_)) if pd_ else "-", nev / n, net / n))


def main():
    Dn, Pn, an = build_market("data/NQ_1m.parquet", "backtest/out/nq1m_sessions.npz", 1.0)
    cfgs = np.load("backtest/out/payout_search.npz", allow_pickle=True)["cfgs"]
    picks = pick_components(cfgs, Pn, an, Pn["years"], len(Pn["years"]))
    comps = [A] + [cfgs[i] for i in picks]
    print("setting under test: same-day risk cap $%d, eval %.2f cushion, funded %.2f cushion, %d components" % (CAP, EF, FF, len(comps)))
    run("NQ (components chosen here - NOT independent)", comps, Dn, Pn, an)
    De, Pe, ae = build_market("data/ES_1m.parquet", "backtest/out/es1m_x4_sessions.npz", 4.0)
    run("ES x4 (never used to choose anything)", comps, De, Pe, ae)


if __name__ == "__main__":
    main()


def control():
    """Same account policy, coin-flip trade directions. If this also pays, the money is coming from the PLAN's economics
    (a $150 downside against a capped payout with a random-walk climb), not from any edge in the strategies."""
    Dn, Pn, an = build_market("data/NQ_1m.parquet", "backtest/out/nq1m_sessions.npz", 1.0)
    cfgs = np.load("backtest/out/payout_search.npz", allow_pickle=True)["cfgs"]
    picks = pick_components(cfgs, Pn, an, Pn["years"], len(Pn["years"]))
    rng = np.random.default_rng(5)
    S = len(Pn["years"])
    comps = []
    for p in [A] + [cfgs[i] for i in picks]:
        q = np.array(p, float).copy(); q[14] = 1.0          # turn ON the coin-flip side
        comps.append(q)
    cal = X.cal_days(Dn); yrs = Pn["years"]
    trs = []; risks = []
    for q in comps:
        has = np.zeros(S, np.bool_); pnl = np.zeros(S); nb = np.zeros(S, np.int64)
        best = np.zeros((S, X.NB)); worst = np.zeros((S, X.NB))
        sg = rng.choice(np.array([-1.0, 1.0]), size=S)
        X.trade_paths(q, *an, sg, has, pnl, nb, best, worst)
        trs.append((has, pnl, nb, best, worst))
        risks.append(np.where(has, (q[11] if q[10] == 0 else 0.75) * Pn["atr"] * 2.0 + 1.5, 0.0))
    has, pnl, nb, best, worst = combine(trs, S, risks, cap=CAP)
    rk = np.where(has, np.maximum(-worst.min(axis=1), 1.0), 1e9)
    szp = np.array([EF, 20.0, 1.0, 1.0, FF, 20.0])
    print("\nCOIN-FLIP CONTROL on NQ: %.2f trades/session, $%.2f per session (should be ~0 or negative)"
          % (has.sum() / S, pnl[has].mean() * 2 * has.sum() / S))
    for H in (32, 63):
        for lab, sel in (("2016-2023", (yrs >= 2016) & (yrs <= 2023)), ("2024+", yrs >= 2024)):
            starts = np.where(sel)[0][::3]
            paid = passed = 0; net = 0.0; nev = 0.0
            for d0 in starts:
                dend = min(d0 + H, S)
                bought, tot, npay, fpass, fpay, st, fees = X.life(int(d0), int(dend), BUILDER, has, nb, best, worst, pnl, cal, True, True, FEE, rk, szp)
                if fpass >= 0: passed += 1
                if fpay >= 0: paid += 1
                net += tot - fees; nev += bought
            n = len(starts)
            print("  %2d sessions %-10s passed %3.0f%% | PAID %3.0f%% | evals %.1f | net $%5.0f" % (H, lab, 100 * passed / n, 100 * paid / n, nev / n, net / n))


if __name__ == "__main__" and "--control" in sys.argv:
    control()
