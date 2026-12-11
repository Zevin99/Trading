#!/usr/bin/env python3
"""Miner v3: more trigger families, several entries a day, trailing exits - on real 1-minute MNQ bars.

Same fill pessimism as miner100k (next-minute open +/- 1 tick, stop fills a tick worse and wins same-bar ties, $1.24 round turn).
A config is a vector p (length 18):
  0 fam   1 L   2 TF   3 t0   4 t1   5 dmode(0 long,1 short,2 both)   6 fade   7 kth   8 fid(daily filter)
  9 stop (x ATR)   10 target (R, 0 none)   11 trail (x stop distance, 0 off)   12 hold (min, 0 = to 15:55)
  13 E (max entries/day)   14 cooldown (min after an exit)   15 seed (1 = coin-flip side from sg)   16 W (opening range min)   17 trend (1 = must agree with VWAP side)

Families (signal evaluated at the CLOSE of a TF-minute bar, filled at the next minute's open):
  0 Donchian    close beyond the last L TF-bars' high/low
  1 Pullback    trend side of VWAP, pulled back >= kth ATR from the running extreme in the last L bars, resumes (closes beyond prior bar)
  2 Failed break the first-W-minutes range broke one way, then a bar closes back inside -> the other way
  3 Momentum    bar range >= kth*ATR*sqrt(TF/390) closing in the outer 30% -> follow
  4 Inside bar  inside bar then a bar closes beyond the mother bar
  5 VWAP reclaim  after >= L closes on one side of VWAP, a close on the other side
fade=1 flips the direction of every signal.
kernel run3 writes per-day: R (sum of trade R), pnl $ at 1 MNQ, trade count, and (optionally) a per-minute open P&L path for the account simulator.
"""
import numpy as np
import numba as nb

SLOT_END = 385
SLIP = 0.25
FEE_PTS = 0.62
NB = 392


@nb.njit(cache=True)
def sim_trade(d, f, tdir, sd, tr_, trail, x, O, H, L, ent, best, worst, f0, off, wantp):
    """simulate one trade entered at minute f. returns (exit_bar, exit_price). writes path (open P&L in $, incl. realised offset off) when wantp."""
    stop = ent - tdir * sd
    tgt = ent + tdir * tr_ * sd
    ext = ent
    half = 0.5 * FEE_PTS
    for j in range(f, x):
        cs = stop
        if trail > 0.0:
            ts = ext - tdir * trail * sd
            if tdir > 0:
                if ts > cs: cs = ts
            else:
                if ts < cs: cs = ts
        if tdir > 0:
            b = H[d, j] - ent; w = L[d, j] - ent
        else:
            b = ent - L[d, j]; w = ent - H[d, j]
        hit = False; ex = 0.0
        if tdir > 0:
            if L[d, j] <= cs:
                ex = min(cs, O[d, j]) - SLIP; hit = True
            elif tr_ > 0 and H[d, j] >= tgt:
                ex = tgt; hit = True
        else:
            if H[d, j] >= cs:
                ex = max(cs, O[d, j]) + SLIP; hit = True
            elif tr_ > 0 and L[d, j] <= tgt:
                ex = tgt; hit = True
        if wantp:
            k = j - f0
            if hit:
                fill = (ex - ent) * tdir
                if fill > b: b = fill
                best[d, k] = off + (b - half) * 2.0
                lw = w - half
                if fill - FEE_PTS < lw: lw = fill - FEE_PTS
                worst[d, k] = off + lw * 2.0
            else:
                best[d, k] = off + (b - half) * 2.0; worst[d, k] = off + (w - half) * 2.0
        if hit:
            return j, ex
        if tdir > 0:
            if H[d, j] > ext: ext = H[d, j]
        else:
            if L[d, j] < ext: ext = L[d, j]
    ex = O[d, x] - tdir * SLIP
    if wantp:
        fill = (ex - ent) * tdir
        k = x - f0
        best[d, k] = off + (fill - FEE_PTS) * 2.0; worst[d, k] = off + (fill - FEE_PTS) * 2.0
    return x, ex


