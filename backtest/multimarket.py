#!/usr/bin/env python3
"""Lever: run the SAME rule on TWO markets at once. Does it buy frequency, or just double the same bet?

Candidate A trades 0.21 sessions on NQ. Adding ES is the cheapest way to raise trades-per-session without needing a
new edge - IF the two are not the same trade. They are both equity indices, so the question is empirical: how often do
they fire on the same day, how correlated are the results, and does the combination pass the MFFU evaluation faster
per unit of risk than NQ alone?
    python backtest/multimarket.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner100k as M, data1m

A0 = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0]
BUILDER = np.array(X.PLANS["Builder 25K"], float)
FEE = 150.0


def market(path, cache, scale):
    D = data1m.build(path=path, cache=cache, scale=scale)
    P = M.prep(D)
    arr = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
    return D, P, arr


def main():
    Dn, Pn, an = market("data/NQ_1m.parquet", "backtest/out/nq1m_sessions.npz", 1.0)
    De, Pe, ae = market("data/ES_1m.parquet", "backtest/out/es1m_x4_sessions.npz", 4.0)
    # align on calendar date, since the two caches can differ by a session
    dn = {d: i for i, d in enumerate(Dn["days"])}
    de = {d: i for i, d in enumerate(De["days"])}
    common = sorted(set(dn) & set(de))
    print("NQ %d sessions, ES %d sessions, %d in common" % (len(dn), len(de), len(common)))
    tn = X.paths(A0, Pn, an)
    te = X.paths(A0, Pe, ae)
    ni = np.array([dn[d] for d in common]); ei = np.array([de[d] for d in common])
    hn, pn_ = tn[0][ni], tn[1][ni]
    he, pe_ = te[0][ei], te[1][ei]
    S = len(common)
    print("\nFiring pattern over %d common sessions:" % S)
    print("  NQ only        %4d  (%.0f%%)" % ((hn & ~he).sum(), 100 * (hn & ~he).sum() / S))
    print("  ES only        %4d  (%.0f%%)" % ((he & ~hn).sum(), 100 * (he & ~hn).sum() / S))
    print("  BOTH same day  %4d  (%.0f%%)" % ((hn & he).sum(), 100 * (hn & he).sum() / S))
    print("  either         %4d  (%.2f trades/session vs %.2f for NQ alone)"
          % ((hn | he).sum(), (hn | he).sum() / S, hn.sum() / S))
    bothm = hn & he
    if bothm.sum() > 10:
        c = np.corrcoef(pn_[bothm], pe_[bothm])[0, 1]
        print("\n  On the %d days BOTH fire, result correlation: %+.2f" % (bothm.sum(), c))
        print("  (near +1 means it is one bet in two accounts - no diversification, just double size)")
    print("\nPer-trade edge, $ at 1 micro each:")
    print("  NQ      %4d trades, $%5.1f/trade" % (hn.sum(), pn_[hn].mean() * 2))
    print("  ES x4   %4d trades, $%5.1f/trade" % (he.sum(), pe_[he].mean() * 2))
    daily_nq = np.where(hn, pn_, 0.0) * 2
    daily_both = (np.where(hn, pn_, 0.0) + np.where(he, pe_, 0.0)) * 2
    for nm, d in (("NQ alone", daily_nq), ("NQ + ES together", daily_both)):
        sd = d[d != 0].std() if (d != 0).any() else 0
        print("  %-18s $%6.2f per session, session sd $%5.0f, return/risk %.3f"
              % (nm, d.mean(), sd, d.mean() / sd if sd else 0))
    print("\nThe honest test: per unit of RISK, does adding ES help? If return/risk is flat, it is")
    print("the same bet twice and the drawdown grows as fast as the profit.")


if __name__ == "__main__":
    main()
