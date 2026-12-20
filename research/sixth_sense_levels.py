"""Do the "Sixth Sense levels" hold? 9 years of NQ 1-minute data (Dec 2017 - Dec 2026), regular hours.

For every level the indicator draws that can be rebuilt from price/volume (and VXN), on every day:
  * from the moment the level is known, wait for price to touch it during 09:30-16:00 ET
  * then: HOLD = price moves k points back away from the level before it moves k points through it
          BREAK = through first; NEITHER = neither by 16:00
  * k = 10% of the average 09:30-16:00 range of the prior 14 days (about 30-40 points in 2026)
Control: the same test on a fake level at the same distance from the 09:30 open, scaled by a random 0.7x-1.3x
(same side, same kind of distance), so "hold %" can be compared with what any price nearby would show.
A fade trade (enter at the level, stop k beyond, target k back) earns hold% - break% of k, before costs.
Options walls and expected-move bands need Sixth Sense data and are not tested.
"""
import numpy as np, pandas as pd, math

rng = np.random.default_rng(7)
df = pd.read_parquet("/home/user/Trading/data/NQ_1m.parquet")[["open", "high", "low", "close", "volume"]]
df.index = df.index.tz_convert("America/New_York")
hm = df.index.hour * 60 + df.index.minute
df["hm"] = hm
# trading date: bars from 18:00 belong to the next day's session
td = (df.index + pd.Timedelta(hours=6)).normalize().tz_localize(None)
df["td"] = td
vxn = pd.read_csv("/home/user/Trading/research/vxn_daily.csv", index_col=0, parse_dates=True).iloc[:, 0]
vxn.index = vxn.index.normalize()

days = sorted(df.td.unique())
G = {d: g for d, g in df.groupby("td")}
rth = {}
for d in days:
    g = G[d]; r = g[(g.hm >= 570) & (g.hm < 960)]
    if len(r) > 300: rth[d] = r
rdays = sorted(rth)


def profile(r, rows=60, share=0.70):
    lo, hi = r.low.min(), r.high.max()
    if hi <= lo: return None
    edges = np.linspace(lo, hi, rows + 1); vol = np.zeros(rows)
    for l, h, v in zip(r.low.values, r.high.values, r.volume.values):
        a = int(np.clip((l - lo) / (hi - lo) * rows, 0, rows - 1)); b = int(np.clip((h - lo) / (hi - lo) * rows, 0, rows - 1))
        vol[a:b + 1] += v / (b - a + 1)
    poc = int(vol.argmax()); inc = {poc}; tot = vol[poc]; a = b = poc
    while tot < share * vol.sum() and (a > 0 or b < rows - 1):
        up = vol[b + 1] if b < rows - 1 else -1; dn = vol[a - 1] if a > 0 else -1
        if up >= dn: b += 1; tot += vol[b]
        else: a -= 1; tot += vol[a]
    mid = (edges[:-1] + edges[1:]) / 2
    return mid[poc], edges[b + 1], edges[a]


def test(r, start_hm, level, k):
    """r: today's RTH bars. Returns 'hold'/'break'/'neither'/None (never touched)."""
    s = r[r.hm >= start_hm]
    if not len(s) or not np.isfinite(level): return None
    H, L, C = s.high.values, s.low.values, s.close.values
    prev = C[0] if start_hm > 570 else r.open.values[0]
    touched = np.flatnonzero((L <= level) & (H >= level))
    if not len(touched): return None
    i = touched[0]
    above = (C[i - 1] if i > 0 else prev) > level        # coming from above: the level is support
    for j in range(i, len(s)):
        if above:
            if L[j] <= level - k: return "break"
            if H[j] >= level + k and j > i: return "hold"
        else:
            if H[j] >= level + k: return "break"
            if L[j] <= level - k and j > i: return "hold"
    return "neither"


rows = []
weekly = {}
for d in rdays:
    wk = (d - pd.Timedelta(days=d.weekday())); weekly.setdefault(wk, []).append(d)
