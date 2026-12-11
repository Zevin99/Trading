#!/usr/bin/env python3
"""1-minute NQ (== MNQ price) -> RTH session matrices + daily/overnight features, cached as .npz.

One row per regular session (09:30-16:00 ET, 390 one-minute bars, NaN where a bar is missing).
Everything a session's features say about 'before the open' is built from data BEFORE 09:30 ET
(prior RTH session, the Globex overnight), so a feature never sees the day it is used on.
Sessions that straddle a contract roll (the continuous series changes instrument) are flagged:
their gap / overnight features are wrong by the roll spread, so the miner drops them.
"""
import os
import numpy as np
import pandas as pd

SLOTS = 390
OPEN_MIN = 9 * 60 + 30


def build(path="data/NQ_1m.parquet", cache="backtest/out/nq1m_sessions.npz", force=False, scale=1.0):
    if os.path.exists(cache) and not force:
        z = np.load(cache, allow_pickle=True)
        return {k: z[k] for k in z.files}
    d = pd.read_parquet(path, columns=["open", "high", "low", "close", "volume", "instrument_id"])
    if scale != 1.0:                                       # e.g. ES x4 as an NQ-sized stand-in (same relative costs)
        for c_ in ("open", "high", "low", "close"):
            d[c_] = d[c_] * scale
    et = d.index.tz_convert("America/New_York")
    mod = (et.hour * 60 + et.minute).to_numpy()
    tday = (et + pd.Timedelta(hours=6)).normalize().tz_localize(None)       # Globex trading date (18:00 ET rolls to next day)
    cal = et.normalize().tz_localize(None)
    o = d["open"].to_numpy(); h = d["high"].to_numpy(); l = d["low"].to_numpy(); c = d["close"].to_numpy()
    v = d["volume"].to_numpy().astype(np.float64); iid = d["instrument_id"].to_numpy()
    rth = (mod >= OPEN_MIN) & (mod < OPEN_MIN + SLOTS) & (et.dayofweek.to_numpy() < 5)
    days = pd.DatetimeIndex(np.sort(pd.unique(cal[rth])))
    S = len(days)
    O = np.full((S, SLOTS), np.nan); H = O.copy(); L = O.copy(); C = O.copy(); V = np.zeros((S, SLOTS)); ID = np.zeros((S, SLOTS), np.int64)
    rows = days.get_indexer(cal[rth])
    cols = mod[rth] - OPEN_MIN
    O[rows, cols] = o[rth]; H[rows, cols] = h[rth]; L[rows, cols] = l[rth]; C[rows, cols] = c[rth]; V[rows, cols] = v[rth]; ID[rows, cols] = iid[rth]
    # overnight (Globex session that ends at this day's 09:30): trading date == day and time before 09:30
    on = (mod < OPEN_MIN) | (mod >= 18 * 60)                                     # evening bars (>=18:00) already carry the NEXT date in tday
    onrow_all = days.get_indexer(tday)
    on &= onrow_all >= 0
    onrow = onrow_all[on]
    ON_H = np.full(S, np.nan); ON_L = ON_H.copy(); ON_O = ON_H.copy(); ON_C = ON_H.copy(); ON_V = np.zeros(S)
    # vectorised group reductions (data is time-ordered, so first/last are the open/close)
    sdf = pd.DataFrame({"r": onrow, "h": h[on], "l": l[on], "o": o[on], "c": c[on], "v": v[on]})
    g = sdf.groupby("r").agg(h=("h", "max"), l=("l", "min"), o=("o", "first"), c=("c", "last"), v=("v", "sum"))
    ON_H[g.index] = g.h; ON_L[g.index] = g.l; ON_O[g.index] = g.o; ON_C[g.index] = g.c; ON_V[g.index] = g.v
    # daily RTH aggregates
    d_open = np.array([C0 if False else O[i][~np.isnan(O[i])][0] if np.any(~np.isnan(O[i])) else np.nan for i in range(S)])
    d_high = np.nanmax(np.where(np.isnan(H), -np.inf, H), 1); d_low = np.nanmin(np.where(np.isnan(L), np.inf, L), 1)
    lastvalid = (~np.isnan(C)).cumsum(1).argmax(1)
    d_close = C[np.arange(S), lastvalid]
    nvalid = (~np.isnan(C)).sum(1)
    pc = np.concatenate([[np.nan], d_close[:-1]])
    tr = np.nanmax(np.vstack([d_high - d_low, np.abs(d_high - pc), np.abs(d_low - pc)]), 0)
    atr = np.full(S, np.nan)
    atr[14] = np.nanmean(tr[1:15])
    for i in range(15, S):
        atr[i] = (atr[i - 1] * 13 + tr[i]) / 14
    sh = lambda x: np.concatenate([[np.nan], x[:-1]])                           # shift one session: only past data
    sma20 = sh(pd.Series(d_close).rolling(20).mean().to_numpy())
    sma50 = sh(pd.Series(d_close).rolling(50).mean().to_numpy())
    # roll flag: instrument at the prior close differs from the instrument at today's open, or changes during the overnight/session
    first_id = np.array([ID[i][ID[i] > 0][0] if np.any(ID[i] > 0) else 0 for i in range(S)])
    last_id = np.array([ID[i][ID[i] > 0][-1] if np.any(ID[i] > 0) else 0 for i in range(S)])
    roll = np.zeros(S, bool)
    roll[1:] = (first_id[1:] != last_id[:-1]) | (first_id[1:] != last_id[1:])
    out = dict(O=O, H=H, L=L, C=C, V=V, days=days.strftime('%Y-%m-%d').to_numpy(), years=days.year.to_numpy(),
               dow=days.dayofweek.to_numpy(), d_open=d_open, d_high=d_high, d_low=d_low, d_close=d_close, pc=pc,
               atr=sh(atr), sma20=sma20, sma50=sma50, prev_high=sh(d_high), prev_low=sh(d_low), prev_open=sh(d_open),
               on_h=ON_H, on_l=ON_L, on_o=ON_O, on_c=ON_C, on_v=ON_V, roll=roll, nvalid=nvalid)
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    np.savez_compressed(cache, **out)
    return out


if __name__ == "__main__":
    D = build(force=True)
    S = len(D["days"])
    print("sessions", S, D["days"][0], "->", D["days"][-1])
    print("full sessions (>=385 bars):", int((D["nvalid"] >= 385).sum()), " short/partial:", int((D["nvalid"] < 385).sum()), " roll-flagged:", int(D["roll"].sum()))
    print("sessions with overnight data:", int((~np.isnan(D["on_h"])).sum()), " ATR nan:", int(np.isnan(D["atr"]).sum()))
    gap = (D["d_open"] - D["pc"]) / D["pc"]
    print("gap %% quantiles (non-roll):", np.round(np.nanpercentile(gap[~D["roll"]] * 100, [1, 5, 50, 95, 99]), 3), " max abs gap on roll days: %.2f%%" % (np.nanmax(np.abs(gap[D["roll"]])) * 100))
    print("per-year sessions:", {int(y): int((D["years"] == y).sum()) for y in np.unique(D["years"])})
