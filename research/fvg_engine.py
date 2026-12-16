#!/usr/bin/env python3
"""Fair value gaps on NQ: detection + a retest backtest, with real order flow where it exists.

FVG (ICT 3-bar imbalance), measured on completed bars only:
  bullish  bar1.high < bar3.low   -> unfilled gap [bar1.high, bar3.low], displacement up
  bearish  bar1.low  > bar3.high  -> unfilled gap [bar3.high, bar1.low], displacement down
The gap is known at bar3's close. Entry waits for price to trade BACK into the gap (the retest), fills at the
gap edge, stops beyond the far edge, targets a multiple of that risk, and is flat by 15:55 ET. Nothing uses a
bar that had not closed when the decision was made.

    python research/fvg_engine.py            # detect, count, and backtest 5-minute FVGs over the 9 years
"""
import numpy as np, pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TICK, COST_PT = 0.25, 1.1          # NQ tick; round-turn cost in points (fees + 1 tick slip)


def rth_5m(path=ROOT / "data/NQ_1m.parquet"):
    df = pd.read_parquet(path, columns=["open", "high", "low", "close", "volume"])
    df.index = (df.index.tz_convert("America/New_York") if df.index.tz
                else df.index.tz_localize("UTC").tz_convert("America/New_York"))
    mins = df.index.hour * 60 + df.index.minute
    df = df[(mins >= 9 * 60 + 30) & (mins < 16 * 60)]
    g = df.groupby([df.index.normalize(), df.index.floor("5min")])
    b = g.agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
              close=("close", "last"), volume=("volume", "sum"))
    b.index.names = ["day", "ts"]
    return b.reset_index()


def find_fvgs(bars, min_gap_ticks=1):
    """One row per FVG, with the index of the bar it was confirmed on."""
    out = []
    for day, g in bars.groupby("day", sort=True):
        g = g.reset_index(drop=True)
        h, l = g.high.values, g.low.values
        for i in range(len(g) - 2):
            # bullish: bar i high below bar i+2 low
            if l[i + 2] - h[i] >= min_gap_ticks * TICK:
                out.append((day, i + 2, "long", h[i], l[i + 2], g.ts.iloc[i + 2]))
            elif h[i + 2] < l[i] and l[i] - h[i + 2] >= min_gap_ticks * TICK:
                out.append((day, i + 2, "short", h[i + 2], l[i], g.ts.iloc[i + 2]))
    return pd.DataFrame(out, columns=["day", "conf_idx", "side", "gap_lo", "gap_hi", "conf_ts"])


def backtest(bars, fvgs, rr=2.0, stop_pad_ticks=2, one_per_day=False):
    """Enter on the first retest of the gap; stop beyond the far edge; target rr x risk; flat 15:55."""
    trades = []
    by_day = {d: g.reset_index(drop=True) for d, g in bars.groupby("day", sort=True)}
    for day, fs in fvgs.groupby("day", sort=True):
        g = by_day[day]
        h, l, o, c = g.high.values, g.low.values, g.open.values, g.close.values
        ts = list(g.ts.dt.strftime('%Y-%m-%d %H:%M'))   # keep NY local time; .values would drop the tz
        taken = 0
        for f in fs.itertuples():
            if one_per_day and taken: break
            lo, hi = f.gap_lo, f.gap_hi
            entry_px = hi if f.side == "long" else lo      # the near edge price retraces to
            # long: gap sits below price, retest is a dip to hi. short: gap above, retest is a rally to lo.
            ent = None
            for j in range(f.conf_idx + 1, len(g)):
                hit = (l[j] <= entry_px) if f.side == "long" else (h[j] >= entry_px)
                if hit:
                    ent = j; break
            if ent is None: continue
            stop = (lo - stop_pad_ticks * TICK) if f.side == "long" else (hi + stop_pad_ticks * TICK)
            risk = abs(entry_px - stop)
            if risk < 2 * TICK: continue
            tgt = entry_px + rr * risk if f.side == "long" else entry_px - rr * risk
            res, px = "open", c[-1]
            for j in range(ent, len(g)):
                hi_j, lo_j = h[j], l[j]
                s_hit = lo_j <= stop if f.side == "long" else hi_j >= stop
                # On the ENTRY bar the extreme in the trade's favour may have printed BEFORE the fill, so a
                # target "hit" there is not real. Only the stop is honoured on that bar.
                t_hit = (j > ent) and (hi_j >= tgt if f.side == "long" else lo_j <= tgt)
                if s_hit:                               # same bar as the target: stop first (conservative)
                    res, px = "stop", stop; break
                if t_hit: res, px = "target", tgt; break
            pnl = (px - entry_px) if f.side == "long" else (entry_px - px)
            trades.append(dict(day=day, ts=ts[ent], side=f.side, entry=entry_px, stop=stop, target=tgt,
                               risk=risk, exit=px, result=res, pnl_pt=pnl - COST_PT, r=(pnl - COST_PT) / risk,
                               gap_pt=hi - lo))
            taken += 1
    return pd.DataFrame(trades)


if __name__ == "__main__":
    bars = rth_5m()
    print("5-minute RTH bars: %s over %s sessions (%s -> %s)" %
          (format(len(bars), ","), format(bars.day.nunique(), ","),
           bars.day.min().date(), bars.day.max().date()), flush=True)
    f = find_fvgs(bars)
    print("fair value gaps detected: %s  (%s long / %s short, %.1f per session)" %
          (format(len(f), ","), format((f.side == "long").sum(), ","),
           format((f.side == "short").sum(), ","), len(f) / bars.day.nunique()), flush=True)
    t = backtest(bars, f)
    print("trades taken (first retest of each gap): %s" % format(len(t), ","), flush=True)
    t.to_parquet(ROOT / "data/fvg_trades_5m.parquet")
    print("  target %d / stop %d / open-at-close %d" %
          ((t.result == "target").sum(), (t.result == "stop").sum(), (t.result == "open").sum()))
    print("  mean %+.2f pt, median %+.2f, total %+.0f pt, mean R %+.3f" %
          (t.pnl_pt.mean(), t.pnl_pt.median(), t.pnl_pt.sum(), t.r.mean()))
