"""The mascot's LONG / SHORT calls on Vest's live candles, using the user's two strategies, and an honest score of them.
A call is written down once, when its candle closes, and never changed. It is then followed on later candles to its stop or
target (stop first when one candle touches both), with Vest's fee and slippage taken off. Nothing here sends an order."""
import math, os, threading
import json
import numpy as np, pandas as pd
from . import calllearn as learner, ote, safeio

NAMES = {"ote": "OTE + iFVG", "zone": "FVG Zone Killer"}
FRESH = {"ote": 10, "zone": 3}                 # minutes a call still counts as "now"
STEP = {"ote": 15, "zone": 1}                  # minutes of the candle that gives the call


def ote_signals(b15):
    """(entries, what it is waiting for) from closed 15-minute candles."""
    tr, pos, wait = ote.run(b15, fee=0.0, slip=0.0)
    ts = lambda ns: pd.Timestamp(ns, tz="UTC").tz_convert(b15.index.tz) + pd.Timedelta(minutes=15)
    out = [dict(strat="ote", side=x["d"], entry=float(x["e"]), stop=float(x["sl"]), target=float(x["tp"]), at=ts(x["t_in"])) for x in tr]
    if pos: out.append(dict(strat="ote", side=pos["d"], entry=float(pos["e"]), stop=float(pos["sl0"]), target=float(pos["tp"]), at=ts(pos["t"])))
    return out, wait


