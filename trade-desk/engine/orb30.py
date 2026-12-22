"""NQ 30-minute opening-range breakout, rules frozen 2026-12-22 (same rules as the TradingView strategy "NQ ORB30 forward test v1"):
  * range = high / low of 09:30-10:00 ET
  * stop order one tick beyond each edge, the first one filled cancels the other, none after 12:30 ET
  * stop at the opposite edge, no target, out at 15:55; one trade a day
Costs: 1.5 pts of slippage on every fill on top of the one-tick offset (measured on 1-second data: about 7 ticks on entry).
Works on closed 5-minute bars. If the entry bar also touches the stop, it counts as stopped out. Nothing here sends an order."""
import numpy as np, pandas as pd

OPEN, RNG_END, LAST_ENTRY, END, TF, TICK, SLIP = 570, 600, 750, 955, 5, 0.25, 1.5
W0, W1 = RNG_END, LAST_ENTRY
HALF_DAYS = ("2026-12-24", "2027-11-26")          # early closes: no trade
RULES = "Nasdaq 30-minute opening range (9:30-10:00 ET): follow the first break of its high or low until 12:30. Stop at the other side, no target, out at 15:55. One trade a day."


def trades(df, fee, slip, since=None):
    """(closed trades, open trade or None, what it is watching). slip is ignored: this test has its own, measured, slippage."""
    m = df.index.hour * 60 + df.index.minute
    d = df[(m >= OPEN) & (m < END)]; out, live, watch = [], None, None
    for day, g in d.groupby(d.index.normalize()):
        if since is not None and day < pd.Timestamp(since).normalize() or day.strftime("%Y-%m-%d") in HALF_DAYS: continue
        S = (g.index.hour * 60 + g.index.minute).values; r = S < RNG_END
        if r.sum() != (RNG_END - OPEN) // TF: continue                       # range not finished, or bars missing
        O, H, L, C = (g[c].values.astype(float) for c in ("open", "high", "low", "close"))
        hi, lo, n, pos = H[r].max(), L[r].min(), len(g), None
        if hi <= lo: continue
        done = S[-1] >= END - TF or df.index[-1] >= day + pd.Timedelta(hours=16)
        for i in range(int(r.sum()), n):
            fresh = False
            if pos is None:
                if S[i] >= LAST_ENTRY: break
                up, dn = H[i] > hi, L[i] < lo
                if not (up or dn): continue
                s = (1 if hi - O[i] <= O[i] - lo else -1) if up and dn else 1 if up else -1
                e = (max(O[i], hi + TICK) if s == 1 else min(O[i], lo - TICK)) + SLIP * s; st = lo if s == 1 else hi
                pos = dict(ts=g.index[i], side=s, entry=e, stop=st, target=None, risk=(e - st) * s, ratio=hi - lo, mfe=0.0, mae=0.0); fresh = True
            s, px = pos["side"], None
            pos["mfe"] = max(pos["mfe"], s * ((H[i] if s == 1 else L[i]) - pos["entry"])); pos["mae"] = max(pos["mae"], -s * ((L[i] if s == 1 else H[i]) - pos["entry"]))
            if (L[i] <= pos["stop"]) if s == 1 else (H[i] >= pos["stop"]):
                px = (pos["stop"] if fresh else min(O[i], pos["stop"]) if s == 1 else max(O[i], pos["stop"])) - SLIP * s; why = "stop"
            elif i == n - 1 and done: px, why = C[i] - SLIP * s, "session end"
            if px is not None:
                out.append(dict(pos, exit=px, why=why, pts=(px - pos["entry"]) * s - fee, out=g.index[i] + pd.Timedelta(minutes=TF))); pos = None; break
        else:
            if pos: live = pos
            elif not done and S[-1] < LAST_ENTRY - TF: watch = dict(at=g.index[-1], ratio=hi - lo, hi=hi, lo=lo)
    return out, live, watch
