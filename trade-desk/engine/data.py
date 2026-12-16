"""Load NQ 1-minute bars (Databento parquet/CSV) -> RTH session matrices, plus optional order-flow delta."""
import os
import numpy as np
import pandas as pd

SLOT_MIN = 5
SLOTS = 78                         # 09:30-16:00 in 5-minute bars
OPEN_MIN = 9 * 60 + 30


def _read(path):
    if path.lower().endswith(".parquet"):
        df = pd.read_parquet(path)
    else:
        df = pd.read_csv(path)
        for c in ("ts_event", "ts", "timestamp", "datetime", "date"):
            if c in df.columns:
                df.index = pd.to_datetime(df.pop(c), utc=True)
                break
    df.columns = [str(c).lower() for c in df.columns]
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("no timestamp: need a datetime index or a ts_event/timestamp column")
    for c in ("open", "high", "low", "close"):
        if c not in df.columns:
            raise ValueError("missing column %r (have %s)" % (c, list(df.columns)))
    if "volume" not in df.columns:
        df["volume"] = 0.0
    idx = df.index.tz_localize("UTC") if df.index.tz is None else df.index
    df.index = idx.tz_convert("America/New_York")
    return df[["open", "high", "low", "close", "volume"]].astype(float)


def load_sessions(path, flow_path=None, progress=lambda s: None, both=False):
    """Returns dict: O,H,L,C (D,78), days (D,) as 'YYYY-MM-DD', trend (D,), flow (D,78) or all-NaN."""
    progress("reading %s" % os.path.basename(path))
    df = _read(path)
    mins = df.index.hour * 60 + df.index.minute
    df = df[(mins >= OPEN_MIN) & (mins < OPEN_MIN + SLOTS * SLOT_MIN)]
    day = df.index.strftime("%Y-%m-%d")
    slot = ((df.index.hour * 60 + df.index.minute - OPEN_MIN) // SLOT_MIN).astype(int)
    g = df.groupby([day, slot])
    b = g.agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"))
    days = np.array(sorted(set(b.index.get_level_values(0))))
    di = {d: i for i, d in enumerate(days)}
    D = len(days)
    O, H, L, C = (np.full((D, SLOTS), np.nan) for _ in range(4))
    r = np.array([di[d] for d in b.index.get_level_values(0)])
    s = b.index.get_level_values(1).values
    O[r, s], H[r, s], L[r, s], C[r, s] = b.open.values, b.high.values, b.low.values, b.close.values
    keep = np.isfinite(C).sum(axis=1) >= SLOTS * 0.8          # drop half sessions / holidays
    O, H, L, C, days = O[keep], H[keep], L[keep], C[keep], days[keep]
    FL = np.full(O.shape, np.nan)
    if flow_path and os.path.exists(flow_path):
        fl = pd.read_csv(flow_path)
        hm = fl.ts_ny.str[11:16]
        sl = ((hm.str[:2].astype(int) * 60 + hm.str[3:].astype(int) - OPEN_MIN) // SLOT_MIN).values
        di2 = {d: i for i, d in enumerate(days)}
        for d, sl_i, v in zip(fl.date.values, sl, fl.delta.values):
            if d in di2 and 0 <= sl_i < SLOTS:
                FL[di2[d], sl_i] = v
        progress("order flow: %d sessions with real delta" % int(np.isfinite(FL).any(axis=1).sum()))
    out = finish(O, H, L, C, FL, days)
    if not both:
        return out
    # the same sessions at 1-minute resolution (390 slots), sharing the daily trend / regime features
    kd = set(days)
    m = df[[x in kd for x in day]]
    dd = m.index.strftime("%Y-%m-%d")
    sl = (m.index.hour * 60 + m.index.minute - OPEN_MIN).astype(int)
    di = {x: i for i, x in enumerate(days)}
    r = np.array([di[x] for x in dd])
    O1, H1, L1, C1 = (np.full((len(days), 390), np.nan) for _ in range(4))
    O1[r, sl], H1[r, sl], L1[r, sl], C1[r, sl] = m.open.values, m.high.values, m.low.values, m.close.values
    d1 = dict(O=O1, H=H1, L=L1, C=C1, FL=np.full(O1.shape, np.nan), days=days, trend=out["trend"], vr=out["vr"])
    progress("1-minute sessions ready (%d)" % len(days))
    return out, d1


def finish(O, H, L, C, FL, days):
    close = np.array([c[np.isfinite(c)][-1] for c in C])
    sma = pd.Series(close).rolling(20).mean().values
    tr = np.zeros(len(days))
    tr[1:] = np.sign(close[:-1] - sma[:-1])          # prior session only
    tr[np.isnan(tr)] = 0
    rng = np.nanmax(H, axis=1) - np.nanmin(L, axis=1)               # prior-session range vs its own 20-day median
    vr = np.zeros(len(days))
    for i in range(21, len(days)):
        vr[i] = 1.0 if rng[i - 1] > np.median(rng[i - 21:i - 1]) else -1.0
    return dict(O=O, H=H, L=L, C=C, FL=FL, days=days, trend=tr, vr=vr)


def split_bounds(n_days, frac=(0.6, 0.2, 0.2)):
    a = int(n_days * frac[0]); b = int(n_days * (frac[0] + frac[1]))
    return a, b


def drift_per_bar(data):
    """Average open-to-close move of one 5-minute bar over the whole history (the market's secular drift)."""
    r = data["C"] - data["O"]
    return float(np.nanmean(r))


def detrend(data, mu=None):
    """Remove the market's average drift from every session so a both-sided strategy cannot earn it by being net long.
    Prices within a session are shifted by mu per bar elapsed; session opens and the daily trend feature are untouched.
    Search and gauntlet run on this; the prop-account simulation reports on the same trades (conservative: it is the
    drift-free P&L, not the lucky bull-market P&L)."""
    mu = drift_per_bar(data) if mu is None else mu
    shift = mu * np.arange(data["O"].shape[1])[None, :]
    d = dict(data)
    for k in ("O", "H", "L", "C"):
        d[k] = data[k] - shift
    d["mu"] = mu
    return d
