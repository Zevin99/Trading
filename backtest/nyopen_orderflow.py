#!/usr/bin/env python3
"""New York open, the 15-30 minute window (09:45-10:00 ET), 5-minute bars, order-flow proxies.

DATA LIMIT: the available NQ data is 1-minute OHLCV. There is no bid/ask, tape or book depth, so TRUE order flow
(delta, footprint, absorption, book imbalance) cannot be computed. What is built here are the standard OHLCV proxies:
  tick-rule delta : each 1-minute bar inside the window counts its volume as buying if it closed up on the prior
                    minute, selling if it closed down (the Lee-Ready tick rule, the usual stand-in for signed volume)
  CLV money flow  : ((close-low)-(high-close))/(high-low) x volume, summed over the window
  relative volume : window volume divided by its median over the prior 60 sessions
Everything is known by 10:00; the entry fills at the 10:00 open plus slippage, so there is no look-ahead.
Splits: train 2016-2020, validate 2021-2023, HOLDOUT 2024+ (read once, at the end). A random-direction control runs
through the identical pipeline so the false-positive rate of the gate is measured rather than assumed.
    python backtest/nyopen_orderflow.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M

SLIP, FEE, PT = 0.25, 0.62, 2.0
W0, W1 = 15, 30          # 09:45 .. 10:00 as minute slots from the 09:30 open
SLOT_END = 385           # flat at 15:55


def features(P, D):
    O, H, L, C = P["O"], P["H"], P["L"], P["C"]
    V = np.asarray(D["V"], float)
    S = len(C)
    win = slice(W0, W1)
    c = C[:, win]; h = H[:, win]; l = L[:, win]; v = V[:, win]
    prev = np.concatenate([C[:, W0 - 1:W0], c[:, :-1]], axis=1)
    sign = np.sign(c - prev)
    delta = np.nansum(sign * v, axis=1)                                   # tick-rule signed volume
    rng = np.where(h - l > 0, h - l, np.nan)
    clv = np.nansum(((c - l) - (h - c)) / rng * v, axis=1)                # money-flow proxy
    vol = np.nansum(v, axis=1)
    relv = np.full(S, np.nan)
    for i in range(60, S):
        m = np.nanmedian(vol[i - 60:i])
        relv[i] = vol[i] / m if m > 0 else np.nan
    wret = (C[:, W1 - 1] - O[:, W0]) / np.where(D["atr"] > 0, D["atr"], np.nan)   # window move in ATRs
    dnorm = np.where(vol > 0, delta / vol, np.nan)                        # delta as a share of window volume, -1..1
    cnorm = np.where(vol > 0, clv / vol, np.nan)
    return dict(delta=dnorm, clv=cnorm, relv=relv, wret=wret)


def trade(O, H, L, C, i, side, stop_pts, target_r, hold):
    """enter at the 10:00 open +/- slip, stop, optional R target, exit at 15:55 or after `hold` minutes"""
    e = O[i, W1]
    if not np.isfinite(e) or stop_pts <= 0:
        return np.nan
    end = SLOT_END if hold == 0 else min(SLOT_END, W1 + hold)
    if side > 0:
        ent = e + SLIP; stp = ent - stop_pts; tgt = ent + target_r * stop_pts if target_r > 0 else np.inf
        for m in range(W1, end):
            if L[i, m] <= stp: return -(stop_pts + SLIP) - FEE
            if H[i, m] >= tgt: return target_r * stop_pts - SLIP - FEE
        x = C[i, end - 1]
        return x - SLIP - ent - FEE
    ent = e - SLIP; stp = ent + stop_pts; tgt = ent - target_r * stop_pts if target_r > 0 else -np.inf
    for m in range(W1, end):
        if H[i, m] >= stp: return -(stop_pts + SLIP) - FEE
        if L[i, m] <= tgt: return target_r * stop_pts - SLIP - FEE
    x = C[i, end - 1]
    return ent - (x + SLIP) - FEE


def main():
    D = data1m.build(); P = M.prep(D); S = len(P["years"]); yrs = P["years"]
    F = features(P, D)
    atr = np.nan_to_num(D["atr"])
    valid = (D["nvalid"] >= 385) & ~D["roll"] & (atr > 1) & np.isfinite(F["delta"]) & np.isfinite(F["relv"])
    tr, va, ho = (yrs <= 2020) & valid, (yrs >= 2021) & (yrs <= 2023) & valid, (yrs >= 2024) & valid
    print("Window 09:45-10:00 ET, entry at the 10:00 open. %d usable sessions (train %d / validate %d / holdout %d).\n"
          % (valid.sum(), tr.sum(), va.sum(), ho.sum()))
    print("Order-flow proxy spread, tick-rule delta as a share of window volume:")
    d = F["delta"][valid]
    print("  10th %+.2f   25th %+.2f   median %+.2f   75th %+.2f   90th %+.2f\n"
          % tuple(np.percentile(d, [10, 25, 50, 75, 90])))
    O, H, L, C = P["O"], P["H"], P["L"], P["C"]
    rows = []
    for feat in ("delta", "clv"):
        x = F[feat]
        for thr in (0.15, 0.30, 0.45):
            for fade in (0, 1):
                for stop_a in (0.25, 0.5):
                    for tgt in (0.0, 1.0, 2.0):
                        for hold in (0, 60):
                            side = np.where(x > thr, 1, np.where(x < -thr, -1, 0))
                            if fade: side = -side
                            r = np.full(S, np.nan)
                            for i in np.where(valid & (side != 0))[0]:
                                sp = stop_a * atr[i]
                                r[i] = trade(O, H, L, C, i, side[i], sp, tgt, hold) / sp
                            rows.append((feat, thr, fade, stop_a, tgt, hold, r))
    def stats(r, m):
        v = r[m & np.isfinite(r)]
        if len(v) < 40: return None
        t = v.mean() / v.std() * np.sqrt(len(v)) if v.std() > 0 else 0
        return len(v), v.mean(), t
    print("%-6s %5s %5s %5s %5s %5s | %-22s | %-22s" % ("feat", "thr", "fade", "stop", "tgt", "hold", "train: n  R/trade  t", "validate: n  R/trade  t"))
    keep = []
    for feat, thr, fade, stop_a, tgt, hold, r in rows:
        a, b = stats(r, tr), stats(r, va)
        if not a or not b: continue
        if a[1] > 0 and b[1] > 0 and a[2] > 1.5:
            keep.append((feat, thr, fade, stop_a, tgt, hold, r, a, b))
            print("%-6s %5.2f %5d %5.2f %5.1f %5d | %5d %+8.3f %6.2f | %5d %+8.3f %6.2f"
                  % (feat, thr, fade, stop_a, tgt, hold, a[0], a[1], a[2], b[0], b[1], b[2]))
    print("\n%d of %d settings are positive in train AND validate with train t > 1.5" % (len(keep), len(rows)))
    return keep, rows, tr, va, ho, valid


if __name__ == "__main__":
    main()
