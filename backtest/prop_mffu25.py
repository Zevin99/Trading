#!/usr/bin/env python3
"""MyFundedFutures 25K account simulation with the OFFICIAL plan rules, on real 1-minute MNQ bars.

Rules source: MFFU's own help-center articles (read 2026-12-11), not third-party summaries:
  Rapid 25K      https://help.myfundedfutures.com/en/articles/14116402-rapid-plan-25k-a-comprehensive-look
  Rapid EOD 25K  https://help.myfundedfutures.com/en/articles/16727601-rapid-eod-25k-a-comprehensive-look
  Builder 25K    https://help.myfundedfutures.com/en/articles/17036130-builder-plan-25k-a-comprehensive-look
  Intraday DD    https://help.myfundedfutures.com/en/articles/12802721-intraday-drawdown-explained

What is modelled (everything below is stated on those pages):
  * eval: $1,500 target, $1,000 EOD trailing max loss that LOCKS at start+$100, min trading days, eval consistency rule
  * sim funded: starts at $0, $1,000 trailing max loss that locks at +$100; INTRADAY trailing on Rapid 25K (the high-water
    mark includes UNREALIZED profit), EOD trailing on Rapid EOD 25K and Builder 25K
  * payouts: $1,100 buffer must be cleared, minimum payout, split (90/10 Rapid, 80/20 Builder), first payout 24h/48h after the
    first funded trade, Builder: $1,000 per-payout cap, max 5 sim payouts, 50% payout consistency, 2 trading days per cycle
  * inactivity: a funded account with no trade for 7 calendar days is closed (switchable: KEEPALIVE = a flat dummy trade)
  * the account is sized 1 MNQ (the plan allows 2-3 minis, but a $443 ATR stop on a $1,000 drawdown cannot carry more)

What is NOT modelled / assumed (printed again in the report):
  * evaluation fee: the help pages give none; $109 (Rapid 25K, third-party figure) is used for every plan
  * the payout MECHANICS after the buffer: a payout withdraws profit ABOVE the $1,100 buffer (balance never goes below the buffer)
  * Rapid funded forbids T1-news trading and the Builder soft daily loss limit ($600 pause) - no news calendar / pause is modelled
  * within one 1-minute bar the high is assumed to come BEFORE the low (worst case for a trailing floor)
  * intraday breach test uses the bar low (long) against the floor in force at that moment

    python backtest/prop_mffu25.py
"""
import os, sys
import numpy as np, pandas as pd
import numba as nb
sys.path.insert(0, os.path.dirname(__file__))
import data1m, miner100k as M

SLOT_END, SLIP, FEE_PTS = M.SLOT_END, M.SLIP, M.FEE_PTS
PT = 2.0                                            # $ per point per MNQ
EVAL_FEE = 109.0
NB = 392                                            # bar columns kept per trade path

# plan vector: 0 target, 1 mll, 2 lock, 3 eval consistency, 4 eval min days, 5 funded intraday, 6 buffer, 7 min payout, 8 payout cap,
# 9 split, 10 first-payout wait (sessions), 11 payout consistency, 12 payout min days / cycle, 13 net above buffer (1st), 14 net since last,
# 15 max payouts (0 = unlimited), 16 breach tested on the close only (sensitivity)
PLANS = {
    "Rapid 25K (intraday funded)": [1500, 1000, 100, 0.50, 2, 1, 1100, 500, 0, 0.90, 1, 0.0, 0, 0, 0, 0, 0],
    "Rapid EOD 25K":               [1500, 1000, 100, 0.30, 4, 0, 1100, 500, 0, 0.90, 1, 0.0, 0, 0, 250, 0, 0],
    "Builder 25K":                 [1500, 1000, 100, 0.00, 1, 0, 1100, 250, 1000, 0.80, 2, 0.50, 2, 250, 250, 5, 0],
}


