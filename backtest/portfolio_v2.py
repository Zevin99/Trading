#!/usr/bin/env python3
"""Portfolio of robust strategy FAMILIES (v2 search): pick one config per family on 2016-23 only, drop near-duplicates of each other,
run them together as ONE MFFU 25K account (1 MNQ each), read 2024+ once.
Same-day overlaps are modelled by a harsh 2-bar path: peak = sum of each trade's best, trough = sum of each trade's worst, then the sum of results."""
import os, sys
import numpy as np, pandas as pd, numba as nb
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner100k as M
from run100k import split_stats
OUT = os.path.join(os.path.dirname(__file__), "out")
PLAN = np.array(X.PLANS["Rapid 25K (intraday funded)"], float)
A = np.array([0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0], float)


def combine(trs, S, risks=None, cap=1e9):
    """trs in priority order; a later trade is skipped on a day when the stop risk already on would exceed cap (the first trade always runs)"""
    has = np.zeros(S, bool); pnl = np.zeros(S); nb_ = np.zeros(S, np.int64); best = np.zeros((S, X.NB)); worst = np.zeros((S, X.NB))
    for d in range(S):
        act = []; rk = 0.0
        for ti, t in enumerate(trs):
            if t[0][d]:
                r = 0.0 if risks is None else risks[ti][d]
                if act and rk + r > cap: continue
                act.append(t); rk += r
        if not act: continue
        has[d] = True
        if len(act) == 1:
            t = act[0]; nb_[d] = t[2][d]; best[d] = t[3][d]; worst[d] = t[4][d]; pnl[d] = t[1][d]
        else:
            pk = sum(t[3][d][:t[2][d]].max() for t in act); tr = sum(t[4][d][:t[2][d]].min() for t in act); fin = sum(t[1][d] for t in act)
            nb_[d] = 2; best[d, 0] = pk; worst[d, 0] = tr; best[d, 1] = fin; worst[d, 1] = fin; pnl[d] = fin
    return has, pnl, nb_, best, worst


def accounts(tp, cal, starts, H=504):
    has, pnl, nbars, best, worst = tp; S = len(has); res = []
    for s in starts:
        res.append(X.attempt(int(s), int(min(s + H, S)), PLAN, has, nbars, best, worst, pnl, cal, True, np.ones(S), np.array([0.0, 30.0])))
    r = np.array([(x[0], x[1], x[2], x[3] >= 0) for x in res], float)
    return dict(paid=float((r[:, 1] > 0).mean()), avg=float(r[:, 1].mean()), med=float(np.median(r[:, 1])), passed=float(r[:, 3].mean()), fblown=float((r[:, 0] == 1).mean()), eblown=float((r[:, 0] == 0).mean()))


