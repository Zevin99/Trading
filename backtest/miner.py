#!/usr/bin/env python3
"""Strategy miner for MNQ/MES day trading over real 5-minute futures bars.

Grid-searches simple, nameable intraday rules (opening-range breakout, open momentum,
VWAP, prior-day break, a long-only control) with ATR stops, R-multiple targets and a
holding-time exit, and scores every config on a TRAIN half and a held-out TEST half.
The point is not to find a winner but to tell a real edge from a lucky fit: it prints
how many configs survive out of sample and compares that to what pure noise would give.

Honest-by-construction
  * one entry a day, evaluated at a FIXED time and filled at that bar's close with +1 tick slippage
  * stop = k x ATR(14, daily) against you; target = R x the stop distance; both filled with the
    usual pessimism (a bar that touches both counts as the STOP first); else exit at the holding
    cap or 15:55 ET close, whichever comes first
  * costs: real per-contract commission/fees + the tick of slippage, sized to a fixed $ risk/trade
  * the big/small-gap threshold and the trend filter use TRAIN data only (no lookahead)
  * TRAIN = first --split years, TEST = the rest; a config "survives" only if it is profitable with
    profit factor > 1.1 on BOTH halves and its TEST t-stat clears a Bonferroni bar for the grid size
  * a random-strategy control (same cadence, random direction) is run so the survivor count has a
    yardstick: if noise yields about as many, the survivors are probably noise too.

    python backtest/miner.py data/NQ_5m.csv --sym NQ
    python backtest/miner.py data/NQ_5m.csv data/ES_5m.csv --out backtest/out/miner.parquet
"""
import argparse
import itertools
import math
import os
import sys

import numpy as np
import pandas as pd

OPEN_MIN = 9 * 60 + 30
FLAT_SLOT = 77                      # the 15:55 bar; flat by its close
TICK = {"NQ": 0.25, "ES": 0.25}
POINT = {"NQ": 2.0, "ES": 5.0}     # MNQ $2/pt, MES $5/pt (NQ price == MNQ price)
FEE_RT = {"NQ": 1.24, "ES": 1.24}  # $ per contract round trip
ENTRY_SLOT = {"09:45": 3, "10:00": 6, "10:30": 12, "11:00": 18}
HOLD_BARS = {"1h": 12, "2h": 24, "eod": 999}

SIGNALS = ["orb15+", "orb15-", "orb30+", "orb30-", "mom_open+", "vwap+", "prevday-", "long"]
FILTERS = ["none", "biggap", "smallgap", "with_trend"]
STOP_ATR = [0.15, 0.3, 0.5, 1.0]
TARGET_R = [0.0, 1.0, 1.5, 2.0, 3.0]
EXITS = ["1h", "2h", "eod"]


def build(path):
    """CSV -> padded (S,78) OHLC matrices in ET RTH, plus per-session daily features."""
    df = pd.read_csv(path)
    idx = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert("America/New_York")
    df.index = idx
    mins = df.index.hour * 60 + df.index.minute
    df = df[(mins >= OPEN_MIN) & (mins < 16 * 60)]
    slot = ((df.index.hour * 60 + df.index.minute) - OPEN_MIN) // 5
    df = df.assign(slot=slot.astype(int), day=df.index.normalize())
    days = sorted(df["day"].unique())
    S, T = len(days), 78
    O = np.full((S, T), np.nan, np.float64)
    H = O.copy(); L = O.copy(); C = O.copy(); V = np.zeros((S, T))
    di = {d: i for i, d in enumerate(days)}
    for (d, s), r in df.groupby(["day", "slot"]).agg(o=("o", "first"), h=("h", "max"), l=("l", "min"),
                                                     c=("c", "last"), v=("v", "sum")).iterrows():
        i = di[d]
        if 0 <= s < T:
            O[i, s], H[i, s], L[i, s], C[i, s], V[i, s] = r.o, r.h, r.l, r.c, r.v
    years = np.array([d.year for d in days])
    # daily OHLC from the session
    d_open = O[:, 0]
    d_high = np.nanmax(H, 1); d_low = np.nanmin(L, 1)
    d_close = np.array([C[i][~np.isnan(C[i])][-1] if np.any(~np.isnan(C[i])) else np.nan for i in range(S)])
    # Wilder ATR(14) on daily bars, in points
    pc = np.concatenate([[np.nan], d_close[:-1]])
    tr = np.nanmax(np.vstack([d_high - d_low, np.abs(d_high - pc), np.abs(d_low - pc)]), 0)
    atr = np.full(S, np.nan)
    seed = np.nanmean(tr[1:15]) if S > 15 else np.nan
    if not np.isnan(seed):
        atr[14] = seed
        for i in range(15, S):
            atr[i] = (atr[i - 1] * 13 + tr[i]) / 14
    sma20 = pd.Series(d_close).rolling(20).mean().to_numpy()
    # NO LOOKAHEAD: the ATR and the 20-day mean at session i must use sessions up to i-1 only; the
    # day's own range and close are not known at the entry bar. (Earlier versions leaked them.)
    atr = np.concatenate([[np.nan], atr[:-1]])
    sma20 = np.concatenate([[np.nan], sma20[:-1]])
    gap = d_open - pc
    # cumulative session VWAP up to each slot
    typ = (H + L + C) / 3.0
    cv = np.nancumsum(np.where(np.isnan(typ), 0, typ * V), 1)
    cvol = np.cumsum(np.where(np.isnan(V), 0, V), 1)
    vwap = np.where(cvol > 0, cv / np.maximum(cvol, 1e-9), np.nan)
    valid = np.sum(~np.isnan(C), 1)
    return dict(O=O, H=H, L=L, C=C, years=years, atr=atr, sma20=sma20, gap=gap, prevlow=np.concatenate([[np.nan], d_low[:-1]]),
                prevhigh=np.concatenate([[np.nan], d_high[:-1]]), d_open=d_open, vwap=vwap, valid=valid, days=days)


