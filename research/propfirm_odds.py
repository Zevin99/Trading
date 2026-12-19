"""Volume spike breakout (5m, >=3x time-of-day volume, 30-bar breakout, follow, stop beyond the spike bar, 3R, after
10:30 ET) run through every prop-firm account: evaluation pass odds, funded survival and payouts, instant accounts.

Method: the strategy's real trades on 9 years of NQ (2017-2026, costs included) are replayed in order from a start on
every 5th session. Each trade carries its stop distance, worst open loss (MAE) and best open profit (MFE), so
intraday-trailing and static drawdowns are checked against open P&L, not just closed trades (adverse move assumed first).
Size: micros so one stop risks a share of the account's max drawdown (10%, 20% or 35%), capped by the contract limit;
a trade whose stop costs more than that on 1 micro is skipped.

MFFU rules: read from help.myfundedfutures.com on 2026-12-17. OTHER FIRMS: from memory, NOT verified (their sites
are blocked here) - check before buying.
"""
import math, sys, json
import numpy as np, pandas as pd

sys.argv = ["x"]
src = open("/home/user/Trading/research/volume_spike_breakout.py").read().split("GRID = dict")[0]
# per-trade detail: stop distance, MAE, MFE
src = src.replace("cache=True", "cache=False")
exec(src)


from numba import njit


@njit(cache=False)
def sim_detail(O, H, L, C, V, VN, ATR, SLOT, FIRST, LAST, mult, lb, tgt, w0, w1, fee, slip, DAYI, out):
    n = len(O); k = 0; pos = 0; entry = 0.0; stop = 0.0; target = 0.0; held = 0; tday = 0; sincefirst = 0
    mae = 0.0; mfe = 0.0; risk = 0.0
    for i in range(n):
        if FIRST[i]: tday = 0; sincefirst = 0
        else: sincefirst += 1
        if pos != 0:
            held += 1
            adv = (entry - L[i]) if pos == 1 else (H[i] - entry)
            fav = (H[i] - entry) if pos == 1 else (entry - L[i])
            closed = False; px = 0.0
            if (pos == 1 and L[i] <= stop) or (pos == -1 and H[i] >= stop):
                px = (min(O[i], stop) - slip) if pos == 1 else (max(O[i], stop) + slip); closed = True
                adv = max(adv, (entry - px) * pos)
            elif tgt > 0 and ((pos == 1 and H[i] >= target) or (pos == -1 and L[i] <= target)):
                px = target; closed = True; fav = max(fav, (target - entry) * pos)
            if adv > mae: mae = adv
            if fav > mfe: mfe = fav
            if not closed and (LAST[i] or held >= 60):
                px = C[i] - slip * pos; closed = True
            if closed:
                out[k, 0] = DAYI[i]; out[k, 1] = (px - entry) * pos - fee; out[k, 2] = risk; out[k, 3] = mae + fee; out[k, 4] = mfe
                k += 1; pos = 0
            continue
        lbe = lb if sincefirst >= lb else sincefirst
        if LAST[i] or tday >= 3 or lbe < 3 or SLOT[i] < w0 or SLOT[i] >= w1: continue
        vn = VN[i]
        if not (vn > 0) or V[i] < mult * vn: continue
        hh = -1e18; ll = 1e18
        for j in range(i - lbe, i):
            if H[j] > hh: hh = H[j]
            if L[j] < ll: ll = L[j]
        side = 0
        if C[i] > hh: side = 1
        elif C[i] < ll: side = -1
        if side == 0 or not (ATR[i] > 0): continue
        e = O[i + 1] + slip * side
        st = L[i] - 0.25 if side == 1 else H[i] + 0.25
        r = (e - st) * side
        if r <= 0.5: continue
        pos = side; entry = e; stop = st; held = -1; tday += 1; risk = r + slip + fee; mae = 0.0; mfe = 0.0
        target = e + side * tgt * r
    return k


