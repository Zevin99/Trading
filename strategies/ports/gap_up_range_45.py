"""Candidate A from the 120,000-version search (backtest/prop_mffu25.py), long only:
  * the 09:30 open is more than 0.15% above the previous 15:59 close
  * from 10:15 to 14:00 ET, a 5-minute close above the 09:30-10:15 high: buy the next minute's open
  * stop 0.25 x the 14-day ATR (regular hours, earlier days only), no target, out at 15:55; one trade a day
The session where the contract rolls is skipped: its gap is not real."""
import numpy as np, pandas as pd
TRIALS, FEE, SLIP, W, END = 120000, 0.9, 0.5, 45, 385


def _roll(prev, day):
    """True on the first session after a quarterly third Friday, when the continuous contract switches."""
    if prev is None or day.month % 3: return False
    fri = pd.Timestamp(day.year, day.month, 15); fri += pd.Timedelta(days=(4 - fri.dayofweek) % 7)
    return prev <= fri < day


def trades(df):
    m = df.index.hour * 60 + df.index.minute - 570; d = df[(m >= 0) & (m < 390) & (df.index.dayofweek < 5)]
    k = (d.index.hour * 60 + d.index.minute - 570).values; V = d[["open", "high", "low", "close"]].values.astype(float); T = d.index
    dn = d.index.tz_localize(None).normalize().values; cut = np.flatnonzero(np.r_[True, dn[1:] != dn[:-1], True])
    out, pc, atr, trs, prev = [], None, None, [], None
    for a, b in zip(cut[:-1], cut[1:]):
        x, s, day = V[a:b], k[a:b], pd.Timestamp(dn[a]); hi, lo = x[:, 1].max(), x[:, 2].min()
        full = s[0] == 0 and (s < W).sum() >= W - 2
        if full and pc and atr and x[0, 0] / pc - 1 > 0.0015 and not _roll(prev, day):
            top = x[s < W, 1].max()
            sig = np.flatnonzero((s >= W + 4) & (s < 270) & (s % 5 == 4) & (x[:, 3] > top))
            if len(sig) and sig[0] + 1 < len(x) and s[sig[0] + 1] < END - 5:
                i = sig[0] + 1; e = x[i, 0] + SLIP; r = 0.25 * atr; st = e - r; px = None
                for j in range(i, len(x)):
                    if x[j, 2] <= st: px = (st if j == i else min(x[j, 0], st)) - SLIP; break
                    if s[j] >= END - 1 or j == len(x) - 1: px = x[j, 3] - SLIP; break
                out.append(dict(t_in=T[a + i], t_out=T[a + j], side=1, pts=px - e - FEE, risk=r))
        tr = hi - lo if pc is None else max(hi - lo, abs(hi - pc), abs(lo - pc))
        if atr is None:
            trs.append(tr)
            if len(trs) == 14: atr = float(np.mean(trs))
        else: atr = (atr * 13 + tr) / 14
        pc, prev = x[-1, 3], day
    return out
