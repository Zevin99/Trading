#!/usr/bin/env python3
"""Backtest of daybot/RULES.md (draft v1: fair-value-gap return, 5m close confirmation) on real 1-minute NQ bars (MNQ prices).

Rules are FIXED: nothing here is tuned. The hold-out (last 12 months) is a separate run:
    python backtest/fvg_rules.py tune      # everything before 2025-11-27 (rules were never fitted to it either)
    python backtest/fvg_rules.py hold      # 2025-11-27 .. 2026-11-26, run once

Entry/exit are exactly as written in RULES.md; read the constants below for the details that the text leaves open.
Exits are resolved on 1-minute bars; if stop and target are both inside one 1-minute bar the STOP is assumed first.
"""
import os, sys, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data1m

PT = 2.0                      # $ per point, MNQ
SLIP = 0.25                   # one tick each side on market fills (entry and stop exit); target limit fills at its price
FEE_PTS = 0.62                # $1.24 round turn per contract
TICK = 0.25
MAX_STOP = 125.0
BODY_MULT = 1.0
WINDOW_FIRST, WINDOW_LAST = 1, 30        # candle-3 bar index: starts 9:35 .. 11:00 (bar 0 = 9:30)
TOUCH_BARS = 12
NO_ENTRY_AFTER = 75                       # bar index of 15:45 (9:30 + 75*5 = 15:45): no entries from that bar's close on
FLAT_MIN = 384                            # 1-minute slot of the 15:54 bar close = flat at 15:55
MAX_TRADES = 3
DAILY_STOP = -625.0
HOLD_START = pd.Timestamp("2025-11-27")
MAX_MICROS = 10


def five_min(z):
    S = z["O"].shape[0]
    O = z["O"].reshape(S, 78, 5); H = z["H"].reshape(S, 78, 5); L = z["L"].reshape(S, 78, 5); C = z["C"].reshape(S, 78, 5)
    ok = ~np.isnan(C).any(2)
    with np.errstate(all="ignore"):
        o = O[:, :, 0]; h = np.nanmax(H, 2); l = np.nanmin(L, 2); c = C[:, :, 4]
    return o, h, l, c, ok


def day_trades(i, z, b5, side, avgbody_prev, risk_usd):
    """All trades of one session for one side (+1 long / -1 short). Returns list of dicts (1 contract numbers; scaled later)."""
    o, h, l, c, ok = b5
    O1, H1, L1, C1 = z["O"][i], z["H"][i], z["L"][i], z["C"][i]
    out = []
    j = WINDOW_FIRST
    exit_bar = -1
    body = np.abs(c[i] - o[i])
    while j <= WINDOW_LAST and len(out) < MAX_TRADES:
        if j < 2 or j - 2 <= exit_bar or not (ok[i, j - 2:j + 1].all()):
            j += 1; continue
        ab = avgbody_prev(i, j - 2)
        if ab is None or ab <= 0:
            j += 1; continue
        if side > 0:
            gap = h[i, j - 2] < l[i, j]; strong = (c[i, j - 1] - o[i, j - 1]) >= BODY_MULT * ab and c[i, j - 1] > o[i, j - 1]
            bot, top = h[i, j - 2], l[i, j]
        else:
            gap = l[i, j - 2] > h[i, j]; strong = (o[i, j - 1] - c[i, j - 1]) >= BODY_MULT * ab and c[i, j - 1] < o[i, j - 1]
            bot, top = h[i, j], l[i, j - 2]          # for a short: gap spans [candle3 high, candle1 low]; 'near' edge = bot, far edge = top
        if not (gap and strong):
            j += 1; continue
        # follow this gap: touch within TOUCH_BARS, then first bar AFTER the touch that closes back out the far side, before any close through the other edge
        touched = False; entry_bar = None
        for k in range(j + 1, NO_ENTRY_AFTER):
            if not ok[i, k]: break
            if side > 0:
                if c[i, k] < bot: break                                   # closed below the gap bottom: gap failed
                if touched and c[i, k] > top: entry_bar = k; break
                if not touched and l[i, k] <= top: touched = True
            else:
                if c[i, k] > top: break
                if touched and c[i, k] < bot: entry_bar = k; break
                if not touched and h[i, k] >= bot: touched = True
            if not touched and k >= j + TOUCH_BARS: break
        if entry_bar is None:
            j += 1; continue
        # ---- the trade
        m0 = (entry_bar + 1) * 5                                        # first 1-minute slot after the confirming bar closed
        entry = c[i, entry_bar] + side * SLIP
        stop = (bot - TICK) if side > 0 else (top + TICK)
        risk = (entry - stop) * side
        if risk <= 0 or risk > MAX_STOP or m0 >= FLAT_MIN:
            j = entry_bar + 1; continue
        target = entry + side * 2 * risk
        res = None; mae = 0.0; mfe = 0.0
        for m in range(m0, FLAT_MIN + 1):
            hi, lo = H1[m], L1[m]
            if np.isnan(hi): continue
            adverse = (entry - lo) if side > 0 else (hi - entry)
            fav = (hi - entry) if side > 0 else (entry - lo)
            hit_stop = (lo <= stop) if side > 0 else (hi >= stop)
            hit_tgt = (hi >= target) if side > 0 else (lo <= target)
            if hit_stop:
                mae = max(mae, risk + SLIP); res = (stop - side * SLIP, m, "stop"); break
            mae = max(mae, adverse); mfe = max(mfe, fav)
            if hit_tgt:
                mfe = max(mfe, fav); res = (target, m, "target"); break
            if m == FLAT_MIN:
                res = (C1[m] - side * 0.0, m, "flat"); break
        if res is None:
            j = entry_bar + 1; continue
        px, m, why = res
        pts = (px - entry) * side - FEE_PTS
        out.append(dict(day=i, side=side, entry_bar=entry_bar, risk_pts=risk, pts=pts, mae=mae, mfe=mfe, why=why, exit_min=m, e_min=m0))
        exit_bar = m // 5
        j = max(j + 1, exit_bar + 1)
    return out


