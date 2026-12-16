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

COST = 1.1            # NQ round turn in points (fees + one tick of slippage)
THROUGH = 0.25        # a resting limit fills only if price trades THROUGH it by this much (1 NQ tick), not on a touch


@njit(cache=True)
def simulate(O, H, L, C, FL, TR, p, cost, out_pnl, out_day, out_risk, out_mae, out_side, out_conf, out_x):
    D, S = O.shape
    min_gap, min_risk, rr, pad, ef = p[0], p[1], p[2], p[3], p[4]
    maxwait, s0, s1 = int(p[5]), int(p[6]), int(p[7])
    dirm, trm, maxtd, flm, tstop = int(p[8]), int(p[9]), int(p[10]), int(p[11]), int(p[12])
    max_risk = p[13]
    through = p[14]
    n = 0
    for d in range(D):
        tcount = 0
        free = 0
        for i in range(S - 2):
            if tcount >= maxtd:
                break
            c = i + 2
            if c < free:
                continue
            h0 = H[d, i]; l0 = L[d, i]; h2 = H[d, c]; l2 = L[d, c]
            side = 0
            glo = 0.0; ghi = 0.0
            if l2 - h0 >= min_gap:
                side = 1; glo = h0; ghi = l2
            elif l0 - h2 >= min_gap:
                side = -1; glo = h2; ghi = l0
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
            width = ghi - glo
            if side == 1:
                px = ghi - ef * width; stop = glo - pad
            else:
                px = glo + ef * width; stop = ghi + pad
            if abs(px - stop) < min_risk or abs(px - stop) > max_risk:
                continue
            last = c + maxwait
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
            risk = abs(fillp - stop)
            tgt = fillp + side * rr * risk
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
                    if l <= stop or o <= stop:
                        exitp = o if o < stop else stop; kx = k; how = 0; break
                    if k > j and h >= tgt:
                        exitp = tgt; kx = k; how = 1; break
                else:
                    if h >= stop or o >= stop:
                        exitp = o if o > stop else stop; kx = k; how = 0; break
                    if k > j and l <= tgt:
                        exitp = tgt; kx = k; how = 1; break
                if tstop > 0 and k - j >= tstop:
                    exitp = C[d, k]; kx = k; how = 2; break
            if exitp != exitp:
                kk = S - 1
                while kk > j and C[d, kk] != C[d, kk]:
                    kk -= 1
                exitp = C[d, kk]; kx = kk; how = 3
            gross = side * (exitp - fillp)
            if gross < mae:
                mae = gross
            out_mae[n] = mae - cost
            out_pnl[n] = gross - cost
            out_day[n] = d
            out_side[n] = side
            out_conf[n] = c
            out_x[n, 0] = j; out_x[n, 1] = kx; out_x[n, 2] = how; out_x[n, 3] = fillp; out_x[n, 4] = exitp; out_x[n, 5] = stop
            out_risk[n] = risk
            n += 1
            tcount += 1
            free = kx + 1
    return n


def run(data, p, cost=COST, full=False):
    D = data["O"].shape[0]
    cap = D * 12
    pnl = np.empty(cap); day = np.empty(cap, dtype=np.int64); risk = np.empty(cap); mae = np.empty(cap)
    side = np.empty(cap, dtype=np.int64); conf = np.empty(cap, dtype=np.int64); xx = np.zeros((cap, 6))
    n = simulate(data["O"], data["H"], data["L"], data["C"], data["FL"], data["trend"],
                 np.asarray(list(p)[:14] + [THROUGH if len(p) < 15 else p[14]], dtype=np.float64), cost, pnl, day, risk, mae, side, conf, xx)
    if full == 'detail':
        return pnl[:n].copy(), day[:n].copy(), risk[:n].copy(), mae[:n].copy(), side[:n].copy(), conf[:n].copy(), xx[:n].copy()
    if full:
        return pnl[:n].copy(), day[:n].copy(), risk[:n].copy(), mae[:n].copy(), side[:n].copy(), conf[:n].copy()
    return pnl[:n].copy(), day[:n].copy(), risk[:n].copy(), mae[:n].copy()