for n, d in enumerate(rdays):
    if n < 15: continue
    r = rth[d]; p = rth[rdays[n - 1]]; g = G[d]
    ranges = [rth[x].high.max() - rth[x].low.min() for x in rdays[n - 14:n]]
    k = 0.10 * float(np.mean(ranges))
    op = r.open.values[0]
    on = g[(g.hm >= 1080) | (g.hm < 570)]
    ib = r[r.hm < 630]; orr = r[r.hm < 585]
    lv = {}
    lv["Prior day high"] = (570, p.high.max()); lv["Prior day low"] = (570, p.low.min()); lv["Prior day close"] = (570, p.close.values[-1])
    if len(on) > 30: lv["Overnight high"] = (570, on.high.max()); lv["Overnight low"] = (570, on.low.min())
    lv["09:30 open"] = (585, op)
    lv["First hour high"] = (630, ib.high.max()); lv["First hour low"] = (630, ib.low.min())
    lv["Opening range high (15m)"] = (585, orr.high.max()); lv["Opening range low (15m)"] = (585, orr.low.min())
    wk = d - pd.Timedelta(days=d.weekday()); pw = weekly.get(wk - pd.Timedelta(days=7))
    if pw:
        lv["Prior week high"] = (570, max(rth[x].high.max() for x in pw)); lv["Prior week low"] = (570, min(rth[x].low.min() for x in pw))
    pr = profile(p)
    if pr: lv["Yesterday POC"] = (570, pr[0]); lv["Yesterday value area high"] = (570, pr[1]); lv["Yesterday value area low"] = (570, pr[2])
    pv = vxn[vxn.index < d]
    if len(pv):
        sd = op * pv.iloc[-1] / 100 / math.sqrt(252)
        lv["IV wall +1 SD"] = (570, op + sd); lv["IV wall -1 SD"] = (570, op - sd); lv["IV wall +2 SD"] = (570, op + 2 * sd); lv["IV wall -2 SD"] = (570, op - 2 * sd)
    for name, (st, L) in lv.items():
        res = test(r, st, L, k)
        u = rng.uniform(0.7, 1.3)
        ctrl = test(r, st, op + (L - op) * u, k) if abs(L - op) > 1e-9 else test(r, st, op + rng.choice([-1, 1]) * k * rng.uniform(1, 4), k)
        rows.append(dict(day=d, level=name, res=res, ctrl=ctrl, k=k))
    # VWAP (dynamic): first touch after 10:00, hold/break measured from the touch price
    vw = ((r.high + r.low + r.close) / 3 * r.volume).cumsum() / r.volume.cumsum()
    s = r[r.hm >= 600]; vws = vw[r.hm >= 600]
    t_ = np.flatnonzero((s.low.values <= vws.values) & (s.high.values >= vws.values))
    if len(t_):
        i = t_[0]; Lv = vws.values[i]; sub = r[r.index >= s.index[i]]
        res = test(sub.assign(hm=sub.hm.clip(lower=600)), 600, Lv, k)
    else: res = None
    rows.append(dict(day=d, level="Session VWAP", res=res, ctrl=None, k=k))

R = pd.DataFrame(rows)
R.to_csv("/home/user/Trading/research/sixth_sense_levels_results.csv", index=False)
out = []
for name, g in R.groupby("level", sort=False):
    t = g[g.res.notna()]; c = g[g.ctrl.notna()]
    def rate(s, v): return 100 * (s == v).mean() if len(s) else np.nan
    hold, brk = rate(t.res, "hold"), rate(t.res, "break")
    chold, cbrk = rate(c.ctrl, "hold"), rate(c.ctrl, "break")
    edge = (t.res == "hold").astype(float) - (t.res == "break").astype(float)
    tt = edge.mean() / (edge.std(ddof=1) / math.sqrt(len(edge))) if len(edge) > 2 else 0
    yrs = t.assign(y=pd.to_datetime(t.day).dt.year, e=edge).groupby("y").e.mean()
    out.append(dict(level=name, days=len(g), touched_pct=100 * len(t) / len(g), hold_pct=hold, break_pct=brk, neither_pct=100 - hold - brk,
                    control_hold_pct=chold, control_break_pct=cbrk, fade_edge_k=(hold - brk) / 100, t=tt,
                    years_fade_positive="%d/%d" % ((yrs > 0).sum(), len(yrs)), recent_2024_26=(yrs[yrs.index >= 2024].mean())))
O = pd.DataFrame(out)
pd.set_option("display.width", 250)
print("k (median) %.1f pts | days %d" % (R.k.median(), R.day.nunique()))
print(O.round(1).to_string(index=False))
O.to_csv("/home/user/Trading/research/sixth_sense_levels_summary.csv", index=False)
