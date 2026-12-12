#!/usr/bin/env python3
"""Build daybot/trade_log.json: the real MNQ opening-range-breakout trade sequences the optimizer artifact replays.

Source: 1-minute NQ bars (== MNQ prices) 2016-01 .. 2026-11, run through the same numba trade kernel as the 100k miner (backtest/miner100k, prop_mffu25.trade_paths).
Variants: direction (L = long on gap-up days, LS = long on gap-up + short on gap-down, SYM = long or short on every day, first break wins)
x gap threshold (0, 0.05, 0.10, 0.15, 0.25 %) x stop cap in points (none, 150, 125, 100, 75: the stop is min(0.25 ATR, cap) and the trade is re-simulated with that stop).
Per trade we keep what the friction model needs: gross points before slippage and commission, stop distance, max adverse excursion, the uncapped stop distance (for the
ATR gate) and ATR relative to its 120-session median (for the doubled-slippage rule).  Run:  python daybot/build_trade_log.py   (needs data/NQ_1m.parquet)
"""
import os, sys, json, datetime
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backtest")); os.chdir(ROOT)
import prop_mffu25 as X, miner100k as M

GAPS = [0.0, 0.0005, 0.0010, 0.0015, 0.0025]
CAPS = [None, 150, 125, 100, 75]
A0 = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0]


def run(p, arr_base, F, atr):
    a = list(arr_base); a[5] = atr; a[12] = F
    S = len(atr); has = np.zeros(S, np.bool_); pnl = np.zeros(S); nb = np.zeros(S, np.int64); best = np.zeros((S, X.NB)); worst = np.zeros((S, X.NB))
    X.trade_paths(np.array(p, float), *a, np.ones(S), has, pnl, nb, best, worst)
    side = np.zeros(S)
    return has, pnl, nb, worst


def main():
    D, P, arr = X.build(); S = len(P["years"]); days = [str(d)[:10] for d in np.array(D["days"], dtype="datetime64[D]")]
    atr_raw = P["atr"].copy(); valid = P["valid"]
    atr_med = np.array([np.nanmedian(D["atr"][max(0, i - 120):i]) if i > 20 else np.nan for i in range(S)])
    rel = np.nan_to_num(atr_raw / atr_med, nan=1.0)
    gap = (P["d_open"] - P["pc"]) / np.where(P["pc"] == 0, np.nan, P["pc"])
    out = {}
    for g in GAPS:
        Fm = np.vstack([(gap > g) & valid, (gap < -g) & valid, valid])
        for dname in ("L", "LS", "SYM", "FL", "FLS", "FSYM"):
            if dname in ("SYM", "FSYM") and g != GAPS[0]: continue
            for cap in CAPS:
                atr = atr_raw if cap is None else np.minimum(atr_raw, cap / 0.25)
                runs = []
                if dname == "L": runs = [(0, 0, +1)]
                elif dname == "LS": runs = [(0, 0, +1), (1, 1, -1)]
                elif dname == "FL": runs = [(0, 1, -1)]                 # fade: short when the 5m close breaks ABOVE the range on a gap-up day
                elif dname == "FLS": runs = [(0, 1, -1), (1, 0, +1)]     # ... and long when it breaks BELOW the range on a gap-down day
                else: runs = [(2, 2, 0)]
                rows = []
                for fid, dmode, sd_ in runs:
                    p = list(A0); p[9] = fid; p[6] = dmode; p[7] = 1.0 if dname.startswith("F") else 0.0
                    has, pnl, nb, worst = run(p, arr, Fm, atr)
                    for d in np.where(has)[0]:
                        n = int(nb[d]); mae = max(0.0, -worst[d, :n].min() / 2.0)
                        G = pnl[d] / 2.0 + M.FEE_PTS + 2 * M.SLIP
                        side = sd_ if sd_ else 0                        # SYM: side recovered below
                        rows.append((int(d), side, G, 0.25 * atr[d], mae, 0.25 * atr_raw[d], rel[d]))
                rows.sort()
                key = "%s|%s|%s" % (dname, "na" if dname in ("SYM", "FSYM") else ("%.4f" % g), "none" if cap is None else cap)
                out[key] = dict(day=[r[0] for r in rows], side=[r[1] for r in rows], g=[int(round(r[2] * 4)) for r in rows], sd=[int(round(r[3] * 4)) for r in rows],
                                mae=[int(round(r[4] * 4)) for r in rows], sdr=[int(round(r[5] * 4)) for r in rows], rel=[int(round(r[6] * 100)) for r in rows])
        print("gap %.4f done" % g, flush=True)
    meta = dict(built=datetime.date.today().isoformat(), source="data/NQ_1m.parquet via backtest/miner100k + prop_mffu25.trade_paths", sessions=S, first=days[0], last=days[-1],
                baseline=dict(slip_pts_per_side=M.SLIP, commission_pts_round_turn=M.FEE_PTS, usd_per_point=2.0), rule="45-min opening range, first 5m close beyond it, stop 0.25 ATR (capped), exit 15:55",
                gaps=GAPS, caps=CAPS, note="g, sd, mae, sdr are in quarter-points (x4); rel = ATR / its 120-session median x100; sd = stop distance used, sdr = uncapped")
    path = os.path.join(ROOT, "daybot", "trade_log.json")
    with open(path, "w") as f: json.dump(dict(meta=meta, days=days, variants=out), f, separators=(",", ":"))
    k = "L|0.0015|none"; v = out[k]
    print("wrote %s  %.2f MB  variants %d | %s: %d trades, net $ at 1 MNQ %.0f" % (path, os.path.getsize(path) / 1e6, len(out), k, len(v["day"]), sum((g / 4 - 0.5 - 0.62) * 2 for g in v["g"])))


if __name__ == "__main__":
    main()
