#!/usr/bin/env python3
"""Read out/eval10k.npz: does a strategy pass a MyFundedFutures 25K eval, does it get paid, and when?
Everything is reported against the paired random-direction control. Writes out/eval10k_report.json for the HTML."""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import miner100k as M

HERE = os.path.dirname(__file__)
z = np.load(os.path.join(HERE, "out", "eval10k.npz"))
cfg, starts, H, yrs = z["cfg"], z["starts"], int(z["horizon"]), z["years"]
R, Ra = z["real_res"], z["real_agg"]
C, Ca = z["ctrl_res"], z["ctrl_agg"]
sy = yrs[starts]
ho = sy >= 2024
FEE = 109.0
meanR = np.where(Ra[:, 0] > 0, Ra[:, 1] / np.maximum(Ra[:, 0], 1), 0.0)
meanRc = np.where(Ca[:, 0] > 0, Ca[:, 1] / np.maximum(Ca[:, 0], 1), 0.0)


def arm(res, m=None):
    r = res if m is None else res[:, m, :]
    st, pay, tp, tf = r[..., 0], r[..., 1], r[..., 2], r[..., 3]
    passed, paid = tp >= 0, tf >= 0
    return dict(
        accounts=int(st.size), pass_pct=100 * float(passed.mean()), paid_pct=100 * float(paid.mean()),
        paid_of_passed=100 * float(paid.sum() / max(passed.sum(), 1)),
        evalblow_pct=100 * float((st == 0).mean()), fundblow_pct=100 * float((st == 1).mean()),
        stuck_pct=100 * float((~passed & (st != 0)).mean()),
        pay_mean=float(pay.mean()), pay_mean_net=float(pay.mean() - FEE),
        pay_med_paid=float(np.median(pay[paid])) if paid.any() else 0.0,
        profit_pct=100 * float((pay > FEE).mean()),
        t_pass_med=float(np.median(tp[passed])) if passed.any() else float("nan"),
        t_pay_med=float(np.median(tf[paid])) if paid.any() else float("nan"),
        t_pay_p25=float(np.percentile(tf[paid], 25)) if paid.any() else float("nan"),
        t_pay_p75=float(np.percentile(tf[paid], 75)) if paid.any() else float("nan"))


def show(tag, a, b):
    print("\n==== %s ====" % tag)
    print("  %-34s %14s %14s" % ("", "REAL", "RANDOM CONTROL"))
    for lab, k, f in [("accounts simulated", "accounts", "{:,}"), ("passed the eval", "pass_pct", "{:.2f}%"),
                      ("never passed, never breached", "stuck_pct", "{:.2f}%"), ("breached during the eval", "evalblow_pct", "{:.2f}%"),
                      ("ever got a payout", "paid_pct", "{:.2f}%"), ("...of the ones that passed", "paid_of_passed", "{:.1f}%"),
                      ("breached once funded", "fundblow_pct", "{:.2f}%"), ("ended ahead of the $109 fee", "profit_pct", "{:.2f}%"),
                      ("avg payout per account", "pay_mean", "${:,.0f}"), ("avg net of the fee", "pay_mean_net", "${:,.0f}"),
                      ("median payout when paid", "pay_med_paid", "${:,.0f}"),
                      ("sessions to pass (median)", "t_pass_med", "{:.0f}"), ("sessions to 1st payout (median)", "t_pay_med", "{:.0f}"),
                      ("  quartiles", "t_pay_p25", "{:.0f}"), ("  ", "t_pay_p75", "{:.0f}")]:
        print("  %-34s %14s %14s" % (lab, f.format(a[k]), f.format(b[k])))


allr, allc = arm(R), arm(C)
isr, isc = arm(R, ~ho), arm(C, ~ho)
hor, hoc = arm(R, ho), arm(C, ho)
show("ALL start dates", allr, allc)
show("IN-SAMPLE starts (2016-2023), %d of %d" % ((~ho).sum(), len(starts)), isr, isc)
show("HOLDOUT starts (2024+), %d of %d" % (ho.sum(), len(starts)), hor, hoc)

print("\n==== strategies rather than accounts (10,000 each arm) ====")
for nm, res in (("real", R), ("control", C)):
    pm = res[..., 1].mean(1); pr = (res[..., 3] >= 0).mean(1)
    print("  %-8s avg payout/account > $109 fee: %4d of 10,000 (%.1f%%) | accounts pay >25%% of the time: %4d | >50%%: %3d | best strategy $%.0f/acct"
          % (nm, (pm > FEE).sum(), 100 * (pm > FEE).mean(), (pr > .25).sum(), (pr > .5).sum(), pm.max()))
