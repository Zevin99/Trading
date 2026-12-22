"""Takes the contract switch out of Yahoo's NQ=F history. Four times a year Yahoo moves NQ=F to the next contract, in the
middle of a session: prices jump (274 points on 2026-12-14 at 11:30) without the market moving, and a bot would trade it.
The new contract's own series shows when and by how much. Bars before the switch are shifted onto the new contract's
prices, and the bar that mixes both contracts is replaced. Moves, stops and results in points stay what they were."""
import time
import numpy as np, pandas as pd

CODES, TTL = {3: "H", 6: "M", 9: "U", 12: "Z"}, 600
_CACHE = {}


def contracts(now):
    """Yahoo names of the contract expiring next (third Friday) and the one after it."""
    out, y, m = [], now.year, now.month
    while len(out) < 2:
        if m in CODES:
            f = pd.Timestamp(y, m, 15); f += pd.Timedelta(days=(4 - f.dayofweek) % 7)
            if f.date() >= now.date(): out.append("NQ%s%02d.CME" % (CODES[m], y % 100))
        m += 1
        if m > 12: y, m = y + 1, 1
    return out


def fix(df, new):
    """df: NQ=F bars; new: the same bars of the contract NQ=F follows now. Returns (clean df, switch time or None, points)."""
    ix = df.index.intersection(new.index)
    if len(ix) < 20: return df, None, 0.0
    d = (new.close.reindex(ix) - df.close.reindex(ix)).dropna(); far = (d.abs() > 0.0015 * df.close.reindex(d.index)).values
    if far[-5:].any() or not far.any(): return df, None, 0.0        # not the contract it follows now / no switch in here
    last = np.flatnonzero(far)[-1]; pts = float(d.iloc[max(0, last - 60):last + 1][far[max(0, last - 60):last + 1]].median())
    if far[max(0, last - 60):last + 1].mean() < 0.9: return df, None, 0.0       # a stray print, not a switch
    t = d.index[last + 1]; out = df.copy(); old = out.index < t; P = ["open", "high", "low", "close"]
    out[P] = out[P].astype(float); out.loc[old, P] += pts
    out.loc[t, P] = new.loc[t, P].astype(float)
    if "volume" in out and "volume" in new:                          # that bar's volume counted both contracts
        a, b = float(out.at[t, "volume"] or 0), float(new.at[t, "volume"] or 0); out.at[t, "volume"] = max(b, a - b)
    return out, t, pts


def clean(df, interval, range_, get):
    """get(interval, range_, symbol) -> bars. Looks the switch up at most every 10 minutes; without it the bars pass through."""
    k = (interval, range_); hit = _CACHE.get(k)
    if not hit or time.time() - hit[0] > TTL:
        ref = None
        for s in contracts(pd.Timestamp.now(tz="America/New_York")):
            try: n = get(interval, range_, s)
            except Exception: continue
            ix = df.index.intersection(n.index)[-6:-1]
            if len(ix) >= 3 and ((df.close.reindex(ix) - n.close.reindex(ix)).abs() < 0.0005 * n.close.reindex(ix)).all(): ref = n; break
        if ref is None and hit: ref = hit[1]
        hit = _CACHE[k] = (time.time(), ref)
    return fix(df, hit[1])[0] if hit[1] is not None else df
