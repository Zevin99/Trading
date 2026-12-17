"""Learning from every mascot scan.

Each scan stores the situation the mascot saw (time of day, trend, momentum, place in the range, FVG zones, its own
call). Later, once the free 1-minute feed has the next 30 minutes, it fills in what price actually did 5, 15 and 30
minutes after. edges() then searches every situation for a move that keeps going the same way.

Honesty rules (the same ones the backtests use):
  * observations closer together than the horizon overlap, so only one per market per horizon window is counted;
  * a bucket needs 30+ counted scans;
  * many buckets are tested at once, so the bar is the chance bar sqrt(2 ln K), not t = 2. Anything between t = 2 and
    that bar is shown as "watching", never as an edge.
Nothing here places a trade.
"""
import json, math, os, threading, time

import numpy as np

HORIZONS = (5, 15, 30)
MIN_N = 30


class ScanLearner:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        try: self.obs = json.load(open(path))
        except Exception: self.obs = []
        self.last_bar = {}
        self._saved = 0.0

    # ------------------------------------------------------------------ record
    @staticmethod
    def features(df, zones, call):
        """The situation at the newest closed bar. df: 1-minute OHLC (oldest first)."""
        c = df.close.values.astype(float); h = df.high.values.astype(float); l = df.low.values.astype(float)
        px = c[-1]
        tr = np.maximum(h[1:], c[:-1]) - np.minimum(l[1:], c[:-1])
        atr = float(np.mean(tr[-30:])) if len(tr) >= 5 else max(px * 1e-4, 1e-9)
        t = df.index[-1]; hh = t.hour * 60 + t.minute
        m5 = (c[-1] - c[-6]) / atr if len(c) > 6 else 0.0
        tr30 = c[-1] - c[-31] if len(c) > 31 else 0.0
        lo60, hi60 = float(l[-60:].min()), float(h[-60:].max())
        pos = (px - lo60) / (hi60 - lo60) if hi60 > lo60 else 0.5
        zone = "none"
        for z in zones or []:
            if z["lo"] <= px <= z["hi"]: zone = "inside %s zone" % ("buy" if z["side"] > 0 else "sell"); break
        if zone == "none":
            near = [z for z in zones or [] if min(abs(px - z["lo"]), abs(px - z["hi"])) <= atr * 2]
            if near:
                z = min(near, key=lambda z: min(abs(px - z["lo"]), abs(px - z["hi"])))
                zone = "near %s zone" % ("buy" if z["side"] > 0 else "sell")
        return dict(half_hour="%02d:%02d" % (hh // 60, 30 * ((hh % 60) // 30)),
                    trend_30m="up" if tr30 > atr else "down" if tr30 < -atr else "flat",
                    momentum_5m="up strong" if m5 > 2 else "up" if m5 > 0.7 else "down strong" if m5 < -2 else "down" if m5 < -0.7 else "flat",
                    range_60m="top third" if pos > 2 / 3 else "bottom third" if pos < 1 / 3 else "middle",
                    zone=zone, mascot_call=call or "none"), px, atr

    def record(self, market, df, zones, call):
        """Called on every scan; adds one observation per new closed bar per market, and resolves old ones."""
        if df is None or len(df) < 35: return
        bar = str(df.index[-1])
        with self.lock:
            self.resolve(market, df)
            if self.last_bar.get(market) == bar or any(o["m"] == market and o["bar"] == bar for o in self.obs[-50:]):
                self.last_bar[market] = bar; return
            self.last_bar[market] = bar
            f, px, atr = self.features(df, zones, call)
            self.obs.append(dict(m=market, bar=bar, t=float(df.index[-1].timestamp()), px=px, atr=atr, f=f, fwd={}))
            del self.obs[:-30000]
            if time.time() - self._saved > 30: self.save()

    def backfill(self, market, df):
        """Replay past closed bars as if the mascot had scanned each one (no zones / call: those only exist live)."""
        if df is None or len(df) < 100: return 0
        with self.lock:
            have = {o["bar"] for o in self.obs if o["m"] == market}
            add = []
            for i in range(60, len(df)):
                bar = str(df.index[i])
                if bar in have: continue
                f, px, atr = self.features(df.iloc[max(0, i - 400):i + 1], None, None)
                f["zone"] = None; f["mascot_call"] = None            # unknown for history: left out of those buckets
                add.append(dict(m=market, bar=bar, t=float(df.index[i].timestamp()), px=px, atr=atr, f=f, fwd={}, bf=1))
            self.obs = sorted(self.obs + add, key=lambda o: o["t"])[-30000:]
            self.resolve(market, df); self.save()
            return len(add)

    def resolve(self, market, df):
        """Fill in what price did 5/15/30 minutes after each scan, in ATRs (so markets and days compare)."""
        ts = np.array([x.timestamp() for x in df.index]); cl = df.close.values.astype(float)
        if not len(ts): return
        for o in self.obs:
            if o["m"] != market or len(o["fwd"]) == len(HORIZONS): continue
            for hz in HORIZONS:
                k = str(hz)
                if k in o["fwd"]: continue
                tt = o["t"] + hz * 60
                if tt > ts[-1]: continue
                i = int(np.searchsorted(ts, tt))
                if i < len(ts) and ts[i] - tt <= 120:
                    o["fwd"][k] = round((cl[i] - o["px"]) / max(o["atr"], 1e-9), 3)
                elif ts[0] > o["t"]:                       # outside the feed's window: give up on it
                    o["fwd"][k] = None

    def save(self):
        try:
            tmp = self.path + ".tmp"; json.dump(self.obs, open(tmp, "w")); os.replace(tmp, self.path); self._saved = time.time()
        except Exception:
            pass

    # ------------------------------------------------------------------ learn
    def edges(self, horizon=15):
        """Every (market, feature = value) bucket: counted scans, average move after `horizon` minutes, t, and a verdict."""
        k = str(horizon)
        with self.lock:
            seen, rows = set(), []
            for o in self.obs:                                  # one per market per horizon window: no overlap
                v = o["fwd"].get(k)
                if v is None: continue
                w = (o["m"], int(o["t"] // (horizon * 60)))
                if w in seen: continue
                seen.add(w); rows.append(o)
        out = []
        for m in sorted({o["m"] for o in rows}):
            mo = [o for o in rows if o["m"] == m]
            for feat in mo[0]["f"] if mo else []:
                groups = {}
                for o in mo:
                    if o["f"].get(feat) is not None: groups.setdefault(o["f"].get(feat), []).append(o["fwd"][k])
                for val, xs in groups.items():
                    x = np.array(xs, float); n = len(x)
                    sd = float(x.std(ddof=1)) if n > 2 else 0.0
                    t = float(x.mean() / (sd / math.sqrt(n))) if sd > 0 else 0.0
                    out.append(dict(market=m, feature=feat, value=val, n=n, avg_atr=float(x.mean()),
                                    up=float((x > 0).mean()), t=t, horizon=horizon))
        tested = max(1, sum(1 for e in out if e["n"] >= MIN_N))
        bar = max(2.0, math.sqrt(2 * math.log(tested))) if tested > 1 else 2.0
        for e in out:
            e["bar"] = round(bar, 2)
            e["side"] = "LONG" if e["avg_atr"] > 0 else "SHORT"
            e["verdict"] = ("EDGE" if e["n"] >= MIN_N and abs(e["t"]) >= bar else
                            "watching" if e["n"] >= MIN_N and abs(e["t"]) >= 2 else
                            "learning" if e["n"] < MIN_N else "no edge")
        out.sort(key=lambda e: (-(e["verdict"] == "EDGE"), -(e["verdict"] == "watching"), -(e["n"] >= MIN_N), -abs(e["t"])))
        return out

    def summary(self):
        with self.lock:
            n = len(self.obs); done = sum(1 for o in self.obs if o["fwd"].get("15") is not None)
            by = {}
            for o in self.obs: by[o["m"]] = by.get(o["m"], 0) + 1
        return dict(scans=n, resolved=done, by_market=by)

    def matching(self, market, f, horizon=15):
        """Edges / watched buckets that match the situation right now."""
        return [e for e in self.edges(horizon) if e["market"] == market and e["verdict"] in ("EDGE", "watching") and f.get(e["feature"]) == e["value"]]