print("  trades: real %s, control %s | per strategy median %d (min %d, max %d)"
      % (format(int(Ra[:, 0].sum()), ","), format(int(Ca[:, 0].sum()), ","), int(np.median(Ra[:, 0])), int(Ra[:, 0].min()), int(Ra[:, 0].max())))
print("  profitable per trade: real %.1f%%  control %.1f%%" % (100 * (meanR > 0).mean(), 100 * (meanRc > 0).mean()))

print("\n==== payout by the strategy's own edge ====")
tiers = []
q = np.percentile(meanR, [0, 20, 40, 60, 80, 100])
for lo, hi in zip(q[:-1], q[1:]):
    m = (meanR >= lo) & (meanR <= hi)
    tf = R[m][..., 3]
    tiers.append(dict(lo=float(lo), hi=float(hi), n=int(m.sum()), paid=100 * float((tf >= 0).mean()),
                      pay=float(R[m][..., 1].mean()), pas=100 * float((R[m][..., 2] >= 0).mean()),
                      t=float(np.median(tf[tf >= 0])) if (tf >= 0).any() else None))
    print("   mean R %+.3f..%+.3f n=%4d | passed %5.1f%% | paid %5.1f%% | avg payout $%6.0f | median sessions to payout %s"
          % (lo, hi, m.sum(), tiers[-1]["pas"], tiers[-1]["paid"], tiers[-1]["pay"], tiers[-1]["t"]))

# the selection trap: best of each arm, and how the real top-15 do on holdout starts
def top(res, agg, mR, k=15):
    pm = res[..., 1].mean(1); o = np.argsort(-pm)[:k]; rows = []
    for i in o:
        tf, tfh = res[i, :, 3], res[i, ho, 3]
        rows.append(dict(pay=float(pm[i]), paid=100 * float((tf >= 0).mean()),
                         t=float(np.median(tf[tf >= 0])) if (tf >= 0).any() else None,
                         ho_paid=100 * float((tfh >= 0).mean()), ho_pay=float(res[i, ho, 1].mean()),
                         n=int(agg[i, 0]), r=float(mR[i]), d=M.describe(cfg[i])))
    return rows

treal, tctrl = top(R, Ra, meanR), top(C, Ca, meanRc)
print("\n==== best 15 of 10,000 REAL, and whether they survive holdout starts ====")
for r in treal:
    print("   $%6.0f/acct paid %5.1f%% in %3s sessions | HOLDOUT paid %5.1f%% $%6.0f | n=%4d R%+.3f | %s"
          % (r["pay"], r["paid"], "%.0f" % r["t"] if r["t"] else "-", r["ho_paid"], r["ho_pay"], r["n"], r["r"], r["d"][:70]))
print("\n==== best 15 of 10,000 RANDOM-DIRECTION CONTROL (these have no edge by construction) ====")
for r in tctrl[:6]:
    print("   $%6.0f/acct paid %5.1f%% in %3s sessions | HOLDOUT paid %5.1f%% $%6.0f | n=%4d R%+.3f"
          % (r["pay"], r["paid"], "%.0f" % r["t"] if r["t"] else "-", r["ho_paid"], r["ho_pay"], r["n"], r["r"]))

# histograms of timing, over every account that got there
def hist(v, lo, hi, step):
    e = np.arange(lo, hi + step, step); h, _ = np.histogram(v, bins=e); return [int(x) for x in h], [int(x) for x in e]
tp_r = R[..., 2][R[..., 2] >= 0]; tf_r = R[..., 3][R[..., 3] >= 0]
tp_c = C[..., 2][C[..., 2] >= 0]; tf_c = C[..., 3][C[..., 3] >= 0]
hpass_r, edges = hist(tp_r, 0, 504, 21); hpass_c, _ = hist(tp_c, 0, 504, 21)
hpay_r, _ = hist(tf_r, 0, 504, 21); hpay_c, _ = hist(tf_c, 0, 504, 21)

# scatter: edge vs payout, subsampled
idx = np.random.default_rng(1).choice(len(cfg), 2500, replace=False)
scat = [[round(float(meanR[i]), 4), round(float(R[i, :, 1].mean()), 1), int(Ra[i, 0])] for i in idx]

