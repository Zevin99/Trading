#!/usr/bin/env python3
"""Does any OTHER prop-firm plan structure beat MFFU Builder 25K for a fast payout? Isolate each structural difference.

Rules below come from firm help-centre pages as returned by search snippets (several firms' sites were not reachable
from this session), so every plan vector is an APPROXIMATION and is labelled with what is assumed. Strategy and size are
held fixed (Candidate A, 4 micros, 25 pt stop) so only the plan changes.

plan vector: target, mll, lock, eval consistency, eval min days, funded intraday, buffer, min payout, payout cap, split,
             wait sessions, payout consistency, payout min days per cycle, net above buffer (1st), net since last, max payouts, close-only
    python backtest/plan_compare.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X

H = 504
PLANS = [
    # name, fee, vector, note.  Fees are ASSUMED $150 everywhere (MFFU's pages state none) except where a source gave one.
    ("MFFU Builder 25K (baseline)", 150, [1500, 1000, 100, 0.0, 1, 0, 1100, 250, 1000, 0.80, 2, 0.5, 2, 250, 250, 5, 0],
     "MFFU page: buffer 1,100 + 250, 2-day cycle, 50% payout consistency, 80/20, $1,000 cap, 5 payouts"),
    ("MFFU Rapid EOD 25K", 150, [1500, 1000, 100, 0.30, 4, 0, 1100, 500, 0, 0.90, 1, 0.0, 0, 0, 250, 0, 0],
     "MFFU page: buffer 1,100, min payout 500, no payout consistency, daily, 90/10, no cap; eval 30% consistency, 4 min days"),
    ("MFFU Rapid 25K (intraday funded)", 150, [1500, 1000, 100, 0.50, 2, 1, 1100, 500, 0, 0.90, 1, 0.0, 0, 0, 250, 0, 0],
     "MFFU page: as Rapid EOD but the funded drawdown trails INTRADAY off unrealised profit"),
    ("MFFU Flex 25K  (being discontinued)", 150, [1500, 1000, 100, 0.50, 2, 0, 0, 250, 1000, 0.80, 1, 0.0, 5, 500, 250, 5, 0],
     "MFFU page: no buffer, 5 winning days of $100+, $500 net, $1,000 cap, 80/20; floor fixed at +$100 after first payout"),
    ("Tradeify Lightning-like 25K (assumed)", 150, [0.01, 1000, 100, 0.0, 1, 0, 0, 1000, 1500, 0.90, 0, 0.20, 0, 1500, 1000, 0, 0],
     "search snippets only: instant funded, $1,500 profit goal for payout 1, 20% consistency, 90/10; cap and fee ASSUMED"),
]


def main():
    D, P, arr = X.build(); S = len(P["years"]); cal = X.cal_days(D); yrs = P["years"]
    medatr = float(np.nanmedian(P["atr"][P["atr"] > 0]))
    a = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, round(25 / medatr, 4), 0, 0, 0]
    has, pnl, nb, best, worst = X.paths(a, P, arr)
    r1 = np.full(S, 50.0)
    szp = np.array([0.0, 4.0, 4.0, 4.0, 0.0, 4.0])
    print("Candidate A, 4 micros, 25 pt stop, two-year accounts, fee re-paid after each breach.\n")
    print("%-34s %7s %7s %9s %9s %10s %9s %8s" % ("plan", "era", "passed", "got paid", "med 1st", "paid<=32s", "evals", "NET"))
    for name, fee, vec, note in PLANS:
        pl = np.array(vec, float)
        for era, sel in (("2016-23", yrs <= 2023), ("2024+", yrs >= 2024)):
            st = np.where(sel)[0][::3]; fees = paid = 0.0; got = fast = 0; fp_ = []; pz = 0
            for d0 in st:
                b, tot, npay, fp, fpay, s_, f = X.life(int(d0), min(int(d0 + H), S), pl, has, nb, best, worst, pnl, cal, True, True, fee, r1, szp)
                fees += f; paid += tot
                if fp >= 0: pz += 1
                if fpay >= 0:
                    got += 1; fp_.append(fpay - d0 + 1)
                    if fpay - d0 + 1 <= 32: fast += 1
            n = len(st)
            print("%-34s %7s %6.0f%% %8.0f%% %9s %9.0f%% %9.1f %8.0f" % (
                name if era == "2016-23" else "", era, 100 * pz / n, 100 * got / n,
                ("%.0f" % np.median(fp_)) if fp_ else "-", 100 * fast / n, fees / n / fee, (paid - fees) / n))
        print("      ^ %s" % note)


if __name__ == "__main__":
    main()
