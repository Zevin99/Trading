"""Vest Capital 1-Step evaluations ($1K-$10K) with the OTE Range + iFVG strategy (and volume spike for comparison).

Rules read from docs.vestmarkets.com on 2026-12-19:
  * profit target 5/10/15/20% of capital, Max. Drawdown 6/7/8% of capital, a STATIC floor (start - drawdown) that
    never moves and closes the account the moment equity (open P&L included) touches it, evaluation or funded
  * no daily loss limit (Customizer accounts), no consistency rule, no minimum days, no time limit
  * funded: same floor; claim profit any time, split 70/80/90/95% chosen at purchase
  * NAS100-PERP: $1 per point per unit, fractional units, funded max leverage 50x; fee ~0.0025% of notional per side
Prices: the three example builds listed on the Account Tiers page.

Size: units so one stop risks a share of the drawdown (10/20/35/50%), capped at 50x leverage. The OTE strategy runs
around the clock (Vest is 24/5 for NAS100, so no forced flat). Each start (every 5th session) runs the evaluation
until pass or breach (no time limit, capped at 2 years), then 1 year funded, claiming all profit above the starting
capital at the end of any day it reaches 2% of capital.
"""
import sys, os, json, math
import numpy as np, pandas as pd

sys.path.insert(0, "/home/user/Trading/research")
import ote_ifvg as OT

VEST_FEE = 0.000025       # per side, share of notional
LEV = 50.0
SIZES = (1000, 2500, 5000, 10000)
PRICES = {(0.20, 0.06, 0.70): (13, 30, 55, 110), (0.10, 0.06, 0.80): (22, 55, 90, 180), (0.05, 0.08, 0.95): (65, 150, 260, 510)}


def trades_ote(**kw):
    tr = OT.run(OT.load(), prop_flat=False, **kw)
    t_out = pd.to_datetime(tr.t_out).dt.tz_localize("UTC").dt.tz_convert("America/New_York")
    sess = (t_out + pd.Timedelta(hours=6)).dt.normalize().dt.tz_localize(None)
    days = pd.date_range(sess.min(), sess.max(), freq="B")
    idx = {d: i for i, d in enumerate(days)}
    price = tr.e.values
    # NQ costs in the trade list (0.9 fee) -> Vest fee on notional; slippage kept
    pts = tr.pts.values + 0.9 - 2 * VEST_FEE * price
    risk = tr.risk.values - 0.9 + 2 * VEST_FEE * price
    mae = tr.mae.values - 0.9 + 2 * VEST_FEE * price
    di = np.array([idx.get(d, -1) for d in sess])
    return days, di, pts, risk, mae, price


def stage(by_day, start, ndays, cap, dd, risk_frac, target=None, funded_days=250, claim_at=0.02, split=0.8):
    floor = cap - dd; eq = cap; claimed = 0.0
    end = min(ndays, start + (500 if target else funded_days))
    for d in range(start, end):
        for pts, risk, mae, px in by_day.get(d, ()):
            u = min(risk_frac * dd / max(risk, 1e-9), LEV * eq / px)
            if u <= 0: continue
            if eq - mae * u <= floor:
                return ("fail", d, claimed) if target else ("blown", d, claimed)
            eq += pts * u
            if eq <= floor:
                return ("fail", d, claimed) if target else ("blown", d, claimed)
            if target and eq >= cap + target:
                return ("pass", d, 0.0)
        if not target and eq - cap >= claim_at * cap:
            claimed += (eq - cap) * split; eq = cap
    return ("open", end, claimed)


def run(days, di, pts, risk, mae, price, y0=2018, stride=5):
    by_day = {}
    for a in zip(di, pts, risk, mae, price):
        if a[0] >= 0: by_day.setdefault(int(a[0]), []).append(a[1:])
    nd = len(days)
    first = next(i for i, d in enumerate(days) if d.year >= y0)
    starts = list(range(max(first, 20), nd - 30, stride))
    rows = []
    for tgt in (0.05, 0.10, 0.15, 0.20):
        for ddp in (0.06, 0.07, 0.08):
            for rf in (0.10, 0.20, 0.35, 0.50):
                cap = 1000.0   # odds do not depend on size (fractional units, leverage cap rarely binds); $ scales with size
                res = []
                for s in starts:
                    st, d, _ = stage(by_day, s, nd, cap, ddp * cap, rf, target=tgt * cap)
                    if st != "pass": res.append((st, 0.0, False, None)); continue
                    fs, fd, cl = stage(by_day, d + 1, nd, cap, ddp * cap, rf, split=1.0)
                    res.append(("pass", cl, cl > 0, fs))
                n = len(res); p = sum(r[0] == "pass" for r in res)
                paid = sum(r[2] for r in res)
                gross = np.mean([r[1] for r in res])
                blown = sum(r[3] == "blown" for r in res if r[0] == "pass")
                rows.append(dict(target=tgt, drawdown=ddp, risk=rf, starts=n, pass_pct=100 * p / n, still_open_pct=100 * sum(r[0] == "open" for r in res) / n,
                                 funded_blown_pct=100 * blown / p if p else None, paid_per_try_pct=100 * paid / n, gross_claim_per_try_per_1k=gross))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "ote"
    y0 = int(sys.argv[2]) if len(sys.argv) > 2 else 2018
    days, di, pts, risk, mae, price = trades_ote()
    R = run(days, di, pts, risk, mae, price, y0=y0)
    R.to_csv("/home/user/Trading/research/vest_odds_%s_from%d.csv" % (which, y0), index=False)
    B = R.sort_values("gross_claim_per_try_per_1k", ascending=False).groupby(["target", "drawdown"]).head(1)
    pd.set_option("display.width", 220)
    print(B.sort_values(["target", "drawdown"]).round(1).to_string(index=False))
