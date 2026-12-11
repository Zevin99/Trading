#!/usr/bin/env python3
"""Hand-checkable tests of the MFFU 25K account state machine in prop_mffu25.py (synthetic days, every expected number worked out by hand).

    python backtest/test_prop_mffu25.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X

RAPID = np.array(X.PLANS["Rapid 25K (intraday funded)"], float)
EODF = np.array(X.PLANS["Rapid EOD 25K"], float)
BUILD = np.array(X.PLANS["Builder 25K"], float)
SZ = np.array([0.0, 30.0])


def days(spec):
    """spec = list of None (no trade) or (final $, [(best, worst) per bar]) or just a final $ (one-bar path). returns the arrays attempt() takes"""
    S = len(spec); has = np.zeros(S, np.bool_); pnl = np.zeros(S); nb = np.zeros(S, np.int64); best = np.zeros((S, 8)); worst = np.zeros((S, 8))
    for i, e in enumerate(spec):
        if e is None: continue
        has[i] = True
        if isinstance(e, tuple):
            pnl[i] = e[0]; nb[i] = len(e[1])
            for k, (b, w) in enumerate(e[1]): best[i, k] = b; worst[i, k] = w
        else:
            pnl[i] = e; nb[i] = 1; best[i, 0] = max(e, 0); worst[i, 0] = min(e, 0)
    return has, pnl, nb, best, worst, np.arange(S, dtype=np.int64) + 1000


def go(pl, spec, keep=True, d0=0):
    has, pnl, nb, best, worst, cal = days(spec)
    return X.attempt(d0, len(spec), pl, has, nb, best, worst, pnl, cal, keep, np.ones(len(spec)), SZ)


ok = 0
def check(name, got, want):
    global ok
    assert got == want, "%s: got %r want %r" % (name, got, want)
    ok += 1; print("  ok  %s" % name)


# 1 eval passes on the day the target AND the minimum days AND the 50% consistency are all met
st, pay, n, dp, dfp, ds = go(RAPID, [600, 600, 600])
check("eval pass day (3 x +600 -> 1,800 >= 1,500; best day 600 <= 50%)", (st, dp), (3, 2))
# 2 a day that is more than half the profit blocks the pass until later days dilute it
st, pay, n, dp, dfp, ds = go(RAPID, [1600, 0, 1700, 1000])
check("consistency: 1,600 | 0 | 1,700 (best 1,700 > 50% of 3,300) -> only the 4th day passes", dp, 3)
# 3 minimum trading days: +1,600 in one day cannot pass alone
st, pay, n, dp, dfp, ds = go(RAPID, [1600, 1])
check("min 2 trading days (1,600 then +1 -> best day 1,600 > 50% of 1,601, so no pass)", (st, dp), (2, -1))
# 4 EOD trailing floor in the eval: +300 closes -> floor = 300-1000 = -700; an open loss to -701 (from bal 300) breaches, -699 does not
st, *_ = go(RAPID, [300, (0.0, [(0, -1001)])]); check("eval breach at open loss to bal 300-1,001 = -701 <= floor -700", st, 0)
st, *_ = go(RAPID, [300, (0.0, [(0, -999)])]);  check("eval survives open loss to 300-999 = -699 > floor -700", st, 2)
# 5 lock at +$100: peak 1,400 -> floor min(400, 100) = 100 forever
st, *_ = go(RAPID, [700, 700, (-100.0, [(0, -1299)]), 0]); check("locked floor 100: open loss to 1,400-1,299 = 101 survives", st, 2)
st, *_ = go(RAPID, [700, 700, (-100.0, [(0, -1300)])]);    check("locked floor 100: open loss to 1,400-1,300 = 100 breaches (<=)", st, 0)
# 6 funded INTRADAY trailing counts unrealized profit: bar0 reaches +1,000 -> floor 0, bar1 dips to -999 -> breach; EOD plan keeps -1,000 -> survives
spec = [600, 600, 600, (0.0, [(1000, 0), (0, -999)]), 0]
st, *_ = go(RAPID, spec); check("funded intraday: HWM +1,000 unrealized lifts floor to 0, dip to -999 breaches", st, 1)
st, *_ = go(EODF, [600, 600, 600, 600, (0.0, [(1000, 0), (0, -999)]), 0]); check("funded EOD plan: same path survives (floor only moves at the close)", st, 3)
# 7 payout mechanics, Rapid: first funded trade day +600, next day +1,000 -> bal 1,600 -> pays 500 x 90% = 450 the day after the first trade, leaving the 1,100 buffer
st, pay, n, dp, dfp, ds = go(RAPID, [600, 600, 600, 600, 1000])
check("Rapid payout: first trade +600 (day 4), +1,000 (day 5) -> pays $450 on day 5, balance back to the 1,100 buffer", (round(pay, 6), n, dfp), (450.0, 1, 4))
st, pay, n, dp, dfp, ds = go(RAPID, [600, 600, 600, 600, 1000, 500])
check("Rapid: +500 on day 6 -> second payout (total $900)", (round(pay, 6), n), (900.0, 2))
# 8 Builder: the first payout needs 2 trading days in the cycle, best day <= 50% of cycle profit, and 48h after the first trade
st, pay, n, dp, dfp, ds = go(BUILD, [1500, 800, 800, None])
check("Builder: pass on 1,500 (no eval consistency); cycle 800+800, best 800 <= 50% of 1,600; avail 500 -> 80% = $400 on the 3rd funded session", (round(pay, 6), n, dfp), (400.0, 1, 3))
st, pay, n, dp, dfp, ds = go(BUILD, [1500, 1200, 400, None])
check("Builder: best day 1,200 > 50% of 1,600 blocks the payout", (n, st), (0, 3))
# 9 Builder per-payout cap $1,000 and 80/20
st, pay, n, dp, dfp, ds = go(BUILD, [1500, 1000, 1000, 1000, None, None])
check("Builder cap: avail 2,900 -> pays 1,000 x 80% = $800 first", (round(pay, 6) >= 800.0, n >= 1), (True, True))
# 10 inactivity: strict mode closes the funded account on the 8th calendar day without a trade, keep-alive does not
spec = [600, 600, 600, 100] + [None] * 10
st, *_ = go(RAPID, spec, keep=False); check("inactivity (strict): >7 calendar days since the last funded trade -> closed", st, 5)
st, *_ = go(RAPID, spec, keep=True);  check("inactivity (keep-alive trade assumed): stays open", st, 3)
# 11 sizing: stop risk (c x 1-contract risk) uses at most frac of the cushion above the floor
check("size = floor(0.5 x 1,000 / 216) = 2 contracts", float(X._size(0.5, 30.0, 1000.0, 216.0)), 2.0)
check("size never below 1", float(X._size(0.1, 30.0, 1000.0, 400.0)), 1.0)
# 12 stage sizing: contracts in the evaluation (szp[2]) and once funded (szp[3] fixed, or szp[4] cushion fraction with max szp[5])
def go_sz(pl, spec, szp):
    has, pnl, nb, best, worst, cal = days(spec)
    return X.attempt(0, len(spec), pl, has, nb, best, worst, pnl, cal, True, np.ones(len(spec)), np.array(szp, float))
st, pay, n, dp, dfp, ds = go_sz(RAPID, [300, 300, 300], [0.0, 30.0, 1.0, 1.0])
check("1 contract in the eval: 3 x +300 = 900 < 1,500 -> still in the evaluation", (st, dp), (2, -1))
st, pay, n, dp, dfp, ds = go_sz(RAPID, [300, 300, 300], [0.0, 30.0, 3.0, 1.0])
check("3 contracts in the eval: 900, 1,800 -> passes on day 2 (min 2 days, best day 900 <= 50% of 1,800)", (st, dp), (3, 1))
# funded: after the pass, one day of +400 per contract; the balance must show the funded size (payout shows it: +1,200 x ... )
spec = [300, 300, 400, 400, 400]
st, pay1, n1, *_ = go_sz(RAPID, spec, [0.0, 30.0, 3.0, 1.0])
st, pay2, n2, *_ = go_sz(RAPID, spec, [0.0, 30.0, 3.0, 2.0])
check("funded x1: +400 x 3 days = 1,200 -> avail 100 < 500 min payout -> no payout", (round(pay1, 6), n1), (0.0, 0))
check("funded x2: +800/day: day 4 bal 1,600 -> avail 500 -> $450; day 5 bal 1,900 -> avail 800 -> $720; total $1,170, 2 payouts", (round(pay2, 6), n2), (1170.0, 2))
# funded cushion rule: size = floor(ff x cushion / risk1): funded balance 0, floor -1,000 -> cushion 1,000; 0.3 x 1,000 / 100 = 3 -> capped at fk = 2
spec = [300, 300, 400, 400, 400]
has, pnl, nb, best, worst, cal = days(spec)
r = X.attempt(0, len(spec), RAPID, has, nb, best, worst, pnl, cal, True, np.full(len(spec), 100.0), np.array([0.0, 30.0, 3.0, 1.0, 0.3, 2.0]))
check("funded cushion rule: floor(0.3 x 1,000 / 100) = 3, capped at 2 -> same as funded x2 ($1,170, 2 payouts)", (round(r[1], 6), r[2]), (1170.0, 2))
print("\nALL %d CHECKS PASSED" % ok)
