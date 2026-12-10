"""Python ports of the farm's two strategies, operating on a UTC-indexed OHLCV frame.

Each returns a per-bar direction list (-1/0/+1) for engine.run. These mirror the Pine
in farm/pine/ as closely as a close-processed backtest allows (indicators use Wilder RMA
like TradingView's ta.rsi / ta.atr). Honest about fills: exits trigger on the close that
breaches a level, not intrabar.
"""
import pandas as pd
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def _rma(s, n):
    return s.ewm(alpha=1.0 / n, adjust=False).mean()


def rsi(close, n=2):
    d = close.diff()
    up = d.clip(lower=0.0)
    dn = (-d).clip(lower=0.0)
    rs = _rma(up, n) / _rma(dn, n).replace(0.0, 1e-12)
    return 100.0 - 100.0 / (1.0 + rs)


def atr(df, n=14):
    pc = df["c"].shift(1)
    tr = pd.concat([df["h"] - df["l"], (df["h"] - pc).abs(), (df["l"] - pc).abs()], axis=1).max(axis=1)
    return _rma(tr, n)


def rsi2_daily(df, buy=10, trend=200, exit_sma=5, max_hold=10, allow_long=True):
    """Connors RSI-2 long-only mean reversion. Buy deep dips above the 200-SMA, exit on
    the bounce (close>SMA5) or after max_hold bars. Returns direction (0/+1)."""
    c = df["c"]
    r = rsi(c, 2).values
    sma_t = c.rolling(trend).mean().values
    sma_x = c.rolling(exit_sma).mean().values
    cl = c.values
    out = [0] * len(cl)
    pos = 0
    held = 0
    for i in range(len(cl)):
        if pos == 1:
            held += 1
            if cl[i] > sma_x[i] or held >= max_hold:
                pos = 0
                held = 0
        if pos == 0 and allow_long and sma_t[i] == sma_t[i] and r[i] == r[i]:  # not NaN
            if cl[i] > sma_t[i] and r[i] < buy:
                pos = 1
                held = 0
        out[i] = pos
    return out


def orb_ny_open(df, atr_len=14, trail_mult=2.0, use_regime=True,
                allow_long=False, allow_short=True,
                or_start="09:30", or_end="10:00", entry_end="11:30", flat_at="15:45"):
    """NY-open opening-range breakout with an ATR trailing stop, one trade/day, flat by close.
    Short-biased by default (the edge in the proxy tests). Returns direction (-1/0/+1).

    Needs intraday bars. The opening range is built or_start..or_end ET; a break is taken
    until entry_end ET; the position trails by trail_mult*ATR and is closed at flat_at ET.
    """
    et = df.index.tz_convert(ET)
    tod = [t.strftime("%H:%M") for t in et]
    day = [t.strftime("%Y-%m-%d") for t in et]
    ema = df["c"].ewm(span=200, adjust=False).mean().values
    a = atr(df, atr_len).values
    o, h, l, c = df["o"].values, df["h"].values, df["l"].values, df["c"].values
    out = [0] * len(c)

    pos = 0
    entry_px = 0.0
    trail = None
    cur_day = None
    or_hi = or_lo = None
    traded = False

    def in_window(t, a0, a1):
        return a0 <= t < a1

    for i in range(len(c)):
        if day[i] != cur_day:                         # new session: reset
            cur_day, or_hi, or_lo, traded, pos, trail = day[i], None, None, False, 0, None

        t = tod[i]
        if in_window(t, or_start, or_end):            # build opening range
            or_hi = h[i] if or_hi is None else max(or_hi, h[i])
            or_lo = l[i] if or_lo is None else min(or_lo, l[i])

        # manage an open position (ATR trailing stop, close-based)
        if pos == -1:
            s = c[i] + a[i] * trail_mult
            trail = s if trail is None else min(trail, s)
            if c[i] > trail:
                pos = 0
        elif pos == 1:
            s = c[i] - a[i] * trail_mult
            trail = s if trail is None else max(trail, s)
            if c[i] < trail:
                pos = 0

        # entries during the entry window only
        if pos == 0 and not traded and or_hi is not None and in_window(t, or_end, entry_end):
            reg_ok_short = (not use_regime) or (c[i] < ema[i])
            reg_ok_long = (not use_regime) or (c[i] > ema[i])
            if allow_short and c[i] < or_lo and reg_ok_short:
                pos, entry_px, trail, traded = -1, c[i], None, True
            elif allow_long and c[i] > or_hi and reg_ok_long:
                pos, entry_px, trail, traded = 1, c[i], None, True

        if t >= flat_at:                              # flat into the close
            pos = 0

        out[i] = pos
    return out


REGISTRY = {
    "rsi2": {"fn": rsi2_daily, "kind": "daily",
             "desc": "RSI-2 mean reversion (long-only, daily)"},
    "orb": {"fn": orb_ny_open, "kind": "intraday",
            "desc": "NY-open ORB short with ATR trailing stop (intraday, flat by close)"},
}
