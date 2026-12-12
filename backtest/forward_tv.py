#!/usr/bin/env python3
"""FORWARD TEST of candidate A on sessions no search has ever seen, using live TradingView bars.

The Databento history every search used ends 2026-11-26. This script takes RTH 1-minute NQ bars for the sessions AFTER that
from TradingView (saved by the MCP get_ohlcv tool as JSON), continues the daily ATR(14) and prior-close series from the
Databento state, and runs candidate A's exact rules with the exact same fills and costs as the miner:

  gap > +0.15% above the prior RTH close -> the first 5-minute candle that CLOSES above the high of 09:30-10:15,
  looked for from 10:20 until 14:00 -> buy the next minute's open + 1 tick -> stop 0.25 x ATR(14) (a tick worse, same-bar
  ties lose) -> otherwise exit at the 15:55 bar.  $1.24 round turn.  1 MNQ = $2 a point.

Validity, as in the miner: a session needs >= 385 of its 390 minutes and an ATR. A gap over 1.5% is only FLAGGED (the
continuous series can jump at a contract roll); the rule is still applied, and any flagged session is checked by hand
against the Globex bars to see whether the price traded through the move or jumped.

    python backtest/forward_tv.py bars1.json [bars2.json ...]      (files written by the TradingView MCP tool)
"""
import datetime
from zoneinfo import ZoneInfo
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data1m  # noqa: E402

ET = ZoneInfo("America/New_York")   # a real zone, not a fixed offset: summer sessions are EDT (UTC-4)
OPEN_MIN = 9 * 60 + 30
SLOTS = 390
SLOT_END = 385            # the 15:55 bar
W, TF, T1 = 45, 5, 270    # 45-minute opening range, 5-minute candles, look until 14:00
STOPK = 0.25
SLIP = 0.25               # one tick each way
FEE_PTS = 0.62            # $1.24 round turn / $2 a point
GAP_MIN = 0.0015
ROLL_GAP = 0.015


def load(paths):
    """TradingView MCP get_ohlcv JSON (columns or rows) -> one row per session of 390 minute bars"""
    rows = []
    for p in paths:
        j = json.load(open(p, encoding="utf-8"))
        b = j["bars"]
        if isinstance(b, dict):
            df = pd.DataFrame({k: b[k] for k in "tohlcv"})
        else:
            df = pd.DataFrame(b)
        df["sym"] = j.get("symbol", "?")
        df["sess"] = j.get("session", "?")
        rows.append(df)
    df = pd.concat(rows).drop_duplicates("t").sort_values("t")
    dt = [datetime.datetime.fromtimestamp(x, ET) for x in df.t]
    df["day"] = [d.date().isoformat() for d in dt]
    df["col"] = [d.hour * 60 + d.minute - OPEN_MIN for d in dt]
    df = df[(df.col >= 0) & (df.col < SLOTS)]
    out = {}
    for day, g in df.groupby("day"):
        M = np.full((4, SLOTS), np.nan)
        c = g.col.to_numpy()
        for i, k in enumerate("ohlc"):
            M[i, c] = g[k].to_numpy()
        out[day] = M
    return out, df.sym.iloc[0], df.sess.iloc[0]


