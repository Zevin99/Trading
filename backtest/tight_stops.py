#!/usr/bin/env python3
"""Can Candidate A carry 10-20 micros? Only with a tiny stop - so does the edge survive one?

MFFU 25K Builder caps size at 2 minis / 20 micros, and the $1,000 trailing floor caps it far lower: at 20 micros a
125-point stop costs $5,000, five times the whole drawdown. Carrying 10-20 micros needs a stop near 20-25 points.
This sweeps the stop from 125 points down to 10 and reports, for each: the edge per contract, how many micros the
floor actually allows, and the resulting dollars per session - which is the number that decides how fast you pass.
    python backtest/tight_stops.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M

SLIP, FEE, PT = 0.25, 0.62, 2.0
CUSHION, WORST, KMAX = 1000.0, 1.3, 20


def main():
    D = data1m.build(); P = M.prep(D)
    O, H, L, C = P["O"], P["H"], P["L"], P["C"]
    atr, pc, d_open, yr = D["atr"], D["pc"], D["d_open"], D["years"]
    valid = (D["nvalid"] >= 385) & ~D["roll"] & ~np.isnan(atr) & (atr > 1) & ~np.isnan(pc)
    gap = (d_open - pc) / pc
    elig = valid & (gap > 0.0015)
    S = len(atr)
    print("Gap-up days: %d of %d sessions. Entry = first 5m close above the 09:30-10:15 high, 10:20-14:00.\n" % (elig.sum(), S))
    print("%7s %8s %7s %8s %9s %9s %8s %10s %11s" % ("stop pt", "trades", "win%", "$/trade", "2016-23", "2024+", "micros", "$/sess", "sess to pass"))
    for cap in (125, 100, 75, 60, 50, 40, 30, 25, 20, 15, 10):
        res = []; yrs = []
        for i in np.where(elig)[0]:
            orh = np.nanmax(H[i, :45])
            trig = -1
            for m in range(45, 271):
                if m + 5 >= 50 and C[i, m] > orh:
                    trig = m; break
            if trig < 0: continue
            ent = C[i, trig] + SLIP
            sd = min(0.25 * atr[i], cap)
            stop = ent - sd
            hit = np.where(L[i, trig + 1:386] <= stop)[0]
            if len(hit):
                res.append(-(sd + SLIP) - FEE)
            else:
                x = C[i, 385] if not np.isnan(C[i, 385]) else C[i, 384]
                res.append(x - SLIP - ent - FEE)
            yrs.append(yr[i])
        r = np.array(res) * PT; y = np.array(yrs)
        if not len(r): continue
        # how many micros the floor allows: worst case 1.3x the stop must fit in the cushion
        risk1 = min(0.25 * np.nanmedian(atr), cap) * PT * WORST
        k = max(1, min(KMAX, int(CUSHION / risk1)))
        per_sess = r.mean() * k * len(r) / S
        to_pass = 1500.0 / per_sess if per_sess > 0 else float("inf")
        print("%7d %8d %6.0f%% %8.1f %9.0f %9.0f %8d %10.2f %11s" % (
            cap, len(r), 100 * (r > 0).mean(), r.mean(), r[y <= 2023].sum(), r[y >= 2024].sum(), k, per_sess,
            ("%.0f" % to_pass) if np.isfinite(to_pass) else "never"))
    print("\n'micros' is what the $1,000 floor allows at 1.3x the stop, capped at the plan's 20.")
    print("'$/sess' is the edge per session at that size. 'sess to pass' is 1500 / that, ignoring variance.")


if __name__ == "__main__":
    main()