@nb.njit(cache=True)
def run3(p, O, H, L, C, VW, atr, d_open, F, sg, outR, outP, outN, nbars, best, worst, wantp):
    S = C.shape[0]
    fam = int(p[0]); LL = int(p[1]); TF = int(p[2]); t0 = int(p[3]); t1 = int(p[4]); dmode = int(p[5]); fade = p[6] > 0.5; kth = p[7]; fid = int(p[8])
    sk = p[9]; tr_ = p[10]; trail = p[11]; hold = int(p[12]); E = int(p[13]); cool = int(p[14]); seed = int(p[15]); W = int(p[16]); trend = p[17] > 0.5
    for d in range(S):
        outR[d] = np.nan; outP[d] = 0.0; outN[d] = 0; nbars[d] = 0
        if not F[fid, d]:
            continue
        a = atr[d]
        sd = sk * a
        if sd < 2.0 or sd < 1.0:
            continue
        hi0 = 0.0; lo0 = 0.0
        if fam == 2:
            hi0 = H[d, 0]; lo0 = L[d, 0]
            for j in range(1, W):
                if H[d, j] > hi0: hi0 = H[d, j]
                if L[d, j] < lo0: lo0 = L[d, j]
        m = TF * ((max(t0, TF, W if fam == 2 else 0) + TF - 1) // TF)
        rh = -1e18; rl = 1e18; done = 0          # running extremes through minute index done-1
        below = 0; above = 0; bup = False; bdn = False
        nent = 0; f0 = -1; off = 0.0; sumR = 0.0; lastx = -1
        while m <= t1 and m - 1 < SLOT_END - 6 and nent < E:
            # running extremes before the current bar
            while done < m - TF:
                if H[d, done] > rh: rh = H[d, done]
                if L[d, done] < rl: rl = L[d, done]
                done += 1
            c = C[d, m - 1]; vw = VW[d, m - 1]
            hiC = H[d, m - TF]; loC = L[d, m - TF]
            for j in range(m - TF + 1, m):
                if H[d, j] > hiC: hiC = H[d, j]
                if L[d, j] < loC: loC = L[d, j]
            sig = 0
            if fam == 0:
                st = m - TF - LL * TF
                if st >= 0:
                    hl = H[d, st]; ll = L[d, st]
                    for j in range(st + 1, m - TF):
                        if H[d, j] > hl: hl = H[d, j]
                        if L[d, j] < ll: ll = L[d, j]
                    if c > hl: sig = 1
                    elif c < ll: sig = -1
            elif fam == 1:
                st = m - TF - LL * TF
                if st >= 0 and m - 2 * TF >= 0:
                    mn = L[d, st]; mx = H[d, st]
                    for j in range(st + 1, m - TF):
                        if L[d, j] < mn: mn = L[d, j]
                        if H[d, j] > mx: mx = H[d, j]
                    ph = H[d, m - 2 * TF]; pl = L[d, m - 2 * TF]
                    for j in range(m - 2 * TF + 1, m - TF):
                        if H[d, j] > ph: ph = H[d, j]
                        if L[d, j] < pl: pl = L[d, j]
                    if c > vw and rh - mn >= kth * a and c > ph: sig = 1
                    elif c < vw and mx - rl >= kth * a and c < pl: sig = -1
            elif fam == 2:
                if c > hi0: bup = True
                if c < lo0: bdn = True
                if bup and c <= hi0 and c >= lo0:
                    sig = -1; bup = False; bdn = False
                elif bdn and c >= lo0 and c <= hi0:
                    sig = 1; bup = False; bdn = False
            elif fam == 3:
                rg = hiC - loC
                if rg >= kth * a * np.sqrt(TF / 390.0) and rg > 0:
                    pos = (c - loC) / rg
                    if pos >= 0.7: sig = 1
                    elif pos <= 0.3: sig = -1
            elif fam == 4:
                if m - 3 * TF >= 0:
                    h1 = H[d, m - 2 * TF]; l1 = L[d, m - 2 * TF]
                    for j in range(m - 2 * TF + 1, m - TF):
                        if H[d, j] > h1: h1 = H[d, j]
                        if L[d, j] < l1: l1 = L[d, j]
                    h0 = H[d, m - 3 * TF]; l0 = L[d, m - 3 * TF]
                    for j in range(m - 3 * TF + 1, m - 2 * TF):
                        if H[d, j] > h0: h0 = H[d, j]
                        if L[d, j] < l0: l0 = L[d, j]
                    if h1 < h0 and l1 > l0:
                        if c > h0: sig = 1
                        elif c < l0: sig = -1
            else:
                if c > vw:
                    if below >= LL: sig = 1
                    above += 1; below = 0
                elif c < vw:
                    if above >= LL: sig = -1
                    below += 1; above = 0
            # include the current bar in the running extremes for next time
            if sig != 0:
                td = -sig if fade else sig
                ok = True
                if dmode == 0 and td < 0: ok = False
                if dmode == 1 and td > 0: ok = False
                if trend and ((td > 0 and c <= vw) or (td < 0 and c >= vw)): ok = False
                if ok:
                    if seed != 0:
                        td = td * sg[d]
                    f = m
                    x = SLOT_END if hold == 0 else min(f + hold, SLOT_END)
                    if x <= f + 1:
                        m += TF
                        continue
                    ent = O[d, f] + td * SLIP
                    if f0 < 0: f0 = f
                    if wantp and f0 >= 0 and lastx >= 0:
                        for j in range(lastx + 1, f):
                            k = j - f0
                            best[d, k] = off; worst[d, k] = off
                    xb, ex = sim_trade(d, f, td, sd, tr_, trail, x, O, H, L, ent, best, worst, f0, off, wantp)
                    r = (ex - ent) * td - FEE_PTS
                    sumR += r / sd; off += r * 2.0; nent += 1; lastx = xb
                    bup = False; bdn = False; below = 0; above = 0
                    m = TF * ((xb + 1 + cool + TF - 1) // TF)
                    if m <= f: m = f + TF
                    continue
            m += TF
        if nent > 0:
            outR[d] = sumR; outP[d] = off; outN[d] = nent
            if wantp:
                nbars[d] = lastx - f0 + 1


@nb.njit(parallel=True, cache=True)
def run_batch3(P, O, H, L, C, VW, atr, d_open, F, SG, R, N):
    S = C.shape[0]
    dummy = np.zeros((1, 1))
    for i in nb.prange(P.shape[0]):
        pn = np.zeros(S); nbr = np.zeros(S, np.int64)
        run3(P[i], O, H, L, C, VW, atr, d_open, F, SG[i], R[i], pn, N[i], nbr, dummy, dummy, False)


# ------------------------------------------------------------------------------------------------ sampler / description
FILT_ALL = None   # filters come from miner100k.prep (same 20 daily filters)
STOPS = np.array([0.15, 0.25, 0.4, 0.6, 1.0])
TARGETS = np.array([0.0, 1.0, 1.5, 2.0, 3.0])
TRAILS = np.array([0.0, 0.0, 1.0, 1.5, 2.5])
HOLDS = np.array([30, 60, 120, 0, 0])
FAMS = ["Donchian", "Pullback", "FailedBreak", "Momentum", "InsideBar", "VWAPreclaim"]


def sample3(n, rng):
    rows = []
    for _ in range(n):
        fam = int(rng.integers(6)); TF = int(rng.choice([1, 5, 5, 15, 30])) if fam != 4 else int(rng.choice([5, 15, 30]))
        L = {0: [3, 6, 12, 24], 1: [3, 6, 12], 5: [2, 3, 5]}.get(fam, [0])
        LL = int(rng.choice(L)); W = int(rng.choice([5, 15, 30, 60])) if fam == 2 else 0
        t0 = int(rng.choice([0, 15, 30, 60, 120])); t1 = int(rng.choice([90, 150, 240, 330, 380]))
        if t1 <= t0 + 3 * TF: t1 = 380
        kth = float(rng.choice([0.1, 0.2, 0.35, 0.5])) if fam in (1, 3) else 0.0
        rows.append([fam, LL, TF, t0, t1, int(rng.integers(3)), int(rng.random() < 0.5), kth, int(rng.integers(20)),
                     float(rng.choice(STOPS)), float(rng.choice(TARGETS)), float(rng.choice(TRAILS)), int(rng.choice(HOLDS)),
                     int(rng.choice([1, 1, 2, 3])), int(rng.choice([0, 15, 30])), 0, W, int(rng.random() < 0.4)])
    return np.array(rows, dtype=np.float64)


def describe3(p):
    from miner100k import FILTERS
    def clock(m): return "%02d:%02d" % divmod(570 + int(m), 60)
    fam = int(p[0]); fl = FILTERS[int(p[8])]; side = ["long only", "short only", "either side"][int(p[5])]
    trig = {0: "close beyond the last %d x %dm bars' high/low" % (p[1], p[2]),
            1: "pullback >= %.2f ATR within %d x %dm bars then resume" % (p[7], p[1], p[2]),
            2: "failed break of the %dm opening range (%dm bars)" % (p[16], p[2]),
            3: "%dm momentum bar >= %.2f ATR-scaled closing in its outer 30%%" % (p[2], p[7]),
            4: "%dm inside-bar break" % p[2],
            5: "VWAP reclaim after %d %dm closes on the other side" % (p[1], p[2])}[fam]
    tg = "no target" if p[10] == 0 else "%.1fR target" % p[10]
    tl = "" if p[11] == 0 else " | trail %.1fx stop" % p[11]
    hd = "exit 15:55" if p[12] == 0 else "exit after %dm" % p[12]
    return "%s%s | %s-%s | %s | filter %s | stop %.2f ATR | %s%s | %s | up to %d entries, cooldown %dm%s" % (
        "FADE " if p[6] > .5 else "", trig, clock(p[3]), clock(p[4]), side, fl, p[9], tg, tl, hd, p[13], p[14], " | with VWAP side" if p[17] > .5 else "")
