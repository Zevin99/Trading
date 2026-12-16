"""Fair-value-gap retest simulator. numba-compiled when available, plain Python otherwise (much slower).

No lookahead, by construction:
  * a gap is confirmed at the close of its third bar; entry can happen no earlier than the NEXT bar
  * the entry fills inside its bar, so on that bar only the STOP is honoured (the favourable extreme may have
    printed before the fill)
  * order-flow delta comes from the confirmation bar, which has closed before any entry
  * a gap that confirms while a position is open is skipped (one position at a time)
"""
import numpy as np
try:
    from numba import njit
    HAVE_NUMBA = True
except Exception:                                       # pragma: no cover
    HAVE_NUMBA = False
    def njit(*a, **k):
        return (lambda f: f) if not (len(a) == 1 and callable(a[0])) else a[0]

COST = 1.1            # legacy, unused
FEE = 0.9             # round-turn commission + exchange fees, in NQ points ($1.80 on 1 MNQ)
SLIP = 0.5            # points of slippage on each MARKET leg (stops, time stops, session close, breakout entries)
DEFAULTS = [0, 6, 12, 0.0, 0.0, 0.0]   # setup, orn, look, volm, gapx, be; trail appended
THROUGH = 0.25        # a resting limit fills only if price trades THROUGH it by this much (1 NQ tick), not on a touch


