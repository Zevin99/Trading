#!/usr/bin/env python3
"""miner_v3 vs an independent plain-python re-implementation of the same spec, on random configs and sessions, plus path sanity."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner100k as M, miner_v3 as V

def ref_day(p, d, O, H, L, C, VW, atr, F):
    fam, LL, TF, t0, t1, dmode = int(p[0]), int(p[1]), int(p[2]), int(p[3]), int(p[4]), int(p[5]); fade = p[6] > .5; kth = p[7]; fid = int(p[8])
    sk, tr_, trail, hold, E, cool, W, trend = p[9], p[10], p[11], int(p[12]), int(p[13]), int(p[14]), int(p[16]), p[17] > .5
    if not F[fid, d]: return None
    a = atr[d]; sd = sk * a
    if sd < 2.0: return None
    if fam == 2:
        hi0 = H[d, :W].max(); lo0 = L[d, :W].min()
    m = TF * ((max(t0, TF, W if fam == 2 else 0) + TF - 1) // TF)
    below = above = 0; bup = bdn = False; nent = 0; sumR = 0.0; pnl = 0.0
    while m <= t1 and m - 1 < V.SLOT_END - 6 and nent < E:
        c = C[d, m - 1]; vw = VW[d, m - 1]
        rh = H[d, :m - TF].max() if m - TF > 0 else -1e18; rl = L[d, :m - TF].min() if m - TF > 0 else 1e18
        hiC = H[d, m - TF:m].max(); loC = L[d, m - TF:m].min(); sig = 0
        if fam == 0:
            st = m - TF - LL * TF
            if st >= 0:
                hl = H[d, st:m - TF].max(); ll = L[d, st:m - TF].min()
                sig = 1 if c > hl else (-1 if c < ll else 0)
        elif fam == 1:
            st = m - TF - LL * TF
            if st >= 0 and m - 2 * TF >= 0:
                mn = L[d, st:m - TF].min(); mx = H[d, st:m - TF].max(); ph = H[d, m - 2 * TF:m - TF].max(); pl = L[d, m - 2 * TF:m - TF].min()
                if c > vw and rh - mn >= kth * a and c > ph: sig = 1
                elif c < vw and mx - rl >= kth * a and c < pl: sig = -1
        elif fam == 2:
            if c > hi0: bup = True
            if c < lo0: bdn = True
            if bup and lo0 <= c <= hi0: sig = -1; bup = bdn = False
            elif bdn and lo0 <= c <= hi0: sig = 1; bup = bdn = False
        elif fam == 3:
            rg = hiC - loC
            if rg >= kth * a * np.sqrt(TF / 390.0) and rg > 0:
                pos = (c - loC) / rg; sig = 1 if pos >= .7 else (-1 if pos <= .3 else 0)
        elif fam == 4:
            if m - 3 * TF >= 0:
                h1 = H[d, m - 2 * TF:m - TF].max(); l1 = L[d, m - 2 * TF:m - TF].min(); h0 = H[d, m - 3 * TF:m - 2 * TF].max(); l0 = L[d, m - 3 * TF:m - 2 * TF].min()
                if h1 < h0 and l1 > l0: sig = 1 if c > h0 else (-1 if c < l0 else 0)
        else:
            if c > vw:
                if below >= LL: sig = 1
                above += 1; below = 0
            elif c < vw:
                if above >= LL: sig = -1
                below += 1; above = 0
        took = False
        if sig != 0:
            td = -sig if fade else sig
            ok = not ((dmode == 0 and td < 0) or (dmode == 1 and td > 0) or (trend and ((td > 0 and c <= vw) or (td < 0 and c >= vw))))
            if ok:
                f = m; x = V.SLOT_END if hold == 0 else min(f + hold, V.SLOT_END)
                if x <= f + 1: m += TF; continue
                ent = O[d, f] + td * V.SLIP; stop = ent - td * sd; tgt = ent + td * tr_ * sd; ext = ent; ex = None; xb = x
                for j in range(f, x):
                    cs = stop
                    if trail > 0:
                        ts = ext - td * trail * sd; cs = max(cs, ts) if td > 0 else min(cs, ts)
                    if td > 0:
                        if L[d, j] <= cs: ex = min(cs, O[d, j]) - V.SLIP; xb = j; break
                        if tr_ > 0 and H[d, j] >= tgt: ex = tgt; xb = j; break
                        ext = max(ext, H[d, j])
                    else:
                        if H[d, j] >= cs: ex = max(cs, O[d, j]) + V.SLIP; xb = j; break
                        if tr_ > 0 and L[d, j] <= tgt: ex = tgt; xb = j; break
                        ext = min(ext, L[d, j])
                if ex is None: ex = O[d, x] - td * V.SLIP; xb = x
                r = (ex - ent) * td - V.FEE_PTS; sumR += r / sd; pnl += r * 2; nent += 1
                bup = bdn = False; below = above = 0
                m = TF * ((xb + 1 + cool + TF - 1) // TF)
                if m <= f: m = f + TF
                took = True
        if not took: m += TF
    return (sumR, pnl, nent) if nent else None

def main():
    D, P, arr = X.build(); S = len(P["years"]); O, H, L, C, VW, atr, d_open = (P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open")); F = P["F"]
    rng = np.random.default_rng(3); cfgs = V.sample3(400, rng); sess = rng.choice(np.where(P["valid"])[0], 60, replace=False)
    bad = 0; checked = 0; trades = 0
    # whole-array run for all configs (wantp False) and path run for sanity
    Rm = np.full((len(cfgs), S), np.nan); Nm = np.zeros((len(cfgs), S), np.int64)
    V.run_batch3(cfgs, O, H, L, C, VW, atr, d_open, F, np.ones((len(cfgs), S)), Rm, Nm)
    for i, p in enumerate(cfgs):
        R_ = np.full(S, np.nan); Pn = np.zeros(S); N_ = np.zeros(S, np.int64); nb_ = np.zeros(S, np.int64); b = np.zeros((S, V.NB)); w = np.zeros((S, V.NB))
        V.run3(p, O, H, L, C, VW, atr, d_open, F, np.ones(S), R_, Pn, N_, nb_, b, w, True)
        assert np.allclose(R_, Rm[i], equal_nan=True) and (N_ == Nm[i]).all(), "batch vs single differ"
        for d in sess:
            ref = ref_day(p, d, O, H, L, C, VW, atr, F); checked += 1
            if ref is None:
                if N_[d] != 0: bad += 1; print("ref none, kernel has trade", i, d)
                continue
            trades += ref[2]
            if N_[d] != ref[2] or abs(R_[d] - ref[0]) > 1e-9 or abs(Pn[d] - ref[1]) > 1e-9:
                bad += 1; print("MISMATCH cfg", i, "day", d, ref, (R_[d], Pn[d], N_[d])); continue
            k = nb_[d]; assert k > 0
            assert b[d, :k].max() >= Pn[d] - 1e-9 and w[d, :k].min() <= Pn[d] + 1e-9 and (w[d, :k] <= b[d, :k] + 1e-9).all(), ("path", i, d)
    print("checked %d config-days (%d trades) | mismatches %d" % (checked, trades, bad)); print("ALL MATCH" if bad == 0 else "FAILED")

if __name__ == "__main__":
    main()
