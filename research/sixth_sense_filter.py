"""Sixth Sense levels as an entry filter on OTE Range + iFVG (default settings, 9 years of NQ, costs included).
For each OTE trade, the levels already known at the entry time are collected: prior day H/L/C, prior week H/L,
yesterday's POC / value area, and from 09:30 the overnight H/L, the 09:30 open and the IV walls (yesterday's VXN),
from 09:45 the 15-minute opening range, from 10:30 the first hour, and during 09:30-16:00 the session VWAP.
Filters (trades that pass vs trades that don't, average R per trade):
  ROOM      no level between the entry and 1R toward the target (nothing in the way)
  AT LEVEL  a level just behind the entry (within 0.5R on the stop side): entering off support / resistance
"""
import math, numpy as np, pandas as pd

df = pd.read_parquet("/home/user/Trading/data/NQ_1m.parquet")[["open", "high", "low", "close", "volume"]]
df.index = df.index.tz_convert("America/New_York")
df["hm"] = df.index.hour * 60 + df.index.minute
df["td"] = (df.index + pd.Timedelta(hours=6)).normalize().tz_localize(None)
vxn = pd.read_csv("/home/user/Trading/research/vxn_daily.csv", index_col=0, parse_dates=True).iloc[:, 0]
G = {d: g for d, g in df.groupby("td")}
rth = {}
for d, g in G.items():
    r = g[(g.hm >= 570) & (g.hm < 960)]
    if len(r) > 300: rth[d] = r
rdays = sorted(rth)
ridx = {d: i for i, d in enumerate(rdays)}


def profile(r, rows=60, share=0.70):
    lo, hi = r.low.min(), r.high.max()
    edges = np.linspace(lo, hi, rows + 1); vol = np.zeros(rows)
    for l, h, v in zip(r.low.values, r.high.values, r.volume.values):
        a = int(np.clip((l - lo) / (hi - lo) * rows, 0, rows - 1)); b = int(np.clip((h - lo) / (hi - lo) * rows, 0, rows - 1))
        vol[a:b + 1] += v / (b - a + 1)
    poc = int(vol.argmax()); tot = vol[poc]; a = b = poc
    while tot < share * vol.sum() and (a > 0 or b < rows - 1):
        up = vol[b + 1] if b < rows - 1 else -1; dn = vol[a - 1] if a > 0 else -1
        if up >= dn: b += 1; tot += vol[b]
        else: a -= 1; tot += vol[a]
    mid = (edges[:-1] + edges[1:]) / 2
    return mid[poc], edges[b + 1], edges[a]


def levels_at(ts):
    d = (ts + pd.Timedelta(hours=6)).normalize().tz_localize(None)
    prev = [x for x in rdays if x < d]
    if len(prev) < 6: return []
    p = rth[prev[-1]]; hmv = ts.hour * 60 + ts.minute
    L = [p.high.max(), p.low.min(), p.close.values[-1]]
    L += list(profile(p))
    wk = d - pd.Timedelta(days=d.weekday()); pw = [x for x in prev if wk - pd.Timedelta(days=7) <= x < wk]
    if pw: L += [max(rth[x].high.max() for x in pw), min(rth[x].low.min() for x in pw)]
    g = G.get(d)
    if g is not None and 570 <= hmv < 1080:
        on = g[(g.hm >= 1080) | (g.hm < 570)]
        if len(on): L += [on.high.max(), on.low.min()]
        r = g[(g.hm >= 570) & (g.index < ts)]
        if len(r):
            op = r.open.values[0]; L.append(op)
            pv = vxn[vxn.index < d]
            if len(pv):
                sd = op * pv.iloc[-1] / 100 / math.sqrt(252); L += [op + sd, op - sd, op + 2 * sd, op - 2 * sd]
            if hmv >= 585: L += [r[r.hm < 585].high.max(), r[r.hm < 585].low.min()]
            if hmv >= 630: L += [r[r.hm < 630].high.max(), r[r.hm < 630].low.min()]
            if hmv < 960:
                rr = r[r.hm < 960]
                L.append(float(((rr.high + rr.low + rr.close) / 3 * rr.volume).sum() / rr.volume.sum()))
    return [x for x in L if np.isfinite(x)]


tr = pd.read_csv("/home/user/Trading/research/ote_ifvg_trades.csv")
rows = []
for _, t in tr.iterrows():
    ts = pd.Timestamp(t.t_in, tz="UTC").tz_convert("America/New_York")
    L = levels_at(ts)
    if not L: continue
    e, s, d = t.e, t.sl, t.d; R1 = abs(e - s)
    ahead = [x for x in L if (d == 1 and e < x <= e + R1) or (d == -1 and e - R1 <= x < e)]
    behind = [x for x in L if (d == 1 and e - 0.5 * R1 <= x <= e) or (d == -1 and e <= x <= e + 0.5 * R1)]
    rows.append(dict(t=ts, R=t.R, room=not ahead, at_level=bool(behind), rth=570 <= ts.hour * 60 + ts.minute < 960))
X = pd.DataFrame(rows)
X["year"] = X.t.dt.year


def cmp(mask, name):
    a, b = X[mask].R, X[~mask].R
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    ya = X[mask].groupby("year").R.mean(); yb = X[~mask].groupby("year").R.mean()
    better = int(((ya - yb).dropna() > 0).sum())
    print("%-28s pass: %4d trades, %+.3f R/trade | fail: %4d trades, %+.3f R/trade | difference %+.3f R (t %.2f) | pass better in %d of %d years"
          % (name, len(a), a.mean(), len(b), b.mean(), a.mean() - b.mean(), (a.mean() - b.mean()) / se, better, len((ya - yb).dropna())))


print("OTE + iFVG trades with levels:", len(X), "| all trades %+.3f R/trade" % X.R.mean())
cmp(X.room, "ROOM (nothing in the way)")
cmp(X.at_level, "AT LEVEL (level behind entry)")
cmp(X.room & X.at_level, "BOTH")
r = X[X.rth]
print("-- regular hours only (%d trades):" % len(r))
X = r; cmp(X.room, "ROOM"); cmp(X.at_level, "AT LEVEL"); cmp(X.room & X.at_level, "BOTH")