@njit(cache=True, nogil=True)
def simulate(O, H, L, C, FL, TR, VR, p, cost, out_pnl, out_day, out_risk, out_mae, out_side, out_conf, out_x):
    D, S = O.shape
    min_gap, min_risk, rr, pad, ef = p[0], p[1], p[2], p[3], p[4]
    maxwait, s0, s1 = int(p[5]), int(p[6]), int(p[7])
    dirm, trm, maxtd, flm, tstop = int(p[8]), int(p[9]), int(p[10]), int(p[11]), int(p[12])
    max_risk = p[13]
    through, fee, slip = p[14], p[15], p[16]
    setup, orn, look, volm = int(p[17]), int(p[18]), int(p[19]), int(p[20])
    gapx, be, trail = p[21], p[22], p[23]
    stp, stm, obx = int(p[24]), p[25], p[26]
    n = 0
    for d in range(D):
        if volm != 0 and VR[d] != (1.0 if volm == 1 else -1.0):
            continue
        tcount = 0
        free = 0
        orh = -1e18; orl = 1e18
        sdir = np.zeros(S); sline = np.zeros(S)
        if setup == 4:
            fu = 0.0; fl = 0.0; pd_ = 0
            for k in range(stp, S):
                if C[d, k] != C[d, k] or C[d, k - 1] != C[d, k - 1]:
                    sdir[k] = pd_; sline[k] = sline[k - 1]; continue
                a = 0.0
                for q in range(k - stp + 1, k + 1):
                    a += max(H[d, q] - L[d, q], max(abs(H[d, q] - C[d, q - 1]), abs(L[d, q] - C[d, q - 1])))
                a /= stp
                h2 = (H[d, k] + L[d, k]) / 2.0
                bu = h2 + stm * a; bl = h2 - stm * a
                if pd_ == 0:
                    fu = bu; fl = bl; nd = 1 if C[d, k] > h2 else -1
                else:
                    nfu = bu if (bu < fu or C[d, k - 1] > fu) else fu
                    nfl = bl if (bl > fl or C[d, k - 1] < fl) else fl
                    if pd_ == -1 and C[d, k] > fu: nd = 1
                    elif pd_ == 1 and C[d, k] < fl: nd = -1
                    else: nd = pd_
                    fu = nfu; fl = nfl
                sdir[k] = nd; pd_ = nd
                sline[k] = fl if nd == 1 else fu
        if setup == 1:
            for k in range(orn):
                if H[d, k] == H[d, k]:
                    if H[d, k] > orh: orh = H[d, k]
                    if L[d, k] < orl: orl = L[d, k]
        for i in range(S - 2):
            if tcount >= maxtd or n >= out_pnl.shape[0] - 1:
                break
            side = 0
            glo = 0.0; ghi = 0.0
            px = 0.0; stop = 0.0
            if setup == 0:
                c = i + 2
                if c < free:
                    continue
                h0 = H[d, i]; l0 = L[d, i]; h2 = H[d, c]; l2 = L[d, c]
                if l2 - h0 >= min_gap:
                    side = 1; glo = h0; ghi = l2
                elif l0 - h2 >= min_gap:
                    side = -1; glo = h2; ghi = l0
                else:
                    continue
                if gapx > 0:
                    if i < 12:
                        continue
                    sr = 0.0
                    for k in range(i - 12, i):
                        sr += H[d, k] - L[d, k]
                    if (ghi - glo) < gapx * sr / 12.0:
                        continue
            elif setup == 1:
                c = i
                if c < free or c < orn or orh < -1e17:
                    continue
                if C[d, c] > orh and C[d, c - 1] <= orh:
                    side = 1
                elif C[d, c] < orl and C[d, c - 1] >= orl:
                    side = -1
                else:
                    continue
            elif setup == 3:                                  # order block: last opposite candle before a displacement close
                c = i + 1
                if c < free or i < 12:
                    continue
                ar = 0.0
                for k in range(i - 12, i):
                    ar += H[d, k] - L[d, k]
                ar /= 12.0
                if C[d, i] < O[d, i] and C[d, c] > H[d, i] and (C[d, c] - O[d, c]) >= obx * ar:
                    side = 1; glo = L[d, i]; ghi = H[d, i]
                elif C[d, i] > O[d, i] and C[d, c] < L[d, i] and (O[d, c] - C[d, c]) >= obx * ar:
                    side = -1; glo = L[d, i]; ghi = H[d, i]
                else:
                    continue
            elif setup == 4:                                  # supertrend flip
                c = i
                if c < free or c <= stp + 1 or sdir[c] == 0 or sdir[c - 1] == 0 or sdir[c] == sdir[c - 1]:
                    continue
                side = int(sdir[c])
            else:
                c = i
                if c < free or c < look:
                    continue
                ph = -1e18; pl = 1e18
                for k in range(c - look, c):
                    if H[d, k] > ph: ph = H[d, k]
                    if L[d, k] < pl: pl = L[d, k]
                if H[d, c] > ph and C[d, c] < ph:
                    side = -1; ghi = H[d, c]
                elif L[d, c] < pl and C[d, c] > pl:
                    side = 1; glo = L[d, c]
                else:
                    continue
            if dirm == 1 and side == -1:
                continue
            if dirm == 2 and side == 1:
                continue
            if trm != 0:
                t = TR[d]
                if t == 0:
                    continue
                want = t if trm == 1 else -t
                if side != want:
                    continue
            if flm == 1:
                f = FL[d, c]
                if f != f:
                    continue
                if (side == 1 and f <= 0) or (side == -1 and f >= 0):
                    continue
            if c + 1 >= S:
                continue
            mkt = 0.0
            if setup == 0 or setup == 3:
                width = ghi - glo
                if side == 1:
                    px = ghi - ef * width; stop = glo - pad
                else:
                    px = glo + ef * width; stop = ghi + pad
            else:
                mkt = slip
                px = O[d, c + 1]
                if px != px:
                    continue
                if setup == 1:
                    stop = (orl - pad) if side == 1 else (orh + pad)
                elif setup == 4:
                    stop = sline[c] - side * pad
                else:
                    stop = (glo - pad) if side == 1 else (ghi + pad)
            if abs(px - stop) < min_risk or abs(px - stop) > max_risk:
                continue
            if (side == 1 and stop >= px) or (side == -1 and stop <= px):
                continue
            last = c + (maxwait if (setup == 0 or setup == 3) else 1)
            if last > S - 1:
                last = S - 1
            j = -1
            fillp = 0.0
            for k in range(c + 1, last + 1):
                if k < s0:
                    continue
                if k > s1:
                    break
                o = O[d, k]
                if o != o:
                    continue
                if side == 1:
                    if o <= px:
                        fillp = o; j = k; break
                    if L[d, k] <= px - through:
                        fillp = px; j = k; break
                else:
                    if o >= px:
                        fillp = o; j = k; break
                    if H[d, k] >= px + through:
                        fillp = px; j = k; break
            if j < 0:
                continue
            fillp += side * mkt                       # a market entry pays the slippage
            risk = abs(fillp - stop)
            if risk < 1e-9:
                continue
            tgt = fillp + side * rr * risk
            curstop = stop
            fav = 0.0
            exitp = np.nan
            kx = S - 1
            how = 0
            mae = 0.0
            for k in range(j, S):
                o = O[d, k]; h = H[d, k]; l = L[d, k]
                if o != o:
                    continue
                adv = (l - fillp) if side == 1 else (fillp - h)
                if adv < mae:
                    mae = adv
                if side == 1:
                    if l <= curstop or o <= curstop:
                        exitp = o if o < curstop else curstop; kx = k; how = 0; break
                    if k > j and h >= tgt:
                        exitp = tgt; kx = k; how = 1; break
                else:
                    if h >= curstop or o >= curstop:
                        exitp = o if o > curstop else curstop; kx = k; how = 0; break
                    if k > j and l <= tgt:
                        exitp = tgt; kx = k; how = 1; break
                if tstop > 0 and k - j >= tstop:
                    exitp = C[d, k]; kx = k; how = 2; break
                if setup == 4 and sdir[k] == side:               # supertrend: the stop rides the band
                    if (side == 1 and sline[k] > curstop) or (side == -1 and sline[k] < curstop):
                        curstop = sline[k]
                if be > 0 or trail > 0:                 # protect AFTER the bar, so the next bar is the first to feel it
                    f2 = (h - fillp) if side == 1 else (fillp - l)
                    if f2 > fav:
                        fav = f2
                    if be > 0 and fav >= be * risk:
                        nb = fillp
                        if (side == 1 and nb > curstop) or (side == -1 and nb < curstop):
                            curstop = nb
                    if trail > 0 and fav >= trail * risk:
                        nt = fillp + side * (fav - trail * risk)
                        if (side == 1 and nt > curstop) or (side == -1 and nt < curstop):
                            curstop = nt
            if exitp != exitp:
                kk = S - 1
                while kk > j and C[d, kk] != C[d, kk]:
                    kk -= 1
                exitp = C[d, kk]; kx = kk; how = 3
            gross = side * (exitp - fillp)
            leg = 0.0 if how == 1 else slip           # a resting target pays no slippage; stops / time / close do
            cst = fee + leg
            if gross < mae:
                mae = gross
            out_mae[n] = mae - cst
            out_pnl[n] = gross - cst
            out_day[n] = d
            out_side[n] = side
            out_conf[n] = c
            out_x[n, 0] = j; out_x[n, 1] = kx; out_x[n, 2] = how; out_x[n, 3] = fillp; out_x[n, 4] = exitp; out_x[n, 5] = curstop
            out_risk[n] = risk
            n += 1
            tcount += 1
            free = kx + 1
    return n


