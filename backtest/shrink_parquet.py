#!/usr/bin/env python3
"""Shrink a Databento 1-minute OHLCV parquet (63 MB -> 20 MB for NQ) with NO change to any value the backtests read.

Drops the constant/unused columns (rtype, publisher_id, symbol), stores prices as float32 (exact for quarter-point prices
below 4 million), volume as uint32, and re-encodes with BYTE_STREAM_SPLIT + zstd. The result is a drop-in replacement:
backtest/data1m.py reads it unchanged and builds identical session matrices (verified on all 26 arrays).
    python backtest/shrink_parquet.py data/NQ_1m.parquet data/NQ_1m_small.parquet
"""
import sys
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq


def main(src, dst):
    d = pd.read_parquet(src)
    for c in ("open", "high", "low", "close"):
        x = d[c].to_numpy()
        if not np.allclose(x * 4, np.round(x * 4)) or np.abs(x).max() > 4_000_000:
            raise SystemExit("%s is not on a quarter-point grid, float32 would not be lossless" % c)
    out = pd.DataFrame({c: d[c].astype("float32") for c in ("open", "high", "low", "close")}, index=d.index)
    out["volume"] = d["volume"].astype("uint32"); out["instrument_id"] = d["instrument_id"].astype("uint32")
    pq.write_table(pa.Table.from_pandas(out), dst, compression="zstd", compression_level=19, use_dictionary=False,
                   use_byte_stream_split=True, row_group_size=1_000_000)
    b = pd.read_parquet(dst)
    ok = all(np.array_equal(d[c].to_numpy(), b[c].to_numpy().astype("float64")) for c in ("open", "high", "low", "close")) \
        and np.array_equal(d["volume"].to_numpy(), b["volume"].to_numpy().astype("uint64")) and d.index.equals(b.index)
    print("wrote %s, lossless check: %s" % (dst, ok))


if __name__ == "__main__":
    main(*sys.argv[1:3])