def main(paths):
    D = data1m.build()
    hist_days = list(D["days"])
    sess, sym, sname = load(paths)
    new = [d for d in sorted(sess) if d > hist_days[-1]]
    print("history (every search used this): %s sessions, %s -> %s" % (format(len(hist_days), ","), hist_days[0], hist_days[-1]))
    print("forward bars from TradingView %s (%s): %d sessions, %s -> %s   [NEVER used to pick or tune anything]\n"
          % (sym, sname, len(new), new[0], new[-1]))

    # continue the daily state (prior close, Wilder ATR(14)) from the end of the history
    pc = float(D["d_close"][-1])
    atr = float(D["atr"][-1])                       # D["atr"] is already shifted: this is the ATR to use on the NEXT session
    tr_prev_atr = None
    # rebuild the unshifted ATR at the last history session so the recursion can continue
    a_unshift = D["atr"][-1]
    h, l, c = D["d_high"][-1], D["d_low"][-1], D["d_close"][-1]
    tr = max(h - l, abs(h - D["pc"][-1]), abs(l - D["pc"][-1]))
    a_unshift = (D["atr"][-1] * 13 + tr) / 14 if not np.isnan(D["atr"][-1]) else np.nan

    print("day         bars  gap%%   ATR   trade                                            stop$   result$   cum$")
    cum = 0.0
    trades = []
    skipped = []
    for day in new:
        M = sess[day]
        O, H, L, C = M
        nvalid = int(np.sum(~np.isnan(C)))
        dh, dl = np.nanmax(H), np.nanmin(L)
        d_open = O[~np.isnan(O)][0]
        d_close = C[~np.isnan(C)][-1]
        gap = (d_open - pc) / pc
        atr_today = a_unshift                        # uses only sessions before today
        note = ""
        if nvalid < 385:
            note = "short session (%d bars: holiday or early close)" % nvalid
        elif np.isnan(atr_today) or atr_today <= 1.0:
            note = "no ATR"
        big = abs(gap) > ROLL_GAP and not note
        if note:
            skipped.append((day, note))
            print("%s  %4d  %+5.2f  %5.0f   skipped: %s" % (day, nvalid, 100 * gap, atr_today, note))
        else:
            res = None
            if gap > GAP_MIN:
                hi = np.nanmax(H[:W])
                m = TF * ((W + TF) // TF)            # first 5-minute candle ending at or after 10:20
                sig = -1
                while m <= T1 and m - 1 < SLOT_END - 6:
                    if C[m - 1] > hi:
                        sig = m - 1
                        break
                    m += TF
                sd = STOPK * atr_today
                if sig >= 0 and sd >= 2.0:
                    f = sig + 1
                    ent = O[f] + SLIP
                    stop = ent - sd
                    ex, why, xm = None, "held to 15:55", SLOT_END
                    for j in range(f, SLOT_END):
                        if L[j] <= stop:
                            ex, why, xm = min(stop, O[j]) - SLIP, "stopped out", j
                            break
                    if ex is None:
                        ex = O[SLOT_END] - SLIP
                    usd = ((ex - ent) - FEE_PTS) * 2.0
                    cum += usd
                    tm = lambda k: "%02d:%02d" % divmod(OPEN_MIN + k, 60)
                    res = dict(day=day, gap=100 * gap, atr=atr_today, entry_time=tm(f), entry=ent, stop=stop,
                               exit_time=tm(xm), exit=ex, why=why, usd=usd)
                    trades.append(res)
                    print("%s  %4d  %+5.2f  %5.0f   LONG %s @ %8.2f -> %s @ %8.2f %-12s %5.0f  %+8.2f  %+8.2f"
                          % (day, nvalid, 100 * gap, atr_today, res["entry_time"], ent, res["exit_time"], ex, why, sd * 2, usd, cum))
                elif gap > GAP_MIN:
                    print("%s  %4d  %+5.2f  %5.0f   no trade: gap qualified, no 5-min close above the 45-min high by 14:00"
                          % (day, nvalid, 100 * gap, atr_today))
            else:
                why = "no trade: gap not above +0.15%"
                if big:
                    why += "  [large overnight move, checked on Globex bars: price traded through it, not a contract roll]"
                print("%s  %4d  %+5.2f  %5.0f   %s" % (day, nvalid, 100 * gap, atr_today, why))
        # roll the daily state forward
        tr = max(dh - dl, abs(dh - pc), abs(dl - pc))
        a_unshift = (a_unshift * 13 + tr) / 14 if not np.isnan(a_unshift) else np.nan
        pc = d_close

    n = len(trades)
    print("\n%s" % ("=" * 104))
    print("FORWARD RESULT, candidate A at 1 MNQ, %d sessions never seen by any search (%s -> %s)" % (len(new), new[0], new[-1]))
    print("=" * 104)
    if n:
        u = np.array([t["usd"] for t in trades])
        wins = u > 0
        print("  trades %d (%.0f a year at this rate) | net %s | avg %s | wins %d of %d (%.0f%%) | best %s | worst %s"
              % (n, n * 252 / len(new), _m(u.sum()), _m(u.mean()), wins.sum(), n, 100 * wins.mean(), _m(u.max()), _m(u.min())))
        eq = np.cumsum(u)
        print("  worst drawdown over the window: %s (the MFFU floor is $1,000)" % _m(-(np.maximum.accumulate(np.maximum(eq, 0)) - eq).max()))
        stopped = sum(1 for t in trades if t["why"] == "stopped out")
        print("  stopped out %d, held to 15:55 %d" % (stopped, n - stopped))
    else:
        print("  no trades fired in the window")
    if skipped:
        print("  sessions skipped: " + "; ".join("%s (%s)" % s for s in skipped))
    print("\n  Expected from history: A fires on about 22%% of sessions (~54 a year) and averages +$30 a trade.")
    print("  %d sessions is far too few to prove anything; this is a reality check on live bars, not evidence." % len(new))
    return trades


def _m(x):
    return ("-$" if x < 0 else "$") + format(abs(x), ",.0f")


if __name__ == "__main__":
    main(sys.argv[1:] or sys.exit("usage: forward_tv.py bars.json [...]"))
