"""Sixth Sense levels, part 2: the dynamic and bar-based pieces (9 years of NQ 1-minute data, 09:30-16:00 ET).

VWAP and its 1 / 2 SD bands (session VWAP from 09:30, volume-weighted SD):
  first touch after 10:00; HOLD = price moves k back away from the line's value at the touch before moving k through it
  k = 10% of the average 09:30-16:00 range of the prior 14 days. CONTROL = the same line shifted by a random
  0.5k-2k up or down for the day, tested the same way (so the comparison is any line moving with VWAP).
Big-volume bars (volume >= 3x the 20-bar average) and absorption bars (volume >= 2x average, body <= 25% of range):
  the move over the next 15 minutes, in the direction of the bar (close vs open) for big-volume bars, and in the
  direction opposite to the previous 10-minute move for absorption bars (absorption = the move gets absorbed), in
  units of k, against the same measure on every bar.
"""
import math, numpy as np, pandas as pd

rng = np.random.default_rng(11)
df = pd.read_parquet("/home/user/Trading/data/NQ_1m.parquet")[["open", "high", "low", "close", "volume"]]
df.index = df.index.tz_convert("America/New_York")
df["hm"] = df.index.hour * 60 + df.index.minute
df = df[(df.hm >= 570) & (df.hm < 960)]
days = [g for _, g in df.groupby(df.index.date) if len(g) > 300]


def test(H, L, line, start, k):
    t = np.flatnonzero((L[start:] <= line[start:]) & (H[start:] >= line[start:]))
    if not len(t): return None
    i = start + t[0]; lv = line[i]
    above = (H[i - 1] + L[i - 1]) / 2 > lv if i > 0 else True
    for j in range(i + 1, len(H)):
        if above:
            if L[j] <= lv - k: return "break"
            if H[j] >= lv + k: return "hold"
        else:
            if H[j] >= lv + k: return "break"
            if L[j] <= lv - k: return "hold"
    return "neither"


res = {n: [] for n in ("VWAP", "VWAP +1 SD", "VWAP -1 SD", "VWAP +2 SD", "VWAP -2 SD")}
ctl = {n: [] for n in res}
bars = []
ranges = []
for n, g in enumerate(days):
    H, L, C, O, V = (g[c].values for c in ("high", "low", "close", "open", "volume"))
    ranges.append(H.max() - L.min())
    if n < 15: continue
    k = 0.10 * float(np.mean(ranges[-15:-1]))
    tp = (H + L + C) / 3; cv = np.cumsum(V)
    vw = np.cumsum(tp * V) / np.maximum(cv, 1)
    sd = np.sqrt(np.maximum(np.cumsum(tp * tp * V) / np.maximum(cv, 1) - vw * vw, 0))
    start = int(np.searchsorted(g.hm.values, 600))
    for name, line in (("VWAP", vw), ("VWAP +1 SD", vw + sd), ("VWAP -1 SD", vw - sd), ("VWAP +2 SD", vw + 2 * sd), ("VWAP -2 SD", vw - 2 * sd)):
        r = test(H, L, line, start, k)
        if r: res[name].append((g.index[0].year, r))
        c = test(H, L, line + rng.choice([-1, 1]) * rng.uniform(0.5, 2.0) * k, start, k)
        if c: ctl[name].append(c)
    av = pd.Series(V).rolling(20).mean().shift(1).values
    for i in range(30, len(g) - 15):
        fwd = (C[i + 15] - C[i]) / k
        dirb = np.sign(C[i] - O[i]); prev = np.sign(C[i] - C[i - 10])
        big = V[i] >= 3 * av[i]
        rngb = H[i] - L[i]
        absorb = V[i] >= 2 * av[i] and rngb > 0 and abs(C[i] - O[i]) <= 0.25 * rngb
        bars.append((g.index[0].year, fwd, dirb, prev, big, absorb))

print("k median %.1f pts, %d days" % (np.median([0.1 * x for x in ranges]), len(days)))
print("%-12s %7s %7s %7s | %15s %15s | %s" % ("line", "touched", "hold %", "break %", "control hold %", "control break%", "hold - break by year"))
for name in res:
    r = pd.DataFrame(res[name], columns=["y", "r"])
    h = 100 * (r.r == "hold").mean(); b = 100 * (r.r == "break").mean()
    c = pd.Series(ctl[name]); ch = 100 * (c == "hold").mean(); cb = 100 * (c == "break").mean()
    e = (r.r == "hold").astype(float) - (r.r == "break").astype(float)
    ec = (c == "hold").astype(float) - (c == "break").astype(float)
    t = (e.mean() - ec.mean()) / math.sqrt(e.var(ddof=1) / len(e) + ec.var(ddof=1) / len(ec))
    yrs = r.assign(e=e).groupby("y").e.mean()
    print("%-12s %7d %6.1f%% %6.1f%% | %14.1f%% %14.1f%% | vs control t %.2f, positive %d/%d years" % (name, len(r), h, b, ch, cb, t, (yrs > 0).sum(), len(yrs)))

B = pd.DataFrame(bars, columns=["y", "fwd", "dir", "prev", "big", "absorb"])
base_dir = (B.fwd * B.dir).mean(); base_rev = (-B.fwd * B.prev).mean()


def show(mask, val, base, name):
    x = val[mask]; t = (x.mean() - base) / (x.std(ddof=1) / math.sqrt(len(x)))
    yrs = pd.DataFrame(dict(y=B.y[mask], v=x)).groupby("y").v.mean()
    print("%-62s %6d bars | next 15 min %+.3f k (all bars %+.3f k) | t %.2f | above average %d/%d years" % (name, len(x), x.mean(), base, t, (yrs > base).sum(), len(yrs)))


show(B.big, B.fwd * B.dir, base_dir, "Big-volume bar: price keeps going the bar's way")
show(B.absorb, -B.fwd * B.prev, base_rev, "Absorption bar: price reverses the previous 10-minute move")