# ---- the "do the opposite" arm, if it has been run
inv = {}
pi = os.path.join(HERE, "out", "eval10k_inv.npz")
pp = os.path.join(HERE, "out", "eval10k_periods.npz")
if os.path.exists(pi):
    zi = np.load(pi); I, Ia = zi["inv_res"], zi["inv_agg"]
    Ri = np.where(Ia[:, 0] > 0, Ia[:, 1] / np.maximum(Ia[:, 0], 1), np.nan)
    okp = ~np.isnan(Ri) & ~np.isnan(meanR)
    inv = dict(all=arm(I), ho=arm(I, ho), trades=int(Ia[:, 0].sum()),
               cost2=float(-np.median(meanR[okp] + Ri[okp])),
               best=float(I[..., 1].mean(1).max()), beat_fee=int((I[..., 1].mean(1) > FEE).sum()),
               top=top(I, Ia, Ri, 6))
    tiersi = []
    for t, (lo, hi) in zip(tiers, zip(q[:-1], q[1:])):
        m = (meanR >= lo) & (meanR <= hi)
        tiersi.append(dict(lo=float(lo), hi=float(hi), n=int(m.sum()),
                           paid=100 * float((I[m][..., 3] >= 0).mean()), pay=float(I[m][..., 1].mean())))
    inv["tiers"] = tiersi
    print("\n==== DO THE OPPOSITE: every trade flipped (same 10,000 strategies) ====")
    print("   all accounts: passed %.2f%% (real %.2f%%) | paid %.2f%% (real %.2f%%) | avg payout $%.0f (real $%.0f)"
          % (inv["all"]["pass_pct"], allr["pass_pct"], inv["all"]["paid_pct"], allr["paid_pct"], inv["all"]["pay_mean"], allr["pay_mean"]))
    print("   a round trip costs %.4f R, so a strategy must lose MORE than that for flipping to gain anything" % inv["cost2"])
    if os.path.exists(pp):
        zp = np.load(pp); tr_o, ho_o, ho_i, okq = zp["tr_o"], zp["ho_o"], zp["ho_i"], zp["ok"]
        rows = []
        for thr, lab in [(0.0315, "lost more than the round-trip cost"), (0.05, "lost more than 0.05R")]:
            sel = okq & (tr_o < -thr)
            rows.append(dict(lab=lab, n=int(sel.sum()), asis=float(np.mean(ho_o[sel])), flip=float(np.mean(ho_i[sel])),
                             paid_asis=100 * float((R[sel][:, ho, 3] >= 0).mean()), paid_flip=100 * float((I[sel][:, ho, 3] >= 0).mean()),
                             pay_flip=float(I[sel][:, ho, 1].mean())))
        qq = np.percentile(tr_o[okq], [0, 20, 40, 60, 80, 100])
        quint = [dict(lo=float(lo), hi=float(hi), n=int((okq & (tr_o >= lo) & (tr_o <= hi)).sum()),
                      asis=float(np.mean(ho_o[okq & (tr_o >= lo) & (tr_o <= hi)])),
                      flip=float(np.mean(ho_i[okq & (tr_o >= lo) & (tr_o <= hi)])))
                 for lo, hi in zip(qq[:-1], qq[1:])]
        inv["oos"] = dict(rows=rows, quint=quint, r=float(np.corrcoef(tr_o[okq], ho_o[okq])[0, 1]),
                          base_asis=float(np.mean(ho_o[okq])), base_flip=float(np.mean(ho_i[okq])),
                          base_paid=100 * float((I[okq][:, ho, 3] >= 0).mean()), n=int(okq.sum()))

json.dump(dict(inv=inv, n_cfg=int(len(cfg)), n_starts=int(len(starts)), horizon=H,
               trades_real=int(Ra[:, 0].sum()), trades_ctrl=int(Ca[:, 0].sum()), accounts=int(R[..., 0].size),
               n_is=int((~ho).sum()), n_ho=int(ho.sum()),
               all_real=allr, all_ctrl=allc, is_real=isr, is_ctrl=isc, ho_real=hor, ho_ctrl=hoc,
               tiers=tiers, top_real=treal, top_ctrl=tctrl, scatter=scat,
               hist=dict(edges=edges, pass_real=hpass_r, pass_ctrl=hpass_c, pay_real=hpay_r, pay_ctrl=hpay_c),
               profitable_real=100 * float((meanR > 0).mean()), profitable_ctrl=100 * float((meanRc > 0).mean()),
               best_real=float(R[..., 1].mean(1).max()), best_ctrl=float(C[..., 1].mean(1).max()),
               med_trades=int(np.median(Ra[:, 0]))),
          open(os.path.join(HERE, "out", "eval10k_report.json"), "w"))
print("\nwrote out/eval10k_report.json")