# ---------------------------------------------------------------------------------------- trade paths (same kernel as miner100k.run_cfg)
@nb.njit(cache=True)
def trade_paths(p, O, H, L, C, VW, atr, d_open, pc, on_h, on_l, pdh, pdl, F, sg, has, pnl, nbars, best, worst):
    """one config on every session. pnl[d] = net $ at 1 MNQ (fees + slippage inside); best/worst[d,k] = open P&L in $ at bar k of the trade
    (relative to the filled entry, entry-side commission included); nbars[d] = bars on the path (last bar = the exit)."""
    S = C.shape[0]
    kind = int(p[0]); a1 = int(p[1]); W = int(p[2]); TF = int(p[3]); t0 = int(p[4]); t1 = int(p[5])
    dmode = int(p[6]); fade = p[7] > 0.5; kth = p[8]; fid = int(p[9]); skind = int(p[10]); sk = p[11]; tr_ = p[12]; hold = int(p[13]); seed = int(p[14])
    for d in range(S):
        has[d] = False; pnl[d] = 0.0; nbars[d] = 0
        if not F[fid, d]:
            continue
        a = atr[d]
        sig = -1; tdir = 0.0
        hi = np.nan; lo = np.nan
        if kind == 0:
            if a1 == 0:
                hi = H[d, 0]; lo = L[d, 0]
                for j in range(1, W):
                    if H[d, j] > hi: hi = H[d, j]
                    if L[d, j] < lo: lo = L[d, j]
            elif a1 == 1:
                hi = on_h[d]; lo = on_l[d]
            else:
                hi = pdh[d]; lo = pdl[d]
            if np.isnan(hi) or np.isnan(lo):
                continue
            m = TF * ((max(t0, W if a1 == 0 else 1) + TF) // TF)
            if m - 1 < (W if a1 == 0 else 0):
                m += TF
            while m <= t1 and m - 1 < SLOT_END - 6:
                c = C[d, m - 1]
                bd = 0.0
                if c > hi: bd = 1.0
                elif c < lo: bd = -1.0
                if bd != 0.0:
                    td = -bd if fade else bd
                    if dmode == 2 or (dmode == 0 and td > 0) or (dmode == 1 and td < 0):
                        sig = m - 1; tdir = td
                        break
                m += TF
        elif kind == 1:
            T = t0
            if T >= SLOT_END - 6:
                continue
            c = C[d, T - 1]
            if a1 == 0: tdir = 1.0
            elif a1 == 1: tdir = -1.0
            else:
                if a1 == 2: ref = d_open[d]
                elif a1 == 3: ref = VW[d, T - 1]
                elif a1 == 4: ref = pc[d]
                else: ref = C[d, max(T - 1 - W, 0)]
                tdir = 1.0 if c > ref else (-1.0 if c < ref else 0.0)
                if fade: tdir = -tdir
            if tdir == 0.0:
                continue
            sig = T - 1
        else:
            m = TF * ((max(t0, 5) + TF - 1) // TF)
            while m <= t1 and m - 1 < SLOT_END - 6:
                dev = (C[d, m - 1] - VW[d, m - 1]) / a
                bd = 0.0
                if dev > kth: bd = 1.0
                elif dev < -kth: bd = -1.0
                if bd != 0.0:
                    td = -bd if fade else bd
                    if dmode == 2 or (dmode == 0 and td > 0) or (dmode == 1 and td < 0):
                        sig = m - 1; tdir = td
                        break
                m += TF
        if sig < 0:
            continue
        if seed != 0:
            tdir = tdir * sg[d]
        f = sig + 1
        ent = O[d, f] + tdir * SLIP
        if skind == 0:
            sd = sk * a
        else:
            sd = (ent - lo) if tdir > 0 else (hi - ent)
            if sd > 1.5 * a:
                continue
        if sd < 2.0 or sd < 4 * 0.25:
            continue
        x = SLOT_END if hold == 0 else min(f + hold, SLOT_END)
        if x <= f + 1:
            continue
        stop = ent - tdir * sd
        tgt = ent + tdir * tr_ * sd
        ex = np.nan; k = 0; half = 0.5 * FEE_PTS
        for j in range(f, x):
            k = j - f
            if tdir > 0:
                b = H[d, j] - ent; w = L[d, j] - ent
            else:
                b = ent - L[d, j]; w = ent - H[d, j]
            hit = False
            if tdir > 0:
                if L[d, j] <= stop:
                    ex = min(stop, O[d, j]) - SLIP; hit = True
                elif tr_ > 0 and H[d, j] >= tgt:
                    ex = tgt; hit = True
            else:
                if H[d, j] >= stop:
                    ex = max(stop, O[d, j]) + SLIP; hit = True
                elif tr_ > 0 and L[d, j] <= tgt:
                    ex = tgt; hit = True
            if hit:
                fill = (ex - ent) * tdir
                b = max(b, fill)
                best[d, k] = (b - half) * 2.0; worst[d, k] = (min(w - half, fill - FEE_PTS)) * 2.0       # exit bar carries the full round-turn fee
                nbars[d] = k + 1
                break
            best[d, k] = (b - half) * 2.0; worst[d, k] = (w - half) * 2.0
        if np.isnan(ex):
            ex = O[d, x] - tdir * SLIP
            fill = (ex - ent) * tdir
            k = x - f
            best[d, k] = (fill - FEE_PTS) * 2.0; worst[d, k] = (fill - FEE_PTS) * 2.0
            nbars[d] = k + 1
        has[d] = True
        pnl[d] = ((ex - ent) * tdir - FEE_PTS) * 2.0


# ---------------------------------------------------------------------------------------- account state machine
@nb.njit(cache=True)
def _size(frac, kmax, cushion, risk1):
    """contracts for today's trade: the stop loss (c x one-contract risk) may use at most `frac` of the cushion above the trailing floor
    (frac = 0 means a fixed 1 MNQ)"""
    if frac <= 0.0:
        return 1.0
    return min(kmax, max(1.0, np.floor(frac * cushion / risk1)))


@nb.njit(cache=True)
def attempt(d0, dend, pl, has, nbars, best, worst, pnl, cal, keep, risk1, szp):
    """one evaluation purchase starting at session d0. returns (status, trader payouts, n payouts, d_pass, d_first_pay, d_stop)
    status: 0 eval breached | 1 funded breached | 2 eval still open at the end of data | 3 funded still open | 4 hit the max payouts | 5 closed for inactivity"""
    target, mll, lock, econs, emin, intraday = pl[0], pl[1], pl[2], pl[3], int(pl[4]), pl[5] > 0.5
    buf, minpay, cap, split, wait, pcons, pmin, net1, netn, maxp = pl[6], pl[7], pl[8], pl[9], int(pl[10]), pl[11], int(pl[12]), pl[13], pl[14], int(pl[15])
    closeonly = pl[16] > 0.5
    frac, kmax = szp[0], szp[1]
    ce = szp[2] if szp.shape[0] > 2 else 1.0      # fixed contracts while in the evaluation (frac == 0)
    cf = szp[3] if szp.shape[0] > 3 else 1.0      # fixed contracts once funded
    ff = szp[4] if szp.shape[0] > 4 else 0.0      # funded stage: cushion fraction (0 = use cf)
    fk = szp[5] if szp.shape[0] > 5 else kmax     # funded stage: max contracts for the cushion rule
    bal = 0.0; peak = 0.0; floor = -mll; best_day = 0.0; tdays = 0; d = d0; dpass = -1
    # ---- evaluation (EOD trailing on every plan)
    while d < dend:
        if has[d]:
            c = _size(frac, kmax, bal - floor, risk1[d]) if frac > 0.0 else ce
            if not closeonly:
                for k in range(nbars[d]):
                    if bal + c * worst[d, k] <= floor:
                        return 0, 0.0, 0, -1, -1, d
            bal += c * pnl[d]; tdays += 1
            if closeonly and bal <= floor:
                return 0, 0.0, 0, -1, -1, d
            if c * pnl[d] > best_day: best_day = c * pnl[d]
        if bal > peak:
            peak = bal; floor = min(peak - mll, lock)
        if has[d] and bal >= target and tdays >= emin and (econs <= 0 or best_day <= econs * bal):
            dpass = d; break
        d += 1
    if dpass < 0:
        return 2, 0.0, 0, -1, -1, dend - 1
    # ---- sim funded
    d = dpass + 1
    bal = 0.0; peak = 0.0; floor = -mll
    first = -1; lastcal = cal[d] if d < dend else cal[dpass]
    cyc_p = 0.0; cyc_b = 0.0; cyc_d = 0; after = 0.0; npay = 0; total = 0.0; dfp = -1
    while d < dend:
        if has[d]:
            if first < 0: first = d
            lastcal = cal[d]
            # funded stage sizes itself: ff/fk win when given, so an evaluation can be sized aggressively and the funded account conservatively
            c = (_size(ff, fk, bal - floor, risk1[d]) if ff > 0.0 else (_size(frac, kmax, bal - floor, risk1[d]) if frac > 0.0 else cf))
            for k in range(nbars[d]):
                if intraday and not closeonly:
                    pk = bal + c * best[d, k]
                    if pk > peak:
                        peak = pk; floor = min(peak - mll, lock)
                if not closeonly and bal + c * worst[d, k] <= floor:
                    return 1, total, npay, dpass, dfp, d
            bal += c * pnl[d]; cyc_p += c * pnl[d]; cyc_d += 1
            if c * pnl[d] > cyc_b: cyc_b = c * pnl[d]
            if closeonly and bal <= floor:
                return 1, total, npay, dpass, dfp, d
        if bal > peak:
            peak = bal; floor = min(peak - mll, lock)
        if (not keep) and cal[d] - lastcal > 7:
            return 5, total, npay, dpass, dfp, d
        if first >= 0 and d - first >= wait:
            avail = bal - buf
            need_net = (avail if npay == 0 else bal - after)
            ok = avail >= minpay and need_net >= (net1 if npay == 0 else netn)
            if ok and cap > 0 and avail > cap: avail = cap
            if ok and pcons > 0 and not (cyc_p > 0 and cyc_b <= pcons * cyc_p): ok = False
            if ok and cyc_d < pmin: ok = False
            if ok:
                bal -= avail; total += avail * split; npay += 1; after = bal
                cyc_p = 0.0; cyc_b = 0.0; cyc_d = 0
                if dfp < 0: dfp = d
                if maxp > 0 and npay >= maxp:
                    return 4, total, npay, dpass, dfp, d
        d += 1
    return 3, total, npay, dpass, dfp, dend - 1


@nb.njit(cache=True)
def life(s, dend, pl, has, nbars, best, worst, pnl, cal, keep, restart, fee, risk1, szp):
    """one trader starting at session s; restart=True buys a new evaluation after each breach. returns
    (n evals bought, trader payouts, n payouts, first-pass session, first-payout session, last status, fees)"""
    d = s; bought = 0; total = 0.0; npay = 0; fpass = -1; fpay = -1; st = 2
    while d < dend:
        bought += 1
        st, pay, n, dp, dfp, dst = attempt(d, dend, pl, has, nbars, best, worst, pnl, cal, keep, risk1, szp)
        total += pay; npay += n
        if fpass < 0 and dp >= 0: fpass = dp
        if fpay < 0 and dfp >= 0: fpay = dfp
        if not restart or st in (2, 3, 4):
            break
        d = dst + 1
    return bought, total, npay, fpass, fpay, st, bought * fee


# ---------------------------------------------------------------------------------------- driver
def build():
    D = data1m.build(); P = M.prep(D)
    arr = [P[k] for k in ("O", "H", "L", "C", "VW", "atr", "d_open", "pc", "on_h", "on_l", "pdh", "pdl", "F")]
    return D, P, arr


def paths(p, P, arr, cap=None):
    S = len(P["years"])
    has = np.zeros(S, np.bool_); pnl = np.zeros(S); nbars = np.zeros(S, np.int64)
    best = np.zeros((S, NB)); worst = np.zeros((S, NB))
    trade_paths(np.array(p, float), *arr, np.ones(S), has, pnl, nbars, best, worst)
    if cap is not None:                                        # skip sessions whose ONE-contract stop risk exceeds the cap
        risk = p[11] * P["atr"] * 2.0
        has &= risk <= cap
    return has, pnl, nbars, best, worst


def cal_days(D):
    return (pd.DatetimeIndex(D["days"]).normalize() - pd.Timestamp("2000-01-01")).days.values.astype(np.int64)


def run_plan(pl, tp, cal, starts, H, keep=True, restart=False, fee=EVAL_FEE, risk1=None, frac=0.0, kmax=30.0):
    has, pnl, nbars, best, worst = tp
    S = len(has); out = []
    risk1 = np.ones(S) if risk1 is None else risk1
    szp = np.array([frac, kmax], float); plv = np.array(pl, float)
    for s in starts:
        dend = min(s + H, S)
        out.append(life(int(s), int(dend), plv, has, nbars, best, worst, pnl, cal, keep, restart, fee, risk1, szp))
    return out


def summarize(res, label, starts):
    b = np.array([r[0] for r in res]); pay = np.array([r[1] for r in res]); n = np.array([r[2] for r in res]); fp = np.array([r[3] for r in res]); fy = np.array([r[4] for r in res])
    st = np.array([r[5] for r in res]); fees = np.array([r[6] for r in res])
    net = pay - fees
    passed = fp >= 0; paid = n > 0
    return dict(label=label, n=len(res), evals=b.mean(), passed=100 * passed.mean(), paid=100 * paid.mean(), pay_med=np.median(pay), pay_avg=pay.mean(),
                net_med=np.median(net), net_avg=net.mean(), net_p10=np.percentile(net, 10), net_p90=np.percentile(net, 90), npay=n.mean(),
                blown_eval=100 * (st == 0).mean(), blown_fund=100 * (st == 1).mean(), inact=100 * (st == 5).mean(), alive=100 * np.isin(st, (2, 3, 4)).mean(),
                d_pass=np.median((fp - starts)[passed]) if passed.any() else np.nan, d_pay=np.median((fy - starts)[paid]) if paid.any() else np.nan)


def fmt(s):
    return ("  %-30s n=%4d | eval pass %5.1f%% | ever paid %5.1f%% | payouts/acct $%6.0f median $%6.0f avg | net of fee(s) median $%6.0f avg $%6.0f [p10 $%6.0f p90 $%6.0f] | "
            "evals bought %.2f | sessions to pass %s / to 1st payout %s | end: evalbreach %4.1f%% fundbreach %4.1f%% inactive %4.1f%% alive %4.1f%%") % (
        s["label"], s["n"], s["passed"], s["paid"], s["pay_med"], s["pay_avg"], s["net_med"], s["net_avg"], s["net_p10"], s["net_p90"], s["evals"],
        "%.0f" % s["d_pass"], "%.0f" % s["d_pay"], s["blown_eval"], s["blown_fund"], s["inact"], s["alive"])


def scaled(tp, c):
    """contracts per session c[d] (0 = skip): P&L and open-P&L paths scale linearly"""
    has, pnl, nbars, best, worst = tp
    c = np.asarray(c, float)
    return (has & (c > 0), pnl * c, nbars, best * c[:, None], worst * c[:, None])


def contracts_for(p, P, budget, kmax=30):
    risk1 = p[11] * P["atr"] * 2.0 + 1.5                        # one MNQ's stop risk incl. the stop's tick of slippage and fees
    return np.clip(np.floor(budget / np.maximum(risk1, 1.0)), 0, kmax)


def main():
    D, P, arr = build(); yrs = P["years"]; cal = cal_days(D); S = len(yrs)
    A = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0]       # candidate A (gap>+0.15%, long, 5m close > 45m opening range, stop 0.25 ATR, hold to 15:55)
    tpA = paths(A, P, arr)
    has, pnl, nbars, best, worst = tpA
    R = np.full((1, S), np.nan); M.run_batch(np.array([A], float), *arr, np.ones((1, S)), R)
    chk = np.nanmax(np.abs(np.where(has, pnl, np.nan) - np.where(has, R[0] * A[11] * P["atr"] * 2.0, np.nan)))
    print("kernel check: max |$ difference| vs miner100k.run_cfg over %d trades = %.2e" % (has.sum(), chk)); assert chk < 1e-6 and (has == ~np.isnan(R[0])).all()
    ok = all(worst[d, :nbars[d]].min() <= pnl[d] + 1e-6 and best[d, :nbars[d]].max() >= pnl[d] - 1e-6 for d in np.where(has)[0])
    print("path check: every trade's open-P&L path brackets its final P&L:", ok); assert ok
    last = lambda H: np.where(np.arange(S) + H <= S)[0]
    print("max open drawdown of the closed-trade equity curve at 1 MNQ (all 590 trades): $%.0f ; worst single trade $%.0f ; worst intraday open loss $%.0f" % (
        (np.maximum.accumulate(np.cumsum(pnl[has])) - np.cumsum(pnl[has])).max(), pnl[has].min(), -min(worst[d, :nbars[d]].min() for d in np.where(has)[0])))

    def periods(H):
        ix = last(H)
        return {"all history": ix, "train+validate starts (<=2023)": ix[yrs[ix] <= 2023], "HOLDOUT starts (2024+)": ix[yrs[ix] >= 2024]}

    print("\n==== 1. candidate A at 1 MNQ on each OFFICIAL plan, by how long the account is allowed to run (one eval purchase, no resets) ====")
    for H, hn in ((252, "1 year"), (504, "2 years"), (756, "3 years")):
        for pn, pl in PLANS.items():
            print(" [%s] horizon %s" % (pn, hn))
            for per, st in periods(H).items():
                if len(st) < 30: continue
                print(fmt(summarize(run_plan(pl, tpA, cal, st, H), per, np.asarray(st))))

    print("\n==== 2. position size (Rapid 25K official): fixed N MNQ, or size each trade so its STOP loss uses at most FRAC of the cushion above the trailing floor ====")
    pl = PLANS["Rapid 25K (intraday funded)"]; risk1 = A[11] * P["atr"] * 2.0 + 1.5
    for H, hn in ((504, "2 years"), (756, "3 years")):
        print(" -- horizon %s" % hn)
        for nm, fr, fixed in (("fixed 1 MNQ", 0.0, 1), ("fixed 2 MNQ", 0.0, 2), ("fixed 3 MNQ", 0.0, 3), ("cushion x 0.15", 0.15, 0), ("cushion x 0.25", 0.25, 0),
                              ("cushion x 0.35", 0.35, 0), ("cushion x 0.50", 0.50, 0), ("cushion x 0.75", 0.75, 0)):
            tp = scaled(tpA, np.full(S, fixed, float)) if fixed else tpA
            for per, st in periods(H).items():
                if len(st) < 30 or per.startswith("train"): continue
                print(fmt(summarize(run_plan(pl, tp, cal, st, H, risk1=risk1, frac=fr), "%s | %s" % (nm, per.split(" (")[0]), np.asarray(st))))

    print("\n==== 3. sensitivity (Rapid 25K official, 1 MNQ, 2-year horizon, holdout starts) ====")
    st = periods(504)["HOLDOUT starts (2024+)"]
    base = list(PLANS["Rapid 25K (intraday funded)"])
    for nm, pl, keep, fee in (("official rules", base, True, EVAL_FEE), ("breach tested on the close only", base[:16] + [1], True, EVAL_FEE),
                              ("STRICT 7-day inactivity (no keep-alive trade)", base, False, EVAL_FEE), ("fee $0 (payout only)", base, True, 0.0), ("fee $200", base, True, 200.0)):
        print(fmt(summarize(run_plan(pl, tpA, cal, st, 504, keep=keep, fee=fee), nm, np.asarray(st))))


if __name__ == "__main__":
    main()
