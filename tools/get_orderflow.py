#!/usr/bin/env python3
"""Buy CME trades data from Databento and boil it down to a small order-flow file you can hand back.

Why this exists: real order flow needs the AGGRESSOR SIDE of every trade, which 1-minute OHLCV does not carry.
The `trades` schema does. Raw trades are large, so this script downloads them and immediately reduces them to one
row per 5-minute bar (buy volume, sell volume, delta, trade count, OHLC). Three months comes out a few MB.

    python tools/get_orderflow.py cost      # free. Prices the download, fetches nothing.
    python tools/get_orderflow.py get       # prices it, asks you to type yes, then downloads.

Needs DATABENTO_API_KEY:
    Windows:   setx DATABENTO_API_KEY "db-..."     then open a NEW terminal
    Mac/Linux: export DATABENTO_API_KEY="db-..."

Writes data/orderflow_5m_<SYM>.csv  ->  send that file back for the edge test.
"""
import os, sys
from pathlib import Path
import numpy as np, pandas as pd
import databento as db

DATASET = "GLBX.MDP3"
SCHEMA = "trades"
SYMBOL = os.environ.get("OF_SYMBOL", "MNQ.c.0")      # OF_SYMBOL=NQ.c.0 for the big contract
START = os.environ.get("OF_START", "2026-09-01")
END = os.environ.get("OF_END", "2026-12-01")
OUT = Path(__file__).resolve().parent.parent / "data"


def client():
    k = os.environ.get("DATABENTO_API_KEY")
    if not k:
        sys.exit("DATABENTO_API_KEY is not set. See the header of this file.")
    return db.Historical(k)


def price(c):
    usd = c.metadata.get_cost(dataset=DATASET, schema=SCHEMA, symbols=[SYMBOL], stype_in="continuous",
                              start=START, end=END)
    size = c.metadata.get_billable_size(dataset=DATASET, schema=SCHEMA, symbols=[SYMBOL], stype_in="continuous",
                                        start=START, end=END)
    print("%s  %s  %s to %s" % (SYMBOL, SCHEMA, START, END))
    print("  cost      : $%.2f   (new accounts start with $125 of free credit)" % usd)
    print("  data size : %.2f GB billable" % (size / 1e9))
    return usd


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "cost"
    c = client()
    usd = price(c)
    if cmd != "get":
        print("\nNothing downloaded. Run with 'get' to download.")
        return
    if input("\nType yes to spend $%.2f of credit and download: " % usd).strip().lower() != "yes":
        sys.exit("cancelled, nothing downloaded")
    print("downloading...", flush=True)
    data = c.timeseries.get_range(dataset=DATASET, schema=SCHEMA, symbols=[SYMBOL], stype_in="continuous",
                                  start=START, end=END)
    df = data.to_df()
    print("  %d trades" % len(df), flush=True)
    if "side" not in df.columns:
        sys.exit("no 'side' column: this schema did not return an aggressor side")

    t = df.index.tz_convert("America/New_York") if df.index.tz else df.index.tz_localize("UTC").tz_convert("America/New_York")
    df = df.assign(ny=t, bucket=t.floor("5min"))
    px = df["price"].astype(float); sz = df["size"].astype(float)

    # Databento marks the aggressor side, but which letter means "buyer aggressed" must not be assumed:
    # getting it backwards silently inverts every signal. Decide it from the data instead - within a bar, the
    # aggressor side that dominates should move price in its own direction.
    isA = df["side"].astype(str).str.upper().str[0].eq("A")
    g = df.groupby("bucket")
    volA = sz.where(isA, 0).groupby(df["bucket"]).sum()
    volB = sz.where(~isA, 0).groupby(df["bucket"]).sum()
    o = g["price"].first(); cl = g["price"].last()
    corrA = np.corrcoef((volA - volB).reindex(o.index).fillna(0), (cl - o).fillna(0))[0, 1]
    a_is_buy = corrA > 0
    print("  sign check: delta using A-as-buy correlates %+.3f with the same-bar price move -> A means %s"
          % (corrA, "BUYER aggressed" if a_is_buy else "SELLER aggressed (signs flipped)"))
    buy, sell = (volA, volB) if a_is_buy else (volB, volA)

    out = pd.DataFrame({
        "buy_vol": buy, "sell_vol": sell,
        "delta": buy - sell, "volume": buy + sell, "trades": g.size(),
        "open": o, "high": g["price"].max(), "low": g["price"].min(), "close": cl,
    }).reset_index().rename(columns={"bucket": "ts_ny"})
    out = out[(out.ts_ny.dt.hour * 60 + out.ts_ny.dt.minute >= 9 * 60 + 30) &
              (out.ts_ny.dt.hour * 60 + out.ts_ny.dt.minute < 16 * 60)]
    OUT.mkdir(exist_ok=True)
    p = OUT / ("orderflow_5m_%s.csv" % SYMBOL.split(".")[0])
    out.to_csv(p, index=False)
    print("wrote %s  (%d five-minute bars, %.1f MB)" % (p, len(out), p.stat().st_size / 1e6))
    print("Send that file back for the edge test.")


if __name__ == "__main__":
    main()
