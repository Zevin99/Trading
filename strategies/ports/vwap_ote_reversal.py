"""VWAP & OTE reversal, built from published conventions because the original's exact rules were not available (see strategies/inbox):
  * 5-minute NQ, regular hours. The move: the last confirmed swing low and swing high of the day (N bars lower/higher on each side)
  * OTE zone: price gives back 62% of the move and does not close beyond 79%
  * VWAP: the bar closes back on the move's side of session VWAP; "touch" also needs the bar to trade through VWAP
  * reversal: that bar closes in the move's direction. Enter at the next bar's open, once per move, at most 3 trades a day
  * stop one tick beyond the start of the move; target the move's extreme or its -0.27 extension; out at 15:55
The move must be at least 0.1% of price, so costs do not swamp it. Shorts are the mirror image."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import harness as h

TRIALS = 24
GRID = [dict(n=n, touch=t, ext=e, last=w) for n in (2, 3, 5) for t in (True, False) for e in (0.0, 0.27) for w in (690, 930)]
BEST = dict(n=5, touch=False, ext=0.27, last=690)      # best of the 24 on the first 60% of days only


def signals(b, n, touch, ext, last):
    """side, stop, target per bar; every value uses only bars up to and including that one."""
    O, H, L, C, V = (b[c].values.astype(float) for c in ("open", "high", "low", "close", "volume")); N = len(b)
    hm = (b.index.hour * 60 + b.index.minute).values; dn = b.index.tz_localize(None).normalize().values
    cut = np.flatnonzero(np.r_[True, dn[1:] != dn[:-1], True]); side, stop, tgt = np.zeros(N), np.full(N, np.nan), np.full(N, np.nan)
    for a, z in zip(cut[:-1], cut[1:]):
        vw = np.cumsum((H[a:z] + L[a:z] + C[a:z]) / 3 * V[a:z]) / np.maximum(np.cumsum(V[a:z]), 1e-9)
        hi = lo = None; used = None
        for i in range(a, z):
            j = i - n                                             # the bar that bar i can confirm as a swing
            if j - n >= a:
                if H[j] == H[j - n:i + 1].max() and H[j] > H[j - 1]: hi = j
                if L[j] == L[j - n:i + 1].min() and L[j] < L[j - 1]: lo = j
            if hi is None or lo is None or hi == lo or hm[i] + 5 > last: continue
            s = 1 if lo < hi else -1; key = (lo, hi)
            if key == used: continue
            start, end = (L[lo], H[hi]) if s == 1 else (H[hi], L[lo]); size = (end - start) * s
            if size < 0.001 * C[i]: continue
            worst = L[i] if s == 1 else H[i]
            if (worst - start) * s <= 0: used = key; continue     # the start of the move broke: this move is over
            if (end - worst) * s < 0.62 * size or (end - C[i]) * s > 0.79 * size: continue
            v = vw[i - a]
            if (C[i] - O[i]) * s <= 0 or (C[i] - v) * s <= 0 or (touch and (worst - v) * s > 0): continue
            side[i], stop[i], tgt[i], used = s, start - 0.25 * s, end + ext * size * s, key
    return side, stop, tgt


def trades(df, **p):
    b = h.bars(df, 5, rth=True)
    return h.run(b, *signals(b, **(p or BEST)), flat="15:55", max_day=3)
