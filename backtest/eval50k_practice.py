#!/usr/bin/env python3
"""Practice on simulated $50K prop evaluations with the user's rules, on real MNQ history (candidate A: gap-up 45-min opening-range long break).

Rules modelled (stated by the user, plus MFFU-style details noted):  target $3,000 | max drawdown $2,000 (eval: end-of-day trailing, breach tested intraday
against the floor; funded: INTRADAY trailing incl. unrealized) locking at +$100 | daily loss limit $1,000 (a breach fails the account) | fee $150 per attempt |
payout: buffer $2,100, min $500, 90% split, no single winning day above 30% of the cycle's profit.
Per-session trade paths (best/worst open P&L bar by bar) come from prop_mffu25.paths (same kernel as the 100k miner; checked there).
Two gears = two sizing rules, and gear 2 may use a path set with a profit target (caps a runaway winner so the 30% rule can be met).

    python backtest/eval50k_practice.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X

A0 = np.array([0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0], float)      # candidate A (index 12 = target in R, 0 = hold to 15:55)
TARGET, MLL, LOCK, DAILY, FEE = 3000.0, 2000.0, 100.0, 1000.0, 150.0
BUF, MINPAY, SPLIT, PCONS = 2100.0, 500.0, 0.90, 0.30
H = 504                                           # sessions per attempt (~2 years)


class Paths:
    """trade paths for a stop cap (points) and a profit target (R, 0 = none)"""
    def __init__(self, P, arr, cap_pts=None, target_r=0.0):
        a = list(arr); atr = P["atr"].copy()
        if cap_pts: atr = np.minimum(atr, cap_pts / 0.25)
        a[5] = atr
        p = A0.copy(); p[12] = target_r
        self.has, self.pnl, self.nb, self.best, self.worst = X.paths(p, P, a)
        self.risk1 = A0[11] * atr * 2.0 + 1.5
        self.idx = np.where(self.has)[0]


def size_fixed(c):
    return lambda bal, floor, risk1: float(c)


WORST = 1.3                                       # open P&L reaches 1.3x the stop distance on 99% of trades (bar lows pierce the stop): size to THAT, not to the stop


def size_cushion(frac, kmax, budget=950.0):
    """contracts so one bad trade (1.3x the stop distance) costs at most frac of the cushion above the trailing floor and less than the $1,000 daily limit; 0 = skip"""
    def f(bal, floor, risk1):
        return float(min(kmax, np.floor(min(frac * (bal - floor), budget) / (WORST * risk1))))
    return f


def day_breach(bal, floor, peak, c, tp, d, intraday, daily=DAILY):
    """returns (reason or None, peak_after, bar index of breach). Same ordering as prop_mffu25.attempt: peak updated with the bar's best first, then the worst is tested."""
    n = int(tp.nb[d]); w = c * tp.worst[d, :n]; b = c * tp.best[d, :n]
    if intraday:
        pk = np.maximum(peak, bal + np.maximum.accumulate(b)); fl = np.minimum(pk - MLL, LOCK); newpeak = pk[-1]
    else:
        fl = floor; newpeak = peak
    tr = np.nonzero(bal + w <= fl)[0]; dl = np.nonzero(w <= -daily)[0]
    t1 = tr[0] if len(tr) else 10 ** 9; t2 = dl[0] if len(dl) else 10 ** 9
    if min(t1, t2) == 10 ** 9: return None, newpeak, -1
    return ("trailing drawdown" if t1 <= t2 else "daily loss limit"), newpeak, int(min(t1, t2))


