"""NQ gap-up 45-minute range breakout ("candidate A"), long only, rules frozen. Same rules as strategies/ports/gap_up_range_45.py:
  * the 09:30 ET open is more than 0.15% above the previous regular close
  * 10:15-14:00: a 5-minute close above the 09:30-10:15 high; buy the next bar's open
  * stop 0.25 x the 14-day ATR (regular hours, earlier days only), no target, out at 15:55; one trade a day
  * no trade on the session where the contract rolls: its gap is not real
Only closed 5-minute bars go in. Nothing here sends an order."""
import numpy as np, pandas as pd

OPEN, RNG_END, LAST_BAR, END, TF, GAP, STOP = 570, 615, 835, 955, 5, 0.0015, 0.25
RULES = "Nasdaq opens 0.15%+ above yesterday's close: buy the first 5-minute close above the 9:30-10:15 high, until 14:00. Stop a quarter of the 14-day range, no target, out at 15:55. Long only, one trade a day."


def rolled(prev, day):
    if prev is None or day.month % 3: return False
    fri = pd.Timestamp(day.year, day.month, 15); fri += pd.Timedelta(days=(4 - fri.dayofweek) % 7)
    return prev <= fri < day


def trades(df, fee, slip, since=None):
    """(closed trades, open trade or None, what it is watching). Needs 14 earlier sessions in df for the ATR."""
    m = df.index.hour * 60 + df.index.minute
    d = df[(m >= OPEN) & (m < 960) & (df.index.dayofweek < 5)]; out, live, watch = [], None, None
    first = None if since is None else pd.Timestamp(since).tz_localize(None).normalize()
    pc = atr = prev = None; trs = []
    for day, g in d.groupby(d.index.tz_localize(None).normalize()):
        S = (g.index.hour * 60 + g.index.minute).values; O, H, L, C = (g[c].values.astype(float) for c in ("open", "high", "low", "close")); r = S < RNG_END; n = len(g)
        ok = S[0] == OPEN and pc and atr and O[0] / pc - 1 > GAP and not rolled(prev, day) and (first is None or day >= first)
        if ok and r.sum() == (RNG_END - OPEN) // TF:
            hi, risk = H[r].max(), STOP * atr
            done = S[-1] >= END - TF or df.index[-1] >= g.index[0].normalize() + pd.Timedelta(hours=16)
            sig = np.flatnonzero(~r & (S <= LAST_BAR) & (C > hi))
            if len(sig) and sig[0] + 1 < n:
                i = sig[0] + 1; e = O[i] + slip
                pos = dict(ts=g.index[i], side=1, entry=e, stop=e - risk, target=None, risk=risk, ratio=hi - L[r].min(), mfe=0.0, mae=0.0); px = None
                for j in range(i, n):
                    if S[j] >= END: break
                    pos["mfe"], pos["mae"] = max(pos["mfe"], H[j] - e), max(pos["mae"], e - L[j])
                    if L[j] <= pos["stop"]: px, why = (pos["stop"] if j == i else min(O[j], pos["stop"])) - slip, "stop"
                    elif S[j] == END - TF or j == n - 1 and done: px, why = C[j] - slip, "session end"
                    if px is not None: out.append(dict(pos, exit=px, why=why, pts=px - e - fee, out=g.index[j] + pd.Timedelta(minutes=TF))); break
                if px is None: live = pos
            elif not len(sig) and not done and S[-1] <= LAST_BAR: watch = dict(at=g.index[-1], ratio=hi - L[r].min(), hi=hi, lo=None)
        h, l = H.max(), L.min(); tr = h - l if pc is None else max(h - l, abs(h - pc), abs(l - pc))
        if atr is None:
            trs.append(tr); atr = float(np.mean(trs)) if len(trs) == 14 else None
        else: atr = (atr * 13 + tr) / 14
        pc, prev = C[-1], day
    return out, live, watch