def signal_dir_cond(D, sig, ke):
    """(direction, condition mask) for a signal evaluated at entry slot ke."""
    C = D["C"]; c = C[:, ke]
    if sig.startswith("orb"):
        orb = int(sig[3:5]); nb = orb // 5
        oh = np.nanmax(D["H"][:, :nb], 1); ol = np.nanmin(D["L"][:, :nb], 1)
        if sig.endswith("+"):
            return 1, c > oh
        return -1, c < ol
    if sig == "mom_open+":
        return 1, c > D["d_open"]
    if sig == "vwap+":
        return 1, c > D["vwap"][:, ke]
    if sig == "prevday-":
        return -1, c < D["prevlow"]
    if sig == "long":
        return 1, np.ones(len(c), bool)
    raise ValueError(sig)


def filter_mask(D, filt, direction, gap_thr):
    if filt == "none":
        return np.ones(len(D["gap"]), bool)
    if filt == "biggap":
        return np.abs(D["gapx"]) >= gap_thr
    if filt == "smallgap":
        return np.abs(D["gapx"]) < gap_thr
    if filt == "with_trend":
        up = D["C"][:, FLAT_SLOT] * 0 + D["d_open"] > D["sma20"]  # trend by open vs sma20
        up = D["d_open"] > D["sma20"]
        return up if direction == 1 else ~up
    raise ValueError(filt)


def simulate(D, sym, entry, sig, filt, stop_atr, target_r, exit_key, risk, gap_thr):
    ke = ENTRY_SLOT[entry]
    nb = int(sig[3:5]) // 5 if sig.startswith("orb") else 0
    if ke < nb:                       # entry must be at/after the opening range
        return None
    direction, cond = signal_dir_cond(D, sig, ke)
    active = cond & filter_mask(D, filt, direction, gap_thr)
    active &= (D["valid"] > ke) & ~np.isnan(D["atr"]) & ~np.isnan(D["sma20"])
    entry_px = D["C"][:, ke] + direction * TICK[sym]
    stop_dist = stop_atr * D["atr"]
    active &= stop_dist > 4 * TICK[sym]
    if active.sum() < 30:
        return None
    stop = entry_px - direction * stop_dist
    target = entry_px + direction * target_r * stop_dist
    exit_slot = FLAT_SLOT if exit_key == "eod" else min(ke + HOLD_BARS[exit_key], FLAT_SLOT)
    S = len(entry_px)
    open_ = active.copy()
    exit_px = np.full(S, np.nan)
    for j in range(ke + 1, exit_slot + 1):
        if not open_.any():
            break
        lo = D["L"][:, j]; hi = D["H"][:, j]
        hit_stop = (lo <= stop) if direction == 1 else (hi >= stop)
        hit_tgt = (hi >= target) if direction == 1 else (lo <= target)
        hit_stop = open_ & np.nan_to_num(hit_stop, nan=False)
        exit_px[hit_stop] = stop[hit_stop] - direction * TICK[sym]      # stop fills a tick worse
        open_ &= ~hit_stop
        if target_r > 0:
            tg = open_ & np.nan_to_num(hit_tgt, nan=False)
            exit_px[tg] = target[tg]
            open_ &= ~tg
    # anyone still open exits at the exit-slot close
    still = open_ & ~np.isnan(D["C"][:, exit_slot])
    exit_px[still] = D["C"][:, exit_slot][still] - direction * TICK[sym]
    open_ &= ~still
    took = active & ~open_ & ~np.isnan(exit_px)
    pts = (exit_px - entry_px) * direction
    contracts = np.maximum(1, np.floor(risk / (stop_dist * POINT[sym])))
    pnl = contracts * pts * POINT[sym] - contracts * FEE_RT[sym]
    return took, pnl, D["years"]


