#!/usr/bin/env python3
"""Vest Capital (Vest Markets) INSTANT account, simulated with Candidate A. TERMS ARE UNVERIFIED - from review/affiliate pages.

Assumed structure (search snippets, not Vest's own pages):
  * Instant account, NO evaluation, no profit target. Price = the maximum drawdown D (one-off, not a subscription).
  * Static drawdown D = 6% of the account: the floor sits at -D from the start balance and NEVER trails.
  * Profit can be claimed on demand at a flat 95%, no cap, ~$1 minimum, paid in USDC in ~24h.
  * Trades are on Vest's NQ perpetual (not a CME contract). Taker fee 0.25 bp of notional per side on NQ/ES, plus hourly
    funding. Funding is NOT modelled (rate unknown) - flagged below.
Policy: after each trade day, if balance >= W, claim it all (95% to you) and return to $0, so the cushion is always D.
Size: k micro-equivalents with k x 1.3 x (stop in $) <= frac x cushion.  Breach = floor touched intraday; account lost,
a new one is bought at price D.  Strategy: Candidate A, 25 pt stop (the validated setting), real kernel paths.
    python backtest/vest_sim.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X

SPLIT, H = 0.95, 252


def attempt_life(d0, has, pnl, nb, worst, extra, D, W, frac, r1, kmax, horizon):
    """one trader from d0: buy an account (cost D), trade, claim at W, re-buy after a breach. returns dict"""
    S = len(has); end = min(d0 + horizon, S)
    bal = 0.0; fees = D; paid = 0.0; first = -1; breaches = 0; claims = 0
    d = d0
    while d < end:
        if has[d]:
            k = max(1.0, min(kmax, np.floor(frac * (bal + D) / (1.3 * r1))))
            if k * 1.3 * r1 > (bal + D) * 1.0:                    # even 1 unit risks more than the whole cushion: skip the day
                if (1.3 * r1) > (bal + D): d += 1; continue
            n = int(nb[d])
            if bal + k * worst[d, :n].min() <= -D:
                breaches += 1; fees += D; bal = 0.0               # account closed, buy another, resume the next session
                d += 1; continue
            bal += k * (pnl[d] - extra[d])
            if bal >= W:
                paid += SPLIT * bal; claims += 1; bal = 0.0
                if first < 0: first = d - d0 + 1
        d += 1
    return dict(paid=paid, fees=fees, first=first, breaches=breaches, claims=claims)


def main():
    Dd, P, arr = X.build(); S = len(P["years"]); yrs = P["years"]
    medatr = float(np.nanmedian(P["atr"][P["atr"] > 0]))
    a = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, round(25 / medatr, 4), 0, 0, 0]
    has, pnl, nb, best, worst = X.paths(a, P, arr)
    price = np.nan_to_num(Dd["d_open"], nan=20000.0)
    # perp taker fee 0.25bp/side of notional vs the 1.24 round turn already inside pnl: add the difference per micro-equivalent
    extra = np.where(has, np.maximum(0.0, 2 * 0.000025 * price * 2.0 - 1.24), 0.0)
    r1 = 25 * 2.0
    print("Vest instant-account simulation. Candidate A, 25 pt stop ($%.0f per micro-equivalent). Funding NOT modelled." % r1)
    print("Average extra fee vs CME: $%.2f per micro-equivalent per trade.\n" % extra[has].mean())
    print("%8s %6s %5s %6s | %-36s | %-36s" % ("account", "price", "W", "frac", "2016-23: paid<=32s  med1st  claims  NET", "2024+: paid<=32s  med1st  claims  NET"))
    rows = []
    for acct in (5000, 10000, 25000):
        D = 0.06 * acct
        for W in (100, 250, 500):
            for frac in (0.3, 0.6, 1.0):
                kmax = 60.0
                cells = []
                for sel in (yrs <= 2023, yrs >= 2024):
                    st = np.where(sel)[0][::4]; res = [attempt_life(int(d0), has, pnl, nb, worst, extra, D, W, frac, r1, kmax, H) for d0 in st]
                    fast = np.mean([(r["first"] > 0 and r["first"] <= 32) for r in res]) * 100
                    got = [r["first"] for r in res if r["first"] > 0]
                    cells.append((fast, np.median(got) if got else float("nan"), np.mean([r["claims"] for r in res]),
                                  np.mean([r["paid"] - r["fees"] for r in res])))
                rows.append((acct, D, W, frac, cells))
                print("%8d %6.0f %5d %6.1f | %4.0f%% %7.0f %7.1f %8.0f           | %4.0f%% %7.0f %7.1f %8.0f" % ((acct, D, W, frac) + cells[0] + cells[1]))
    both = [(r[0], r[2], r[3], r[4][0][3], r[4][1][3], r[4][1][0]) for r in rows if r[4][0][3] > 0 and r[4][1][3] > 0]
    both.sort(key=lambda x: -min(x[3], x[4]))
    print("\npositive NET in both eras: %d of %d. Top by the weaker era:" % (len(both), len(rows)))
    for acct, W, frac, a1, a2, f in both[:6]:
        print("   $%d account, claim at $%d, size frac %.1f   2016-23 $%.0f   2024+ $%.0f   paid<=32s (2024+) %.0f%%" % (acct, W, frac, a1, a2, f))
    return rows


if __name__ == "__main__":
    main()