class Calls:
    def __init__(self, path):
        self.path, self.lock = path, threading.RLock()
        try: st = json.load(open(path)) if os.path.exists(path) else {}
        except (OSError, ValueError): st = {}
        if not isinstance(st, dict): st = {}
        self.rows, self.seen = st.get("rows", []), st.get("seen", {})

    def _save(self): safeio.dump(dict(rows=self.rows[-5000:], seen=self.seen), self.path)

    def update(self, market, strat, signals, last_close, now=None, b15=None):
        """Writes down entries on candles that closed since the last look. The first look only sets the starting point."""
        now = pd.Timestamp.now(tz="America/New_York") if now is None else now
        with self.lock:
            k = market + "-" + strat; was = self.seen.get(k); new = []
            if was is not None and pd.Timestamp(was) >= last_close: return new
            for s in signals:
                if was is None or not pd.Timestamp(was) < s["at"] <= last_close: continue
                if any(r["market"] == market and r["strat"] == strat and pd.Timestamp(r["at"]) <= s["at"] and (r["status"] == "open" or pd.Timestamp(r["end"]) > s["at"]) for r in self.rows + new): continue
                f = learner.conditions(b15, s["at"], s["side"], abs(s["entry"] - s["stop"])) if b15 is not None else {}
                late = (now - s["at"]).total_seconds() / 60
                new.append(dict(id="%s-%s-%s" % (market, strat, s["at"].isoformat()), market=market, strat=strat, side=int(s["side"]), entry=s["entry"], stop=s["stop"],
                                target=s["target"], at=s["at"].isoformat(), upto=s["at"].isoformat(), status="open", r=None, live=late <= FRESH[strat], f=f, skip=self.skip(market, strat, f), mfe=0.0, mae=0.0))
            self.rows += new; self.seen[k] = last_close.isoformat(); self._save()
            return new

    def learned(self, market, strat):
        """What it knows after the last finished call: every condition's record, what it skips, what it keeps, and whether skipping helps."""
        with self.lock: a = [r for r in self.rows if r["market"] == market and r["strat"] == strat and r["r"] is not None]
        tab = learner.study([(r.get("f") or {}, r["r"]) for r in a]); bad, good = learner.rules(tab)
        sk = [r["r"] for r in a if r.get("skip")]
        off = len(sk) >= 20 and float(np.mean(sk)) > 0                    # the calls it skipped would have made money: stop skipping
        return dict(n=len(a), table=tab, skips=[] if off else bad, keeps=good, off=off, n_skipped=len(sk), skipped_avg=round(float(np.mean(sk)), 3) if sk else 0.0)

    def skip(self, market, strat, f):
        k = self.learned(market, strat)
        if k["off"] or not f: return None
        d = learner.verdict(f, k["table"])
        return "%s keep losing (%d calls, %+.2fR each)" % (d["words"], d["n"], d["avg"]) if d else None

    @staticmethod
    def lesson(r, table):
        """One plain sentence on what went right or wrong, from the call's own path and conditions."""
        risk = abs(r["entry"] - r["stop"]) or 1.0; best, worst = r.get("mfe", 0.0) / risk, r.get("mae", 0.0) / risk; f = r.get("f") or {}
        w = next((d for d in (table if r["r"] <= 0 else table[::-1]) if f.get(d["feature"]) == d["value"] and d["n"] >= 5 and (d["avg"] < 0) == (r["r"] <= 0)), None)
        why = "; %s: %d won of %d so far" % (w["words"], w["won"], w["n"]) if w else ""
        if r["r"] > 0: return "RIGHT: reached the target%s%s." % (", barely went against it" if worst < 0.3 else "", why)
        how = "never went its way" if best < 0.2 else "was up %.1fR, then gave it all back" % best if best >= 1 else "went %.1fR its way, then reversed" % best
        return "WRONG: %s%s%s." % (how, ", against the trend" if f.get("with_trend") == "against" else "", why)

    def follow(self, market, frames, fee_pct=0.0, slip=0.0):
        """frames: {minutes: closed candles}. Plays open calls forward on the finest candles that reach back far enough."""
        done = []
        with self.lock:
            for r in [x for x in self.rows if x["market"] == market and x["status"] == "open"]:
                cur = pd.Timestamp(r["upto"]); order = sorted((m for m in frames if len(frames[m])), reverse=True)
                if not order: continue
                if frames[order[0]].index[0] > cur:            # the app was off for longer than Vest's history
                    r.update(status="unknown", end=r["upto"]); done.append(r); continue
                for n, m in enumerate(order):
                    f = frames[m]; f = f[f.index >= cur]
                    if n + 1 < len(order):                       # hand over to finer candles as soon as they exist
                        fine = frames[order[n + 1]].index[0]
                        if fine <= cur: continue
                        f = f[f.index < fine]
                    for t, o, h, l in zip(f.index, f.open.values, f.high.values, f.low.values):
                        s, end = r["side"], t + pd.Timedelta(minutes=m); px = None
                        if (l <= r["stop"]) if s == 1 else (h >= r["stop"]): px, why = (min(o, r["stop"]) if s == 1 else max(o, r["stop"])), "stopped"
                        elif (h >= r["target"]) if s == 1 else (l <= r["target"]): px, why = r["target"], "target hit"
                        cur = end
                        r["mfe"] = max(r.get("mfe", 0.0), min((h - r["entry"]) if s == 1 else (r["entry"] - l), abs(r["target"] - r["entry"])) if px is None or px == r["target"] else 0.0)
                        r["mae"] = max(r.get("mae", 0.0), min((r["entry"] - l) if s == 1 else (h - r["entry"]), abs(r["entry"] - r["stop"])))
                        if px is not None:
                            cost = fee_pct / 100.0 * (r["entry"] + px) + slip * (2 if why == "stopped" else 1)
                            r.update(status=why, end=end.isoformat(), exit=float(px), r=round(float((s * (px - r["entry"]) - cost) / abs(r["entry"] - r["stop"])), 3)); done.append(r); break
                    if r["status"] != "open": break
                r["upto"] = cur.isoformat()
            for r in done:
                if r["r"] is not None: r["lesson"] = self.lesson(r, self.learned(market, r["strat"])["table"])
            if done: self._save()
        return done

    def open(self, market):
        with self.lock: return sorted((dict(r) for r in self.rows if r["market"] == market and r["status"] == "open"), key=lambda r: r["at"], reverse=True)

    def last(self, market):
        with self.lock: d = [dict(r) for r in self.rows if r["market"] == market and r["r"] is not None]
        return max(d, key=lambda r: r["end"]) if d else None

    def score(self, market="NAS100"):
        with self.lock: rows = [dict(r) for r in self.rows if r["market"] == market]
        out = []
        for s in NAMES:
            a = [r for r in rows if r["strat"] == s]; R = np.array([r["r"] for r in a if r["r"] is not None], float); n = len(R)
            sd = R.std(ddof=1) if n > 1 else 0.0; t = float(R.mean() / (sd / math.sqrt(n))) if sd > 0 else 0.0
            days = len({r["at"][:10] for r in a})
            v = "too early to say" if n < 30 else "losing" if t <= -2 else "looks like an edge" if n >= 100 and t >= 3 else "promising, not proven" if t >= 2 else "no edge so far"
            took = [r["r"] for r in a if r["r"] is not None and not r.get("skip")]; k = self.learned(market, s)
            out.append(dict(took=len(took), took_avg=round(float(np.mean(took)), 3) if took else 0.0, n_skipped=k["n_skipped"], skipped_avg=k["skipped_avg"], learn_off=k["off"],
                            skips=k["skips"], keeps=k["keeps"], watch=[d for d in k["table"] if d["n"] >= 5 and d["avg"] < 0 and d not in k["skips"]][:2], strat=s, name=NAMES[s], n=n, open=sum(r["status"] == "open" for r in a), won=int((R > 0).sum()), avg=round(float(R.mean()), 3) if n else 0.0, total=round(float(R.sum()), 2), t=round(t, 2), days=days, verdict=v))
        return out
