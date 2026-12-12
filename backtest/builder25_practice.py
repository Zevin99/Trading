#!/usr/bin/env python3
"""MyFundedFutures $25K BUILDER plan practice: simulated evaluations and sim-funded payout cycles on real MNQ history (candidate A family).

Rules modelled exactly as given: eval target $1,500 (min 1 day, no consistency) | $1,000 EOD trailing floor, locks at +$100, breach tested bar by bar against the
floor in force | daily loss $600 SOFT pause (the position is closed and trading stops for the session; not a breach) | max 20 micros |
sim funded: starts at $0, same floor | payout needs balance >= $1,100 buffer + $250 | 2 trading days per cycle | best day <= 50% of the cycle's profit |
max $1,000 per payout, 80% to you, max 5 payouts | fee per attempt: $150 (your placeholder said $100-150).
Assumptions: a flat 'keep-alive' trade avoids the 7-day inactivity close (candidate A trades ~21% of sessions); open P&L is taken at the bar extreme (conservative).
    python backtest/builder25_practice.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X
from eval50k_practice import Paths, size_fixed

TARGET, MLL, LOCK, PAUSE, FEE = 1500.0, 1000.0, 100.0, 600.0, 150.0
BUF, NET1, NETN, CAP, SPLIT, PCONS, MINDAYS, MAXPAY = 1100.0, 250.0, 250.0, 1000.0, 0.80, 0.50, 2, 5
KMAX, WORST, H = 20, 1.3, 504


def sizer(frac, kmax=KMAX, budget=540.0):
    """contracts so one bad trade (1.3x the stop distance) costs at most frac of the cushion over the floor and stays under the $600 pause"""
    return lambda bal, floor, risk1: float(min(kmax, np.floor(min(frac * (bal - floor), budget) / (WORST * risk1))))


def day(bal, floor, c, tp, d):
    """one trading day at c contracts. Returns (pnl, breached). The soft pause closes the day at -$600 (assumed no recovery)."""
    n = int(tp.nb[d]); w = c * tp.worst[d, :n]
    tr = np.nonzero(bal + w <= floor)[0]; ps = np.nonzero(w <= -PAUSE)[0]
    t1 = tr[0] if len(tr) else 10 ** 9; t2 = ps[0] if len(ps) else 10 ** 9
    if t1 < 10 ** 9 and t1 <= t2: return 0.0, True
    if t2 < 10 ** 9: return -PAUSE, False
    return c * tp.pnl[d], False


def attempt(d0, S, ev, fu, size_ev, size_fu, horizon=H, log=False):
    o = dict(start=d0, status="open", days=0, trades=0, peak=0.0, final=0.0, reason="", end=-1, pass_d=-1, payouts=0, paid=0.0, cycles=[], fund="", pauses=0)
    dend = min(d0 + horizon, S); bal = peak = 0.0; floor = -MLL
    for d in ev.idx[(ev.idx >= d0) & (ev.idx < dend)]:
        c = size_ev(bal, floor, ev.risk1[d])
        if c < 1: continue
        pl, dead = day(bal, floor, c, ev, d)
        if dead: o.update(status="BLOWN", reason="EOD floor breached intraday (day %d)" % (d - d0 + 1), end=d, final=bal); return o
        if pl == -PAUSE: o["pauses"] += 1
        bal += pl; o["trades"] += 1; o["days"] = d - d0 + 1
        if bal > peak: peak = bal; floor = min(peak - MLL, LOCK)
        o["peak"] = peak; o["final"] = bal
        if bal >= TARGET: o.update(status="PASS", pass_d=d, end=d); break
    if o["status"] != "PASS": return o
    bal = peak = 0.0; floor = -MLL; cyc_p = cyc_b = 0.0; cyc_d = 0; after = 0.0; start_bal = 0.0; first = -1
    for d in fu.idx[(fu.idx > o["pass_d"]) & (fu.idx < dend)]:
        c = size_fu(bal, floor, fu.risk1[d])
        if c < 1: continue
        pl, dead = day(bal, floor, c, fu, d)
        if dead: o["fund"] = "BLOWN day %d of funded" % (d - o["pass_d"]); return o
        bal += pl; cyc_p += pl; cyc_d += 1
        if pl > cyc_b: cyc_b = pl
        if first < 0: first = d
        if bal > peak: peak = bal; floor = min(peak - MLL, LOCK)
        avail = bal - BUF
        need = avail if o["payouts"] == 0 else bal - after
        if avail >= 250.0 and need >= (NET1 if o["payouts"] == 0 else NETN) and cyc_d >= MINDAYS and cyc_p > 0 and cyc_b <= PCONS * cyc_p:
            pay = min(avail, CAP); o["cycles"].append((cyc_d, round(bal), round(avail), round(pay), round(100 * cyc_b / cyc_p), round(pay * SPLIT)))
            bal -= pay; after = bal; o["paid"] += pay * SPLIT; o["payouts"] += 1; cyc_p = cyc_b = 0.0; cyc_d = 0
            if o["payouts"] >= MAXPAY: o["fund"] = "5 payouts done"; return o
    o["blocked"] = (bal - BUF >= 250.0) and not (cyc_p > 0 and cyc_b <= PCONS * cyc_p)
    o["fund"] = "alive"; o["fbal"] = bal
    return o


def pop(S, starts, *a, **k): return [attempt(int(s), S, *a, **k) for s in starts]


def summ(rs, label):
    n = len(rs); ps = [r for r in rs if r["status"] == "PASS"]; bl = [r for r in rs if r["status"] == "BLOWN"]
    paid = [r for r in ps if r["payouts"] > 0]; fb = [r for r in ps if r["fund"].startswith("BLOWN")]
    pay = np.array([r["paid"] for r in rs]); first = [r["pass_d"] - r["start"] for r in ps]
    return dict(label=label, n=n, pas=100 * len(ps) / n, blown=100 * len(bl) / n, openp=100 * (n - len(ps) - len(bl)) / n, paid=100 * len(paid) / max(1, len(ps)),
                fblown=100 * len(fb) / max(1, len(ps)), pay=pay.mean(), ev=pay.mean() - FEE, p10=np.percentile(pay - FEE, 10), med=np.median(pay - FEE), dpass=np.median(first) if first else np.nan,
                npay=np.mean([r["payouts"] for r in ps]) if ps else 0, blocked=sum(1 for r in ps if r.get("blocked")))


def fmt(s):
    return "%-40s n=%3d | pass %5.1f%% blown %5.1f%% open %4.1f%% | passed->paid %5.1f%% funded-blown %4.1f%% payouts/pass %.2f | payouts/attempt $%5.0f  EV/$150 $%6.0f  [median $%5.0f p10 $%5.0f] | sessions to pass %s" % (
        s["label"], s["n"], s["pas"], s["blown"], s["openp"], s["paid"], s["fblown"], s["npay"], s["pay"], s["ev"], s["med"], s["p10"], "%.0f" % s["dpass"])


def table(S, days, picks, ev, fu, se, sf):
    print("| # | start | sessions | peak EOD equity | final P&L | outcome |\n|---|---|---|---|---|---|")
    for k, s in enumerate(picks):
        r = attempt(int(s), S, ev, fu, se, sf)
        oc = "PASS" if r["status"] == "PASS" else ("BLOWN: " + r["reason"] if r["status"] == "BLOWN" else "still open at 2y")
        print("| %d | %s | %d | $%.0f | %+.0f | %s |" % (k + 1, days[s].date(), (r["end"] - s + 1) if r["end"] >= 0 else H, r["peak"], r["final"], oc))


def main():
    D, P, arr = X.build(); S = len(P["years"]); days = pd.to_datetime(D["days"]); hold0 = int(np.argmax(days >= pd.Timestamp("2025-12-01")))
    ts = np.arange(0, hold0 - 60, 3); hs = np.arange(hold0, S - 20, 3); base = Paths(P, arr); base_t = Paths(P, arr, None, 2.0)
    picks = np.linspace(40, hold0 - 300, 10).astype(int)
    print("tuning sessions %d | hold-out %d | candidate-A days %d | one MNQ stop = $%.0f median ($%.0f p90)" % (hold0, S - hold0, len(base.idx), np.median(base.risk1[base.idx]), np.percentile(base.risk1[base.idx], 90)))
    print("\n##### V1: Gear 1 = fixed 10 MNQ, Gear 2 = fixed 4 MNQ, hold to 15:55")
    v1 = (base, base, size_fixed(10), size_fixed(4)); print(fmt(summ(pop(S, ts, *v1), "V1 tuning, all starts")))
    table(S, days, picks, *v1)
    r1 = [r for r in pop(S, ts, *v1) if r["status"] == "BLOWN"]
    print("\nV1 post-mortem: %d blow-ups; one-trade stop at 10 MNQ on those days: median $%.0f, > $600 pause on %.0f%% of ALL candidate-A days, > $1,000 on %.0f%%" % (
        len(r1), np.median([base.risk1[r["end"]] * 10 for r in r1]), 100 * (base.risk1[base.idx] * 10 > 600).mean(), 100 * (base.risk1[base.idx] * 10 > 1000).mean()))
    print("\n##### V2 search, Gear 1 (eval) - tuning period only")
    rows = []
    for frac in (0.3, 0.45, 0.6, 0.8, 1.0):
        for km in (10, 20):
            s = summ(pop(S, ts, base, base, sizer(frac, km), size_fixed(2)), "eval frac %.2f kmax %d | funded 2" % (frac, km)); rows.append(s); print(fmt(s))
    print("\n##### Gear 2 (funded) search with eval frac 0.6/kmax 20")
    for nm, fup in (("hold", base), ("2R target", base_t)):
        for lab, sz in (("1", size_fixed(1)), ("2", size_fixed(2)), ("3", size_fixed(3)), ("4", size_fixed(4)), ("cushion .3 k4", sizer(0.3, 4)), ("cushion .5 k6", sizer(0.5, 6))):
            print(fmt(summ(pop(S, ts, base, fup, sizer(0.6, 20), sz), "funded %s %s" % (nm, lab))))
    return dict(P=P, arr=arr, S=S, days=days, hold0=hold0, ts=ts, hs=hs, base=base, base_t=base_t, picks=picks)


def final(c):
    S, days, base, ts, hs, picks, hold0 = c["S"], c["days"], c["base"], c["ts"], c["hs"], c["picks"], c["hold0"]
    v2 = (base, base, sizer(0.6, 10), size_fixed(1))
    print("\n##### PRACTICE BATCH 2 - V2 (Gear 1: cushion sizing frac 0.6, max 10 MNQ; Gear 2: 1 MNQ) - same 10 start dates")
    table(S, days, picks, *v2)
    allr = pop(S, ts, *v2); print(fmt(summ(allr, "V2 tuning, all starts")))
    print("\n##### 5 SIM-FUNDED PAYOUT CYCLES (V2 Gear 2 = 1 MNQ, from passing evaluations)")
    print("| cycle | funded trading days | balance at payout | above $1,100 buffer | payout (cap $1,000) | best day % of cycle profit | to you (80%) |\n|---|---|---|---|---|---|---|")
    got = 0
    for r in allr:
        if r["status"] == "PASS" and len(r["cycles"]) >= 5:
            for k, cy in enumerate(r["cycles"][:5]): print("| %d | %d | $%d | $%d | $%d | %d%% | $%d |" % ((k + 1,) + cy))
            print("(one account, eval start %s, five consecutive payouts)" % days[r["start"]].date()); got = 1; break
    if not got: print("no single account reached five payouts in the window")
    print("\nfunded outcome across ALL passes (tuning): see 'passed->paid' and 'funded-blown' above; cycles per pass histogram:", np.bincount([len(r["cycles"]) for r in allr if r["status"] == "PASS"]))
    print("\n##### HOLD-OUT (starts 2025-12..2026-11), run once")
    v1 = (base, base, size_fixed(10), size_fixed(4))
    for lab, v in (("V1", v1), ("V2", v2)): print(fmt(summ(pop(S, hs, *v), lab + " hold-out")))
    cap = Paths(c["P"], c["arr"], 125)                      # V2c = V2 + stop capped at 125 points (ATR doubled in 2026: 0.25 ATR = $443 per MNQ)
    v2c = (cap, cap, sizer(0.6, 10), size_fixed(1))
    print(fmt(summ(pop(S, ts, *v2c), "V2c tuning (stop cap 125pt)"))); print(fmt(summ(pop(S, hs, *v2c), "V2c hold-out (stop cap 125pt)")))
    for k in (2,):
        print(fmt(summ(pop(S, hs, cap, cap, sizer(0.6, 10), size_fixed(k)), "V2c hold-out, funded %d MNQ" % k)))
    print("  trades in the hold-out year: %d of %d sessions; stop in points last 60 sessions median %.0f (uncapped) / %.0f (capped)" % (base.has[hold0:].sum(), S - hold0, np.median(base.risk1[-60:][base.has[-60:]] if base.has[-60:].any() else [0]), np.median(cap.risk1[-60:][cap.has[-60:]] if cap.has[-60:].any() else [0])))
    hr = pop(S, hs, *v2); print("  hold-out V2 outcomes by start month:", end=" ")
    import collections; cnt = collections.Counter((days[r["start"]].strftime("%Y-%m"), r["status"]) for r in hr)
    print(", ".join("%s %s:%d" % (m, st, n) for (m, st), n in sorted(cnt.items())))


if __name__ == "__main__":
    c = main(); final(c)
