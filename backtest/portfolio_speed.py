#!/usr/bin/env python3
"""Does a PORTFOLIO of strategies buy the frequency the arithmetic says we need, on the MFFU 25K Builder plan with two-stage sizing?

$/session = (cushion fraction x cushion / 1.3) x (trades per session) x (edge in R). One strategy with 5x the edge does not exist;
several uncorrelated strategies firing on different days raise trades-per-session instead. Components are chosen by FAMILY on
2016-2023 only (the portfolio_v2 rule: families whose share of configs positive in both train and validate beats twice the
coin-flip control's ceiling), then run together as ONE account. 2024+ is read once at the end.
    python backtest/portfolio_speed.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner100k as M
from portfolio_v2 import combine, A
from run100k import split_stats

OUT = os.path.join(os.path.dirname(__file__), "out")
BUILDER = np.array(X.PLANS["Builder 25K"], float)
FEE, HP = 150.0, 63
POL = [(0.25, 0.20), (0.35, 0.20), (0.5, 0.20), (0.5, 0.25), (0.65, 0.20), (0.65, 0.30), (0.8, 0.20)]


def pick_components(cfgs, P, arr, yrs, S):
    fs = pd.read_parquet(os.path.join(OUT, "family_stats.parquet"))
    fc = pd.read_parquet(os.path.join(OUT, "family_stats_ctrl.parquet"))
    key = ["kind", "a1", "dm", "fade", "fid"]

    def fam(df):
        d = df[(df.n_tr >= 60) & (df.n_va >= 40)].copy()
        d["allpos"] = (d.m_tr > 0) & (d.m_va > 0)
        g = d.groupby(key).agg(n=("allpos", "size"), allpos=("allpos", "mean")).reset_index()
        return g[g.n >= 25]

    gr, gc = fam(fs), fam(fc)
    ceil = gc.allpos.max()
    keep = gr[gr.allpos > 2 * ceil]
    print("control family ceiling %.3f | real families above 2x that: %d" % (ceil, len(keep)))
    tv = yrs <= 2023
    picks = []
    for _, f in keep.iterrows():
        m = np.ones(len(cfgs), bool)
        for k, c in zip(key, (0, 1, 6, 7, 9)):
            m &= cfgs[:, c] == f[k]
        idx = np.where(m)[0]
        if not len(idx):
            continue
        q = cfgs[idx]
        R = np.full((len(q), S), np.nan)
        M.run_batch(q.copy(), *arr, np.ones((len(q), S)), R)
        n, mean, t, pf = split_stats(R, tv)
        ok = n >= 150
        if not ok.any():
            continue
        j = int(np.argmax(np.where(ok, t, -9)))
        picks.append(idx[j])
    return picks


def report(name, tp, cal, S, yrs, risk1):
    has, pnl, nb, best, worst = tp
    st_in = np.where((yrs >= 2016) & (yrs <= 2023))[0][::3]
    st_ho = np.where(yrs >= 2024)[0][::3]
    tps = has.sum() / len(has)
    d = pnl[has]
    print("\n%s: %d trading sessions of %d (%.2f/session), avg $%.1f/trading day, $%.2f/session"
          % (name, has.sum(), len(has), tps, d.mean() * 2, d.mean() * 2 * tps))
    print("  %-26s %7s %8s %9s %9s %9s" % ("eval/funded", "passed", "GOT PAID", "med pass", "evals", "net $"))
    for ef, ff in POL:
        szp = np.array([ef, 20.0, 1.0, 1.0, ff, 20.0])
        for lab, starts in (("IS", st_in), ("HO", st_ho)):
            paid = passed = 0; net = 0.0; nev = 0.0; pd_ = []
            for d0 in starts:
                dend = min(d0 + HP, S)
                bought, tot, npay, fpass, fpay, st, fees = X.life(int(d0), int(dend), BUILDER, has, nb, best, worst, pnl, cal, True, True, FEE, risk1, szp)
                if fpass >= 0: passed += 1; pd_.append(fpass - d0 + 1)
                if fpay >= 0: paid += 1
                net += tot - fees; nev += bought
            n = len(starts)
            print("  %-26s %6.0f%% %7.0f%% %9s %9.1f %9.0f" % ("%.2f / %.2f %s" % (ef, ff, lab), 100 * passed / n, 100 * paid / n,
                  ("%.0f" % np.median(pd_)) if pd_ else "-", nev / n, net / n))


def main():
    D, P, arr = X.build(); S = len(P["years"]); yrs = P["years"]; cal = X.cal_days(D)
    cfgs = np.load(os.path.join(OUT, "payout_search.npz"), allow_pickle=True)["cfgs"]
    picks = pick_components(cfgs, P, arr, yrs, S)
    comps = [A] + [cfgs[i] for i in picks]
    print("portfolio components (Candidate A + %d family picks)" % len(picks))
    trs = []; risks = []
    for p in comps:
        tp = X.paths(p, P, arr); trs.append(tp)
        risks.append(np.where(tp[0], (p[11] if p[10] == 0 else 0.75) * P["atr"] * 2.0 + 1.5, 0.0))
    r1A = np.minimum(0.25 * P["atr"], 125.0) * 2.0
    r1A = np.where(r1A > 0, r1A, 1e9)
    report("Candidate A alone", trs[0], cal, S, yrs, r1A)
    for cap in (150.0, 250.0):
        tp = combine(trs, S, risks, cap=cap)
        # one-contract risk of the COMBINED day = sum of the component risks actually taken that day, approximated by the worst bar
        rk = np.maximum(-tp[4].min(axis=1), 1.0)
        rk = np.where(tp[0], rk, 1e9)
        report("Portfolio of %d, same-day risk cap $%d" % (len(comps), cap), tp, cal, S, yrs, rk)


if __name__ == "__main__":
    main()
