"""Port of the indicator "Inverse Fair Value Gap° [Pro+]" (Pine v5), traded as a strategy on 9 years of NQ.

The indicator has no orders, so the trade is what it draws:
  * entry  = close of the inversion bar (its entryPrice)
  * target = the nearest untaken BSL (long) / SSL (short) it projects; setups with no target are skipped
  * exit on a loss = its invalidation: a close back below the gap bottom (long) / above the top (short), "Close" mode
  * one position at a time; costs 0.9 pt round turn + 0.5 pt slippage on market fills (entry, invalidation exit)
Defaults: liquidity TF 15m, swing lookback 15, require sweep (window 8 bars), raw FVG expiry 80, threshold "All",
no session filter, bias neutral.

Faithful quirks:
  * request.security(15m, high) with lookahead_off: on historical bars a lower-TF chart sees each 15m bar's high
    from the chart bar that closes it; ta.pivothigh then runs on THAT chart-bar series with 15 CHART bars each side.
  * swing bar = the chart bar (last 150) whose high is closest to the pivot value.
  * bullish raw FVGs register only while a BSL sweep is active, bearish ones only while an SSL sweep is active,
    and a +IFVG needs an active SSL sweep, a -IFVG an active BSL sweep (exactly as the code reads).
"""
import sys, math
import numpy as np, pandas as pd

FEE, SLIP = 0.9, 0.5


def load():
    return pd.read_parquet("/home/user/Trading/data/NQ_1m.parquet")[["open", "high", "low", "close"]]


