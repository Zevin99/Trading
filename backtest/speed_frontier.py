#!/usr/bin/env python3
"""The speed/survival frontier: how fast CAN an MFFU 25K Builder evaluation be passed, and what does the speed cost?

For one strategy, sweep how aggressively the evaluation is sized (cushion fraction x max contracts) and measure, over many
start dates: the chance of passing within 5 / 10 / 15 / 21 sessions, the chance of blowing the account, and the $ expectancy
per attempt after the $150 fee. Selection era = starts 2016-2023; 2024+ read separately. Stop cap 125 pts (the kept rule).
    python backtest/speed_frontier.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X

A0 = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0]      # Candidate A: 45-min OR, gap-up filter, 0.25 ATR stop
FEE, HORIZON = 150.0, 252
BUILDER = X.PLANS["Builder 25K"]


def main():
    D, P, arr = X.build()
    S = len(P["years"]); cal = X.cal_days(D)
    has, pnl, nb, best, worst = X.paths(A0, P, arr)
    risk1 = np.minimum(0.25 * P["atr"], 125.0) * 2.0                 # $ risk of ONE contract (stop capped at 125 pts)
    risk1 = np.where(risk1 > 0, risk1, 1e9)
    yrs = P["years"]
    st_in = np.where((yrs >= 2016) & (yrs <= 2023))[0][::3]
    st_ho = np.where(yrs >= 2024)[0][::3]
    pl = np.array(BUILDER, float)
    print("Candidate A, MFFU 25K Builder. %d in-sample starts, %d hold-out starts. Fee $%d/attempt." % (len(st_in), len(st_ho), FEE))
    print("%-22s %6s %6s %6s %6s %7s %7s %8s" % ("sizing", "<=5d", "<=10d", "<=15d", "<=21d", "blown", "medPass", "EV/attempt"))
    rows = []
    for frac, kmax in [(0.3, 20), (0.5, 20), (0.6, 10), (0.8, 20), (1.0, 20), (1.3, 20), (1.6, 20), (2.0, 20), (3.0, 20)]:
        szp = np.array([frac, float(kmax), 1.0, 1.0, 0.0, float(kmax)])
        for label, starts in (("IS", st_in), ("HO", st_ho)):
            dp = []; blown = 0; ev = 0.0
            for d0 in starts:
                dend = min(d0 + HORIZON, S)
                st, paid, npay, dpass, dfp, dstop = X.attempt(int(d0), int(dend), pl, has, nb, best, worst, pnl, cal, True, risk1, szp)
                if st == 0: blown += 1; dp.append(10 ** 6)
                elif dpass >= 0: dp.append(dpass - d0 + 1)
                else: dp.append(10 ** 6)
                ev += paid - FEE
            dp = np.array(dp); n = len(dp)
            r = dict(frac=frac, kmax=kmax, era=label, p5=(dp <= 5).mean(), p10=(dp <= 10).mean(), p15=(dp <= 15).mean(),
                     p21=(dp <= 21).mean(), blown=blown / n, med=np.median(dp[dp < 10 ** 6]) if (dp < 10 ** 6).any() else np.nan, ev=ev / n)
            rows.append(r)
            print("%-22s %5.0f%% %5.0f%% %5.0f%% %5.0f%% %6.0f%% %7s %8.0f" % (
                "%.1f cushion /%d max %s" % (frac, kmax, label), 100 * r["p5"], 100 * r["p10"], 100 * r["p15"], 100 * r["p21"],
                100 * r["blown"], ("%.0f" % r["med"]) if r["med"] == r["med"] else "-", r["ev"]))
    return rows


if __name__ == "__main__":
    main()


def payout_race(horizon_sessions=32):
    """Your actual goal: a PAYOUT within ~6.5 weeks (32 sessions), re-buying a $150 evaluation after every blow-up."""
    D, P, arr = X.build(); S = len(P["years"]); cal = X.cal_days(D)
    has, pnl, nb, best, worst = X.paths(A0, P, arr)
    risk1 = np.minimum(0.25 * P["atr"], 125.0) * 2.0
    risk1 = np.where(risk1 > 0, risk1, 1e9)
    yrs = P["years"]
    st_in = np.where((yrs >= 2016) & (yrs <= 2023))[0][::3]
    st_ho = np.where(yrs >= 2024)[0][::3]
    pl = np.array(BUILDER, float)
    H = horizon_sessions
    print("\nPAYOUT RACE: first payout within %d sessions (~%.1f weeks), re-buying evals at $150 after each blow-up.\n" % (H, H / 5))
    print("%-24s %8s %9s %9s %9s %9s" % ("sizing", "passed", "GOT PAID", "med pass", "evals", "net $ to you"))
    for frac, kmax in [(0.3, 20), (0.5, 20), (0.6, 10), (0.8, 20), (1.0, 20), (1.3, 20), (2.0, 20)]:
        szp = np.array([frac, float(kmax), 1.0, 1.0, 0.0, float(kmax)])
        for label, starts in (("IS", st_in), ("HO", st_ho)):
            paid = 0; passed = 0; net = 0.0; ev = 0.0; pd_ = []
            for d0 in starts:
                dend = min(d0 + H, S)
                bought, total, npay, fpass, fpay, st, fees = X.life(int(d0), int(dend), pl, has, nb, best, worst, pnl, cal, True, True, FEE, risk1, szp)
                if fpass >= 0: passed += 1; pd_.append(fpass - d0 + 1)
                if fpay >= 0: paid += 1
                net += total - fees; ev += bought
            n = len(starts)
            print("%-24s %7.0f%% %8.0f%% %9s %9.1f %9.0f" % ("%.1f cushion /%d %s" % (frac, kmax, label), 100 * passed / n,
                  100 * paid / n, ("%.0f" % np.median(pd_)) if pd_ else "-", ev / n, net / n))


if __name__ == "__main__" and "--race" in sys.argv:
    payout_race()


def two_stage(H=63):
    """Size the EVALUATION aggressively (only $150 is at risk) and the FUNDED account conservatively (that is where the money is)."""
    D, P, arr = X.build(); S = len(P["years"]); cal = X.cal_days(D)
    has, pnl, nb, best, worst = X.paths(A0, P, arr)
    risk1 = np.minimum(0.25 * P["atr"], 125.0) * 2.0
    risk1 = np.where(risk1 > 0, risk1, 1e9)
    yrs = P["years"]
    st_in = np.where((yrs >= 2016) & (yrs <= 2023))[0][::3]
    st_ho = np.where(yrs >= 2024)[0][::3]
    pl = np.array(BUILDER, float)
    print("\nTWO-STAGE SIZING, horizon %d sessions (~%.0f months). Re-buy a $150 eval after each blow-up." % (H, H / 21))
    print("%-30s %7s %8s %9s %9s %9s" % ("eval size / funded size", "passed", "GOT PAID", "med pass", "evals", "net $ to you"))
    best_rows = []
    for ef in (0.8, 1.0, 1.3, 2.0):
        for ff, fk in ((0.0, 1.0), (0.2, 20.0), (0.3, 20.0), (0.5, 20.0)):
            szp = np.array([ef, 20.0, 1.0, 1.0, ff, fk])
            out = {}
            for label, starts in (("IS", st_in), ("HO", st_ho)):
                paid = 0; passed = 0; net = 0.0; nev = 0.0; pd_ = []
                for d0 in starts:
                    dend = min(d0 + H, S)
                    bought, total, npay, fpass, fpay, st, fees = X.life(int(d0), int(dend), pl, has, nb, best, worst, pnl, cal, True, True, FEE, risk1, szp)
                    if fpass >= 0: passed += 1; pd_.append(fpass - d0 + 1)
                    if fpay >= 0: paid += 1
                    net += total - fees; nev += bought
                n = len(starts)
                out[label] = (100 * passed / n, 100 * paid / n, np.median(pd_) if pd_ else np.nan, nev / n, net / n)
            fname = "fixed 1 MNQ" if ff == 0.0 else "%.1f cushion" % ff
            for label in ("IS", "HO"):
                p_, pay_, med_, ev_, net_ = out[label]
                print("%-30s %6.0f%% %7.0f%% %9s %9.1f %9.0f" % ("%.1f cushion / %s %s" % (ef, fname, label), p_, pay_,
                      ("%.0f" % med_) if med_ == med_ else "-", ev_, net_))
            best_rows.append((ef, ff, out))
    return best_rows


if __name__ == "__main__" and "--two" in sys.argv:
    two_stage()
