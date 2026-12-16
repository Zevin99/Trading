#!/usr/bin/env python3
"""Spend a fixed Databento budget on NY-open (09:30-10:30 ET) NQ trades, newest sessions first.

Prices every day with metadata.get_cost (free) before downloading it, and stops before the running total
would pass BUDGET. Reduces each day to 5-minute order-flow bars (buy/sell volume, delta, OHLC) and appends them
to data/orderflow_nyopen_5m_<SYM>.csv, with a ledger so a rerun resumes. Key comes from DATABENTO_API_KEY.
    OF_BUDGET=85 OF_SYMBOL=NQ.c.0 python tools/get_orderflow_window.py
"""
import os, sys, json
from pathlib import Path
import numpy as np, pandas as pd, databento as db

DATASET, SYMBOL = "GLBX.MDP3", os.environ.get("OF_SYMBOL", "NQ.c.0")
BUDGET = float(os.environ.get("OF_BUDGET", "85"))
LAST = os.environ.get("OF_LAST", "2026-12-15")
OUT = Path(__file__).resolve().parent.parent / "data"; OUT.mkdir(exist_ok=True)
tag = SYMBOL.split(".")[0]
CSV, LEDGER = OUT / f"orderflow_nyopen_5m_{tag}.csv", OUT / f"orderflow_nyopen_ledger_{tag}.json"
c = db.Historical(os.environ["DATABENTO_API_KEY"])
led = json.loads(LEDGER.read_text()) if LEDGER.exists() else {"spent": 0.0, "days": {}}

def window(d):
    s = pd.Timestamp(f"{d} 09:30", tz="America/New_York").tz_convert("UTC")
    return s.isoformat(), (s + pd.Timedelta(hours=1)).isoformat()

def reduce(df):
    t = df.index.tz_convert("America/New_York")
    df = df.assign(bucket=t.floor("5min")); sz = df["size"].astype(float)
    isA = df["side"].astype(str).str.upper().str[0].eq("A")
    isB = df["side"].astype(str).str.upper().str[0].eq("B")
    g = df.groupby("bucket")
    out = pd.DataFrame({"a_vol": sz.where(isA, 0).groupby(df["bucket"]).sum(),
                        "b_vol": sz.where(isB, 0).groupby(df["bucket"]).sum(),
                        "trades": g.size(), "open": g["price"].first(), "high": g["price"].max(),
                        "low": g["price"].min(), "close": g["price"].last()})
    return out.reset_index().rename(columns={"bucket": "ts_ny"})

day = pd.Timestamp(LAST)
n = 0
while True:
    if day.dayofweek >= 5 or str(day.date()) in led["days"]:
        day -= pd.Timedelta(days=1)
        if day < pd.Timestamp("2016-01-01"): break
        continue
    d = str(day.date()); s, e = window(d)
    try:
        usd = c.metadata.get_cost(dataset=DATASET, schema="trades", symbols=[SYMBOL], stype_in="continuous", start=s, end=e)
    except Exception as ex:
        print("price fail", d, str(ex)[:100]); break
    if usd == 0:
        led["days"][d] = 0.0
    else:
        if led["spent"] + usd > BUDGET:
            print("budget reached before", d); break
        data = c.timeseries.get_range(dataset=DATASET, schema="trades", symbols=[SYMBOL], stype_in="continuous", start=s, end=e)
        df = data.to_df()
        if len(df):
            r = reduce(df); r.insert(0, "date", d)
            r.to_csv(CSV, mode="a", header=not CSV.exists(), index=False)
        led["spent"] = round(led["spent"] + usd, 4); led["days"][d] = round(usd, 4)
        n += 1
        LEDGER.write_text(json.dumps(led))  # every day, so a kill can never leave a paid day unrecorded
        if n % 20 == 0:
            print(f"{d} days={n} spent=${led['spent']:.2f}", flush=True)
    day -= pd.Timedelta(days=1)
LEDGER.write_text(json.dumps(led))
print(f"DONE days={n} spent=${led['spent']:.2f} csv={CSV}")
