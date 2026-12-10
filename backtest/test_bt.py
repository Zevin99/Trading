#!/usr/bin/env python3
"""Offline tests for the backtester: engine math, loader parsing, and both strategies on
synthetic data. No network, no real data file needed. Run: python backtest/test_bt.py"""
import os
import sys
import tempfile

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine
import loader
import strategies

ok = []


def check(name, cond):
    ok.append((name, bool(cond)))


# 1) engine hand-computed case: long 10 units, +10% then close at a loss
idx = pd.to_datetime(["2020-01-01", "2020-01-02", "2020-01-03"], utc=True)
df = pd.DataFrame({"o": [100, 110, 99], "h": [100, 110, 99], "l": [100, 110, 99],
                   "c": [100, 110, 99], "v": [0, 0, 0]}, index=idx)
r = engine.run(df, [1, 1, 0], {"mode": "notional", "usd": 1000, "mult": 1.0}, initial=1000.0)
check("engine net = -10", abs(r["net_profit"] - (-10.0)) < 1e-6)
check("engine 1 trade", r["trades"] == 1)
check("engine max_dd = 110 (1100->990)", abs(r["max_drawdown"] - 110.0) < 1e-6)

# 2) contracts sizing + mult (MNQ-like): 1 contract, +50 points, mult 2 -> +100
idx2 = pd.to_datetime(["2020-01-01", "2020-01-02"], utc=True)
df2 = pd.DataFrame({"o": [100, 150], "h": [100, 150], "l": [100, 150],
                    "c": [100, 150], "v": [0, 0]}, index=idx2)
r2 = engine.run(df2, [-1, 0], {"mode": "contracts", "n": 1, "mult": 2.0}, initial=25000.0)
check("short 1 contract, +50pts move -> -100 (short loses)", abs(r2["net_profit"] - (-100.0)) < 1e-6)

# 3) loader: CSV with ISO ts + fixed-point price rescale (1e-9)
tmp = tempfile.mkdtemp()
fp = os.path.join(tmp, "fx.csv")
with open(fp, "w") as fh:
    fh.write("ts_event,open,high,low,close,volume\n")
    for i, px in enumerate([100, 101, 102]):
        fh.write(f"2020-01-0{i+1}T00:00:00Z,{px*10**9},{px*10**9},{px*10**9},{px*10**9},5\n")
ld = loader.load_csv(fp)
check("loader rescales 1e-9 fixed-point", abs(float(ld['c'].iloc[-1]) - 102.0) < 1e-6)
check("loader indexes UTC datetimes", str(ld.index.tz) == "UTC" and len(ld) == 3)

# 4) rsi2 on a synthetic daily series with deep dips above a rising trend
import math
closes = []
px = 100.0
for i in range(400):
    px *= (1 + 0.003)                        # strong uptrend (keeps price well above SMA200)
    if i % 23 == 0 and i > 210:
        px *= 0.92                           # sharp dip -> RSI(2) oversold -> buy signal
    closes.append(round(px, 2))
didx = pd.date_range("2020-01-01", periods=400, freq="D", tz="UTC")
ddf = pd.DataFrame({"o": closes, "h": closes, "l": closes, "c": closes, "v": 0}, index=didx)
dirn = strategies.rsi2_daily(ddf)
check("rsi2 produces long entries", sum(1 for d in dirn if d == 1) > 0)
rr = engine.run(ddf, dirn, {"mode": "notional", "usd": 25000, "mult": 1.0}, initial=25000.0)
check("rsi2 runs end-to-end with trades", rr["trades"] > 0 and isinstance(rr["net_profit"], float))

# 5) orb on synthetic intraday: a down-trend day should trigger a profitable short
rows = []
for day in range(3):
    base = pd.Timestamp(f"2020-03-0{day+2} 09:30", tz=strategies.ET)
    for m in range(390):                      # 09:30 -> 16:00, 1-min bars
        t = base + pd.Timedelta(minutes=m)
        if m < 30:                            # opening range oscillates ~100
            c = 100 + (0.4 if m % 2 else -0.4)
        else:                                 # then it declines all session
            c = 100 - (m - 30) * 0.02
        rows.append((t.tz_convert("UTC"), c + 0.1, c + 0.15, c - 0.15, c))
oidx = pd.DatetimeIndex([r[0] for r in rows])
odf = pd.DataFrame({"o": [r[1] for r in rows], "h": [r[2] for r in rows],
                    "l": [r[3] for r in rows], "c": [r[4] for r in rows],
                    "v": 0}, index=oidx)
odir = strategies.orb_ny_open(odf, use_regime=False)   # regime off: isolate the break logic
shorts = sum(1 for d in odir if d == -1)
check("orb takes short trades on a breakdown", shorts > 0)
check("orb is flat at/after 15:45 ET", odir[-1] == 0)
ro = engine.run(odf, odir, {"mode": "contracts", "n": 1, "mult": 2.0}, initial=25000.0)
check("orb short profits in a downtrend", ro["net_profit"] > 0)

passed = sum(v for _, v in ok)
for name, v in ok:
    print(("  PASS " if v else "  FAIL ") + name)
print(f"{passed}/{len(ok)} backtest checks passed")
sys.exit(0 if passed == len(ok) else 1)
