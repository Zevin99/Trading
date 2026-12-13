#!/usr/bin/env python3
"""This year only: every account STARTED in 2026, followed to the last session in the data (2026-11-26).
No multi-year averaging. Strategy Candidate A, 25 pt stop. Vest figures use the unverified review-site terms.
    python backtest/year2026.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, vest_eval_sim as VE, vest_sim as VS

B = np.array(X.PLANS["Builder 25K"], float)
RAPID = np.array([1500, 1000, 100, 0.50, 2, 1, 1100, 500, 0, 0.90, 1, 0.0, 0, 0, 250, 0, 0], float)


def main():
    Dd, P, arr = X.build(); S = len(P["years"]); cal = X.cal_days(D := Dd); yrs = P["years"]
    days = [str(d)[:10] for d in np.array(Dd["days"], dtype="datetime64[D]")]
    st = np.where(yrs == 2026)[0]
    print("2026 sessions in the data: %d (%s to %s). Accounts started on each of them, followed to %s.\n" % (len(st), days[st[0]], days[st[-1]], days[-1]))
    medatr = float(np.nanmedian(P["atr"][P["atr"] > 0]))
    a = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, round(25 / medatr, 4), 0, 0, 0]
    has, pnl, nb, best, worst = X.paths(a, P, arr)
    r1 = np.full(S, 50.0)
    price = np.nan_to_num(Dd["d_open"], nan=20000.0)
    extra = np.where(has, np.maximum(0.0, 2 * 0.000025 * price * 2.0 - 1.24), 0.0)
    month = lambda d: days[d][:7]
    print("The rule itself at 1 micro in 2026: %d trades, net $%.0f after costs.\n" % (has[st].sum(), (pnl[st][has[st]]).sum() * 1.0))
    print("%-44s %7s %9s %10s %10s %8s %9s" % ("account", "accts", "passed", "got paid", "paid<=32s", "buys", "NET/acct"))
    rows = []
    # MFFU
    for name, pl in (("MFFU Builder 25K, 4 micro (what you have)", B), ("MFFU Rapid 25K, 4 micro", RAPID)):
        szp = np.array([0.0, 4.0, 4.0, 4.0, 0.0, 4.0]); fees = paid = 0.0; ps = pp = fast = 0; buys = 0.0
        for d0 in st:
            b, tot, npay, fp, fpay, s_, f = X.life(int(d0), S, pl, has, nb, best, worst, pnl, cal, True, True, 150.0, r1, szp)
            fees += f; paid += tot; buys += b
            ps += fp >= 0; pp += fpay >= 0; fast += (fpay >= 0 and fpay - d0 + 1 <= 32)
        n = len(st)
        print("%-44s %7d %8.0f%% %9.0f%% %9.0f%% %8.1f %9.0f" % (name, n, 100 * ps / n, 100 * pp / n, 100 * fast / n, buys / n, (paid - fees) / n))
    # Vest evaluation
    for pct, frac in ((5, 0.3), (5, 0.6), (10, 0.3), (10, 0.6)):
        res = [VE.life(int(d0), has, pnl, nb, worst, extra, 1500.0, 25000 * pct / 100.0, 250.0, 0.80, frac, 375.0, horizon=S) for d0 in st]
        n = len(res)
        print("%-44s %7d %8.0f%% %9.0f%% %9.0f%% %8.1f %9.0f" % ("Vest 1-Step $25K, %d%% target, size %.1f" % (pct, frac), n,
              100 * np.mean([r["fp"] > 0 for r in res]), 100 * np.mean([r["fc"] > 0 for r in res]),
              100 * np.mean([(r["fc"] > 0 and r["fc"] <= 32) for r in res]), 1 + np.mean([r["breaches"] for r in res]),
              np.mean([r["paid"] - r["fees"] for r in res])))
    # Vest instant
    for frac in (0.3, 0.6):
        res = [VS.attempt_life(int(d0), has, pnl, nb, worst, extra, 1500.0, 250.0, frac, 50.0, 60.0, S) for d0 in st]
        n = len(res)
        print("%-44s %7d %9s %9.0f%% %9.0f%% %8.1f %9.0f" % ("Vest Instant $25K (price $1,500), size %.1f" % frac, n, "n/a",
              100 * np.mean([r["first"] > 0 for r in res]), 100 * np.mean([(r["first"] > 0 and r["first"] <= 32) for r in res]),
              1 + np.mean([r["breaches"] for r in res]), np.mean([r["paid"] - r["fees"] for r in res])))
    # one concrete trace: the first session of 2026
    d0 = int(st[0]); print("\nOne real path, an account bought on %s (first session of 2026):" % days[d0])
    szp = np.array([0.0, 4.0, 4.0, 4.0, 0.0, 4.0])
    b, tot, npay, fp, fpay, s_, f = X.life(d0, S, B, has, nb, best, worst, pnl, cal, True, True, 150.0, r1, szp)
    print("  MFFU Builder 4 micro: bought %d eval(s), passed %s, first payout %s, payouts %d, you received $%.0f, fees $%.0f"
          % (b, days[fp] if fp >= 0 else "never", days[fpay] if fpay >= 0 else "never", npay, tot, f))
    r = VE.life(d0, has, pnl, nb, worst, extra, 1500.0, 1250.0, 250.0, 0.80, 0.3, 375.0, horizon=S)
    print("  Vest 1-Step 5%% size 0.3: passed %s, first claim %s, claims %d, breaches %d, you received $%.0f, fees $%.0f"
          % (days[d0 + r["fp"] - 1] if r["fp"] > 0 else "never", days[d0 + r["fc"] - 1] if r["fc"] > 0 else "never", r["claims"], r["breaches"], r["paid"], r["fees"]))


if __name__ == "__main__":
    main()