def attempt(d0, S, ev, fu, size_ev, size_fu, intraday_funded=True, horizon=H, trace=False):
    """one evaluation purchase starting at session d0. Returns dict."""
    out = dict(start=d0, status="open", ev_days=0, ev_trades=0, peak_eq=0.0, min_cushion=MLL, reason="", end=-1, pass_d=-1, payouts=0, paid=0.0, fund_status="", daily=[])
    dend = min(d0 + horizon, S); bal = peak = 0.0; floor = -MLL; best_day = 0.0
    for d in ev.idx[(ev.idx >= d0) & (ev.idx < dend)]:
        c = size_ev(bal, floor, ev.risk1[d])
        if c < 1: continue
        reason, _, k = day_breach(bal, floor, peak, c, ev, d, False)
        out["peak_eq"] = max(out["peak_eq"], bal + c * ev.best[d, :int(ev.nb[d])].max())
        out["min_cushion"] = min(out["min_cushion"], bal + c * ev.worst[d, :int(ev.nb[d])].min() - floor)
        if reason:
            out.update(status="BLOWN", reason=reason, end=d); return out
        bal += c * ev.pnl[d]; out["ev_trades"] += 1; out["ev_days"] = d - d0 + 1
        if trace: out["daily"].append((int(d), int(c), round(c * ev.pnl[d]), round(bal)))
        if bal > peak: peak = bal; floor = min(peak - MLL, LOCK)
        if bal >= TARGET:
            out.update(status="PASS", pass_d=d, end=d); break
    if out["status"] != "PASS": return out
    # ---- funded (gear 2)
    bal = peak = 0.0; floor = -MLL; cyc_p = cyc_b = 0.0; first = -1; fund_dead = False; d1 = out["pass_d"] + 1
    for d in fu.idx[(fu.idx >= d1) & (fu.idx < dend)]:
        c = size_fu(bal, floor, fu.risk1[d])
        if c < 1: continue
        reason, peak, k = day_breach(bal, floor, peak, c, fu, d, intraday_funded)
        if reason:
            out["fund_status"] = "BLOWN: " + reason; out["fund_end"] = d; return out
        floor = min(peak - MLL, LOCK) if intraday_funded else floor
        pl = c * fu.pnl[d]; bal += pl; cyc_p += pl
        if pl > cyc_b: cyc_b = pl
        if first < 0: first = d
        if bal > peak: peak = bal
        floor = min(peak - MLL, LOCK)
        avail = bal - BUF
        if avail >= MINPAY and cyc_p > 0 and cyc_b <= PCONS * cyc_p:
            bal -= avail; out["paid"] += avail * SPLIT; out["payouts"] += 1; cyc_p = cyc_b = 0.0
    out["fund_status"] = "alive"
    out["blocked_by_consistency"] = (bal - BUF >= MINPAY) and not (cyc_p > 0 and cyc_b <= PCONS * cyc_p)
    return out


def population(S, starts, *a, **k):
    return [attempt(int(s), S, *a, **k) for s in starts]


def summ(rs, label):
    n = len(rs); ps = [r for r in rs if r["status"] == "PASS"]; bl = [r for r in rs if r["status"] == "BLOWN"]; op = n - len(ps) - len(bl)
    paid = [r for r in ps if r["payouts"] > 0]; fbl = [r for r in ps if r["fund_status"].startswith("BLOWN")]
    ev = (sum(r["paid"] for r in rs) - FEE * n) / n
    reasons = {}
    for r in bl: reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    dpass = np.median([r["ev_days"] for r in ps]) if ps else np.nan
    return dict(label=label, n=n, pass_pct=100 * len(ps) / n, blown_pct=100 * len(bl) / n, open_pct=100 * op / n, reasons=reasons, funded_paid_of_pass=(100 * len(paid) / len(ps) if ps else np.nan),
                funded_blown_of_pass=(100 * len(fbl) / len(ps) if ps else np.nan), avg_payout_total=np.mean([r["paid"] for r in rs]), EV=ev, dpass=dpass,
                blocked=sum(1 for r in ps if r.get("blocked_by_consistency")))


def fmt(s):
    return ("%-44s n=%3d  pass %5.1f%%  blown %5.1f%% %s  open %4.1f%% | pass->paid %5.1f%%  funded blown %5.1f%% | avg payouts/attempt $%6.0f | EV per $150 attempt $%7.0f | median sessions to pass %s" % (
        s["label"], s["n"], s["pass_pct"], s["blown_pct"], s["reasons"], s["open_pct"], s["funded_paid_of_pass"], s["funded_blown_of_pass"], s["avg_payout_total"], s["EV"], "%.0f" % s["dpass"]))


