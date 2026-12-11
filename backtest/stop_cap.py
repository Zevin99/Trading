#!/usr/bin/env python3
"""ATR doubled in late 2026 (885 pts: a 0.25 ATR stop on 1 MNQ = $443 vs a $1,000 trailing floor).  Cap the stop at C points (min(0.25 ATR, C))
and see what it does to A: trades, dollars, drawdown, and MFFU 25K accounts (3 MNQ in the eval, 1 funded, restart on breach)."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, stage_sizing as Z

def main():
    D, P, arr = X.build(); S = len(P["years"]); yrs = P["years"]; cal = X.cal_days(D); s24 = int(np.argmax(yrs >= 2024))
    A = Z.A; atr0 = P["atr"].copy(); szp = np.array([0.0, 30.0, 3.0, 1.0]); szf = np.array([0.0, 30.0, 3.0, 1.0, 0.2, 2.0])
    print("ATR now %.0f pts (median %.0f); 0.25 ATR stop = %.0f pts = $%.0f per MNQ" % (atr0[-1], np.nanmedian(atr0), .25 * atr0[-1], .25 * atr0[-1] * 2))
    print("cap(pts)  stop$max | trades  net$   2024-26$  worst  maxDD$ | all-starts: paid2y  net(eval3/f1)  net(eval3/ff.2) | 2024+: paid2y net(f1) | last 60 sessions trades")
    for cap in (None, 150, 125, 100, 80, 60):
        arr2 = list(arr); atr = atr0.copy() if cap is None else np.minimum(atr0, cap / 0.25); arr2[5] = atr
        has, pnl, nb, b, w = X.paths(A, P, arr2)
        d = np.where(has, pnl, 0.0); eq = np.cumsum(d); dd = (np.maximum.accumulate(eq) - eq).max()
        out = []
        for st in (np.arange(0, S - 504 + 1, 5), np.arange(s24, S - 504 + 1, 5)):
            res = []
            for sz in (szp, szf):
                r = [X.life(int(s), int(min(s + 504, S)), Z.PL, has, nb, b, w, pnl, cal, True, True, 109.0, np.minimum(1.0, 1.0) * np.ones(S) * (A[11] * atr * 2 + 1.5), sz) for s in st]
                a = np.array([(x[1], x[6], x[4] >= 0) for x in r]); res.append((a[:, 2].mean(), (a[:, 0] - a[:, 1]).mean()))
            out.append(res)
        print("%-8s %6.0f | %5d %6.0f %8.0f %6.0f %6.0f | %5.0f%%  $%6.0f   $%6.0f | %5.0f%% $%5.0f | %d" % (
            "none" if cap is None else cap, (A[11] * atr.max() * 2), has.sum(), d.sum(), d[yrs >= 2024].sum(), d.min(), dd, 100 * out[0][0][0], out[0][0][1], out[0][1][1], 100 * out[1][0][0], out[1][0][1], has[-60:].sum()))

if __name__ == "__main__":
    main()
