#!/usr/bin/env python3
"""A (long 45-min opening-range break, gap-up days) + its mirror S (SHORT 45-min opening-range break on high-volatility / big-gap days).
S was not mined: it is A's mirror with the 8 daily filters tried once (all periods and ES shown in the table printed by the exploration)."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, portfolio_v2 as Q, stage_sizing as Z
PL = Z.PL
S_VOL = np.array([0, 0, 45, 5, 0, 270, 1, 0, 0.0, 11, 0, 0.25, 0, 0, 0], float)       # vol_hi
S_GAP = np.array([0, 0, 45, 5, 0, 270, 1, 0, 0.0, 3, 0, 0.25, 0, 0, 0], float)        # gap_big

def acct(tp, cal, starts, szp, S, risk):
    has, pnl, nb, b, w = tp; r = []
    for s in starts:
        x = X.life(int(s), int(min(s + 504, S)), PL, has, nb, b, w, pnl, cal, True, True, 109.0, risk, szp)
        r.append((x[1], x[6], x[4] >= 0, (x[4] - s) if x[4] >= 0 else -1))
    r = np.array(r, float); t = r[r[:, 2] > 0, 3]
    return dict(paid=r[:, 2].mean(), p1y=((r[:, 3] >= 0) & (r[:, 3] <= 252)).mean(), med=np.median(t) / 5 if len(t) else np.nan, net=(r[:, 0] - r[:, 1]).mean())

def main():
    D, P, arr = X.build(); S = len(P["years"]); yrs = P["years"]; cal = X.cal_days(D); s24 = int(np.argmax(yrs >= 2024))
    comp = {"A": Z.A, "S_vol": S_VOL, "S_gap": S_GAP}
    trs = {k: X.paths(v, P, arr) for k, v in comp.items()}
    risk = {k: np.where(t[0], v[11] * P["atr"] * 2 + 1.5, 0.0) for (k, t), v in zip(trs.items(), comp.values())}
    for k, t in trs.items():
        d = np.where(t[0], t[1], 0.0); print("%-6s trades %4d  total $%6.0f  2016-20 $%5.0f  2021-23 $%5.0f  2024-26 $%5.0f  worst $%4.0f  corr with A %.2f" % (
            k, t[0].sum(), d.sum(), d[yrs <= 2020].sum(), d[(yrs >= 2021) & (yrs <= 2023)].sum(), d[yrs >= 2024].sum(), d.min(), np.corrcoef(d, np.where(trs["A"][0], trs["A"][1], 0))[0, 1]))
    szs = {"1/1": np.array([0., 30., 1., 1.]), "3/1": np.array([0., 30., 3., 1.])}
    for cap in (400.0, 800.0):
        print("\nday risk cap $%d (a second trade only if the stop risk already on + its own <= cap)" % cap)
        for name, ids in (("A", ["A"]), ("A+S_vol", ["A", "S_vol"]), ("A+S_gap", ["A", "S_gap"]), ("A+S_vol+S_gap", ["A", "S_vol", "S_gap"])):
            tp = Q.combine([trs[i] for i in ids], S, [risk[i] for i in ids], cap)
            d = np.where(tp[0], tp[1], 0.0)
            line = "  %-14s trades %4d total $%6.0f 2024-26 $%5.0f worst day $%5.0f |" % (name, tp[0].sum(), d.sum(), d[yrs >= 2024].sum(), d.min())
            for szn, sz in szs.items():
                for lab, st in (("all", np.arange(0, S - 504 + 1, 5)), ("24+", np.arange(s24, S - 504 + 1, 5))):
                    a = acct(tp, cal, st, sz, S, np.ones(S)); line += " %s %s: paid %3.0f%% 1y %3.0f%% med %2.0fwk net $%5.0f |" % (szn, lab, 100 * a["paid"], 100 * a["p1y"], a["med"], a["net"])
            print(line)

if __name__ == "__main__":
    main()
