"""What the mascot learns from its own calls. Each call keeps the conditions it was made in (known at that moment only).
After every finished call the averages are updated; a condition that keeps losing beyond chance is skipped from then on.
Skipped calls are still followed, so a rule that stops being true is dropped again."""
import math
import numpy as np, pandas as pd

MIN_N, T_SKIP, T_KEEP = 20, -2.0, 2.0
WORDS = {"session": "%s", "side": "%s calls", "with_trend": "calls %s the trend", "pace": "a %s market", "stop_size": "a %s stop"}
FEATS = tuple(WORDS)


def conditions(b15, at, side, risk):
    """b15: 15-minute candles. Uses only those that had closed by `at`."""
    n = b15.index.searchsorted(at - pd.Timedelta(minutes=15), side="right"); w = b15.iloc[max(0, n - 97):n]
    m = at.hour * 60 + at.minute
    f = dict(side="LONG" if side > 0 else "SHORT", session="Asia" if m >= 1080 or m < 180 else "London" if m < 570 else "New York morning" if m < 720 else "New York afternoon" if m < 960 else "after the close")
    if len(w) < 60: return f
    h, l, c = w.high.values, w.low.values, w.close.values; bar = float(np.mean(h - l)) or 1.0
    f["with_trend"] = "with" if side * (c[-1] - c[-80:].mean()) > 0 else "against"
    r4 = np.array([h[i - 4:i].max() - l[i - 4:i].min() for i in range(4, len(w) + 1)])
    f["pace"] = "fast" if r4[-1] > np.median(r4) else "quiet"
    f["stop_size"] = "tight" if risk < bar else "wide" if risk > 3 * bar else "normal"
    return f


def study(rows):
    """[(conditions, result in R)] -> every condition's record, worst first."""
    by = {}
    for f, r in rows:
        for k in FEATS:
            if k in f: by.setdefault((k, f[k]), []).append(r)
    out = []
    for (k, v), x in by.items():
        x = np.asarray(x, float); n = len(x); sd = x.std(ddof=1) if n > 2 else 0.0
        out.append(dict(feature=k, value=v, words=WORDS[k] % v, n=n, avg=float(x.mean()), won=int((x > 0).sum()), t=float(np.clip(x.mean() / (max(sd, 0.05) / math.sqrt(n)), -99, 99)) if n > 2 else 0.0))
    return sorted(out, key=lambda d: d["t"])


def rules(table, min_n=MIN_N, t_skip=T_SKIP, t_keep=T_KEEP):
    return ([d for d in table if d["n"] >= min_n and d["t"] <= t_skip], [d for d in table if d["n"] >= min_n and d["t"] >= t_keep])


def verdict(f, table, **k):
    """The rule that says skip this call, or None. A proven winning condition overrules it."""
    bad, good = rules(table, **k); hit = lambda d: f.get(d["feature"]) == d["value"]
    return None if any(hit(d) for d in good) else next((d for d in bad if hit(d)), None)