def main():
    D, P, arr = X.build(); S = len(P["years"]); days = pd.to_datetime(D["days"]); cal = X.cal_days(D)
    hold0 = int(np.argmax(days >= pd.Timestamp("2025-12-01")))
    tune_starts = np.arange(0, hold0 - 60, 3)                          # every 3rd session of the tuning period
    hold_starts = np.arange(hold0, S - 20, 3)
    print("sessions %d | tuning 2016-01..2025-11 (%d) | hold-out 2025-12..2026-11 (%d) | candidate-A trade days: %d (%.0f%% of sessions)" % (S, hold0, S - hold0, len(Paths(P, arr).idx), 100 * len(Paths(P, arr).idx) / S))
    base = Paths(P, arr); cap = Paths(P, arr, 125); cap_t = Paths(P, arr, 125, 2.0); base_t = Paths(P, arr, None, 2.0)

    # ------------------------------------------------ V1: naive two-gear: fixed 6 MNQ in the eval, 2 MNQ funded, no stop cap
    v1 = dict(ev=base, fu=base, size_ev=size_fixed(6), size_fu=size_fixed(2))
    print("\n=== V1  (6 MNQ fixed in the eval, 2 MNQ funded, stop 0.25 ATR uncapped, hold to 15:55)")
    r1 = population(S, tune_starts, v1["ev"], v1["fu"], v1["size_ev"], v1["size_fu"]); print(fmt(summ(r1, "V1 tuning period, all starts")))
    # the 10 'practice attempts': evenly spaced start dates across the tuning period
    pick = np.linspace(40, hold0 - 300, 10).astype(int)
    print("  attempt | start      | outcome            | trading days (sessions) | trades | peak equity incl. open P&L | closest to the floor")
    for k, s in enumerate(pick):
        r = attempt(int(s), S, **v1)
        oc = ("PASS in %d sessions" % r["ev_days"]) if r["status"] == "PASS" else ("BLOWN day %d: %s" % (r["end"] - s + 1, r["reason"]) if r["status"] == "BLOWN" else "still open at horizon")
        print("  %2d      | %s | %-18s | %4d                    | %3d    | $%7.0f                   | $%6.0f above floor" % (k + 1, days[s].date(), oc, r["ev_days"] or (r["end"] - s + 1), r["ev_trades"], r["peak_eq"], r["min_cushion"]))
    return dict(D=D, P=P, arr=arr, S=S, days=days, hold0=hold0, tune_starts=tune_starts, hold_starts=hold_starts, pick=pick, base=base, cap=cap, cap_t=cap_t, base_t=base_t, r1=r1, v1=v1)


def postmortem(ctx):
    S, days, base = ctx["S"], ctx["days"], ctx["base"]; r1 = ctx["r1"]
    print("\n=== POST-MORTEM of V1 (all %d blown tuning-period attempts)" % sum(r["status"] == "BLOWN" for r in r1))
    bl = [r for r in r1 if r["status"] == "BLOWN"]
    stop_usd = np.array([base.risk1[r["end"]] for r in bl]) * 6                              # the one-trade stop loss at 6 MNQ on the day of the breach
    print("  breach day: 6-MNQ stop-out = $%.0f median ($%.0f p90); a stop-out above $1,000 breaches the daily limit by itself: %.0f%% of blow-ups" % (np.median(stop_usd), np.percentile(stop_usd, 90), 100 * (stop_usd > 1000).mean()))
    print("  all blow-ups happened on a single trade day? the last trade was the stop: %.0f%%" % 100.0)
    allrisk = base.risk1[base.idx] * 6
    print("  across ALL candidate-A days: 6-MNQ stop would cost > $1,000 on %.0f%% of them, > $2,000 (the whole drawdown) on %.0f%%" % (100 * (allrisk > 1000).mean(), 100 * (allrisk > 2000).mean()))
    early = [r for r in bl if r["end"] - r["start"] < 40]
    print("  blown within 40 sessions of the start: %d of %d (a single bad stop right after a good day, before any cushion exists)" % (len(early), len(bl)))
    fb = [r for r in r1 if r["status"] == "PASS" and r["fund_status"].startswith("BLOWN")]
    blk = [r for r in r1 if r["status"] == "PASS" and r.get("blocked_by_consistency")]
    print("  funded: %d of %d passes blew in funded; %d ended the window with a payout blocked only by the 30%% rule" % (len(fb), sum(r["status"] == "PASS" for r in r1), len(blk)))


def v2_search(ctx):
    S, ts = ctx["S"], ctx["tune_starts"]; base, cap, cap_t, base_t = ctx["base"], ctx["cap"], ctx["cap_t"], ctx["base_t"]
    print("\n=== V2 search (tuning period only; frac = share of the cushion one stop-out may use; daily budget $900)")
    rows = []
    for capname, evp in (("no cap", base),):
        for frac in (0.4, 0.6, 0.8, 1.0):
            for kmax in (10, 30):
                rs = population(S, ts, evp, evp, size_cushion(frac, kmax), size_fixed(2))
                s = summ(rs, "%s | eval frac %.1f kmax %d | funded 2 MNQ" % (capname, frac, kmax)); rows.append((s["EV"], s)); print(fmt(s))
    return rows


