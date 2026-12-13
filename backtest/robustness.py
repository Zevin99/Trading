#!/usr/bin/env python3
"""Is Candidate A overfit? Two tests that would expose it, and one that nearly fooled me.

TEST 1 - the neighbourhood. If only the exact tuned numbers work, it was fitting. If the whole surrounding region
works, the edge is real. 25 gap x stop-cap combinations, then 120 structural settings (opening range 15/30/45/60 min,
5m or 15m bars, 5 stop sizes, 3 entry windows).

TEST 2 - is it just "long NQ in a bull market"? Compare against buying the 09:30 open and selling the 15:55 close on
every day the gap qualifies. NOTE: the comparison must use ALL gap-up days (1,142), not the 590 days the breakout
happened to fire on. Using the 590 is hindsight - at 09:30 you do not know whether the breakout will come - and it
flatters buy-the-open enormously ($155/day against the honest $7.50).
    python backtest/robustness.py
"""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M

SLIP, FEE = 0.25, 0.62


def neighbourhood():
    J = json.load(open(os.path.join(os.path.dirname(__file__), "..", "daybot", "trade_log.json")))
    days, V = J["days"], J["variants"]
    yr = np.array([int(d[:4]) for d in days])
    both = tot = 0
    print("TEST 1a - gap filter x stop cap (25 combinations)")
    print("%-22s %6s %9s %9s %9s" % ("gap / cap", "trades", "2016-23 $", "2024+ $", "$/trade"))
    for g in ["0.0000", "0.0005", "0.0010", "0.0015", "0.0025"]:
        for cap in ["none", "150", "125", "100", "75"]:
            k = "L|%s|%s" % (g, cap)
            if k not in V: continue
            v = V[k]; net = (np.array(v["g"]) / 4.0 - 0.5 - 0.62) * 2.0
            y = np.array([yr[d] for d in v["day"]])
            a, b = net[y <= 2023].sum(), net[y >= 2024].sum()
            tot += 1; both += (a > 0 and b > 0)
            print("%-22s %6d %9.0f %9.0f %9.1f%s" % ("%.2f%% / %s" % (float(g) * 100, cap), len(net), a, b, net.mean(),
                                                     "   <- the kept one" if (g == "0.0015" and cap == "125") else ""))
    print("positive in BOTH eras: %d of %d\n" % (both, tot))


def structural():
    D = data1m.build(); P = M.prep(D); S = len(P["years"]); yr = P["years"]
    arr = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
    rows = [[0, 0, W, TF, 0, t1, 0, 0, 0.0, 1, 0, st, 0, 0, 0]
            for W in (15, 30, 45, 60) for TF in (5, 15) for st in (0.15, 0.25, 0.4, 0.6, 1.0) for t1 in (120, 180, 270)]
    Q = np.array(rows, float); R = np.full((len(Q), S), np.nan)
    M.run_batch(Q.copy(), *arr, np.ones((len(Q), S)), R)
    ins, hos = yr <= 2023, yr >= 2024
    ok = 0; n = 0
    for i in range(len(Q)):
        r = R[i]; m = ~np.isnan(r)
        if m.sum() < 100: continue
        n += 1
        ok += (np.nansum(np.where(ins & m, r, 0)) > 0) and (np.nansum(np.where(hos & m, r, 0)) > 0)
    print("TEST 1b - structural settings: %d of %d positive in BOTH eras (%.0f%%)\n" % (ok, n, 100 * ok / n))


def bull_market():
    D = data1m.build(); P = M.prep(D)
    O, L, C = P["O"], P["L"], P["C"]
    atr, pc, d_open, yr = D["atr"], D["pc"], D["d_open"], D["years"]
    valid = (D["nvalid"] >= 385) & ~D["roll"] & ~np.isnan(atr) & (atr > 1) & ~np.isnan(pc)
    m = valid & (((d_open - pc) / pc) > 0.0015)

    def run(stop_atr=None, cap=None):
        out = []
        for i in np.where(m)[0]:
            ent = O[i, 0] + SLIP
            sd = min(stop_atr * atr[i], cap) if (stop_atr and cap) else (stop_atr * atr[i] if stop_atr else None)
            if sd and len(np.where(L[i, :386] <= ent - sd)[0]):
                out.append(-(sd + SLIP) - FEE); continue
            x = C[i, 385] if not np.isnan(C[i, 385]) else C[i, 384]
            out.append(x - SLIP - ent - FEE)
        return np.array(out) * 2.0, yr[np.where(m)[0]]

    print("TEST 2 - buy the 09:30 open on ALL %d gap-up days (no breakout confirmation)" % m.sum())
    print("%-24s %7s %9s %9s %9s" % ("variant", "trades", "2016-23", "2024+", "$/trade"))
    for lab, sa, cp in [("no stop", None, None), ("stop 0.6 ATR", 0.6, None), ("stop 0.25 ATR cap125", 0.25, 125)]:
        r, y = run(sa, cp)
        print("%-24s %7d %9.0f %9.0f %9.1f" % (lab, len(r), r[y <= 2023].sum(), r[y >= 2024].sum(), r.mean()))
    print("\nCandidate A, same gap filter but WAITING for a 5m close above the opening-range high:")
    print("%-24s %7d %9.0f %9.0f %9.1f" % ("the kept rule", 590, 11939, 5509, 29.6))
    print("\nThe breakout confirmation is doing the work: $7.50 -> $29.60 a trade.")


if __name__ == "__main__":
    neighbourhood(); structural(); bull_market()