def metrics(pnl):
    n = len(pnl)
    if n < 20:
        return None
    net = float(pnl.sum()); mean = float(pnl.mean()); sd = float(pnl.std(ddof=1))
    wins = pnl[pnl > 0].sum(); losses = -pnl[pnl < 0].sum()
    t = mean / sd * math.sqrt(n) if sd > 0 else 0.0
    return {"n": n, "net": round(net, 0), "avg": round(mean, 2), "t": round(t, 2),
            "pf": round(float(wins / losses), 3) if losses > 0 else float("inf"),
            "win": round(float((pnl > 0).mean() * 100), 1)}


def run_symbol(D, sym, split, risk, rng):
    tr_mask_year = D["years"] < split
    gap_thr = float(np.nanmedian(np.abs(D["gapx"][tr_mask_year])))
    rows = []
    for entry, sig, filt, sa, tr_, ex in itertools.product(ENTRY_SLOT, SIGNALS, FILTERS, STOP_ATR, TARGET_R, EXITS):
        r = simulate(D, sym, entry, sig, filt, sa, tr_, ex, risk, gap_thr)
        if r is None:
            continue
        took, pnl, years = r
        tr_sel = took & (years < split); te_sel = took & (years >= split)
        m_tr = metrics(pnl[tr_sel]); m_te = metrics(pnl[te_sel])
        if not m_tr or not m_te:
            continue
        rows.append({"sym": sym, "entry": entry, "signal": sig, "filter": filt, "stop_atr": sa,
                     "target_r": tr_, "exit": ex, "risk": risk,
                     "n_tr": m_tr["n"], "net_tr": m_tr["net"], "pf_tr": m_tr["pf"], "t_tr": m_tr["t"], "avg_tr": m_tr["avg"],
                     "n_te": m_te["n"], "net_te": m_te["net"], "pf_te": m_te["pf"], "t_te": m_te["t"], "avg_te": m_te["avg"], "win_te": m_te["win"]})
    return rows, gap_thr


