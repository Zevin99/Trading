"""Is candidate A (gap-up 45-minute range break) more than a rising market? Controls and stress tests, 2010-2026."""
import sys, math, os; sys.path.insert(0, "/home/user/Trading/strategies")
import numpy as np, pandas as pd, harness as h
from concurrent.futures import ProcessPoolExecutor
src = open("/home/user/Trading/strategies/ports/gap_up_range_45.py").read()
VAR = {"A as is": [], "A, slippage x4 (2 pts a fill)": [("0.9, 0.5, 45", "0.9, 2.0, 45")],
  "CONTROL any day, same breakout": [("x[0, 0] / pc - 1 > 0.0015", "True")], "CONTROL gap-DOWN days, same breakout": [("x[0, 0] / pc - 1 > 0.0015", "x[0, 0] / pc - 1 < -0.0015")],
  "CONTROL gap-up days, just buy at 10:20": [("& (x[:, 3] > top)", "")], "CONTROL every day, just buy at 10:20": [("x[0, 0] / pc - 1 > 0.0015", "True"), ("& (x[:, 3] > top)", "")]}
def go(a):
    n, per = a; s = src
    for o, w in VAR[n]: assert o in s, o; s = s.replace(o, w)
    g = {}; exec(s, g); T = pd.DataFrame(g["trades"](h.load_fresh() if per == "2010-17" else h.load())); T["R"] = T.pts / T.risk; T["y"] = [x.year for x in T.t_in]
    if per == "2010-15": T = T[T.y < 2016]
    return n, per, len(T), 100 * (T.pts > 0).mean(), T.R.mean(), T.R.mean() / (T.R.std() / math.sqrt(len(T))), T
def mffu(T, target, dd, k, days=250, eval_days=250):
    """EOD-trailing floor locking at +100, open loss not recorded: a stop is the worst case. Starts every 5th trade day."""
    d = pd.Series((T.pts * 2 * k).values, index=[x.normalize().tz_localize(None) for x in T.t_in]); cal = pd.bdate_range(d.index[0], d.index[-1]); v = d.reindex(cal).fillna(0).values; res = []
    for s in range(0, len(v) - eval_days, 5):
        b = pk = 0; st = "open"
        for i in range(s, s + eval_days):
            b += v[i]
            if b <= min(100, pk - dd): st = "fail"; break
            pk = max(pk, b)
            if b >= target: st = "pass"; break
        res.append((st, i - s + 1))
    p = [r for r in res if r[0] == "pass"]; return "pass %.0f%% (median %d trading days), blow %.0f%%, still open after a year %.0f%%" % (100 * len(p) / len(res), np.median([r[1] for r in p]) if p else 0, 100 * sum(r[0] == "fail" for r in res) / len(res), 100 * sum(r[0] == "open" for r in res) / len(res))
if __name__ == "__main__":
    with ProcessPoolExecutor(3) as ex: R = list(ex.map(go, [(n, p) for n in VAR for p in ("2010-17", "2018-26")]))
    for n, p, c, w, r, t, T in R:
        extra = "| 2010-15 %+.3fR" % T[T.y < 2016].R.mean() if p == "2010-17" else ""
        print("%-40s %s n %4d win %2.0f%% avg %+.3fR t %5.2f %s" % (n, p, c, w, r, t, extra))
    A = R[1][6]; print("2026 stop $ on 1 MNQ: median %.0f, max %.0f; last 3 yrs median %.0f" % ((A[A.y == 2026].risk * 2).median(), (A[A.y == 2026].risk * 2).max(), (A[A.y >= 2024].risk * 2).median()))
    big = A.R.sort_values(ascending=False); print("without its 10 best trades: %+.3fR" % big.iloc[10:].mean()); print("skip stops over $250: n %d avg %+.3fR $%.0f" % ((A.risk * 2 <= 250).sum(), A[A.risk * 2 <= 250].R.mean(), 2 * A[A.risk * 2 <= 250].pts.sum()))
    eq = np.r_[0, (A[A.y >= 2024].pts * 2).cumsum()]; print("2024-26: $%.0f, drawdown $%.0f" % (eq[-1], (np.maximum.accumulate(eq) - eq).max()))
    for nm, S in (("2018-26", A), ("2024-26", A[A.y >= 2024])):
        for lab, tg, dd, k in (("MFFU 25K, 1 MNQ", 1500, 1000, 1), ("MFFU 50K, 1 MNQ", 3000, 2000, 1), ("MFFU 50K, 2 MNQ", 3000, 2000, 2)): print(nm, lab, mffu(S, tg, dd, k))