def bars(df1, m):
    if m == 1: return df1
    return df1.resample("%dmin" % m, label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def run(df1, chart=5, liq=15, swing=15, window=8, require_sweep=True, expiry=80, max_swings=8, prop_flat=False, invalid="close"):
    C = bars(df1, chart)
    O, H, L, Cl = (C[k].values for k in ("open", "high", "low", "close"))
    T = C.index
    n = len(C)
    # liquidity series on chart bars (value of the last 15m bar that has closed by this chart bar's close)
    if liq == chart:
        lh, ll = H.copy(), L.copy()
    else:
        Q = bars(df1, liq)
        qclose = Q.index + pd.Timedelta(minutes=liq)
        cclose = T + pd.Timedelta(minutes=chart)
        pos = np.searchsorted(qclose.values, cclose.values, side="right") - 1
        lh = np.where(pos >= 0, Q.high.values[np.clip(pos, 0, None)], np.nan)
        ll = np.where(pos >= 0, Q.low.values[np.clip(pos, 0, None)], np.nan)
    ny = T.tz_convert("America/New_York"); hm = (ny.hour * 60 + ny.minute).values
    bsl = []; ssl = []          # [price, bar, taken]
    raw = []                    # [top, bottom, rightBar, bullOrigin, sweepPrice]
    sinceB = sinceS = 9999
    lastSB = lastSS = np.nan
    posn = None; trades = []
    sw = swing
    for i in range(n):
        h, l, c = H[i], L[i], Cl[i]
        # ---------- manage the open trade (from the bar after entry)
        if posn is not None:
            s = posn["d"]
            posn["mae"] = max(posn["mae"], (posn["e"] - l) if s == 1 else (h - posn["e"]))
            posn["mfe"] = max(posn["mfe"], (h - posn["e"]) if s == 1 else (posn["e"] - l))
            px = None
            if (s == 1 and h >= posn["tp"]) or (s == -1 and l <= posn["tp"]): px, why = posn["tp"], "target"
            elif (s == 1 and c < posn["inv"]) or (s == -1 and c > posn["inv"]): px, why = c - SLIP * s, "invalidated"
            elif prop_flat and hm[i] + chart >= 17 * 60 and hm[i] < 17 * 60: px, why = c - SLIP * s, "flat 17:00"
            if px is not None:
                pts = (px - posn["e"]) * s - FEE
                trades.append(dict(t_in=posn["t"], t_out=T[i], d=s, e=posn["e"], tp=posn["tp"], inv=posn["inv"], exit=px, why=why, pts=pts,
                                   R=pts / posn["risk"], risk=posn["risk"] + SLIP + FEE, mae=posn["mae"] + FEE, mfe=posn["mfe"]))
                posn = None
        # ---------- swings on the liquidity series (pivot confirmed sw chart bars later)
        k = i - sw
        if k - sw >= 0 and not np.isnan(lh[k - sw]):
            cv = lh[k]
            if all(cv > lh[k - j] for j in range(1, sw + 1)) and all(cv >= lh[k + j] for j in range(1, sw + 1)):
                lo_ = max(0, i - 150); seg = np.abs(H[lo_:i + 1][::-1] - cv); b = i - int(np.argmin(seg))
                bsl.append([cv, b, False]); bsl = bsl[-max_swings:]
            cv = ll[k]
            if all(cv < ll[k - j] for j in range(1, sw + 1)) and all(cv <= ll[k + j] for j in range(1, sw + 1)):
                lo_ = max(0, i - 150); seg = np.abs(L[lo_:i + 1][::-1] - cv); b = i - int(np.argmin(seg))
                ssl.append([cv, b, False]); ssl = ssl[-max_swings:]
        # ---------- sweeps
        bs = ss = False
        for sp in reversed(bsl):
            if not sp[2] and h > sp[0] and i > sp[1]: sp[2] = True; bs = True; lastSB = sp[0]
        for sp in reversed(ssl):
            if not sp[2] and l < sp[0] and i > sp[1]: sp[2] = True; ss = True; lastSS = sp[0]
        sinceB = 0 if bs else sinceB + 1
        sinceS = 0 if ss else sinceS + 1
        bAct, sAct = sinceB <= window, sinceS <= window
        # ---------- raw FVGs
        if i >= 2:
            if l > H[i - 2] and (bAct or not require_sweep): raw.append([l, H[i - 2], i, True, lastSB])
            if h < L[i - 2] and (sAct or not require_sweep): raw.append([L[i - 2], h, i, False, lastSS])
        new = []
        for j in range(len(raw) - 1, -1, -1):
            top, bot, rb, bull, swp = raw[j]
            if i - rb > expiry:
                raw.pop(j); continue
            up = (not bull) and c > top; dn = bull and c < bot
            if up or dn:
                ok = (sAct if up else bAct) or not require_sweep
                if ok:
                    d = 1 if up else -1
                    tgt = np.nan
                    pool = bsl if d == 1 else ssl
                    for sp in reversed(pool):
                        if not sp[2] and sp[1] < i: tgt = sp[0]; break
                    inv = bot if d == 1 else top
                    if invalid == "swing" and not np.isnan(swp): inv = swp
                    new.append((d, tgt, inv))
                raw.pop(j)
        # ---------- open a trade on a new setup (entry at this bar's close)
        if posn is None and new:
            for d, tgt, inv in new:
                if np.isnan(tgt): continue
                if prop_flat and (16 * 60 + 45 <= hm[i] < 18 * 60): continue
                e = c + SLIP * d
                if (d == 1 and not (inv < c < tgt)) or (d == -1 and not (tgt < c < inv)): continue
                posn = dict(d=d, e=e, tp=tgt, inv=inv, risk=abs(e - inv), t=T[i], mae=0.0, mfe=0.0)
                break
    return pd.DataFrame(trades)


def summary(tr, label):
    if not len(tr): print(label, "no trades"); return None
    x = tr.pts.values; n = len(x); t = x.mean() / (x.std(ddof=1) / math.sqrt(n))
    eq = np.cumsum(x * 2); dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max()
    print("%s: trades %d | win %.0f%% | avg %.2f pts (%.2f R) | t %.2f | $%.0f on 1 MNQ | worst drawdown $%.0f | avg loss on invalidation %.1f pts | worst trade %.0f pts"
          % (label, n, 100 * (x > 0).mean(), x.mean(), tr.R.mean(), t, eq[-1], dd, tr[tr.why == "invalidated"].pts.mean(), x.min()), flush=True)
    return tr


if __name__ == "__main__":
    df1 = load()
    for ch in (15, 5, 1):
        tr = summary(run(df1, chart=ch), "%dm chart" % ch)
        if tr is not None:
            y = pd.to_datetime(tr.t_out).dt.tz_convert("America/New_York").dt.year
            print(tr.groupby(y).pts.agg(["count", "mean"]).T.round(1).to_string())
            print("  longs %.2f (n %d) | shorts %.2f (n %d) | exits %s" % (tr[tr.d == 1].pts.mean(), (tr.d == 1).sum(), tr[tr.d == -1].pts.mean(), (tr.d == -1).sum(), tr.why.value_counts().to_dict()))
            tr.to_csv("/home/user/Trading/research/ifvg_pro_trades_%dm.csv" % ch, index=False)
