import sys, numpy as np, pandas as pd
sys.argv=["x"]
src=open('/home/user/Trading/research/volume_spike_breakout.py').read().split("GRID = dict")[0]
exec(src.replace("cache=True","cache=False"))
d = prep(resample(df, 5)); codes, days = pd.factorize(d.day, sort=True); d["dayi"] = codes.astype(np.int64)
yrs = np.array([x.year for x in days])
rows=[]
for mult in (2.5, 3, 3.5, 4):
  for lb in (10, 20, 30, 60):
    for tgt in (2, 3, 4):
      pnl, di = run(d, (mult, lb, 0, 0, tgt, "late", "tod"))
      y = pd.Series(pnl).groupby(yrs[di]).mean()
      rows.append(dict(mult=mult, lb=lb, tgt=tgt, n=len(pnl), avg=pnl.mean(), t=pnl.mean()/(pnl.std(ddof=1)/np.sqrt(len(pnl))), pos_years=int((y>0).sum()), years=len(y)))
R=pd.DataFrame(rows); print(R.round(2).to_string(index=False))
pnl, di = run(d, (3, 30, 0, 0, 3, "late", "tod"))
y=pd.DataFrame(dict(p=pnl,y=yrs[di])).groupby("y").p.agg(["count","mean","sum"])
y["usd_1MNQ"]=y["sum"]*2; print("\nspike 3x, lb 30, 3R, after 10:30 — by year (pts, after costs):"); print(y.round(2).to_string())
w=(pnl>0).mean(); eq=np.cumsum(pnl*2); dd=(np.maximum.accumulate(eq)-eq).max()
print("trades %d, win %.0f%%, avg %.2f pts, total $%.0f on 1 MNQ over 9 yrs, worst drawdown $%.0f" % (len(pnl), 100*w, pnl.mean(), eq[-1], dd))

# long vs short: re-run with a side-tracking copy
import numba
side_src = src.replace("cache=True","cache=False").replace("out_pnl[k] = ", "out_day[k] = DAYI[i] * 10 + (1 if pos == 1 else 0); out_pnl[k] = ").replace("; out_day[k] = DAYI[i]; k += 1", "; k += 1")
ns = {}; exec(side_src.split("df = pd.read_parquet")[0] + side_src[side_src.index("@njit"):side_src.index("def stats")], {**globals()}, ns)
pnl2, code = ns["run"](d, (3, 30, 0, 0, 3, "late", "tod"))
lg = code % 10 == 1
print("longs: n %d avg %.2f | shorts: n %d avg %.2f" % (lg.sum(), pnl2[lg].mean(), (~lg).sum(), pnl2[~lg].mean()))
# MFFU 25K: $1000 EOD trailing drawdown on 1 MNQ ($2/pt): how often a fresh account would be blown
eqd = pd.Series(pnl*2).groupby(di).sum()
blown = 0; starts = 0
vals = eqd.values
for s in range(0, len(vals), 20):
    starts += 1; bal = 0; peak = 0
    for v in vals[s:s+120]:
        bal += v; peak = max(peak, bal)
        if bal <= min(peak, 100) - 1000: blown += 1; break
print("MFFU 25K sim, 1 MNQ, start every 20 trading days, 120 trading days each: blown %d of %d" % (blown, starts))
