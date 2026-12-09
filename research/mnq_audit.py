#!/usr/bin/env python3
"""Rigorous audit of the DEPLOYED PropFarmCombo+ICT strategy, built on the validated
nt_replica engine (same logic as the live NinjaScript, real frictions). Day-level, because
the engine books P&L per day (the granularity that actually governs prop-firm pass/fail)."""
import os, sys
# Original lived at d:\prop-farm\prop-farm and imported the live NinjaScript
# replica (nt_replica) + ICT OTE engine (ict_ote) that sit next to it. Point
# PROPFARM_ENGINE_DIR at that folder if you have those modules; they are NOT in
# this repo (they belong to the NinjaTrader replica, intentionally not ported).
sys.path.insert(0, os.environ.get("PROPFARM_ENGINE_DIR", os.path.dirname(__file__)))
import numpy as np, nt_replica as R, ict_ote as I

days, D = R.days, R.D
I.RISK = 1.0
ict = np.nan_to_num(I.run("10:00", 0.1, 0.618)) * 100.0            # ICT OTE daily $ ($100/trade)
combo_ev = R.series("combo", risk=300, max_q=20, loss_lim=450, profit_cap=450)   # 25K eval caps
combo_fu = R.series("combo", risk=300, max_q=20, loss_lim=450, profit_cap=1e12)  # funded (no cap)
ev = np.where(np.isfinite(combo_ev), combo_ev, 0.0) + ict          # eval daily $
fu = np.where(np.isfinite(combo_fu), combo_fu, 0.0) + ict          # funded daily $ (raw edge)
traded = np.isfinite(combo_ev) | (ict != 0.0)

tot_days = D; n_trade = int(traded.sum())
print(f"calendar days={tot_days}  trade days={n_trade}  trade-day rate={n_trade/tot_days:.0%}")

def score(p, mask, label):
    q = p[mask]; n = len(q)
    if not n: print(f"  {label}: (no days)"); return
    wins = q[q > 0]; losses = q[q < 0]
    gp = wins.sum(); gl = -losses.sum()
    pf = gp / gl if gl > 0 else float('inf')
    eq = np.cumsum(q); maxdd = (np.maximum.accumulate(eq) - eq).max()
    cur = mx = 0
    for x in q:
        if x < 0: cur += 1; mx = max(mx, cur)
        else: cur = 0
    sd = q.std(); sharpe = q.mean()/sd*np.sqrt(252) if sd > 0 else 0
    dn = losses.std() if len(losses) > 1 else (abs(losses.mean()) if len(losses) else 0)
    sortino = q.mean()/dn*np.sqrt(252) if dn > 0 else 0
    print(f"  {label:10s}: days {n:4d}  winday {len(wins)/n:3.0%}  PF {pf:4.2f}  "
          f"net ${q.sum():>8,.0f}  avgW ${wins.mean() if len(wins) else 0:>6,.0f}  "
          f"avgL ${losses.mean() if len(losses) else 0:>6,.0f}  exp/day ${q.mean():>5,.1f}  "
          f"maxDD ${maxdd:>6,.0f}  loseStreak {mx:2d}  Sharpe {sharpe:4.2f}  Sortino {sortino:4.2f}")

print("\n== DAY-LEVEL SCORECARD (COMBO+ICT, funded daily $, traded days) ==")
score(fu, traded, "FULL 10yr")
for k, m in (("2016-21", days.year < 2022), ("2022-26", days.year >= 2022), ("2025-26", days.year >= 2025)):
    score(fu, traded & m, k)

print("\n== DAY OF WEEK (funded daily $, traded days) ==")
wd = np.array([d.weekday() for d in days]); nm = ['Mon','Tue','Wed','Thu','Fri']
for i in range(5):
    q = fu[traded & (wd == i)]
    if len(q): print(f"  {nm[i]}: days {len(q):4d}  winday {np.mean(q>0):3.0%}  net ${q.sum():>8,.0f}  exp/day ${q.mean():>5,.1f}")

print("\n== VOLATILITY REGIME (prior-day range / ATR terciles, traded days) ==")
ratio = R.prev_rng / R.atr
valid = traded & np.isfinite(ratio)
th = np.nanpercentile(ratio[valid], [33, 66])
for lab, lo, hi in (("tight/chop", -1e9, th[0]), ("normal", th[0], th[1]), ("expansion", th[1], 1e9)):
    q = fu[valid & (ratio > lo) & (ratio <= hi)]
    if len(q): print(f"  {lab:10s} (range/ATR {max(lo,0):.2f}-{hi if hi<1e8 else 9.99:.2f}): days {len(q):4d}  winday {np.mean(q>0):3.0%}  net ${q.sum():>8,.0f}  exp/day ${q.mean():>5,.1f}")

print("\n== IN-SAMPLE (first 70%) vs OUT-OF-SAMPLE (last 30%) of traded days ==")
idx = np.where(traded)[0]; cut = int(len(idx)*0.7)
for lab, sel in (("IS ", idx[:cut]), ("OOS", idx[cut:])):
    q = fu[sel]; gp = q[q>0].sum(); gl = -q[q<0].sum(); pf = gp/gl if gl>0 else float('inf')
    print(f"  {lab}: days {len(q):4d}  winday {np.mean(q>0):3.0%}  PF {pf:4.2f}  net ${q.sum():>8,.0f}  exp/day ${q.mean():>5,.1f}")

print("\n== MONTE CARLO prop-firm survival (1000 reshuffles of the EVAL daily series) ==")
rng = np.random.default_rng(42)
pool = ev[traded]
cal_mult = tot_days / n_trade   # trade-days -> calendar days
def mc(T, MLL, iters=1000):
    p = b = o = 0; dts = []
    for _ in range(iters):
        s = rng.permutation(pool)
        st, j, _ = R.lucid(s, 0, T=T, MLL=MLL)
        if st == "pass": p += 1; dts.append(j)
        elif st == "fail": b += 1
        else: o += 1
    med = np.median(dts) if dts else float('nan')
    print(f"  {('$%dK' % (T and 0)) if False else ''}T=${T} MLL=${MLL}: pass {p/iters:3.0%}  blow {b/iters:3.0%}  open {o/iters:3.0%}  "
          f"median trade-days to pass {med:.0f} (~{med*cal_mult:.0f} calendar, ~{med*cal_mult/30.4:.1f} mo)")
# real account is 25K; 50K/150K scale ~proportionally with proportional sizing
mc(1250, 1000)     # 25K (real)
# worst losing streak distribution
streaks = []
for _ in range(1000):
    s = rng.permutation(pool); cur = mx = 0
    for x in s:
        if x < 0: cur += 1; mx = max(mx, cur)
        else: cur = 0
    streaks.append(mx)
# actual historical streak
cur = hmx = 0
for x in pool:
    if x < 0: cur += 1; hmx = max(hmx, cur)
    else: cur = 0
print(f"  losing-streak (trade-days): historical {hmx}, Monte-Carlo median {np.median(streaks):.0f}, 95th pct {np.percentile(streaks,95):.0f}")
print("  NOTE: 50K($2,500 trail)/150K($4,500 trail) with proportional sizing => ~same survival odds as 25K;")
print("        trailing DD here is on closed-day equity (Apex-style +100 lock via R.lucid), not intraday tick.")


