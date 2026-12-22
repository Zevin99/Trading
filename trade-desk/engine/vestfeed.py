"""Vest's own live candles (the public ones its chart shows): no login, read only, nothing is ever sent but the request.
bars(market, interval) -> OHLCV in New York time, the newest bar still forming. Raises when Vest can't be reached."""
import json, threading, time, urllib.request
import pandas as pd
from . import net as _net

URL = "https://api-gateway.hz.vestmarkets.com/v2/klines?symbol=%s&interval=%s"
SYMS = {"NAS100": "NDX-USD-PERP", "BTC": "BTC-PERP", "GOLD": "GC-PERP"}
MIN = {"1m": 1, "5m": 5, "15m": 15}
TTL = {"1m": 4, "5m": 15, "15m": 20}
_C, _L = {}, threading.Lock()


def bars(market, interval="1m"):
    k = (market, interval)
    with _L:
        h = _C.get(k)
        if h and time.time() - h[0] < TTL[interval]:
            if isinstance(h[1], Exception): raise h[1]
            return h[1]
    try:
        req = urllib.request.Request(URL % (SYMS[market], interval), headers={"User-Agent": "Mozilla/5.0"})
        d = json.loads(_net.urlopen(req, timeout=10).read())["data"]
        df = pd.DataFrame([[float(x) for x in r[1:6]] for r in d], columns=["open", "high", "low", "close", "volume"],
                          index=pd.to_datetime([int(r[0]) for r in d], unit="ms", utc=True).tz_convert("America/New_York")).sort_index()
        df = df[~df.index.duplicated(keep="last") & (df.high >= df.low) & (df.close > 0)]
        if len(df) < 30: raise RuntimeError("Vest sent too few candles")
    except Exception as ex: df = ex
    with _L: _C[k] = (time.time(), df)
    if isinstance(df, Exception): raise df
    return df


def closed(df, interval, now=None):
    now = pd.Timestamp.now(tz="America/New_York") if now is None else now
    return df[df.index + pd.Timedelta(minutes=MIN[interval]) <= now]
