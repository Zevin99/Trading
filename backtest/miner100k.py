#!/usr/bin/env python3
"""100k+ strategy search on MNQ (NQ price) using real 1-minute bars, with an honest validation design.

What a "config" is: ONE entry per session, from one of three trigger families, a daily-state filter,
an ATR (or range) stop, an optional R target and a time exit. Everything is filled on 1-minute bars with
the usual pessimism (entry next minute's open +1 tick, stop fills a tick worse and wins a same-bar tie,
$1.24 round turn).  Results are in R (profit / stop distance), so every trade risks the same amount.

  K0 level break  : close of a TF-minute bar beyond a level (opening range W min / overnight H-L / prior-day H-L),
                    follow it or fade it, long / short / either, inside an entry window
  K1 fixed time   : enter at minute T by a direction rule (always long/short, follow or fade the move since the
                    open / VWAP / the gap / the last L minutes)
  K2 VWAP stretch : TF-bar close more than k ATR from session VWAP, follow or fade

Splits (by session year):  TRAIN 2016-2020 | VALIDATE 2021-2023 | HOLDOUT 2024-2026.
A config is selected using TRAIN+VALIDATE only.  The HOLDOUT columns are computed for every config (cheap)
but are only READ for configs that pass the gate - see selection code in run100k.py.
A random-direction control (same triggers, cadence, filters, stops - coin-flip side per day) is pushed through
the same gate, so the false-positive rate of the gate is measured, not guessed.
"""
import numpy as np
import numba as nb

SLOT_END = 385          # flat by the 15:55 bar
SLIP = 0.25             # one tick each way on market-style fills
FEE_PTS = 0.62          # $1.24 round turn / $2 per point
N_FILT = 20
FILTERS = ["none", "gap_up", "gap_down", "gap_big", "gap_small", "up20", "down20", "up50", "down50", "prior_up", "prior_down",
           "vol_hi", "vol_lo", "on_wide", "on_narrow", "on_up", "on_down", "not_wed", "mon_tue", "thu_fri"]


def prep(D):
    """clean matrices (forward-fill gaps) + the daily filter masks. Thresholds use TRAIN years only."""
    O, H, L, C, V = (np.array(D[k], dtype=np.float64) for k in "OHLCV")
    S = len(C)
    # forward fill: a missing minute = flat bar at the last close
    for i in range(S):
        c = C[i]; bad = np.isnan(c)
        if bad.all():
            continue
        if bad.any():
            idx = np.where(~bad, np.arange(len(c)), 0); np.maximum.accumulate(idx, out=idx)
            c2 = c[idx]
            first = np.argmax(~bad)
            c2[:first] = c[first]
            C[i] = c2
            for M in (O, H, L):
                m = np.isnan(M[i]); M[i][m] = c2[m]
    typ = (H + L + C) / 3.0
    cv = np.cumsum(typ * V, 1); vv = np.cumsum(V, 1)
    VW = np.where(vv > 0, cv / np.maximum(vv, 1e-9), C)
    years = D["years"]; tr = years <= 2020
    gap = (D["d_open"] - D["pc"]) / D["pc"]
    agap = np.abs(gap)
    big, small = np.nanpercentile(agap[tr & ~D["roll"]], 66), np.nanpercentile(agap[tr & ~D["roll"]], 33)
    atr = D["atr"]
    atr_med = np.array([np.nanmedian(atr[max(0, i - 120):i]) if i > 20 else np.nan for i in range(S)])
    on_rng = (D["on_h"] - D["on_l"]) / atr
    on_mid = np.nanmedian(on_rng[tr])
    on_dir = D["on_c"] - D["on_o"]
    prior_up = D["pc"] > D["prev_open"]
    F = np.zeros((N_FILT, S), bool)
    F[0] = True; F[1] = gap > 0.0015; F[2] = gap < -0.0015; F[3] = agap >= big; F[4] = agap < small
    F[5] = D["d_open"] > D["sma20"]; F[6] = D["d_open"] < D["sma20"]; F[7] = D["d_open"] > D["sma50"]; F[8] = D["d_open"] < D["sma50"]
    F[9] = prior_up; F[10] = ~prior_up
    F[11] = atr > atr_med; F[12] = atr < atr_med
    F[13] = on_rng > on_mid; F[14] = on_rng <= on_mid; F[15] = on_dir > 0; F[16] = on_dir < 0
    dow = D["dow"]; F[17] = dow != 2; F[18] = dow <= 1; F[19] = dow >= 3
    valid = (D["nvalid"] >= 385) & ~D["roll"] & ~np.isnan(atr) & ~np.isnan(D["sma50"]) & ~np.isnan(D["pc"]) & (atr > 1.0)
    F &= valid[None, :]
    P = dict(O=O, H=H, L=L, C=C, VW=VW, atr=np.nan_to_num(atr, nan=0.0), d_open=np.nan_to_num(D["d_open"]), pc=np.nan_to_num(D["pc"]),
             on_h=D["on_h"], on_l=D["on_l"], pdh=D["prev_high"], pdl=D["prev_low"], F=F, years=years, valid=valid,
             thr=dict(gap_big=float(big), gap_small=float(small), on_mid=float(on_mid)))
    return P


