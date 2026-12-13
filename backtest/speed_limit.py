#!/usr/bin/env python3
"""What quality of strategy would it actually take to pass an MFFU 25K evaluation in two weeks?

The evaluation is a biased random walk: reach +$1,500 before a trailing floor $1,000 below the peak catches you.
Only two things decide it - the drift per session and the noise per session. Their ratio is the per-session Sharpe.
Size is a free dial: bigger size speeds everything up and raises the chance of hitting the floor first, so for each
Sharpe we take the BEST size for the target (fastest pass at a given confidence). That makes the answer a property of
the strategy alone, not of the sizing.
    python backtest/speed_limit.py
"""
import numpy as np

TARGET, MLL, LOCK = 1500.0, 1000.0, 100.0
RUNS = 20000


def simulate(sharpe, sigma, n_sessions, rng):
    """fraction of accounts that reach the target within n_sessions without breaching the trailing floor"""
    mu = sharpe * sigma
    r = rng.normal(mu, sigma, size=(RUNS, n_sessions))
    bal = np.zeros(RUNS); peak = np.zeros(RUNS); floor = np.full(RUNS, -MLL)
    alive = np.ones(RUNS, bool); passed = np.zeros(RUNS, bool)
    for t in range(n_sessions):
        bal = np.where(alive, bal + r[:, t], bal)
        dead = alive & (bal <= floor)
        alive &= ~dead
        hit = alive & (bal >= TARGET)
        passed |= hit
        alive &= ~hit
        newpk = alive & (bal > peak)
        peak = np.where(newpk, bal, peak)
        floor = np.where(newpk, np.minimum(peak - MLL, LOCK), floor)
    return passed.mean()


def main():
    rng = np.random.default_rng(7)
    sizes = [60, 120, 200, 300, 450, 650, 900]          # $ standard deviation per session = the size dial
    print("Chance of PASSING inside N sessions, at the best size for that horizon.\n")
    print("Candidate A's measured per-session Sharpe: 0.041  (12.86 drift / 311 noise, 1 micro)")
    print("For scale: a world-class hedge fund runs about 0.13 per session (2.0 a year).\n")
    print("%-28s %10s %10s %10s" % ("per-session Sharpe", "10 sessions", "21 sessions", "63 sessions"))
    for sh, label in [(0.041, "Candidate A (yours)"), (0.08, "twice as good"), (0.13, "world-class fund"),
                      (0.25, "4x world-class"), (0.50, "unheard of"), (0.75, "fantasy")]:
        row = []
        for n in (10, 21, 63):
            row.append(max(simulate(sh, s, n, rng) for s in sizes))
        print("%-28s %9.0f%% %9.0f%% %9.0f%%" % ("%.3f  %s" % (sh, label), 100 * row[0], 100 * row[1], 100 * row[2]))
    print("\nAnd the reverse question - what Sharpe clears 10 sessions at a given confidence:")
    for want in (0.5, 0.75, 0.9):
        lo, hi = 0.01, 3.0
        for _ in range(18):
            mid = (lo + hi) / 2
            p = max(simulate(mid, s, 10, rng) for s in sizes)
            if p < want: lo = mid
            else: hi = mid
        print("   %2.0f%% chance of passing in 10 sessions needs Sharpe %.2f per session  (%.0f a year)"
              % (100 * want, hi, hi * np.sqrt(252)))


if __name__ == "__main__":
    main()