import os
STRAT = os.environ.get("STRAT", "volspike")
if STRAT.startswith("ote"):
    # Pine "OTE Range + iFVG Entry", ported in ote_ifvg.py; flat before the 17:00 ET close for prop firms
    sys.path.insert(0, "/home/user/Trading/research")
    import ote_ifvg as OT
    kw = json.loads(os.environ.get("OTE_ARGS", "{}"))
    tr = OT.run(OT.load(), prop_flat=True, **kw)
    sess = (pd.to_datetime(tr.t_out).dt.tz_localize("UTC").dt.tz_convert("America/New_York") + pd.Timedelta(hours=7)).dt.normalize()
    allsess = (df.index.tz_convert("America/New_York") if df.index.tz is not None else df.index)
    days = np.array(sorted(set(pd.Timestamp(x) for x in pd.to_datetime(sess.dt.date.unique()))))
    full = pd.date_range(days[0], days[-1], freq="B")                 # every weekday is a session
    days = np.array([pd.Timestamp(x) for x in full])
    idx = {d.date(): i for i, d in enumerate(days)}
    T = np.column_stack([[idx.get(x.date(), -1) for x in sess], tr.pts.values, tr.risk.values, tr.mae.values, tr.mfe.values])
    T = T[T[:, 0] >= 0]
    k = len(T)
    OUT_TAG = "_" + STRAT
elif STRAT == "zonekiller":
    # the app's FVG Zone Killer, exactly as seeded in Prop Pimpin' (setup 5, 1-minute data)
    sys.path.insert(0, "/home/user/Trading/trade-desk")
    from engine import sim as zsim, data as zdata
    from engine.search import to_params
    g = json.load(open("/home/user/Trading/trade-desk/seed_strategies.json"))["FVG Zone Killer"]["g"]
    _, d1 = zdata.load_sessions("/home/user/Trading/data/NQ_1m.parquet", both=True)
    pnl, dayi, risk, mae, side, conf = zsim.run(d1, to_params(g, 400.0), full=True)
    days = np.array([pd.Timestamp(str(x)) for x in d1["days"]])
    # MFE is not recorded by the engine: a winner's best open profit is taken as its exit (optimistic for intraday trailing)
    T = np.column_stack([dayi, pnl, risk + zsim.SLIP + zsim.FEE, np.abs(mae) + zsim.FEE, np.maximum(pnl, 0)])
    k = len(T)
    OUT_TAG = "_zonekiller"
else:
    OUT_TAG = ""
    d = prep(resample(df, 5)); codes, days = pd.factorize(d.day, sort=True); d["dayi"] = codes.astype(np.int64)
    out = np.zeros((20000, 5))
    k = sim_detail(d.open.values, d.high.values, d.low.values, d.close.values, d.volume.values.astype(np.float64), d.vtod.values.astype(np.float64),
                   d.atr.values, d.slot.values.astype(np.int64), d["first"].values, d["last"].values, 3.0, 30, 3.0, 630, 950, FEE, SLIP, d.dayi.values, out)
    T = out[:k]
NDAYS = len(days)
print("trades %d, avg %.2f pts, median stop %.1f pts (2026: %.1f)" % (k, T[:, 1].mean(), np.median(T[:, 2]),
      np.median(T[np.array([days[int(x)].year for x in T[:, 0]]) == 2026, 2])), flush=True)
by_day = {}
for row in T: by_day.setdefault(int(row[0]), []).append(row[1:])

# ------------------------------------------------------------------------------------------------ account rules
V, U = "verified", "unverified (from memory)"


def A(firm, name, kind, src, **r): return dict(firm=firm, name=name, kind=kind, src=src, **r)


ACCOUNTS = []
# ---- MyFundedFutures (verified 2026-12-17)
for sz, tg, dd, mc, buf in ((25, 1500, 1000, 30, 1100), (50, 3000, 2000, 40, 2100), (100, 6000, 3000, 80, 3100), (150, 9000, 4500, 100, 4600)):
    ACCOUNTS.append(A("MyFundedFutures", "Rapid %dK" % sz, "eval", V, target=tg, dd=dd, dd_type="eod", lock=100, cons=0.5, min_days=2, micros=mc,
                      f_dd=dd, f_type="intraday", f_lock=100, buffer=buf, min_payout=500, cap=None, split=0.9, max_payouts=99))
