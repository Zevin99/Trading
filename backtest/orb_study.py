#!/usr/bin/env python3
"""Opening-range-breakout study on real MNQ-equivalent futures bars (5-minute CSV).

The setup the mnq-daytrade skill uses: wait for the opening range (09:30 ET, 15 or 30 min),
enter on the first 5-minute bar that CLOSES beyond it, stop at the range midpoint (or the
opposite side), target N x risk, flat by 15:55 ET. One MNQ contract ($2/pt).

Honest-by-construction choices
  * fills are bar-based: entry at the signal bar's close, +1 tick slippage against you;
    stops fill at the stop price -1 tick; targets fill at the target (limit, no slippage)
  * if a bar touches both stop and target, the STOP is assumed to hit first (pessimistic)
  * costs: $1.24 round trip commissions/fees per contract + the slippage above
  * a fixed, small parameter grid is run and ALL of it is printed (no cherry-picking), and each
    config is shown in-sample (2016-2020) vs out-of-sample (2021+) so a lucky fit shows up as a gap
  * NQ price == MNQ price; MNQ is 1/10th the dollars per point. Results are for 1 MNQ.

    python backtest/orb_study.py data/NQ_5m.csv
    python backtest/orb_study.py data/NQ_5m.csv --split 2021 --json out.json
"""
import argparse
import itertools
import json
import sys

import numpy as np
import pandas as pd

POINT = 2.0          # $ per index point, MNQ
TICK = 0.25
FEE_RT = 1.24        # $ per contract round trip
SLIP = TICK          # one tick each way against you (entry, stop exits)


def load_sessions(path):
    df = pd.read_csv(path)
    ts = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert("America/New_York")
    df.index = ts
    mins = df.index.hour * 60 + df.index.minute
    df = df[(mins >= 9 * 60 + 30) & (mins < 16 * 60)]
    sessions = []
    for day, g in df.groupby(df.index.date):
        if len(g) < 12 or g.index[0].hour * 60 + g.index[0].minute != 9 * 60 + 30:
            continue
        m = (g.index.hour * 60 + g.index.minute).to_numpy()
        sessions.append({"date": day, "min": m, "o": g["o"].to_numpy(), "h": g["h"].to_numpy(),
                         "l": g["l"].to_numpy(), "c": g["c"].to_numpy()})
    return sessions


def trade(S, or_bars, side, stop_rule, rr):
    """One session -> (pnl_usd, R) or None. side: long | short | both."""
    m, h, l, c = S["m"] if "m" in S else S["min"], S["h"], S["l"], S["c"]
    if len(c) <= or_bars + 1:
        return None
    oh, ol = h[:or_bars].max(), l[:or_bars].min()
    mid = (oh + ol) / 2.0
    last_entry_min = 15 * 60 + 25          # signal bar must start by 15:25 (entries before 15:30)
    for k in range(or_bars, len(c) - 1):
        if m[k] > last_entry_min:
            return None
        direction = 0
        if c[k] > oh and side in ("long", "both"):
            direction = 1
        elif c[k] < ol and side in ("short", "both"):
            direction = -1
        if not direction:
            continue
        entry = c[k] + direction * SLIP
        stop = (mid if stop_rule == "mid" else (ol if direction == 1 else oh))
        risk = (entry - stop) * direction
        if risk < 4 * TICK:                # stop on the wrong side / absurdly tight: skip the day
            return None
        target = entry + direction * rr * risk
        exit_px = None
        for j in range(k + 1, len(c)):
            if m[j] >= 15 * 60 + 55:       # flat at the 15:55 bar's open (= prior close)
                exit_px = c[j - 1] - direction * SLIP
                break
            hit_stop = (l[j] <= stop) if direction == 1 else (h[j] >= stop)
            hit_tgt = (h[j] >= target) if direction == 1 else (l[j] <= target)
            if hit_stop:                   # stop first when both touch (pessimistic)
                exit_px = stop - direction * SLIP
                break
            if hit_tgt:
                exit_px = target
                break
        if exit_px is None:
            exit_px = c[-1] - direction * SLIP
        pts = (exit_px - entry) * direction
        return pts * POINT - FEE_RT, (pts - FEE_RT / POINT) / risk
    return None


def stats(trades):
    if not trades:
        return {"n": 0}
    pnl = np.array([t[0] for t in trades]); R = np.array([t[1] for t in trades])
    wins, losses = pnl[pnl > 0].sum(), -pnl[pnl < 0].sum()
    eq = np.cumsum(pnl)
    dd = float((np.maximum.accumulate(eq) - eq).max()) if len(eq) else 0.0
    return {"n": int(len(pnl)), "win": round(float((pnl > 0).mean() * 100), 1), "net": round(float(pnl.sum()), 0),
            "avg": round(float(pnl.mean()), 2), "avgR": round(float(R.mean()), 3),
            "pf": round(float(wins / losses), 2) if losses else float("inf"), "maxdd": round(dd, 0)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--split", type=int, default=2021, help="first out-of-sample year")
    ap.add_argument("--json", help="write all results here")
    a = ap.parse_args(argv)

    sessions = load_sessions(a.csv)
    print("%d sessions, %s -> %s" % (len(sessions), sessions[0]["date"], sessions[-1]["date"]))
    grid = list(itertools.product((3, 6), ("long", "short", "both"), ("mid", "opposite"), (1.0, 2.0)))
    rows = []
    for or_bars, side, stop_rule, rr in grid:
        ins, oos = [], []
        for S in sessions:
            t = trade(S, or_bars, side, stop_rule, rr)
            if t:
                (oos if S["date"].year >= a.split else ins).append(t)
        rows.append({"or_min": or_bars * 5, "side": side, "stop": stop_rule, "R": rr,
                     "all": stats(ins + oos), "in_sample": stats(ins), "out_of_sample": stats(oos)})

    print("\n1 MNQ, costs in. IS = before %d, OOS = %d onward.  net=$ , avgR=expectancy per trade in R\n" % (a.split, a.split))
    print("%-4s %-5s %-8s %-3s | %-34s | %-34s" % ("OR", "side", "stop", "R", "in-sample", "out-of-sample"))
    f = lambda s: "n=%-4d win%%=%-4s net=%-7s avgR=%-6s pf=%-4s" % (s["n"], s["win"], s["net"], s["avgR"], s["pf"]) if s["n"] else "no trades"
    for r in rows:
        print("%-4d %-5s %-8s %-3s | %-34s | %-34s" % (r["or_min"], r["side"], r["stop"], r["R"], f(r["in_sample"]), f(r["out_of_sample"])))
    both_pos = [r for r in rows if r["in_sample"].get("avgR", -1) > 0 and r["out_of_sample"].get("avgR", -1) > 0]
    print("\nconfigs with positive expectancy in BOTH halves: %d of %d" % (len(both_pos), len(rows)))
    for r in both_pos:
        print("   OR%d %s %s %sR   IS avgR %s   OOS avgR %s   (all-years net $%s, maxDD $%s)" % (
            r["or_min"], r["side"], r["stop"], r["R"], r["in_sample"]["avgR"], r["out_of_sample"]["avgR"],
            r["all"]["net"], r["all"]["maxdd"]))
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(rows, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
