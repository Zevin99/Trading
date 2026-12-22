"""The user's real prop account, as shown on their own Tradovate page (ui/tvread.js). Reading only: nothing here can place an order.

Balance = Equity - Open P/L. It only moves when a trade closes or a fee, payout or reset posts, so each move is written down."""
import json, math, os, threading, time
from datetime import datetime
from zoneinfo import ZoneInfo
from . import prop, safeio

NY = ZoneInfo("America/New_York"); LIVE_S = 30


def day(ts):
    """Futures trading day: the evening session belongs to the next day."""
    return datetime.fromtimestamp(ts + 6 * 3600, NY).strftime("%Y-%m-%d")


def _num(v, lim=1e7):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > lim: return None
    return round(float(v), 2)


class Real:
    def __init__(self, path):
        self.path, self.lock, self.now, self.seen = path, threading.Lock(), None, dict(t=0, state="off")
        self.accts = {}
        try:
            d = json.load(open(path, encoding="utf-8"))
            for k, a in d.items():
                if isinstance(a, dict) and _num(a.get("bal")) is not None:
                    self.accts[k] = dict(bal=a["bal"], t=float(a.get("t") or 0), eod={x: y for x, y in dict(a.get("eod") or {}).items() if _num(y) is not None},
                                         moves=[m for m in list(a.get("moves") or []) if isinstance(m, dict) and _num(m.get("usd")) is not None and _num(m.get("t"), 1e11)])
        except (OSError, ValueError, TypeError, AttributeError): pass
        self.cand = None

    def update(self, q, now=None):
        now = now or time.time()
        with self.lock:
            eq, op = _num(q.get("equity")), _num(q.get("open")); k = "".join(c for c in str(q.get("acct") or "") if c.isalnum() or c in "_-")[-4:]
            if eq is None:
                self.seen = dict(t=now, state="login" if q.get("login") is True else "nonumbers"); self.cand = None; return
            self.seen = dict(t=now, state="ok"); self.now = dict(t=now, acct=k, equity=eq, open=op)
            if op is None: self.cand = None; return
            bal = round(eq - op, 2); steady = self.cand == (k, bal); self.cand = (k, bal)
            if not steady: return                                    # the page was mid-update: wait until two reads agree
            a = self.accts.get(k); dirty = False
            if a is None: a = self.accts[k] = dict(bal=bal, t=now, eod={}, moves=[]); dirty = True
            step = round(bal - a["bal"], 2)
            if step:
                m = a["moves"][-1] if a["moves"] else None; away = now - a["t"] > 120
                if m and not away and not m.get("away") and now - m["t"] < 15: m.update(t=now, usd=round(m["usd"] + step, 2), bal=bal)      # a trade and its fee post seconds apart
                else: a["moves"].append(dict(t=now, usd=step, bal=bal, away=away))
                del a["moves"][:-500]; a["bal"] = bal; dirty = True
            if a["eod"].get(day(now)) != bal: a["eod"][day(now)] = bal; dirty = True
            if now - a["t"] > 60: dirty = True
            if dirty or not a["t"]: a["t"] = now; safeio.dump(self.accts, self.path)

    def view(self, now=None):
        now = now or time.time()
        with self.lock:
            n = self.now; live = bool(n and now - n["t"] < LIVE_S); st = self.seen["state"] if now - self.seen["t"] < LIVE_S else "off"
            k = n["acct"] if n else max(self.accts, key=lambda x: self.accts[x]["t"]) if self.accts else None
            a = self.accts.get(k)
            out = dict(state="ok" if live and st == "ok" else st, acct=k, live=live, equity=None, open=None, balance=None, today=None, moves=[], room=None, floor=None, to_target=None, seen=None)
            if n: out.update(equity=n["equity"], open=n["open"] if live else None, seen=n["t"])
            elif a: out.update(equity=a["bal"], seen=a["t"])
            if a:
                td = day(now); mv = [m for m in a["moves"] if day(m["t"]) == td and not m.get("away")]
                out.update(balance=a["bal"], today=dict(n=len(mv), won=sum(m["usd"] > 0 for m in mv), usd=round(sum(m["usd"] for m in mv), 2)), moves=a["moves"][-12:][::-1])
                R = prop.RULES; start = 25000.0 if 20000 <= a["bal"] <= 40000 else R["funded_start"] if -R["mll"] <= a["bal"] <= 10000 else None
                if start is not None and out["equity"] is not None:                      # MFFU Builder 25K: trails the best END-OF-DAY balance, then locks
                    high = max([start] + [v for d, v in a["eod"].items() if d < td]); fl = min(high - R["mll"], start + R["lock"])
                    out.update(floor=fl, room=round(out["equity"] - fl, 2), to_target=round(max(0.0, start + R["target"] - out["equity"]), 2) if start else None)
            return out
