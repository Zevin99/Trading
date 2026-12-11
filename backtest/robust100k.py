#!/usr/bin/env python3
"""Robustness checks for candidate A (gap-up opening-range breakout, long, hold to the close): gap threshold, extra costs,
volatility regime vs a per-trade risk cap, entry-time distribution, and the plain time-of-day drift of the index."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import candidate100k as C
import miner100k as M
P, D, yrs, S = C.P, C.D, C.yrs, C.S
A = C.CANDS[[k for k in C.CANDS if k.startswith("A")][0]]
atr = P["atr"]; gap = (D["d_open"] - D["pc"]) / D["pc"]

print("=== gap threshold sensitivity (candidate A, everything else fixed; no cap) ===")
base = P["F"][1].copy(); valid = P["valid"]
for thr in (0.0, 0.001, 0.0015, 0.0025, 0.0035, 0.005, 0.0075):
    F2 = np.vstack([P["F"][:1], (gap > thr)[None, :] & valid[None, :], P["F"][2:]])
    P2 = dict(P); P2["F"] = F2
    arr = [P2[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
    R = np.full((1, S), np.nan); M.run_batch(np.array([A], float), *arr, np.ones((1, S)), R); usd, _ = C.dollars(A, R[0])
    out = []
    for lab, m in (("train", yrs <= 2020), ("validate", (yrs >= 2021) & (yrs <= 2023)), ("holdout", yrs >= 2024)):
        s = C.stats(np.where(m, usd, np.nan)); out.append("%s n=%d avg $%.1f PF %.2f" % (lab, s["n"], s["avg"], s["pf"]))
    print("  gap > %.2f%%:  " % (100 * thr) + " | ".join(out))

R = C.run(A); usd, risk = C.dollars(A, R)
print("\n=== extra cost stress (candidate A): subtract extra $ per trade, no cap ===")
for extra in (0, 2, 4, 8):
    x = usd - extra; print("  +$%d/trade:  " % extra + " | ".join("%s avg $%.1f PF %.2f" % (lab, C.stats(np.where(m, x, np.nan))["avg"], C.stats(np.where(m, x, np.nan))["pf"]) for lab, m in (("train", yrs <= 2020), ("validate", (yrs >= 2021) & (yrs <= 2023)), ("holdout", yrs >= 2024))))

print("\n=== volatility regime vs per-trade risk (0.25 ATR stop, 1 MNQ) ===")
tr = ~np.isnan(R)
for y in np.unique(yrs):
    m = tr & (yrs == y); a = atr[yrs == y]
    print("  %d  median ATR %4.0f pts  median 1-contract stop risk $%4.0f  trades %2d  share within $250: %3.0f%%  within $400: %3.0f%%" % (y, np.nanmedian(a), np.nanmedian(risk[m]), m.sum(), 100 * (risk[m] <= 250).mean(), 100 * (risk[m] <= 400).mean()))
last = np.where(P["valid"])[0][-60:]
print("  last 60 sessions: median ATR %.0f pts -> median stop risk $%.0f; sessions within $250: %.0f%%, within $400: %.0f%%" % (np.median(atr[last]), np.median(atr[last] * 0.25 * 2), 100 * (atr[last] * 0.5 <= 250).mean(), 100 * (atr[last] * 0.5 <= 400).mean()))

print("\n=== when A enters (minutes after 09:30) ===")
ent = []
for d in np.where(tr)[0]:
    O, H, L, Cc = P["O"][d], P["H"][d], P["L"][d], P["C"][d]
    hi = H[:45].max(); m = 50
    while m <= 270 and not (Cc[m - 1] > hi): m += 5
    ent.append(m)
ent = np.array(ent); print("  entry clock-time quantiles:", {q: "%02d:%02d" % divmod(570 + int(np.percentile(ent, q)), 60) for q in (10, 25, 50, 75, 90)}, "| entered by 10:30: %.0f%%" % (100 * (ent <= 60).mean()))

print("\n=== plain time-of-day drift in ATR units (mean move per 30-min block; all days vs gap-up days; t-stat) ===")
O_, C_ = P["O"], P["C"]; v = P["valid"]; up = P["F"][1]
for s in range(0, 390, 30):
    r = (C_[:, s + 29] - O_[:, s]) / np.where(atr > 0, atr, np.nan)
    f = lambda m: (np.nanmean(r[m]), np.nanmean(r[m]) / (np.nanstd(r[m]) / np.sqrt(np.sum(m & ~np.isnan(r)))))
    a, ta = f(v); b, tb = f(up & v)
    print("  %02d:%02d-%02d:%02d  all days %+.3f ATR (t %+.1f) | gap-up days %+.3f (t %+.1f)" % (*divmod(570 + s, 60), *divmod(600 + s, 60), a, ta, b, tb))
