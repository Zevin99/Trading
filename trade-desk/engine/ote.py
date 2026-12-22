"""OTE Range + iFVG Entry, the user's Pine strategy at its default settings: 30-minute swing range, .705 pullback, 15-minute
inversion FVG entry at the close, stop at the retracement low/high, 3.2R target. Same code as research/ote_ifvg.py.
run(bars) takes 15-minute (or finer) CLOSED bars and returns (closed trades, open trade, what it is waiting for)."""
import numpy as np, pandas as pd


def bars(df1, minutes):
    r = df1.resample("%dmin" % minutes, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return r


def pivots(h, l, ln):
    n = len(h); ph = np.full(n, np.nan); pl = np.full(n, np.nan)
    for b in range(ln, n - ln):
        c = h[b]
        if all(c > h[b - k] for k in range(1, ln + 1)) and all(c >= h[b + k] for k in range(1, ln + 1)): ph[b] = c
        c = l[b]
        if all(c < l[b - k] for k in range(1, ln + 1)) and all(c <= l[b + k] for k in range(1, ln + 1)): pl[b] = c
    return ph, pl


def run(df1, htf=30, ltf=15, piv=3, rr=3.2, slmode="retrace", fTop=0.62, fMid=0.705, extend=True, maxAge=60,
        need_retrace=True, one_per_range=True, prop_flat=False, fee=0.9, slip=0.5):
    C = bars(df1, ltf); H30 = bars(df1, htf)
    T = C.index.values.astype("datetime64[ns]").astype(np.int64)  # ns
    O, Hh, Ll, Cc = C.open.values, C.high.values, C.low.values, C.close.values
    htf_ns = htf * 60 * 10**9
    # HTF swing events: visible from the open of HTF bar b+piv+1 until the next HTF bar
    hh, hl = H30.high.values, H30.low.values
    ht = H30.index.values.astype("datetime64[ns]").astype(np.int64)
    ph, pl = pivots(hh, hl, piv)
    ev = {}
    for b in range(len(ht) - piv - 1):
        at = ht[b + piv + 1]
        if not np.isnan(ph[b]): ev.setdefault(at, [None, None])[0] = (ph[b], ht[b])
        if not np.isnan(pl[b]): ev.setdefault(at, [None, None])[1] = (pl[b], ht[b])
    et_hm = ((C.index.tz_convert("America/New_York").hour * 60 + C.index.tz_convert("America/New_York").minute).values)

    state = 0; dr = 0; rHi = rLo = np.nan; rHiT = rLoT = None; clearT = None; fired = False
    sPH = sPL = np.nan; sPHt = sPLt = None
    dGaps = []; uGaps = []        # [top, bot, time(mid candle), idx]
    lastL = lastS = None
    pos = None; trades = []

    def lvl(f): return rHi - (rHi - rLo) * f if dr == 1 else rLo + (rHi - rLo) * f

    n = len(C)
    for i in range(n):
        t = T[i]; h = Hh[i]; l = Ll[i]; c = Cc[i]
        # ---------------- manage an open position (exits evaluated on bars after the entry bar)
        if pos is not None:
            s = pos["d"]
            adv = (pos["e"] - l) if s == 1 else (h - pos["e"]); fav = (h - pos["e"]) if s == 1 else (pos["e"] - l)
            px = None; why = None
            if (s == 1 and l <= pos["sl"]) or (s == -1 and h >= pos["sl"]):
                px = (min(O[i], pos["sl"]) - slip) if s == 1 else (max(O[i], pos["sl"]) + slip); why = "stop"
                adv = max(adv, (pos["e"] - px) * s)
            elif (s == 1 and h >= pos["tp"]) or (s == -1 and l <= pos["tp"]):
                px = pos["tp"]; why = "target"; fav = max(fav, abs(pos["tp"] - pos["e"]))
            elif prop_flat and et_hm[i] == 16 * 60 + 45:            # prop firms: flat before the 17:00 ET close
                px = c - slip * s; why = "flat 16:59"
            pos["mae"] = max(pos["mae"], adv); pos["mfe"] = max(pos["mfe"], fav)
            if px is not None:
                pts = (px - pos["e"]) * s - fee
                trades.append(dict(t_in=pos["t"], t_out=int(t), d=s, e=pos["e"], sl=pos["sl0"], tp=pos["tp"], exit=px, why=why,
                                   pts=pts, R=pts / pos["risk"], risk=pos["risk"] + slip + fee, mae=pos["mae"] + fee, mfe=pos["mfe"]))
                pos = None
        # ---------------- iFVG (entry TF = chart TF)
        lTop = lBot = lTim = None
        keep = []
        for g in dGaps:
            expired = i - g[3] > maxAge; inverted = c > g[0]
            if inverted and not expired and (lTim is None or g[2] > lTim): lTop, lBot, lTim = g[0], g[1], g[2]
            if not (expired or inverted): keep.append(g)
        dGaps = keep
        sTop = sBot = sTim = None
        keep = []
        for g in uGaps:
            expired = i - g[3] > maxAge; inverted = c < g[1]
            if inverted and not expired and (sTim is None or g[2] > sTim): sTop, sBot, sTim = g[0], g[1], g[2]
            if not (expired or inverted): keep.append(g)
        uGaps = keep
        if i >= 2:
            if h < Ll[i - 2]: dGaps.append([Ll[i - 2], h, T[i - 1], i])
            if l > Hh[i - 2]: uGaps.append([l, Hh[i - 2], T[i - 1], i])
            dGaps = dGaps[-40:]; uGaps = uGaps[-40:]
        eLSigT = t if lTim is not None else None
        eSSigT = t if sTim is not None else None
        # ---------------- new HTF swings
        e = ev.get(t)
        newPH = newPL = False
        if e:
            if e[0] and (sPHt is None or e[0][1] != sPHt): sPH, sPHt = e[0]; newPH = True
            if e[1] and (sPLt is None or e[1][1] != sPLt): sPL, sPLt = e[1]; newPL = True
        if (newPH or newPL) and state != 2 and sPHt is not None and sPLt is not None:
            cDir = 1 if sPHt > sPLt else -1
            endT = sPHt if cDir == 1 else sPLt
            fresh = clearT is None or endT > clearT
            same = state == 1 and dr == cDir and ((rLoT == sPLt and sPH <= rHi) if cDir == 1 else (rHiT == sPHt and sPL >= rLo))
            if fresh and not same:
                dr = cDir; rHi, rHiT, rLo, rLoT = sPH, sPHt, sPL, sPLt; state = 1; fired = False
                legEndT = rHiT if dr == 1 else rLoT
                j0 = i
                while j0 - 1 >= 0 and i - j0 < 900 and T[j0 - 1] >= legEndT: j0 -= 1
                started = False
                for j in range(j0, i):
                    hj, lj = Hh[j], Ll[j]
                    if not started:
                        started = (hj >= rHi if dr == 1 else lj <= rLo) or T[j] >= legEndT + htf_ns
                        continue
                    if state == 1:
                        if extend:
                            if dr == 1 and hj > rHi: rHi, rHiT = hj, T[j]
                            elif dr == -1 and lj < rLo: rLo, rLoT = lj, T[j]
                        if (dr == 1 and lj <= lvl(fMid)) or (dr == -1 and hj >= lvl(fMid)): state = 2
                    if state == 2 and (hj > rHi or lj < rLo):
                        state = 0; clearT = T[j]; break
        # ---------------- live bar: extend, tap, clear
        if state == 1:
            if extend:
                if dr == 1 and h > rHi: rHi, rHiT = h, t
                elif dr == -1 and l < rLo: rLo, rLoT = l, t
            if (dr == 1 and l <= lvl(fMid)) or (dr == -1 and h >= lvl(fMid)): state = 2
        if state == 2 and (h > rHi or l < rLo):
            state = 0; clearT = t
        # ---------------- signals
        newL = eLSigT is not None and (lastL is None or eLSigT != lastL)
        newS = eSSigT is not None and (lastS is None or eSSigT != lastS)
        if newL: lastL = eLSigT
        if newS: lastS = eSSigT
        longSig = state == 2 and dr == 1 and newL and not (one_per_range and fired) and (not need_retrace or lTim >= rHiT)
        shortSig = state == 2 and dr == -1 and newS and not (one_per_range and fired) and (not need_retrace or sTim >= rLoT)
        if longSig or shortSig: fired = True
        if (longSig or shortSig) and pos is None:
            if prop_flat and (16 * 60 + 45 <= et_hm[i] < 18 * 60): continue
            d = 1 if longSig else -1
            if slmode == "ote": sl = rLo if d == 1 else rHi
            elif slmode == "ifvg": sl = lBot if d == 1 else sTop
            else:
                fromT = rHiT if d == 1 else rLoT
                j = i; v = l if d == 1 else h
                while j - 1 >= 0 and i - j < 900 and T[j - 1] >= fromT:
                    j -= 1; v = min(v, Ll[j]) if d == 1 else max(v, Hh[j])
                sl = v
            ent = c + slip * d
            risk = abs(ent - sl)
            tp = ent + d * rr * abs(c - sl)
            if risk > 0 and ((d == 1 and sl < c < tp) or (d == -1 and sl > c > tp)):
                pos = dict(d=d, e=ent, sl=sl, sl0=sl, tp=tp, risk=risk, t=int(t), mae=0.0, mfe=0.0)
    wait = dict(state=state, side=dr, high=float(rHi), low=float(rLo), trigger=float(lvl(fMid)), fired=fired) if state and dr else None
    return trades, pos, wait