@nb.njit(cache=True)
def run_cfg(p, O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, sg, out):
    """simulate one config on every session; out[d] = net R (NaN = no trade)"""
    S = C.shape[0]
    kind = int(p[0]); a1 = int(p[1]); W = int(p[2]); TF = int(p[3]); t0 = int(p[4]); t1 = int(p[5])
    dmode = int(p[6]); fade = p[7] > 0.5; kth = p[8]; fid = int(p[9]); skind = int(p[10]); sk = p[11]; tr_ = p[12]; hold = int(p[13]); seed = int(p[14])
    for d in range(S):
        out[d] = np.nan
        if not F[fid, d]:
            continue
        a = atr[d]
        sig = -1; tdir = 0.0
        hi = np.nan; lo = np.nan
        if kind == 0:
            if a1 == 0:
                hi = H[d, 0]; lo = L[d, 0]
                for j in range(1, W):
                    if H[d, j] > hi: hi = H[d, j]
                    if L[d, j] < lo: lo = L[d, j]
            elif a1 == 1:
                hi = on_h[d]; lo = on_l[d]
            else:
                hi = pdh[d]; lo = pdl[d]
            if np.isnan(hi) or np.isnan(lo):
                continue
            m = TF * ((max(t0, W if a1 == 0 else 1) + TF) // TF)          # first bar END (minutes since open) after the range / start
            if m - 1 < (W if a1 == 0 else 0):
                m += TF
            while m <= t1 and m - 1 < SLOT_END - 6:
                c = C[d, m - 1]
                bd = 0.0
                if c > hi: bd = 1.0
                elif c < lo: bd = -1.0
                if bd != 0.0:
                    td = -bd if fade else bd
                    if dmode == 2 or (dmode == 0 and td > 0) or (dmode == 1 and td < 0):
                        sig = m - 1; tdir = td
                        break
                m += TF
        elif kind == 1:
            T = t0
            if T >= SLOT_END - 6:
                continue
            c = C[d, T - 1]
            if a1 == 0: tdir = 1.0
            elif a1 == 1: tdir = -1.0
            else:
                if a1 == 2: ref = d_open[d]
                elif a1 == 3: ref = VW[d, T - 1]
                elif a1 == 4: ref = pc[d]
                else: ref = C[d, max(T - 1 - W, 0)]
                tdir = 1.0 if c > ref else (-1.0 if c < ref else 0.0)
                if fade: tdir = -tdir
            if tdir == 0.0:
                continue
            sig = T - 1
        else:
            m = TF * ((max(t0, 5) + TF - 1) // TF)
            while m <= t1 and m - 1 < SLOT_END - 6:
                dev = (C[d, m - 1] - VW[d, m - 1]) / a
                bd = 0.0
                if dev > kth: bd = 1.0
                elif dev < -kth: bd = -1.0
                if bd != 0.0:
                    td = -bd if fade else bd
                    if dmode == 2 or (dmode == 0 and td > 0) or (dmode == 1 and td < 0):
                        sig = m - 1; tdir = td
                        break
                m += TF
        if sig < 0:
            continue
        if seed != 0:
            tdir = tdir * sg[d]                  # control: coin-flip side per day (real draws, see run100k.py)
        f = sig + 1
        ent = O[d, f] + tdir * SLIP
        if skind == 0:
            sd = sk * a
        else:                                  # range-opposite stop (K0 follow only)
            sd = (ent - lo) if tdir > 0 else (hi - ent)
            if sd > 1.5 * a:
                continue
        if sd < 2.0 or sd < 4 * 0.25:
            continue
        x = SLOT_END if hold == 0 else min(f + hold, SLOT_END)
        if x <= f + 1:
            continue
        stop = ent - tdir * sd
        tgt = ent + tdir * tr_ * sd
        ex = np.nan
        for j in range(f, x):
            if tdir > 0:
                if L[d, j] <= stop:
                    ex = min(stop, O[d, j]) - SLIP; break
                if tr_ > 0 and H[d, j] >= tgt:
                    ex = tgt; break
            else:
                if H[d, j] >= stop:
                    ex = max(stop, O[d, j]) + SLIP; break
                if tr_ > 0 and L[d, j] <= tgt:
                    ex = tgt; break
        if np.isnan(ex):
            ex = O[d, x] - tdir * SLIP
        out[d] = ((ex - ent) * tdir - FEE_PTS) / sd


@nb.njit(parallel=True, cache=True)
def run_batch(P, O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, SG, R):
    for i in nb.prange(P.shape[0]):
        run_cfg(P[i], O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, SG[i], R[i])


T_ENDS = np.array([60, 120, 180, 270])
HOLDS = np.array([30, 60, 120, 0])
STOPS = np.array([0.15, 0.25, 0.4, 0.6, 1.0])
TARGETS = np.array([0.0, 1.0, 1.5, 2.0, 3.0])
K1_TIMES = np.array([5, 15, 30, 45, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330, 360])
K1_RULES = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (2, 1, 0), (3, 0, 0), (3, 1, 0), (4, 0, 0), (4, 1, 0),
            (5, 0, 15), (5, 1, 15), (5, 0, 30), (5, 1, 30), (5, 0, 60), (5, 1, 60)]       # (rule, fade, lookback minutes)


def sample_configs(n0, n1, n2, rng):
    """random draw from the three grids (each draw is one tested config, counted in the multiplicity)"""
    rows = []
    # K0 level breaks
    src_w = [(0, 5), (0, 10), (0, 15), (0, 30), (0, 45), (0, 60), (1, 0), (2, 0)]
    for _ in range(n0):
        a1, W = src_w[rng.integers(len(src_w))]; TF = int(rng.choice([1, 5, 15, 30]))
        fade = int(rng.random() < 0.5)
        skind = 1 if (a1 == 0 and not fade and rng.random() < 0.2) else 0
        t1 = int(rng.choice(T_ENDS))
        if t1 <= W + TF: t1 = int(T_ENDS[-1])
        rows.append([0, a1, W, TF, 0, t1, int(rng.integers(3)), fade, 0.0, int(rng.integers(20)), skind, float(rng.choice(STOPS)),
                     float(rng.choice(TARGETS)), int(rng.choice(HOLDS)), 0])
    for _ in range(n1):
        T = int(rng.choice(K1_TIMES)); r, fd, lb = K1_RULES[rng.integers(len(K1_RULES))]
        rows.append([1, r, lb, 1, T, 0, 2, fd, 0.0, int(rng.integers(20)), 0, float(rng.choice(STOPS)), float(rng.choice(TARGETS)), int(rng.choice(HOLDS)), 0])
    for _ in range(n2):
        TF = int(rng.choice([5, 15, 30])); t0 = int(rng.choice([15, 30, 60])); t1 = int(rng.choice([120, 180, 270]))
        rows.append([2, 0, 0, TF, t0, t1, int(rng.integers(3)), int(rng.random() < 0.5), float(rng.choice([0.2, 0.35, 0.5, 0.75, 1.0])),
                     int(rng.integers(20)), 0, float(rng.choice(STOPS)), float(rng.choice(TARGETS)), int(rng.choice(HOLDS)), 0])
    return np.array(rows, dtype=np.float64)


def describe(p):
    k = int(p[0]); fl = FILTERS[int(p[9])]
    stop = "range-opposite stop" if int(p[10]) == 1 else "stop %.2f ATR" % p[11]
    tgt = "no target" if p[12] == 0 else "%.1fR target" % p[12]
    hold = "exit 15:55" if int(p[13]) == 0 else "exit after %dm" % p[13]
    def clock(m): return "%02d:%02d" % divmod(570 + int(m), 60)
    fade = "FADE" if p[7] > 0.5 else "follow"
    side = ["long", "short", "either side"][int(p[6])]
    if k == 0:
        src = ["%dm opening range" % p[2], "overnight high/low", "prior-day high/low"][int(p[1])]
        return "%s break of the %s on %dm bars until %s, %s, %s | filter %s | %s | %s | %s" % (fade, src, p[3], clock(p[5]), side, "", fl, stop, tgt, hold)
    if k == 1:
        rule = ["always long", "always short", "%s the move since the open" % fade, "%s vs VWAP" % fade, "%s the gap" % fade, "%s the last %dm" % (fade, p[2])][int(p[1])]
        return "enter %s: %s | filter %s | %s | %s | %s" % (clock(p[4]), rule, fl, stop, tgt, hold)
    return "%s a VWAP stretch of %.2f ATR on %dm bars, %s-%s, %s | filter %s | %s | %s | %s" % (fade, p[8], p[3], clock(p[4]), clock(p[5]), side, fl, stop, tgt, hold)