for sz, tg, dd, mc, buf, unl in ((25, 1500, 1000, 20, 1100, 250), (50, 3000, 2000, 30, 2100, 500)):
    ACCOUNTS.append(A("MyFundedFutures", "Rapid EOD %dK" % sz, "eval", V, target=tg, dd=dd, dd_type="eod", lock=100, cons=0.3, min_days=4, micros=mc,
                      f_dd=dd, f_type="eod", f_lock=100, buffer=buf, next_min=unl, min_payout=500, cap=None, split=0.9, max_payouts=99))
for sz, tg, dd, pause, mc, buf, first, mn, cap in ((25, 1500, 1000, 600, 30, 1100, 0, 250, 1000), (50, 3000, 2000, 1000, 40, 2100, 500, 500, 2000),
                                                   (100, 6000, 3000, 1750, 60, 3100, 1000, 1000, 3000), (150, 9000, 4500, 2500, 90, 4600, 1500, 1500, 4500)):
    ACCOUNTS.append(A("MyFundedFutures", "Builder %dK" % sz, "eval", V, target=tg, dd=dd, dd_type="eod", lock=100, dll=pause, min_days=1, micros=mc,
                      f_dd=dd, f_type="eod", f_lock=100, f_dll=pause, buffer=buf, first_extra=first, next_min=mn, min_payout=mn, cap=cap, split=0.8,
                      max_payouts=5, p_cons=0.5, cycle_days=2))
for sz, tg, dd, mc, buf, cons, md, nm in ((50, 3000, 2000, 30, 2100, 0.5, 2, "Pro 50K"), (100, 6000, 3000, 60, 3100, 0.5, 2, "Pro 100K"),
                                          (150, 9000, 4500, 90, 4600, 0.5, 2, "Pro 150K"), (50, 4000, 2000, 30, 2100, None, 1, "Pro 50K One Day")):
    ACCOUNTS.append(A("MyFundedFutures", nm, "eval", V, target=tg, dd=dd, dd_type="eod", lock=100, cons=cons, min_days=md, micros=mc,
                      f_dd=dd, f_type="eod", f_lock=100, buffer=buf, min_payout=1000, cap=None, split=0.8, max_payouts=99, wait=10, static_after_payout=True))
for sz, tg, dd, mc, mn in ((5, 500, 250, 5, 100), (10, 1000, 500, 10, 250), (20, 2000, 1000, 20, 250)):
    ACCOUNTS.append(A("MyFundedFutures", "Signature %dK" % sz, "eval", V, target=tg, dd=dd, dd_type="static", lock=0, min_days=0, micros=mc,
                      f_dd=dd, f_type="static", f_lock=0, buffer=0, min_payout=mn, cap=None, split=0.8, max_payouts=99))
for nm, dd, mc in (("Studio Instant #004 (5K)", 200, 4), ("Studio Instant #005 (10K)", 400, 8)):
    ACCOUNTS.append(A("MyFundedFutures", nm, "instant", V, micros=mc, f_dd=dd, f_type="static", f_lock=0, buffer=0, min_payout=50, cap=None, split=0.8, max_payouts=99))
# ---- Topstep (unverified)
for sz, tg, dd, mc in ((50, 3000, 2000, 50), (100, 6000, 3000, 100), (150, 9000, 4500, 150)):
    ACCOUNTS.append(A("Topstep", "Combine %dK" % sz, "eval", U, target=tg, dd=dd, dd_type="eod", lock=0, cons=0.5, min_days=2, micros=mc,
                      f_dd=dd, f_type="eod", f_lock=0, buffer=0, mode="pct", pct=0.5, cap=5000, win_days=5, win_amt=150, min_payout=125, split=0.9, max_payouts=99))