def noise_rate(D, sym, split, risk, gap_thr, trials, rng):
    """Random strategies (random entry slot + direction + stop/target) -> OOS survivor rate."""
    survived = 0; tried = 0
    for _ in range(trials):
        entry = rng.choice(list(ENTRY_SLOT)); ke = ENTRY_SLOT[entry]
        direction = rng.choice([1, -1]); sa = rng.choice(STOP_ATR); tr_ = rng.choice(TARGET_R)
        ex = rng.choice(EXITS)
        cond = rng.random(len(D["gap"])) < 0.5          # random day selection, ~half the days
        active = cond & (D["valid"] > ke) & ~np.isnan(D["atr"])
        entry_px = D["C"][:, ke] + direction * TICK[sym]
        stop_dist = sa * D["atr"]; active &= stop_dist > 4 * TICK[sym]
        if active.sum() < 60:
            continue
        stop = entry_px - direction * stop_dist; target = entry_px + direction * tr_ * stop_dist
        exit_slot = FLAT_SLOT if ex == "eod" else min(ke + HOLD_BARS[ex], FLAT_SLOT)
        open_ = active.copy(); exit_px = np.full(len(entry_px), np.nan)
        for j in range(ke + 1, exit_slot + 1):
            lo = D["L"][:, j]; hi = D["H"][:, j]
            hs = open_ & np.nan_to_num((lo <= stop) if direction == 1 else (hi >= stop), nan=False)
            exit_px[hs] = stop[hs] - direction * TICK[sym]; open_ &= ~hs
            if tr_ > 0:
                tg = open_ & np.nan_to_num((hi >= target) if direction == 1 else (lo <= target), nan=False)
                exit_px[tg] = target[tg]; open_ &= ~tg
        still = open_ & ~np.isnan(D["C"][:, exit_slot]); exit_px[still] = D["C"][:, exit_slot][still] - direction * TICK[sym]; open_ &= ~still
        took = active & ~open_ & ~np.isnan(exit_px)
        pts = (exit_px - entry_px) * direction
        contracts = np.maximum(1, np.floor(risk / (stop_dist * POINT[sym])))
        pnl = (contracts * pts * POINT[sym] - contracts * FEE_RT[sym])
        m_tr = metrics(pnl[took & (D["years"] < split)]); m_te = metrics(pnl[took & (D["years"] >= split)])
        if not m_tr or not m_te:
            continue
        tried += 1
        if m_tr["net"] > 0 and m_tr["pf"] > 1.1 and m_te["net"] > 0 and m_te["pf"] > 1.1:
            survived += 1
    return survived, tried


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--sym", default=None, help="override symbol (else inferred from filename: NQ/ES)")
    ap.add_argument("--split", type=int, default=2022, help="first out-of-sample year")
    ap.add_argument("--risk", type=float, default=100.0, help="$ risk per trade")
    ap.add_argument("--noise", type=int, default=400, help="random-strategy trials for the yardstick")
    ap.add_argument("--gap-mode", choices=("pct", "pts"), default="pct",
                    help="gap size as %% of prior close (default) or raw points (drifts with price level)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    rng = np.random.default_rng(19)

    all_rows = []
    for path in a.csv:
        sym = a.sym or ("ES" if "ES" in os.path.basename(path).upper() else "NQ")
        D = build(path)
        # gap in % of the prior close by default: a fixed point threshold drifts as the index price rises
        D["gapx"] = D["gap"] / (D["d_open"] - D["gap"]) if a.gap_mode == "pct" else D["gap"]
        rows, gap_thr = run_symbol(D, sym, a.split, a.risk, rng)
        ns, nt = noise_rate(D, sym, a.split, a.risk, gap_thr, a.noise, rng)
        all_rows += rows
        df = pd.DataFrame(rows)
        n = len(df)
        bonf_t = 0.0 if n == 0 else round(abs(_norm_ppf(1 - 0.05 / (2 * n))), 2)
        surv = df[(df.net_tr > 0) & (df.pf_tr > 1.1) & (df.net_te > 0) & (df.pf_te > 1.1) & (df.t_te >= bonf_t)] if n else df
        print("\n===== %s  (%d sessions %d-%d, split %d; MNQ/MES $%.0f risk/trade) =====" % (
            sym, len(D["days"]), D["years"].min(), D["years"].max(), a.split, a.risk))
        print("gap threshold (train median |gap|, %s): %.4f" % (a.gap_mode, gap_thr))
        print("%d configs scored. TEST profitable: %.1f%%. Bonferroni t bar for %d tests: %.2f" % (
            n, 100 * (df.net_te > 0).mean() if n else 0, n, bonf_t))
        noise_pct = (100.0 * ns / nt) if nt else 0.0
        print("survive BOTH halves (net>0, PF>1.1) + TEST t>=%.2f: %d (%.1f%%)   | random-strategy baseline: %.1f%% survive both halves" % (
            bonf_t, len(surv), 100 * len(surv) / n if n else 0, noise_pct))
        cols = ["entry", "signal", "filter", "stop_atr", "target_r", "exit", "n_tr", "pf_tr", "t_tr", "net_tr", "n_te", "pf_te", "t_te", "net_te", "win_te"]
        if len(surv):
            print("\nsurvivors (sorted by TEST t-stat):")
            print(surv.sort_values("t_te", ascending=False)[cols].head(20).to_string(index=False))
        else:
            print("\nno config survives the out-of-sample + multiple-testing bar. Top 8 by TEST t-stat (did NOT pass):")
            print(df.sort_values("t_te", ascending=False)[cols].head(8).to_string(index=False) if n else "  (none)")
    if a.out and all_rows:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        out = pd.DataFrame(all_rows)
        out.to_parquet(a.out) if a.out.endswith(".parquet") else out.to_csv(a.out, index=False)
        print("\nwrote %s (%d rows)" % (a.out, len(out)))
    return 0


def _norm_ppf(p):
    """Inverse normal CDF (Acklam) — no scipy dependency."""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    pl = 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p)); return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p <= 1 - pl:
        q = p - 0.5; r = q * q; return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    q = math.sqrt(-2 * math.log(1 - p)); return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)


if __name__ == "__main__":
    sys.exit(main())
