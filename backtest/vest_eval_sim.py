#!/usr/bin/env python3
"""Vest Capital 1-STEP EVALUATION account ($25K), simulated with Candidate A. TERMS UNVERIFIED (review/affiliate pages).

Reported: target 10% = $2,500 (builder offers 5/10/15/20%), STATIC drawdown 6% = $1,500 (builder 7/8%), no minimum days, no time
limit, no consistency rule, split 80% (builder 70/90/95%), price $210-$430 depending on source. The 2-Step was reportedly removed
from the builder on 2026-11-23. After passing you trade a SIMULATED funded account; its claim rules are not in the snippets, so
the funded stage is assumed to mirror the Instant account: floor static at -D from $0, claim all profit at threshold W.
Not modelled: hourly funding on the perpetual, the optional daily loss limit. Extra perp taker fee IS included.
Policy: size k micro-equivalents with k x 1.3 x $50 <= frac x (balance + D). Breach (intraday floor touch) = account lost,
re-buy a new evaluation at the fee.
    python backtest/vest_eval_sim.py
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X

H = 252
R1 = 50.0


def life(d0, has, pnl, nb, worst, extra, D, T, W, split, frac, fee, kmax=60.0, horizon=H):
    S = len(has); end = min(d0 + horizon, S)
    phase = 0; bal = 0.0; fees = fee; paid = 0.0; first_pass = -1; first_claim = -1; breaches = 0; claims = 0; ps = d0
    d = d0
    while d < end:
        if has[d]:
            cush = bal + D
            k = max(1.0, min(kmax, np.floor(frac * cush / (1.3 * R1))))
            if 1.3 * R1 > cush:
                d += 1; continue
            n = int(nb[d])
            if bal + k * worst[d, :n].min() <= -D:
                breaches += 1; fees += fee; bal = 0.0; phase = 0
                d += 1; continue
            bal += k * (pnl[d] - extra[d])
            if phase == 0 and bal >= T:
                phase = 1; bal = 0.0
                if first_pass < 0: first_pass = d - d0 + 1
            elif phase == 1 and bal >= W:
                paid += split * bal; claims += 1; bal = 0.0
                if first_claim < 0: first_claim = d - d0 + 1
        d += 1
    return dict(paid=paid, fees=fees, fp=first_pass, fc=first_claim, breaches=breaches, claims=claims)


def build(flag=False, rng=None):
    Dd, P, arr = X.build(); S = len(P["years"])
    medatr = float(np.nanmedian(P["atr"][P["atr"] > 0]))
    a = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, round(25 / medatr, 4), 0, 0, 1.0 if flag else 0.0]
    sg = rng.choice(np.array([-1.0, 1.0]), size=S) if flag else np.ones(S)
    has = np.zeros(S, np.bool_); pnl = np.zeros(S); nb = np.zeros(S, np.int64)
    best = np.zeros((S, X.NB)); worst = np.zeros((S, X.NB))
    X.trade_paths(np.array(a, float), *arr, sg, has, pnl, nb, best, worst)
    price = np.nan_to_num(Dd["d_open"], nan=20000.0)
    extra = np.where(has, np.maximum(0.0, 2 * 0.000025 * price * 2.0 - 1.24), 0.0)
    return has, pnl, nb, worst, extra, P["years"]


def cell(tp, yrs, sel, D, T, W, split, frac, fee):
    has, pnl, nb, worst, extra = tp
    st = np.where(sel)[0][::4]
    res = [life(int(d0), has, pnl, nb, worst, extra, D, T, W, split, frac, fee) for d0 in st]
    fp = [r["fp"] for r in res if r["fp"] > 0]; fc = [r["fc"] for r in res if r["fc"] > 0]
    return dict(p10=100 * np.mean([(r["fp"] > 0 and r["fp"] <= 10) for r in res]), pas=100 * len(fp) / len(res),
                medp=np.median(fp) if fp else float("nan"), c32=100 * np.mean([(r["fc"] > 0 and r["fc"] <= 32) for r in res]),
                medc=np.median(fc) if fc else float("nan"), net=np.mean([r["paid"] - r["fees"] for r in res]),
                br=np.mean([r["breaches"] for r in res]))


def main():
    has, pnl, nb, worst, extra, yrs = build()
    tp = (has, pnl, nb, worst, extra)
    D = 1500.0; split = 0.80; W = 250.0; fee = 375.0
    print("Vest 1-Step $25K evaluation. Static drawdown $1,500, split 80%%, claim at $%d, fee $%d (assumed), one-year horizon.\n" % (W, fee))
    print("%6s %6s | %-52s | %-52s" % ("target", "frac", "2016-23: pass<=10s  passed  med  claim<=32s  med  NET", "2024+: pass<=10s  passed  med  claim<=32s  med  NET"))
    rows = []
    for pct in (5, 10, 15, 20):
        T = 25000 * pct / 100.0
        for frac in (0.3, 0.6, 1.0):
            cs = [cell(tp, yrs, sel, D, T, W, split, frac, fee) for sel in (yrs <= 2023, yrs >= 2024)]
            rows.append((pct, frac, cs))
            f = lambda c: "%4.0f%% %6.0f%% %5.0f %7.0f%% %5.0f %7.0f" % (c["p10"], c["pas"], c["medp"], c["c32"], c["medc"], c["net"])
            print("%5d%% %6.1f | %-52s | %-52s" % (pct, frac, f(cs[0]), f(cs[1])))
    return rows


if __name__ == "__main__":
    main()