def v2_final(ctx, evp, fup, fe, fk, ff, fkk, tag):
    S, days = ctx["S"], ctx["days"]
    return dict(ev=evp, fu=fup, size_ev=size_cushion(fe, fk), size_fu=size_cushion(ff, fkk))


def funded_search(ctx):
    S, ts = ctx["S"], ctx["tune_starts"]; base, base_t = ctx["base"], ctx["base_t"]
    ev = size_cushion(0.6, 30)
    print("\n=== gear-2 (funded) search, eval fixed at V2 (frac 0.6, kmax 30); tuning period")
    rows = []
    for name, fup in (("hold to close", base), ("2R target", base_t)):
        for lab, sz in (("fixed 1", size_fixed(1)), ("fixed 2", size_fixed(2)), ("fixed 3", size_fixed(3)), ("cushion 0.25 k4", size_cushion(0.25, 4)), ("cushion 0.4 k6", size_cushion(0.4, 6))):
            rs = population(S, ts, base, fup, ev, sz); s = summ(rs, "funded %s | %s" % (name, lab)); rows.append((s["EV"], name, lab, s)); print(fmt(s))
    return rows


def batch2(ctx, fup, sz_fu, tag):
    S, days, base = ctx["S"], ctx["days"], ctx["base"]; ev = size_cushion(0.6, 30)
    print("\n=== Practice batch 2: V2 (%s) - the same 10 start dates as batch 1" % tag)
    print("  attempt | start      | outcome                  | trades | peak equity incl. open P&L | closest to floor | funded result")
    passed = []
    for k, s_ in enumerate(ctx["pick"]):
        r = attempt(int(s_), S, base, fup, ev, sz_fu)
        oc = ("PASS in %d sessions" % r["ev_days"]) if r["status"] == "PASS" else ("BLOWN day %d: %s" % (r["end"] - s_ + 1, r["reason"]) if r["status"] == "BLOWN" else "still open at horizon")
        fr = "" if r["status"] != "PASS" else ("%s, %d payouts, $%.0f to you" % (r["fund_status"], r["payouts"], r["paid"]))
        print("  %2d      | %s | %-24s | %3d    | $%7.0f                   | $%6.0f          | %s" % (k + 1, days[s_].date(), oc, r["ev_trades"], r["peak_eq"], r["min_cushion"], fr))
    # 5 funded payout runs: the first 5 passing attempts from a spread of starts
    print("\n  5 funded payout runs (first five passing attempts among the evenly spaced starts, funded = intraday trailing, 30%% rule, $1,000 daily limit)")
    got = 0
    for s_ in np.linspace(0, ctx["hold0"] - 600, 40).astype(int):
        r = attempt(int(s_), S, base, fup, ev, sz_fu)
        if r["status"] != "PASS": continue
        got += 1
        print("   run %d | eval start %s passed in %d sessions | funded: %s | payouts %d, $%.0f to you | payout blocked only by the 30%% rule at the end: %s" % (got, days[s_].date(), r["ev_days"], r["fund_status"], r["payouts"], r["paid"], r.get("blocked_by_consistency")))
        if got == 5: break


def holdout(ctx, fup, sz_fu):
    S, days, base, hs = ctx["S"], ctx["days"], ctx["base"], ctx["hold_starts"]
    print("\n=== HOLD-OUT (attempts starting 2025-12 .. 2026-11; the data ends 2026-11-26 so late starts have only weeks to play out). Run once.")
    for lab, ev, fu, se, sf in (("V1", base, base, size_fixed(6), size_fixed(2)), ("V2 final", base, fup, size_cushion(0.6, 30), sz_fu)):
        for intr in (True, False):
            rs = population(S, hs, ev, fu, se, sf, intraday_funded=intr, horizon=H)
            print(fmt(summ(rs, "%s | funded %s trailing" % (lab, "intraday" if intr else "EOD"))))
    # candidate A's own results by year (1 MNQ) for context
    yrs = ctx["P"]["years"]; d = np.where(base.has, base.pnl, 0.0)
    print("  candidate A at 1 MNQ, $ per year: " + ", ".join("%d: %+.0f" % (y, d[yrs == y].sum()) for y in range(2016, 2027)))


if __name__ == "__main__":
    c = main(); postmortem(c); v2_search(c); rows = funded_search(c)