def main():
    D, P, arr = X.build(); S = len(P["years"]); yrs = P["years"]; cal = X.cal_days(D)
    z = np.load(os.path.join(OUT, "payout_search.npz"), allow_pickle=True); cfgs = z["cfgs"]
    fs = pd.read_parquet(os.path.join(OUT, "family_stats.parquet")); fc = pd.read_parquet(os.path.join(OUT, "family_stats_ctrl.parquet"))
    key = ["kind", "a1", "dm", "fade", "fid"]
    def fam(df):
        d = df[(df.n_tr >= 60) & (df.n_va >= 40)].copy(); d["allpos"] = (d.m_tr > 0) & (d.m_va > 0)       # 2016-23 only: the holdout plays no part in choosing families
        g = d.groupby(key).agg(n=("allpos", "size"), allpos=("allpos", "mean")).reset_index(); return g[g.n >= 25]
    gr, gc = fam(fs), fam(fc); ceil = gc.allpos.max(); print("control family ceiling (share of configs positive in train AND validate): %.2f; real families above 2x that: %d" % (ceil, (gr.allpos > 2 * ceil).sum()))
    keep_f = gr[gr.allpos > 2 * ceil]
    # one config per family, chosen on 2016-23 only: best t among configs with >=150 trades
    tv = yrs <= 2023; picks = []
    for _, f in keep_f.iterrows():
        m = np.ones(len(cfgs), bool)
        for k, c in zip(key, (0, 1, 6, 7, 9)): m &= cfgs[:, c] == f[k]
        idx = np.where(m)[0]; q = cfgs[idx]
        R = np.full((len(q), S), np.nan); M.run_batch(q.copy(), *arr, np.ones((len(q), S)), R)
        n, mean, t, pf = split_stats(R, tv); n_ho, m_ho, _, _ = split_stats(R, yrs >= 2024)
        ok = (n >= 150)
        if not ok.any(): continue
        j = np.argmax(np.where(ok, t, -9)); picks.append((idx[j], f.allpos, t[j], n[j], m_ho[j]))
    print("components picked on 2016-23:", len(picks))
    comps = [("A", A, 1.0, 0.0)] + [(M.describe(cfgs[i]), cfgs[i], t, mh) for i, ap, t, n, mh in picks]
    trs = []; daily = []
    for nm, p, t, mh in comps:
        has, pnl, nbars, b, w = X.paths(p, P, arr); trs.append((has, pnl, nbars, b, w)); daily.append(np.where(has, pnl, 0.0))
    risks = [np.where(trs[k][0], (comps[k][1][11] if comps[k][1][10] == 0 else 0.75) * P["atr"] * 2.0 + 1.5, 0.0) for k in range(len(comps))]
    S_in = int((yrs <= 2023).sum()); s24 = int(np.argmax(yrs >= 2024))
    st_in = np.arange(0, S_in - 504 + 1, 5); st_ho = np.arange(s24, S - 504 + 1, 5); st_all = np.arange(0, S - 504 + 1, 5)
    CAP = float(os.environ.get("CAP", "600"))
    def score(ids):
        tp = combine([trs[j] for j in ids], S, [risks[j] for j in ids], CAP); r = accounts(tp, cal, st_in)
        return r["avg"] - 600 * r["eblown"] - 300 * r["fblown"], r
    chosen = [0]; cur, _ = score(chosen); print("\nA alone, in-sample score %.0f" % cur)
    while len(chosen) < 5:
        bestj, bests = None, cur
        for j in range(1, len(comps)):
            if j in chosen: continue
            sc, _ = score(chosen + [j])
            if sc > bests + 25: bestj, bests = j, sc
        if bestj is None: break
        chosen.append(bestj); cur = bests; print("  + %s  -> in-sample score %.0f" % (comps[bestj][0], cur))
    out = {}
    for nm, ids in (("A alone", [0]), ("portfolio (%d setups, day risk cap $%d)" % (len(chosen), CAP), chosen)):
        tp = combine([trs[j] for j in ids], S, [risks[j] for j in ids], CAP)
        out[nm] = {k: accounts(tp, cal, st, 504) for k, st in (("in-sample starts", st_in), ("2024+ starts", st_ho), ("all starts", st_all))}
        d = np.where(tp[0], tp[1], 0.0)
        print("\n%s: trades %d, $%.0f total, 2016-23 $%.0f, 2024-26 $%.0f, worst day $%.0f" % (nm, tp[0].sum(), d.sum(), d[yrs <= 2023].sum(), d[yrs >= 2024].sum(), d.min()))
        for k, v in out[nm].items(): print("   %-17s paid %.0f%% | avg payout $%.0f | median $%.0f | passed eval %.0f%% | eval blown %.0f%% | funded blown %.0f%%" % (k, 100 * v["paid"], v["avg"], v["med"], 100 * v["passed"], 100 * v["eblown"], 100 * v["fblown"]))
    print("\ncomponents:")
    for j in chosen:
        pn = daily[j]; print(" - %s | n=%d | 2016-23 $%.0f | 2024-26 $%.0f" % (comps[j][0], trs[j][0].sum(), pn[yrs <= 2023].sum(), pn[yrs >= 2024].sum()))
    pd.to_pickle(dict(comps=[(c[0], c[1]) for c in comps], chosen=chosen, out=out, cap=CAP), os.path.join(OUT, "portfolio_v2.pkl"))


if __name__ == "__main__":
    main()