def full_params(p):
    p = list(p)
    if len(p) < 15: p.append(THROUGH)
    if len(p) < 16: p += [FEE, SLIP]
    if len(p) < 18: p += [0, 6, 12, 0, 0.0, 0.0, 0.0]
    if len(p) < 27: p += [10, 3.0, 1.0]
    return np.asarray(p, dtype=np.float64)


def run(data, p, cost=COST, full=False):
    D = data["O"].shape[0]
    cap = D * 40 + 100
    pnl = np.empty(cap); day = np.empty(cap, dtype=np.int64); risk = np.empty(cap); mae = np.empty(cap)
    side = np.empty(cap, dtype=np.int64); conf = np.empty(cap, dtype=np.int64); xx = np.zeros((cap, 6))
    vr = data["vr"] if "vr" in data else np.zeros(D)
    n = simulate(data["O"], data["H"], data["L"], data["C"], data["FL"], data["trend"], vr, full_params(p), cost,
                 pnl, day, risk, mae, side, conf, xx)
    if full == 'detail':
        return pnl[:n].copy(), day[:n].copy(), risk[:n].copy(), mae[:n].copy(), side[:n].copy(), conf[:n].copy(), xx[:n].copy()
    if full:
        return pnl[:n].copy(), day[:n].copy(), risk[:n].copy(), mae[:n].copy(), side[:n].copy(), conf[:n].copy()
    return pnl[:n].copy(), day[:n].copy(), risk[:n].copy(), mae[:n].copy()
