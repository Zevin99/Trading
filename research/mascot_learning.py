"""Does the mascot's learner help? Walk forward over 9 years: at each trade it knows only trades that had already ended."""
import sys, math; sys.path[:0] = ["/home/user/Trading/trade-desk", "/home/user/Trading/strategies"]
import numpy as np, pandas as pd, harness as h
from concurrent.futures import ProcessPoolExecutor
from engine import calllearn as L
RULES = [(20, -2.0), (40, -2.5), (100, -3.0)]
def s(x): x = np.asarray(x, float); return "%4d trades %+.3fR t %5.2f total %+6.0fR" % (len(x), x.mean(), x.mean() / (x.std(ddof=1) / math.sqrt(len(x))), x.sum()) if len(x) > 2 else "%d trades" % len(x)
def go(a):
    name, per = a; df = h.load() if per == "2017-26" else h.load_fresh(); T = sorted(h.port(name).trades(df), key=lambda t: t["t_in"])
    b = df.resample("15min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    F = [L.conditions(b, t["t_in"], t["side"], t["risk"]) for t in T]; R = [t["pts"] / t["risk"] for t in T]; out = ["%s %s  ALL                    %s" % (name, per, s(R))]
    for n, tt in RULES:
        take, skip = [], []
        for i in range(len(T)):
            known = [(F[j], R[j]) for j in range(i) if T[j]["t_out"] <= T[i]["t_in"]]
            if i % 5 == 0 or i == 0: tab = L.study(known)
            (skip if L.verdict(F[i], tab, min_n=n, t_skip=tt) else take).append(R[i])
        out.append("   learner n>=%3d t<=%.1f  TOOK %s | SKIPPED %s" % (n, tt, s(take), s(skip)))
    tab = L.study(list(zip(F, R))); out.append("   best/worst conditions: " + "; ".join("%s %+.2fR n%d t%.1f" % (d["words"], d["avg"], d["n"], d["t"]) for d in tab[:3] + tab[-2:])); return "\n".join(out)
if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex:
        for o in ex.map(go, [(n, p) for n in ("ote_ifvg", "fvg_zone_killer") for p in ("2017-26", "2010-17")]): print(o, flush=True)
