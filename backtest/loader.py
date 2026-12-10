"""Load OHLCV bars for backtesting from Databento files or plain CSV.

Supported inputs (auto-detected by extension):
  * .dbn / .dbn.zst  — Databento Binary, read via the `databento` package. Any OHLCV
    schema (ohlcv-1s/1m/1h/1d) is used directly; a trades/mbp schema is resampled to bars.
  * .csv             — columns auto-detected (ts/open/high/low/close/volume). Databento
    CSV with fixed-point integer prices (1e-9) is rescaled automatically.

Returns a pandas DataFrame indexed by a UTC DatetimeIndex with float columns
o, h, l, c, v (sorted, de-duplicated). Everything downstream speaks this one shape.
No network, no API key — this reads local files only.
"""
import os
import pandas as pd

OHLCV = ["o", "h", "l", "c", "v"]


def _finalize(df):
    df = df[~df.index.duplicated(keep="last")].sort_index()
    for col in OHLCV:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["o", "h", "l", "c"])
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("index is not datetime after load")
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    else:
        df.index = df.index.tz_convert("UTC")
    df.index.name = "ts"
    return df[OHLCV]


def _rescale_if_fixed_point(df):
    """Databento DBN prices are 1e-9 fixed-point ints; CSV exports may keep them raw.
    If closes look like integers in the billions, rescale by 1e-9."""
    med = df["c"].astype("float64").abs().median()
    if med > 1e7:  # no real instrument we trade is priced in tens of millions
        for col in ("o", "h", "l", "c"):
            df[col] = df[col].astype("float64") / 1e9
    return df


def load_csv(path):
    df = pd.read_csv(path)
    cols = {c.lower().strip(): c for c in df.columns}

    def pick(*names):
        for n in names:
            if n in cols:
                return cols[n]
        return None

    tcol = pick("ts_event", "ts_recv", "timestamp", "ts", "time", "date", "datetime")
    o, h, l, c = pick("open", "o"), pick("high", "h"), pick("low", "l"), pick("close", "c", "price")
    v = pick("volume", "v", "size", "vol")
    if tcol is None or c is None:
        raise ValueError(f"CSV missing a time or price column; saw {list(df.columns)}")
    # timestamps: epoch ns/us/ms/s or ISO string
    ts = df[tcol]
    if pd.api.types.is_numeric_dtype(ts):
        n = float(ts.iloc[0])
        unit = "ns" if n > 1e17 else "us" if n > 1e14 else "ms" if n > 1e11 else "s"
        idx = pd.to_datetime(ts, unit=unit, utc=True)
    else:
        idx = pd.to_datetime(ts, utc=True)
    out = pd.DataFrame({
        "o": (df[o] if o else df[c]).to_numpy(),
        "h": (df[h] if h else df[c]).to_numpy(),
        "l": (df[l] if l else df[c]).to_numpy(),
        "c": df[c].to_numpy(),
        "v": (df[v].to_numpy() if v else 0.0)})
    out.index = pd.DatetimeIndex(idx)  # assign after build: avoids 0..N vs datetime realignment -> NaN
    return _finalize(_rescale_if_fixed_point(out))


def load_dbn(path, resample="1min"):
    import databento as db
    store = db.DBNStore.from_file(path)
    df = store.to_df()  # float prices, ts_event (UTC) index
    df.columns = [c.lower() for c in df.columns]
    if {"open", "high", "low", "close"}.issubset(df.columns):  # an ohlcv schema
        out = df.rename(columns={"open": "o", "high": "h", "low": "l",
                                 "close": "c", "volume": "v"})
        if "v" not in out.columns:
            out["v"] = 0.0
        return _finalize(out[OHLCV])
    if "price" in df.columns:  # trades / mbp-1 -> resample to bars
        px = df["price"].astype("float64")
        sz = df["size"].astype("float64") if "size" in df.columns else pd.Series(0.0, index=df.index)
        bars = pd.DataFrame({
            "o": px.resample(resample).first(), "h": px.resample(resample).max(),
            "l": px.resample(resample).min(), "c": px.resample(resample).last(),
            "v": sz.resample(resample).sum()}).dropna(subset=["c"])
        return _finalize(bars)
    raise ValueError(f"DBN schema has neither OHLCV nor price columns: {list(df.columns)}")


def load(path, resample="1min"):
    low = path.lower()
    if low.endswith(".dbn") or low.endswith(".dbn.zst"):
        return load_dbn(path, resample=resample)
    if low.endswith(".csv"):
        return load_csv(path)
    raise ValueError(f"unknown data file type: {os.path.basename(path)} (want .dbn/.dbn.zst/.csv)")
