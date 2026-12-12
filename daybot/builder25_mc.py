#!/usr/bin/env python3
"""Monte Carlo for the MyFundedFutures $25K BUILDER plan: thousands of evaluation + sim-funded runs from YOUR win rate and R:R.

    python daybot/builder25_mc.py --win 0.55 --avg-win-r 1.2 --avg-loss-r 0.85 --stop-usd 111 --trades-per-day 0.21 --runs 10000

--stop-usd       dollars lost per ONE micro when the stop is hit (stop points x $2 for MNQ)
--avg-win-r      average winner in R (R = the stop distance), --avg-loss-r average loser in R (a stopped trade is about 0.85-1.0)
--trades-per-day chance that a session has a trade (candidate A: 0.21); 1.0 = one trade every day
Rules (edit the constants to change plan): eval target 1,500, floor -1,000 trailing on end-of-day balance (locks at +100), soft pause at -600/day,
max 20 micros; funded: same floor, payout when balance >= 1,100 buffer + 250, 2 trading days per cycle, best day <= 50% of the cycle's profit,
max 1,000 per payout, 80% to you, max 5 payouts. Open P&L is modelled: losers overshoot the stop by up to --overshoot, winners dip first.
Gear 1 (eval): contracts = floor(min(g1_frac x cushion, 540) / (1.3 x stop_usd)), capped at --g1-max.  Gear 2 (funded): fixed --g2 micros.
"""
import argparse
import numpy as np

TARGET, MLL, LOCK, PAUSE = 1500.0, 1000.0, 100.0, 600.0
BUF, NET, CAP, SPLIT, PCONS, MINDAYS, MAXPAY, KMAX = 1100.0, 250.0, 1000.0, 0.80, 0.50, 2, 5, 20


def trade(rng, a):
    """returns (pnl per micro, worst open P&L per micro) for one trade"""
    if rng.random() < a.win:
        r = max(0.05, rng.normal(a.avg_win_r, 0.35 * a.avg_win_r)); dip = rng.uniform(0, 0.8) * a.avg_loss_r
        return r * a.stop_usd, -dip * a.stop_usd
    r = min(1.0, max(0.05, rng.normal(a.avg_loss_r, 0.15))); over = 1 + rng.uniform(0, a.overshoot)
    return -r * a.stop_usd, -max(r, 1.0 if r > 0.9 else r) * over * a.stop_usd


def day(rng, a, bal, floor, c):
    p, w = trade(rng, a); p *= c; w *= c
    if bal + w <= floor: return 0.0, True
    if w <= -PAUSE: return -PAUSE, False
    return p, False


def run_one(rng, a):
    bal = peak = 0.0; floor = -MLL; sess = 0
    while sess < a.horizon:                                           # ---- evaluation
        sess += 1
        if rng.random() > a.trades_per_day: continue
        c = min(a.g1_max, KMAX, np.floor(min(a.g1_frac * (bal - floor), 540.0) / (1.3 * a.stop_usd)))
        if c < 1: continue
        pl, dead = day(rng, a, bal, floor, c)
        if dead: return 0, 0.0, "blown"
        bal += pl
        if bal > peak: peak = bal; floor = min(peak - MLL, LOCK)
        if bal >= TARGET: break
    else:
        return 0, 0.0, "open"
    bal = peak = 0.0; floor = -MLL; cyc_p = cyc_b = 0.0; cyc_d = 0; after = 0.0; n = 0; paid = 0.0
    while sess < a.horizon:                                           # ---- sim funded (gear 2)
        sess += 1
        if rng.random() > a.trades_per_day: continue
        c = min(a.g2, KMAX)
        pl, dead = day(rng, a, bal, floor, c)
        if dead: return n, paid, "funded blown"
        bal += pl; cyc_p += pl; cyc_d += 1; cyc_b = max(cyc_b, pl)
        if bal > peak: peak = bal; floor = min(peak - MLL, LOCK)
        avail = bal - BUF; need = avail if n == 0 else bal - after
        if avail >= NET and need >= NET and cyc_d >= MINDAYS and cyc_p > 0 and cyc_b <= PCONS * cyc_p:
            pay = min(avail, CAP); bal -= pay; after = bal; paid += pay * SPLIT; n += 1; cyc_p = cyc_b = 0.0; cyc_d = 0
            if n >= MAXPAY: return n, paid, "5 payouts"
    return n, paid, "alive"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--win", type=float, default=0.55); ap.add_argument("--avg-win-r", type=float, default=1.2); ap.add_argument("--avg-loss-r", type=float, default=0.85)
    ap.add_argument("--stop-usd", type=float, default=111.0); ap.add_argument("--trades-per-day", type=float, default=0.21); ap.add_argument("--overshoot", type=float, default=0.3)
    ap.add_argument("--g1-frac", type=float, default=0.6); ap.add_argument("--g1-max", type=int, default=10); ap.add_argument("--g2", type=int, default=1)
    ap.add_argument("--fee", type=float, default=150.0); ap.add_argument("--horizon", type=int, default=504, help="sessions per account (252 = a year)")
    ap.add_argument("--runs", type=int, default=10000); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(); rng = np.random.default_rng(a.seed)
    res = [run_one(rng, a) for _ in range(a.runs)]; n = np.array([r[0] for r in res]); pay = np.array([r[1] for r in res]); st = np.array([r[2] for r in res])
    ev = pay - a.fee
    pf = (a.win * a.avg_win_r) / ((1 - a.win) * a.avg_loss_r)
    print("inputs: win %.0f%%  avg win %.2fR  avg loss %.2fR  (profit factor %.2f, expectancy %+.3fR)  stop $%.0f/micro  trades/session %.2f  fee $%.0f  runs %d" % (
        100 * a.win, a.avg_win_r, a.avg_loss_r, pf, a.win * a.avg_win_r - (1 - a.win) * a.avg_loss_r, a.stop_usd, a.trades_per_day, a.fee, a.runs))
    passed = (n > 0) | (st == "funded blown") | (st == "alive") | (st == "5 payouts")
    print("evaluation: pass %.1f%%  blown %.1f%%  still open at the horizon %.1f%%" % (100 * passed.mean(), 100 * (st == "blown").mean(), 100 * (st == "open").mean()))
    print("of passes: reach a payout %.1f%%  blow the funded account %.1f%%  average payouts %.2f" % (100 * (n > 0).sum() / max(1, passed.sum()), 100 * (st == "funded blown").sum() / max(1, passed.sum()), n[passed].mean() if passed.any() else 0))
    print("EV per $%.0f attempt (your 80%% share minus the fee): $%.0f   median $%.0f   p10 $%.0f   p90 $%.0f   P(ever paid) %.1f%%" % (a.fee, ev.mean(), np.median(ev), np.percentile(ev, 10), np.percentile(ev, 90), 100 * (n > 0).mean()))


if __name__ == "__main__":
    main()
