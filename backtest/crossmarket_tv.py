#!/usr/bin/env python3
"""Candidate A's rule on index futures the search NEVER saw, using TradingView 5-minute bars.

The search only ever looked at NQ (and ES as a check). If "buy the first break of the 45-minute opening range on a
gap-up day" is a real behaviour of index futures rather than a quirk of NQ's history, it should show up in the Dow,
the Russell and the S&P too. This runs the identical rule on each market's own bars, with that market's own tick size
and micro-contract value, and reports the result in R (profit divided by the stop distance) so the markets compare.

5-minute bars are used because that is how far TradingView history reaches; backtest/validate_5m.py shows the
5-minute version reproduces the 1-minute engine on NQ to 0.7% ($17,690 vs $17,817, correlation 0.997).

Everything a session needs (prior close, ATR14, opening range) is built from the bars themselves, previous sessions
only - no look-ahead. Costs: 1 tick of slippage each way plus $1.24 round turn on the micro contract.

    python backtest/crossmarket_tv.py NQ=file1.json,file2.json YM=file3.json ...
"""
import datetime
from zoneinfo import ZoneInfo
import json
import os
import sys
from collections import defaultdict

import numpy as np

# tick size, micro-contract dollars per point, full-size dollars per point
MARKETS = {
    "NQ": (0.25, 2.0, 20.0, "Nasdaq-100"),
    "ES": (0.25, 5.0, 50.0, "S&P 500"),
    "YM": (1.00, 0.50, 5.0, "Dow Jones"),
    "RTY": (0.10, 5.0, 50.0, "Russell 2000"),
}
FEE_USD = 1.24          # round turn on the micro
GAP_MIN = 0.0015
STOPK = 0.25
OR_BARS, FIRST_BAR, LAST_BAR, FLAT_BAR = 9, 9, 53, 77
ATR_LEN = 14
ET = ZoneInfo("America/New_York")   # a real zone, not a fixed offset: summer sessions are EDT (UTC-4)


def sessions(paths):
    """TradingView 5-minute JSON -> {day: (o, h, l, c) arrays in session order}, newest files win on overlap"""
    bars = {}
    for p in paths:
        j = json.load(open(p, encoding="utf-8"))
        b = j["bars"]
        if isinstance(b, dict):
            rows = zip(b["t"], b["o"], b["h"], b["l"], b["c"])
        else:
            rows = ((x["t"], x["o"], x["h"], x["l"], x["c"]) for x in b)
        for t, o, h, l, c in rows:
            bars[t] = (o, h, l, c)
    day = defaultdict(list)
    for t in sorted(bars):
        d = datetime.datetime.fromtimestamp(t, ET)
        # the regular session of CME index futures starts 09:30 ET; bars stamped 16:00+ are the 16:00-16:15 tail
        if d.hour * 60 + d.minute < 9 * 60 + 30 or d.hour >= 16:
            continue
        day[d.date().isoformat()].append(bars[t])
    return {k: np.array(v, float) for k, v in sorted(day.items()) if len(v) >= 70}


def run(name, paths, verbose=False):
    tick, micro, full, label = MARKETS[name]
    sess = sessions(paths)
    days = list(sess)
    fee_pts = FEE_USD / micro                      # the round turn, in points of this market
    prevC = None
    atr = None
    tr_seed = []
    trades = []
    for d in days:
        b = sess[d]
        o, h, l, c = b[:, 0], b[:, 1], b[:, 2], b[:, 3]
        sO, sH, sL, sC = o[0], h.max(), l.min(), c[-1]
        if prevC is not None and atr is not None:
            gap = (sO - prevC) / prevC
            sd = STOPK * atr
            if gap > GAP_MIN and sd > 2 * tick and len(b) >= FLAT_BAR:
                hi = h[:OR_BARS].max()
                sig = next((k for k in range(FIRST_BAR, min(LAST_BAR, len(b) - 2) + 1) if c[k] > hi), None)
                if sig is not None:
                    f = sig + 1
                    ent = o[f] + tick
                    stop = ent - sd
                    ex, why = None, "held to the close"
                    for j in range(f, min(FLAT_BAR, len(b))):
                        if l[j] <= stop:
                            ex, why = min(stop, o[j]) - tick, "stopped out"
                            break
                    if ex is None:
                        ex = o[min(FLAT_BAR, len(b) - 1)] - tick
                    pts = (ex - ent) - fee_pts
                    trades.append(dict(day=d, R=pts / sd, usd_micro=pts * micro, pts=pts, stop_pts=sd, why=why, gap=100 * gap))
                    if verbose:
                        print("    %s gap %+.2f%%  stop %.1f pts  %-16s %+8.2f pts  %+.3f R" % (d, 100 * gap, sd, why, pts, pts / sd))
        # roll the daily state forward (previous sessions only)
        tr = (sH - sL) if prevC is None else max(sH - sL, abs(sH - prevC), abs(sL - prevC))
        if atr is None:
            tr_seed.append(tr)
            if len(tr_seed) >= ATR_LEN:
                atr = float(np.mean(tr_seed))
        else:
            atr = (atr * (ATR_LEN - 1) + tr) / ATR_LEN
        prevC = sC
    return days, trades, label, micro


def main(args):
    print("Candidate A's rule on other index futures - TradingView 5-minute bars, each market's own tick and micro value")
    print("R = profit / stop distance, so the markets compare. Costs: 1 tick each way + $1.24 round turn.\n")
    print("market                sessions  window                    trades  per-session  avg R    total R   net $ (1 micro)  wins")
    rows = []
    for a in args:
        name, _, files = a.partition("=")
        days, tr, label, micro = run(name, files.split(","), verbose="-v" in sys.argv)
        if not days:
            print("%-20s  no sessions" % name)
            continue
        R = np.array([t["R"] for t in tr]) if tr else np.array([])
        usd = np.array([t["usd_micro"] for t in tr]) if tr else np.array([])
        rows.append((name, label, len(days), R))
        print("%-4s %-16s %6d  %s -> %s  %5d  %9.1f%%  %+.3f  %+8.2f  %+13.0f  %3.0f%%"
              % (name, label, len(days), days[0], days[-1], len(tr), 100 * len(tr) / len(days),
                 R.mean() if len(R) else np.nan, R.sum() if len(R) else 0, usd.sum() if len(usd) else 0,
                 100 * (R > 0).mean() if len(R) else np.nan))
    if rows:
        allR = np.concatenate([r[3] for r in rows if len(r[3])])
        print("\npooled across the markets shown: %d trades, avg %+.3f R, %.0f%% winners" % (len(allR), allR.mean(), 100 * (allR > 0).mean()))
        print("NQ over 2016-2026 on the full 1-minute history: +0.282 R a trade (590 trades) - the number to compare against.")


if __name__ == "__main__":
    main([a for a in sys.argv[1:] if not a.startswith("-")] or sys.exit(__doc__))
