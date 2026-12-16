#!/usr/bin/env python3
"""Do fair value gaps have an edge, and does real order flow add to them?

Reads the trades from fvg_engine.py. Splits by era (train/validate/holdout), runs a random-direction control
through the same pipeline, then overlays the real aggressor-side delta on the sessions where it exists
(09:30-10:30 ET, 821 sessions) to ask whether flow confirmation helps. The delta used is the one from the FVG's
CONFIRMATION bar - known at its close, before the retest entry - so there is no look-ahead.
    python research/fvg_orderflow_test.py
"""
import numpy as np, pandas as pd
from math import sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BAD = {'2025-09-17', '2025-09-24', '2025-11-28', '2026-03-16', '2026-04-10'}
era = lambda d: 'train' if d < '2023-01-01' else ('validate' if d < '2025-01-01' else 'holdout')


def stats(x):
    if len(x) < 3: return (len(x), np.nan, np.nan, np.nan)
    return len(x), x.mean(), x.mean() / (x.std(ddof=1) / sqrt(len(x))), (x > 0).mean() * 100


def line(lab, by):
    cells = []
    for e in ['train', 'validate', 'holdout']:
        n, m, t, w = stats(by.get(e, pd.Series(dtype=float)))
        cells.append("n=%-6s %+6.2fpt t=%+5.2f win %4.1f%%" % (format(n, ","), m, t, w) if n >= 3 else "n=%-6s --" % n)
    print("  %-26s %s" % (lab, "  ".join(cells)))


t = pd.read_parquet(ROOT / "data/fvg_trades_5m.parquet")
t['date'] = pd.to_datetime(t.day).dt.strftime('%Y-%m-%d')
t['era'] = t.date.map(era)
t['hm'] = t.ts.str[11:16]
print("FVG retest trades: %s over %s sessions\n" % (format(len(t), ","), format(t.date.nunique(), ",")))

print("=== 1. The FVG leg on its own, 5-minute, 2017-12 to 2026-12")
grp = lambda d, col='pnl_pt': {e: g[col] for e, g in d.groupby('era')}
line("all FVG retests", grp(t))
line("long only", grp(t[t.side == 'long']))
line("short only", grp(t[t.side == 'short']))
rng = np.random.default_rng(0)
flip = t.assign(pnl_pt=t.pnl_pt * rng.choice([-1.0, 1.0], len(t)))
line("random direction (control)", grp(flip))
print()
# gap size: does a bigger imbalance pay better?
t['gap_q'] = pd.qcut(t.gap_pt, 4, labels=['Q1 small', 'Q2', 'Q3', 'Q4 large'])
for q in t.gap_q.cat.categories:
    line("gap size %s" % q, grp(t[t.gap_q == q]))

print("\n=== 2. Does real order flow add? (09:30-10:30 only, where the tape was bought)")
of = pd.read_csv(ROOT / "data/orderflow_nyopen_5m_NQ_signed.csv")
of['hm'] = of.ts_ny.str[11:16]
of = of[~of.date.isin(BAD)]
key = of.set_index(['date', 'hm'])
# delta of the FVG confirmation bar, normalised by that bar's volume
w = t[(t.hm >= '09:35') & (t.hm < '10:30')].copy()
# The entry fills DURING its bar, so that bar's delta is not known yet: use the last bar that CLOSED before it.
w['prev_hm'] = (pd.to_datetime(w.hm, format='%H:%M') - pd.Timedelta(minutes=5)).dt.strftime('%H:%M')
w = w.join(key[['delta', 'volume']].rename(columns={'delta': 'pdelta', 'volume': 'pvol'}),
           on=['date', 'prev_hm'])
w = w[w.pdelta.notna()].copy()
w['dn'] = w.pdelta / w.pvol.replace(0, np.nan)
w['flow_dir'] = np.sign(w.dn)
w['want'] = np.where(w.side == 'long', 1, -1)
print("  overlap trades with real flow: %s over %s sessions" % (format(len(w), ","), format(w.date.nunique(), ",")))
if len(w):
    line("  all overlap trades", grp(w))
    line("  flow AGREES with FVG", grp(w[w.flow_dir == w.want]))
    line("  flow DISAGREES", grp(w[w.flow_dir != w.want]))
    print("  agreement rate: %.1f%% of overlap trades" % ((w.flow_dir == w.want).mean() * 100))
    rng2 = np.random.default_rng(7)
    for k in range(3):
        pick = rng2.random(len(w)) < (w.flow_dir == w.want).mean()
        line("  random subset %d (control)" % (k + 1), grp(w[pick]))
    a = w[w.flow_dir == w.want].groupby('era').pnl_pt.mean()
    d = w[w.flow_dir != w.want].groupby('era').pnl_pt.mean()
    print("\n  contrast agree - disagree (pt): " +
          "  ".join("%s %+.2f" % (e, a.get(e, np.nan) - d.get(e, np.nan)) for e in ['train', 'validate', 'holdout']))

# ---------------------------------------------------------------------------
# 3. The same tests with a minimum-risk filter. A trade whose stop distance is
#    near the 1.1 pt round turn loses to the fee whatever the market does, so
#    those tell us nothing about the setup. Require risk >= 3x cost.
MIN_RISK = 3.3
print("\n=== 3. Minimum risk %.1f pt (3x the round turn), so the fee cannot decide the outcome" % MIN_RISK)
tr = t[t.risk >= MIN_RISK].copy()
print("  %s of %s trades survive the filter" % (format(len(tr), ","), format(len(t), ",")))
line("all FVG retests", grp(tr))
rng3 = np.random.default_rng(3)
line("random direction (control)", grp(tr.assign(pnl_pt=tr.pnl_pt * rng3.choice([-1.0, 1.0], len(tr)))))
line("long only", grp(tr[tr.side == 'long']))
line("short only", grp(tr[tr.side == 'short']))

ww = w[w.risk >= MIN_RISK].copy()
print("\n  with real order flow, risk-filtered: %s trades over %s sessions" %
      (format(len(ww), ","), format(ww.date.nunique(), ",")))
if len(ww):
    line("  flow AGREES with FVG", grp(ww[ww.flow_dir == ww.want]))
    line("  flow DISAGREES", grp(ww[ww.flow_dir != ww.want]))
    rate = (ww.flow_dir == ww.want).mean()
    rng4 = np.random.default_rng(11)
    for k in range(3):
        line("  random subset %d (control)" % (k + 1), grp(ww[rng4.random(len(ww)) < rate]))
    a2 = ww[ww.flow_dir == ww.want].groupby('era').pnl_pt.mean()
    d2 = ww[ww.flow_dir != ww.want].groupby('era').pnl_pt.mean()
    print("  contrast agree - disagree (pt): " +
          "  ".join("%s %+.2f" % (e, a2.get(e, np.nan) - d2.get(e, np.nan)) for e in ['validate', 'holdout']))
