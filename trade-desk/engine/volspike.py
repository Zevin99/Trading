"""Volume spike breakout, exactly as tested in research/volume_spike_breakout.py (5-minute NQ, rules locked):
  * a 5-minute bar from 10:30 ET with volume >= 3x the median of the same time of day over the previous 20 sessions
  * it closes beyond the high / low of the previous 30 bars of the day (all bars since the open while there are fewer)
  * follow it: enter at the next bar's open, stop one tick beyond the spike bar, target 3R, out at 15:55
  * one position at a time, at most 3 a day
Only closed bars go in. Nothing here sends an order."""
import numpy as np, pandas as pd

MULT, LB, RR, W0, W1, DAY_MAX, OPEN, END, TF = 3.0, 30, 3.0, 630, 950, 3, 570, 955, 5
RULES = "5-minute NQ, 10:30-15:50 ET: volume 3x normal for that time of day, close beyond the last 30 bars. Follow it, stop beyond the spike bar, target 3R, flat by 15:55."


def prepare(df):
    """df: closed 5-minute OHLCV bars, New York time. Adds the slot, day and normal volume (earlier sessions only)."""
    m = df.index.hour * 60 + df.index.minute
    d = df[(m >= OPEN) & (m < END)].copy()
    d["slot"] = d.index.hour * 60 + d.index.minute
    d["day"] = d.index.normalize()
    piv = d.pivot_table(index="day", columns="slot", values="volume", aggfunc="first")
    med = piv.shift(1).rolling(20, min_periods=10).median().stack()
    d["normal"] = med.reindex(pd.MultiIndex.from_arrays([d.day, d.slot])).values
    return d


def trades(df, fee, slip, since=None):
    """(closed trades, open trade or None, what it is watching). A day that is still running is not closed out early."""
    d = prepare(df); out, live, watch = [], None, None
    for day, g in d.groupby("day"):
        if since is not None and day < pd.Timestamp(since).normalize(): continue
        O, H, L, C, V, N, S = (g[c].values.astype(float) for c in ("open", "high", "low", "close", "volume", "normal", "slot"))
        # finished only when the 15:50 bar is in, or later bars show the session is over (half days): the feed is delayed
        done = S[-1] >= END - TF or df.index[-1] >= day + pd.Timedelta(hours=16)
        n, pos, count, i = len(g), None, 0, 0
        for i in range(n):
            last = i == n - 1 and done
            if pos:
                s = pos["side"]; px = None
                pos["mfe"] = max(pos["mfe"], s * ((H[i] if s == 1 else L[i]) - pos["entry"])); pos["mae"] = max(pos["mae"], -s * ((L[i] if s == 1 else H[i]) - pos["entry"]))
                if (s == 1 and L[i] <= pos["stop"]) or (s == -1 and H[i] >= pos["stop"]):
                    px = (min(O[i], pos["stop"]) if s == 1 else max(O[i], pos["stop"])) - slip * s; why = "stop"
                elif (s == 1 and H[i] >= pos["target"]) or (s == -1 and L[i] <= pos["target"]): px, why = pos["target"], "target"
                elif last: px, why = C[i] - slip * s, "session end"
                if px is not None:
                    out.append(dict(pos, exit=px, why=why, pts=(px - pos["entry"]) * s - fee, out=g.index[i] + pd.Timedelta(minutes=TF))); pos = None
                continue
            lb = min(LB, i)
            if i == n - 1 or count >= DAY_MAX or lb < 3 or not W0 <= S[i] < W1 or not N[i] > 0:
                if i == n - 1 and not done and N[i] > 0:
                    watch = dict(at=g.index[i], ratio=V[i] / N[i], hi=H[max(0, i - LB):i].max() if i else np.nan, lo=L[max(0, i - LB):i].min() if i else np.nan)
                continue
            if V[i] < MULT * N[i]: continue
            s = 1 if C[i] > H[i - lb:i].max() else -1 if C[i] < L[i - lb:i].min() else 0
            if not s: continue
            e = O[i + 1] + slip * s; st = L[i] - 0.25 if s == 1 else H[i] + 0.25; risk = (e - st) * s
            if risk <= 0.5: continue
            count += 1
            pos = dict(ts=g.index[i + 1], side=s, entry=e, stop=st, target=e + s * RR * risk, risk=risk, ratio=V[i] / N[i], mfe=0.0, mae=0.0)
        if pos: live = pos
    return out, live, watch
