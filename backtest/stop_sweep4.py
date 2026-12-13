#!/usr/bin/env python3
"""Stop-size x contracts sweep around the 4-micro leader, both eras, full MFFU 25K Builder account simulation.
Stop is k x ATR with k = target_points / median cash-session ATR (209), so the typical stop equals the label.
Fixed contracts in evaluation and funded. 2-year accounts, $150 per evaluation, re-bought after a breach.
    python backtest/stop_sweep4.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X

B = np.array(X.PLANS["Builder 25K"], float); H = 504; FEE = 150.0


def main():
    D, P, arr = X.build(); S = len(P["years"]); cal = X.cal_days(D); yrs = P["years"]
    medatr = float(np.nanmedian(P["atr"][P["atr"] > 0]))
    rows = []
    print("%5s %6s | %-28s | %-28s" % ("stop", "micros", "2016-2023: pass med  paid  NET", "2024+: pass med  paid  NET"))
    for tgt in (15, 20, 25, 30, 40, 50, 60):
        a = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, round(tgt / medatr, 4), 0, 0, 0]
        has, pnl, nb, best, worst = X.paths(a, P, arr)
        r1 = np.full(S, tgt * 2.0)
        for k in (3, 4, 5, 6):
            cells = []
            for sel in (yrs <= 2023, yrs >= 2024):
                szp = np.array([0.0, float(k), float(k), float(k), 0.0, float(k)])
                st = np.where(sel)[0][::3]; fees = paid = 0.0; pz = []; got = 0
                for d0 in st:
                    b, tot, npay, fp, fpay, s_, f = X.life(int(d0), min(int(d0 + H), S), B, has, nb, best, worst, pnl, cal, True, True, FEE, r1, szp)
                    fees += f; paid += tot
                    if fp >= 0: pz.append(fp - d0 + 1)
                    if fpay >= 0: got += 1
                n = len(st)
                cells.append((100 * len(pz) / n, np.median(pz) if pz else float("nan"), 100 * got / n, (paid - fees) / n))
            rows.append((tgt, k, cells))
            print("%5d %6d | %5.0f%% %4.0f %4.0f%% %6.0f     | %5.0f%% %4.0f %4.0f%% %6.0f" % (tgt, k, *cells[0], *cells[1]))
    both = [(t, k, c[0][3], c[1][3]) for t, k, c in rows if c[0][3] > 0 and c[1][3] > 0]
    both.sort(key=lambda x: -min(x[2], x[3]))
    print("\npositive NET in BOTH eras: %d of %d cells. Best by the weaker era:" % (len(both), len(rows)))
    for t, k, a, b in both[:8]:
        print("   stop %3d pt  %d micro   2016-23 $%5.0f   2024+ $%5.0f" % (t, k, a, b))


if __name__ == "__main__":
    main()