def run(period, risk_usd):
    z = data1m.build()
    days = pd.to_datetime(z["days"]); S = len(days)
    b5 = five_min(z)
    o, h, l, c, ok = b5
    flat_body = np.abs(c - o).reshape(-1)                              # chronological, rolls ignored (tiny effect on a 14-bar mean)
    cs = np.nancumsum(np.nan_to_num(flat_body)); cnt = np.cumsum(~np.isnan(flat_body))
    def avgbody_prev(i, k):                                            # mean body of the 14 bars BEFORE candle 1 (bar k = candle 1)
        p = i * 78 + k
        if p < 14: return None
        return (cs[p - 1] - (cs[p - 15] if p >= 15 else 0)) / 14.0
    sel = (days >= HOLD_START) if period == "hold" else (days < HOLD_START)
    good = (z["nvalid"] >= 380) & (~z["roll"].astype(bool))
    rows = []
    for i in np.where(sel & good)[0]:
        if days[i].dayofweek == 4 and days[i].day <= 7:                 # NFP proxy (first Friday); see report
            nfp = True
        else: nfp = False
        for side in (+1, -1):
            for t in day_trades(i, z, b5, side, avgbody_prev, risk_usd):
                t["nfp"] = nfp; t["date"] = days[i]; rows.append(t)
    return z, days, sel & good, pd.DataFrame(rows)


def size_and_book(trades, risk_usd, sides, skip_nfp=False):
    """Apply sizing + daily stop in chronological order per day. sides: (1,), (-1,) or (1,-1)."""
    t = trades[trades.side.isin(sides)].copy()
    if skip_nfp: t = t[~t.nfp]
    t = t.sort_values(["day", "e_min"]).reset_index(drop=True)
    keep = []; day_pnl = {}; day_n = {}; last_exit = {}; stopped_days = set()
    for idx, r in t.iterrows():
        d = r.day
        if r.e_min < last_exit.get(d, -1): continue                      # one position at a time across both sides
        if day_n.get(d, 0) >= MAX_TRADES: continue
        if day_pnl.get(d, 0.0) <= DAILY_STOP: stopped_days.add(d); continue
        k = int(min(MAX_MICROS, np.floor(risk_usd / (r.risk_pts * PT)))) if risk_usd else 1
        if k < 1: continue
        pnl = r.pts * PT * k; day_pnl[d] = day_pnl.get(d, 0.0) + pnl; day_n[d] = day_n.get(d, 0) + 1; last_exit[d] = r.exit_min
        keep.append((idx, k, pnl))
    if not keep: return t.iloc[0:0].assign(k=[], pnl=[]), stopped_days
    out = t.loc[[a for a, _, _ in keep]].copy(); out["k"] = [b for _, b, _ in keep]; out["pnl"] = [c for _, _, c in keep]
    out["mae_usd"] = out.mae * PT * out.k; out["mfe_usd"] = out.mfe * PT * out.k
    return out, stopped_days


