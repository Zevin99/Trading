#!/usr/bin/env python3
"""Does REAL order flow add anything to a trend filter at the NY open?

Trend comes from DAILY NQ closes strictly BEFORE each session (no look-ahead). Order flow is the real
aggressor-side delta bought from Databento. The question is not whether trend+delta makes money - it is whether
delta ADDS to the trend filter, so every cell reports trend-only, delta-only, agree (the strategy) and disagree
(the control). If order flow confirms trend, AGREE must beat DISAGREE and beat TREND-ONLY.

    python research/nyopen_trend_orderflow.py
Needs data/orderflow_nyopen_5m_NQ_signed.csv and data/nq_daily.csv.
"""
import pandas as pd, numpy as np
from math import sqrt
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "data"
BAD = {'2025-09-17','2025-09-24','2025-11-28','2026-03-16','2026-04-10'}
COST = 1.1          # NQ round turn in points
ERAS = ['train','validate','holdout']

of = pd.read_csv(D/"orderflow_nyopen_5m_NQ_signed.csv")
of = of[~of.date.isin(BAD)].copy(); of['hm'] = of.ts_ny.str[11:16]
dy = pd.read_csv(D/"nq_daily.csv").sort_values('date').reset_index(drop=True)

# --- trend features, shifted so a session only ever sees days BEFORE it ---
c = dy.c
dy['sma20'] = c.rolling(20).mean(); dy['sma10'] = c.rolling(10).mean(); dy['sma30'] = c.rolling(30).mean()
dy['t_sma20'] = np.sign(c - dy.sma20)
dy['t_mom5']  = np.sign(c - c.shift(5))
dy['t_cross'] = np.sign(dy.sma10 - dy.sma30)
dy['t_prev']  = np.sign(c - dy.o)
TRENDS = ['t_sma20','t_mom5','t_cross','t_prev']
for t in TRENDS:
    dy[t] = dy[t].shift(1)                      # strictly prior session
trend = dy.set_index('date')[TRENDS]

SPECS = [("sig 09:30-09:45 -> trade 09:45-10:00", ['09:30','09:35','09:40'], '09:45','09:55'),
         ("sig 09:45-10:00 -> trade 10:00-10:30", ['09:45','09:50','09:55'], '10:00','10:25'),
         ("sig 09:30-10:00 -> trade 10:00-10:30", ['09:30','09:35','09:40','09:45','09:50','09:55'], '10:00','10:25')]

sess = {d: g.set_index('hm') for d, g in of.groupby('date') if len(g) == 12}
era = lambda d: 'train' if d < '2025-01-01' else ('validate' if d < '2026-01-01' else 'holdout')

def stats(x):
    if len(x) < 3: return (len(x), np.nan, np.nan, np.nan)
    t = x.mean() / (x.std(ddof=1)/sqrt(len(x)))
    return len(x), x.mean(), t, (x > 0).mean()*100

rng = np.random.default_rng(0)
rows = []
for lab, sig, ein, exb in SPECS:
    recs = []
    for d, g in sess.items():
        if d not in trend.index: continue
        w = g.loc[sig]; v = w.volume.sum()
        if v <= 0: continue
        r = dict(date=d, era=era(d), delta=np.sign(w.delta.sum()/v),
                 fwd=g.loc[exb,'close'] - g.loc[ein,'open'])
        for t in TRENDS: r[t] = trend.at[d, t]
        recs.append(r)
    r = pd.DataFrame(recs).dropna()
    print("\n=== %s   n=%d" % (lab, len(r)))
    print("   %-10s %-9s %s" % ("trend", "arm", "  ".join("%-26s" % e for e in ERAS)))
    for t in TRENDS:
        arms = {"trend-only": (r[t], r),
                "delta-only": (r.delta, r),
                "agree":      (r[t], r[r.delta == r[t]]),
                "disagree":   (r[t], r[r.delta != r[t]])}
        for arm, (direction, sub) in arms.items():
            dirn = direction.reindex(sub.index)
            x = dirn * sub.fwd - COST
            cells = []
            for e in ERAS:
                n, m, tt, w = stats(x[sub.era == e])
                cells.append("n=%-4d %+6.1fpt t=%+5.2f" % (n, m, tt) if n >= 3 else "n=%-4d  --" % n)
            print("   %-10s %-9s %s" % (t if arm == "trend-only" else "", arm, "  ".join("%-26s" % c for c in cells)))
            rows.append(dict(spec=lab, trend=t, arm=arm,
                             **{e: stats(x[sub.era == e])[1] for e in ERAS}))
    # random-direction control through the identical pipeline
    x = pd.Series(rng.choice([-1.0, 1.0], len(r)), index=r.index) * r.fwd - COST
    print("   %-10s %-9s %s" % ("", "random", "  ".join("%-26s" % ("n=%-4d %+6.1fpt t=%+5.2f" % stats(x[r.era == e])[:3]) for e in ERAS)))

res = pd.DataFrame(rows)
ok = res[(res.arm == "agree") & (res.train > 0) & (res.validate > 0)]
print("\n%d trend x window combinations tested. 'agree' arms positive in BOTH train and validate: %d" % (len(res[res.arm=='agree']), len(ok)))
if len(ok): print(ok.to_string(index=False))