# ---- Apex Trader Funding (unverified, classic intraday-trailing rules)
for sz, tg, dd, mc, caps in ((25, 1500, 1500, 40, [1500]), (50, 3000, 2500, 100, [2000, 2500, 2500]), (100, 6000, 3000, 140, [2500, 3000, 3000]),
                             (150, 9000, 5000, 170, [2750, 3000, 3000])):
    ACCOUNTS.append(A("Apex", "Eval %dK" % sz, "eval", U, target=tg, dd=dd, dd_type="intraday", lock=0, min_days=1, micros=mc,
                      f_dd=dd, f_type="intraday", f_lock=100, buffer=dd + 100, min_payout=500, cap=caps, split=0.9, max_payouts=99, p_cons=0.3,
                      cycle_days=8, win_days=5, win_amt=50, micros_f=mc // 2))
# ---- Take Profit Trader (unverified)
for sz, tg, dd, mc in ((25, 1500, 1500, 30), (50, 3000, 2000, 60), (100, 6000, 3000, 120), (150, 9000, 4500, 150)):
    ACCOUNTS.append(A("Take Profit Trader", "Test %dK -> PRO" % sz, "eval", U, target=tg, dd=dd, dd_type="eod", lock=0, cons=0.5, min_days=5, micros=mc,
                      f_dd=dd, f_type="intraday", f_lock=0, buffer=dd, min_payout=250, cap=None, split=0.8, max_payouts=99))
# ---- Tradeify (unverified)
ACCOUNTS.append(A("Tradeify", "Growth 50K", "eval", U, target=3000, dd=2000, dd_type="eod", lock=100, min_days=1, micros=40, dll=1250,
                  f_dd=2000, f_type="eod", f_lock=100, buffer=2100, min_payout=1000, cap=1500, split=0.9, max_payouts=99, p_cons=0.35, cycle_days=7, win_days=7, win_amt=150))
ACCOUNTS.append(A("Tradeify", "Select 50K (Flex)", "eval", U, target=2500, dd=2000, dd_type="eod", lock=100, cons=0.4, min_days=3, micros=40,
                  f_dd=2000, f_type="eod", f_lock=100, buffer=0, min_payout=250, cap=1500, split=0.9, max_payouts=99, win_days=5, win_amt=100, cycle_days=5))
ACCOUNTS.append(A("Tradeify", "Lightning 50K (instant)", "instant", U, micros=40, f_dd=2000, f_type="eod", f_lock=100, f_dll=1250, buffer=2100,
                  min_payout=1000, cap=2000, split=0.9, max_payouts=99, p_cons=0.2, cycle_days=7))
# ---- Lucid Trading (unverified)
ACCOUNTS.append(A("Lucid Trading", "LucidFlex 50K", "eval", U, target=3000, dd=2000, dd_type="eod", lock=100, min_days=1, micros=40, cons=0.5,
                  f_dd=2000, f_type="eod", f_lock=100, buffer=0, min_payout=500, cap=2000, split=0.9, max_payouts=6, p_cons=0.5, win_days=5, win_amt=150, cycle_days=5))
# ---- Bulenox (unverified)
ACCOUNTS.append(A("Bulenox", "50K Option 1 (trailing)", "eval", U, target=3000, dd=2500, dd_type="intraday", lock=100, min_days=1, micros=70,
                  f_dd=2500, f_type="intraday", f_lock=100, buffer=2600, min_payout=1000, cap=1500, split=0.9, max_payouts=99, p_cons=0.4, cycle_days=10))
ACCOUNTS.append(A("Bulenox", "50K Option 2 (EOD + DLL)", "eval", U, target=3000, dd=2500, dd_type="eod", lock=100, min_days=1, micros=70, dll=1100, dll_hard=True,
                  f_dd=2500, f_type="eod", f_lock=100, f_dll=1100, buffer=2600, min_payout=1000, cap=1500, split=0.9, max_payouts=99, p_cons=0.4, cycle_days=10))
# ---- Earn2Trade (unverified)
ACCOUNTS.append(A("Earn2Trade", "Gauntlet Mini 50K", "eval", U, target=3000, dd=2000, dd_type="eod", lock=0, min_days=10, micros=60, dll=1100, dll_hard=True, cons=0.3,
                  f_dd=2000, f_type="eod", f_lock=0, buffer=0, min_payout=100, cap=None, split=0.8, max_payouts=99, f_dll=1100))
# ---- Alpha Futures (unverified)
ACCOUNTS.append(A("Alpha Futures", "Standard 50K", "eval", U, target=3000, dd=2000, dd_type="eod", lock=0, min_days=2, micros=50, cons=0.5,
                  f_dd=2000, f_type="eod", f_lock=0, buffer=0, min_payout=200, cap=None, split=0.7, max_payouts=99, p_cons=0.4, win_days=2, win_amt=200, cycle_days=10))


# ------------------------------------------------------------------------------------------------ simulation
def qty_for(risk_pts, budget, micros):
    q = int(budget // (risk_pts * 2.0))
    return min(q, micros)


def run_stage(start_day, R, risk_frac, stage, max_days):
    """stage 'eval': returns ('pass'|'fail'|'timeout', day_index). stage 'funded': returns dict of payouts."""
    ev = stage == "eval"
    dd = R["dd"] if ev else R["f_dd"]; typ = R["dd_type"] if ev else R["f_type"]; lock = R["lock"] if ev else R["f_lock"]
    dll = R.get("dll") if ev else R.get("f_dll"); hard = R.get("dll_hard", False)
    micros = R["micros"] if ev else R.get("micros_f", R["micros"])
    budget = risk_frac * dd
    bal = 0.0; hwm = 0.0; floor = -dd; days_traded = 0; best = 0.0; daypnls = []
    paid = []; cyc_start_bal = 0.0; cyc_days = 0; cyc_best = 0.0; cyc_wins = 0; static_floor = False; tdays = 0
    for di in range(start_day, min(NDAYS, start_day + max_days)):
        tdays += 1
        trades = by_day.get(di, [])
        dstart = bal; traded = False
        for pnl, risk, mae, mfe in trades:
            q = qty_for(risk, budget, micros)
            if q <= 0: continue
            if dll and bal - dstart <= -dll: break
            k = 2.0 * q; traded = True
            # adverse first: open-loss checks
            if dll and hard and (bal - dstart) - mae * k <= -dll:
                return ("fail", di) if ev else dict(blown=True, paid=paid, days=tdays)
            low = bal - mae * k
            if typ in ("intraday", "static") and low <= floor:
                return ("fail", di) if ev else dict(blown=True, paid=paid, days=tdays)
            if dll and not hard and (bal - dstart) - mae * k <= -dll:      # soft pause: flattened at the limit
                bal = dstart - dll; break
            if typ == "intraday" and not static_floor:
                hwm = max(hwm, bal + mfe * k); floor = max(floor, min(hwm - dd, lock))
            bal += pnl * k
            if typ == "eod" and bal <= floor:
                return ("fail", di) if ev else dict(blown=True, paid=paid, days=tdays)
            if typ == "intraday" and not static_floor:
                hwm = max(hwm, bal); floor = max(floor, min(hwm - dd, lock))
        dp = bal - dstart
        if not ev and R.get("daycap") and dp > R["daycap"]: bal -= dp - R["daycap"]; dp = R["daycap"]
        if traded:
            days_traded += 1; daypnls.append(dp); best = max(best, dp); cyc_days += 1; cyc_best = max(cyc_best, dp)
            if dp >= R.get("win_amt", 0) and dp > 0: cyc_wins += 1
        if typ == "eod" and not static_floor:
            hwm = max(hwm, bal); floor = max(floor, min(hwm - dd, lock))
            if bal <= floor and traded: return ("fail", di) if ev else dict(blown=True, paid=paid, days=tdays)
        if ev:
            if bal >= R["target"] and days_traded >= R.get("min_days", 0):
                if R.get("cons") and best > R["cons"] * bal: continue          # consistency not met: keep trading
                return ("pass", di)
            continue
        # ---------------- funded payouts (checked at the end of each day)
        if len(paid) >= R["max_payouts"] or tdays < R.get("wait", 0): continue
        cyc_profit = bal - cyc_start_bal
        if cyc_days < R.get("cycle_days", 1) or cyc_wins < R.get("win_days", 0): continue
        if R.get("p_cons") and cyc_profit > 0 and cyc_best > R["p_cons"] * cyc_profit: continue
        if R.get("mode") == "pct":
            amt = 0.5 * bal
        else:
            need = R["buffer"] + (R.get("first_extra", 0) if not paid else 0)
            if bal < need: continue
            if paid and cyc_profit < R.get("next_min", 0): continue
            amt = bal - R["buffer"]
        cap = R.get("cap")
        if isinstance(cap, list): cap = cap[min(len(paid), len(cap) - 1)] if len(paid) < len(cap) else None
        if cap: amt = min(amt, cap)
        if amt < R["min_payout"]: continue
        bal -= amt; paid.append(amt * R["split"])
        cyc_start_bal = bal; cyc_days = 0; cyc_best = 0.0; cyc_wins = 0
        if R.get("static_after_payout"): static_floor = True; floor = 100.0
        if R.get("mode") == "pct": floor = max(floor, 0.0) if typ == "eod" else floor
    if ev: return ("timeout", start_day + max_days)
    return dict(blown=False, paid=paid, days=tdays)


def evaluate(R, risk_frac, stride=5, eval_days=120, funded_days=250):
    y0 = int(os.environ.get("START_YEAR", "0"))
    first = next((i for i, x in enumerate(days) if x.year >= y0), 60) if y0 else 60
    starts = range(max(60, first), NDAYS - 30, stride)
    res = dict(n=0, passed=0, failed=0, timeout=0, f_blown=0, f_paid1=0, f_net=[], per_try=[])
    for s in starts:
        res["n"] += 1
        if R["kind"] == "eval":
            st, di = run_stage(s, R, risk_frac, "eval", eval_days)
            if st != "pass":
                res["failed" if st == "fail" else "timeout"] += 1; res["per_try"].append(0.0); continue
            res["passed"] += 1; fs = di + 1
        else:
            fs = s
        f = run_stage(fs, R, risk_frac, "funded", funded_days)
        net = sum(f["paid"]); res["f_net"].append(net); res["per_try"].append(net)
        res["f_blown"] += int(f["blown"]); res["f_paid1"] += int(len(f["paid"]) > 0)
    nf = len(res["f_net"])
    return dict(firm=R["firm"], account=R["name"], type=R["kind"], rules=R["src"], risk="%d%%" % round(risk_frac * 100),
                starts=res["n"],
                pass_pct=round(100 * res["passed"] / res["n"], 1) if R["kind"] == "eval" else None,
                fail_pct=round(100 * res["failed"] / res["n"], 1) if R["kind"] == "eval" else None,
                funded_blown_pct=round(100 * res["f_blown"] / nf, 1) if nf else None,
                funded_paid_pct=round(100 * res["f_paid1"] / nf, 1) if nf else None,
                avg_net_payouts_funded=round(float(np.mean(res["f_net"])), 0) if nf else 0.0,
                odds_paid_per_try=round(100 * res["f_paid1"] / res["n"], 1),
                avg_net_per_try=round(float(np.mean(res["per_try"])), 0))


rows = []
for R in ACCOUNTS:
    best = None
    for rf in (0.10, 0.20, 0.35, 0.5):
        r = evaluate(R, rf); rows.append(r)
    print("done", R["firm"], R["name"], flush=True)
X = pd.DataFrame(rows)
X.to_csv("/home/user/Trading/research/propfirm_odds%s%s.csv" % (OUT_TAG, ("_from" + os.environ["START_YEAR"]) if os.environ.get("START_YEAR") else ""), index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 500); pd.set_option("display.max_columns", 30)
B = X.sort_values("avg_net_per_try", ascending=False).groupby(["firm", "account"], sort=False).head(1)
print(B.sort_values("avg_net_per_try", ascending=False).to_string(index=False))