def stats(t, label, days_all, cost_gross=None):
    if len(t) == 0: return {"label": label, "trades": 0}
    w = t[t.pnl > 0]; lo = t[t.pnl <= 0]
    dp = t.groupby("day").pnl.sum()
    eq = dp.reindex(range(int(days_all.min()), int(days_all.max()) + 1), fill_value=0).cumsum()
    dd = (eq.cummax() - eq).max()
    streak = cur = 0
    for p in t.sort_values(["day", "e_min"]).pnl:
        cur = cur + 1 if p <= 0 else 0; streak = max(streak, cur)
    return dict(label=label, trades=len(t), win_rate=round(100 * len(w) / len(t), 1), avg_win=round(w.pnl.mean(), 0) if len(w) else 0,
                avg_loss=round(lo.pnl.mean(), 0) if len(lo) else 0, profit_factor=round(w.pnl.sum() / max(1e-9, -lo.pnl.sum()), 2),
                net_usd=round(t.pnl.sum(), 0), ret_pct_25k=round(100 * t.pnl.sum() / 25000, 1), max_dd_usd=round(dd, 0),
                worst_day=round(dp.min(), 0), worst_losing_streak=streak, avg_R=round((t.pts / t.risk_pts).mean(), 3),
                gross_net_usd=round(((t.pts + FEE_PTS) * PT * t.k).sum(), 0))


def mffu_breaches(t, kind):
    """One continuous account from 0, restarted after each breach. kind 'intraday' (Rapid) or 'eod' (Rapid EOD / Builder). Floor -1000 trails, locks at +100."""
    bal = 0.0; peak = 0.0; breaches = []
    for d, g in t.sort_values(["day", "e_min"]).groupby("day", sort=True):
        run_bal = bal; dead = False
        floor_eod = min(100.0, peak) - 1000.0
        for _, r in g.iterrows():
            fl = (min(100.0, max(peak, run_bal)) - 1000.0) if kind == "intraday" else floor_eod
            hi_peak = peak
            if kind == "intraday": hi_peak = max(peak, run_bal + r.mfe_usd)
            fl = (min(100.0, hi_peak) - 1000.0) if kind == "intraday" else floor_eod
            if run_bal - r.mae_usd <= fl: dead = True; breaches.append(str(r.date.date())); break
            run_bal += r.pnl
            if kind == "intraday": peak = max(peak, hi_peak, run_bal)
        if dead: bal = 0.0; peak = 0.0; continue
        bal = run_bal; peak = max(peak, bal)
    return breaches


def main():
    period = sys.argv[1] if len(sys.argv) > 1 else "tune"
    z, days, mask, trades = run(period, 250)
    idx = np.where(mask)[0]
    dc = z["d_close"][idx]; first_close = z["pc"][idx[0]] if not np.isnan(z["pc"][idx[0]]) else dc[0]
    ret = dc[-1] / first_close - 1; dr = pd.Series(dc).pct_change().fillna(dc[0] / first_close - 1)
    eqi = (1 + dr).cumprod(); bh_dd = (1 - eqi / eqi.cummax()).max()
    print(f"\n==== {period.upper()}  {days[idx[0]].date()} .. {days[idx[-1]].date()}  sessions={len(idx)}  raw setups={len(trades)} ====")
    print(f"buy & hold the index over the same sessions: {100*ret:+.1f}%  max drawdown {100*bh_dd:.1f}%  worst day {100*dr.min():+.1f}%  (1 NQ-sized future, no costs)")
    res = {}
    for name, risk in (("risk $250/trade (1%)", 250), ("risk $100/trade", 100), ("1 MNQ", 0)):
        for sides, sl in (((1,), "long"), ((-1,), "short"), ((1, -1), "both")):
            t, stopped = size_and_book(trades, risk, sides)
            s = stats(t, f"{name} | {sl}", np.where(mask)[0]); s["days_daily_stop_hit"] = len(stopped)
            res[(name, sl)] = (t, s)
            print(json.dumps(s))
    t, _ = size_and_book(trades, 250, (1, -1), skip_nfp=True)
    print("NFP-proxy (first Friday) removed, $250 both:", json.dumps(stats(t, "nfp", np.where(mask)[0])))
    for name in ("risk $250/trade (1%)", "risk $100/trade", "1 MNQ"):
        for sl in ("long", "both"):
            t = res[(name, sl)][0]
            if len(t) == 0: continue
            for kind in ("intraday", "eod"):
                b = mffu_breaches(t, kind)
                print(f"MFFU 25K ($1,000 trailing, {kind}) | {name} | {sl}: {len(b)} account blow-ups" + (": " + ", ".join(b[:12]) + (" ..." if len(b) > 12 else "") if b else ""))
    pd.concat([r[0].assign(cfg=f"{k[0]}|{k[1]}") for k, r in res.items() if len(r[0])]).to_csv(os.path.join(os.path.dirname(__file__), "out", f"fvg_rules_{period}_trades.csv"), index=False)


if __name__ == "__main__":
    main()
