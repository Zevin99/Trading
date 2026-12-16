#!/usr/bin/env python3
"""Buy NQ 1-minute OHLCV from Databento and write data/NQ_1m.parquet (the shape backtest/data1m.py reads).

Prices the window first and REFUSES to download if it costs more than OF_BUDGET, so the free credit cannot be
overrun into a card charge. Key comes from DATABENTO_API_KEY (proxy-injected in this environment).
    OF_BUDGET=12.00 OF_START=2017-12-01 OF_END=2026-12-16 python tools/get_nq_1m.py
"""
import os, sys
from pathlib import Path
import pandas as pd, databento as db

DATASET, SYMBOL, SCHEMA = "GLBX.MDP3", os.environ.get("OF_SYMBOL", "NQ.c.0"), "ohlcv-1m"
START = os.environ.get("OF_START", "2017-12-01")
END = os.environ.get("OF_END", "2026-12-16")
BUDGET = float(os.environ.get("OF_BUDGET", "12.00"))
OUT = Path(__file__).resolve().parent.parent / "data"; OUT.mkdir(exist_ok=True)

c = db.Historical(os.environ["DATABENTO_API_KEY"])
usd = c.metadata.get_cost(dataset=DATASET, schema=SCHEMA, symbols=[SYMBOL], stype_in="continuous",
                          start=START, end=END)
print("%s %s  %s -> %s   cost $%.2f  (budget $%.2f)" % (SYMBOL, SCHEMA, START, END, usd, BUDGET), flush=True)
if usd > BUDGET:
    sys.exit("REFUSED: $%.2f exceeds the budget of $%.2f. Nothing downloaded." % (usd, BUDGET))

print("downloading...", flush=True)
data = c.timeseries.get_range(dataset=DATASET, schema=SCHEMA, symbols=[SYMBOL], stype_in="continuous",
                              start=START, end=END)
df = data.to_df()
print("  %s rows" % format(len(df), ","), flush=True)
keep = [k for k in ["open", "high", "low", "close", "volume", "instrument_id", "symbol"] if k in df.columns]
df = df[keep]
df.index.name = "ts_event"
p = OUT / "NQ_1m.parquet"
df.to_parquet(p)
print("wrote %s  (%.1f MB)  %s -> %s" % (p, p.stat().st_size / 1e6, df.index.min(), df.index.max()))
