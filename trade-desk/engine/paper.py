"""Live paper trading: delayed free NQ quotes (Yahoo) -> the SAME simulator the backtest uses, run on today's partial
session, -> a simulated MFFU Builder 25K account. No orders are ever sent anywhere."""
import json, os, threading, time, urllib.request
from . import safeio
from . import net as _net
import numpy as np, pandas as pd
from . import sim, prop
from .data import SLOTS, SLOT_MIN, OPEN_MIN
from .search import to_params, describe, MIN_TRAIN_TRADES

URL = "https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=%s&range=%s"
NY = "America/New_York"


def fetch(interval, range_, symbol="NQ=F"):
    req = urllib.request.Request(URL % (symbol, interval, range_), headers={"User-Agent": "Mozilla/5.0"})
    j = json.loads(_net.urlopen(req, timeout=15).read())["chart"]["result"][0]
    q = j["indicators"]["quote"][0]
    df = pd.DataFrame(q, index=pd.to_datetime(j["timestamp"], unit="s", utc=True).tz_convert(NY))
    return df.dropna(subset=["open", "high", "low", "close"])


def pick_strategy(ledger_rows):
    """Best in-sample strategy that needs no order-flow tape (none is available live)."""
    ok = [r for r in ledger_rows if r.get("n_tr", 0) >= MIN_TRAIN_TRADES and r["g"]["flm"] == 0 and r.get("m_tr", 0) > 0]
    ok.sort(key=lambda r: -r.get("t_va", -9) - r.get("t_tr", -9))
    return ok[0] if ok else None


def account(trades, rules=prop.RULES):
    """Replay closed paper trades day by day: EOD trailing floor, $600 daily pause. Returns state + equity list."""
    bal, peak = 0.0, 0.0
    floor = -rules["mll"]
    eq, labels, kept, status, blown = [], [], [], "ok", False
    for d in sorted({t["date"] for t in trades}):
        day = 0.0
        for t in sorted([t for t in trades if t["date"] == d], key=lambda t: t["slot"]):
            if blown:                                         # a blown account takes no more trades
                kept.append(dict(t, skipped="account blown")); continue
            if day <= -rules["daily_pause"]:
                kept.append(dict(t, skipped="daily pause")); continue
            day += t["usd"]; bal += t["usd"]; eq.append(bal); labels.append("%s %s" % (d[5:], t.get("time", "")))
            kept.append(dict(t, skipped=False))
            if bal <= floor:
                blown, status = True, "BLOWN (trailing drawdown hit)"
        peak = max(peak, bal)
        floor = min(max(floor, peak - rules["mll"]), rules["lock"])
    if not blown and bal >= rules["target"]:
        status = "PASSED (target reached)"
    counted = sum(1 for t in kept if not t["skipped"])
    return dict(balance=bal, floor=floor, peak=peak, status=status, equity=eq, labels=labels, trades=kept,
                n_counted=counted, n_skipped=len(kept) - counted, target=rules["target"], to_target=max(0.0, rules["target"] - bal))


class Paper:
    def __init__(self, ledger_rows, state_path, rules=prop.RULES, risk_dollars=250, flow_free=True):
        self.rules, self.path = rules, state_path
        self.row = pick_strategy(ledger_rows)
        self.max_risk = prop.max_risk_points(rules, risk_dollars)
        self.stop_evt = threading.Event()
        self.s = dict(running=False, status="idle", strategy=describe(self.row["g"]) if self.row else None,
                      price=None, last_bar=None, session=None, open_pos=None, error=None, polls=0,
                      acct=account([]), started=None)
        st = json.load(open(state_path)) if os.path.exists(state_path) else {}
        self.trades = st.get("trades", [])
        self.t0 = st.get("t0")
        self.s["started"] = self.t0
        self.s["acct"] = account(self.trades, rules)

    def save(self):
        safeio.dump(dict(trades=self.trades, t0=self.t0), self.path)

    def start(self):
        if not self.row:
            self.s["error"] = None; self.s["status"] = "No strategy yet. Run a search first so the engine has something to trade."; return
        if self.s["running"]: return
        if self.t0 is None: self.t0 = pd.Timestamp.now(tz=NY).isoformat(); self.save()
        self.s.update(running=True, started=self.t0); self.stop_evt.clear()
        threading.Thread(target=self.loop, daemon=True).start()

    def stop(self):
        self.stop_evt.set(); self.s.update(running=False, status="stopped")

    def replay(self):
        try: self.poll(replay=True); self.s["error"] = None
        except Exception as ex: self.s["error"] = "feed failed: %s" % ex

    def reset(self):
        self.trades, self.t0 = [], pd.Timestamp.now(tz=NY).isoformat(); self.save()
        self.s.update(acct=account([]), open_pos=None, started=self.t0)

    def loop(self):
        while not self.stop_evt.is_set():
            try: self.poll(); self.s["error"] = None
            except Exception as ex: self.s["error"] = "%s (will retry)" % ex
            self.stop_evt.wait(30)

    def poll(self, replay=False):
        now = pd.Timestamp.now(tz=NY)
        df = fetch("5m", "5d"); self.s["polls"] += 1
        self.s["price"] = float(df.close.iloc[-1])
        mins = df.index.hour * 60 + df.index.minute
        df = df[(mins >= OPEN_MIN) & (mins < OPEN_MIN + SLOTS * SLOT_MIN)]
        if df.empty: self.s["status"] = "no regular-hours bars yet"; return
        date = df.index[-1].strftime("%Y-%m-%d"); today = now.strftime("%Y-%m-%d")
        df = df[df.index.strftime("%Y-%m-%d") == date]
        df = df[df.index + pd.Timedelta(minutes=SLOT_MIN) <= now]          # only CLOSED bars
        if replay: self.s["price"] = float(df.close.iloc[-1])
        if len(df) < 3: self.s["status"] = "waiting for the 09:30 ET open (%d closed bars)" % len(df); return
        slot = ((df.index.hour * 60 + df.index.minute - OPEN_MIN) // SLOT_MIN).astype(int)
        O, H, L, C = (np.full((1, SLOTS), np.nan) for _ in range(4))
        O[0, slot], H[0, slot], L[0, slot], C[0, slot] = df.open.values, df.high.values, df.low.values, df.close.values
        trend, vr = self.regime(date)
        data = dict(O=O, H=H, L=L, C=C, FL=np.full((1, SLOTS), np.nan), trend=np.array([trend]), vr=np.array([vr]))
        pnl, day, risk, mae, side, conf, xx = sim.run(data, to_params(self.row["g"], self.max_risk), full="detail")
        session_over = replay or now.strftime("%H%M") >= "1600" or date != today
        have = {(t["date"], t["slot"]) for t in self.trades}
        t0 = pd.Timestamp(self.t0) if self.t0 else now
        rep = []
        if not replay: self.s["open_pos"] = None
        for i in range(len(pnl)):
            j, kx, how = int(xx[i, 0]), int(xx[i, 1]), int(xx[i, 2])
            entry_ts = df.index[0].normalize() + pd.Timedelta(minutes=OPEN_MIN + j * SLOT_MIN)
            if entry_ts < t0 and not replay: continue                              # never backfill trades from before you pressed Start
            is_open = how == 3 and not session_over
            rec = dict(date=date, slot=j, side="LONG" if side[i] == 1 else "SHORT", entry=float(xx[i, 3]),
                       exit=float(xx[i, 4]), stop=float(xx[i, 5]), pts=float(pnl[i]),
                       usd=float(pnl[i] * self.rules["usd_per_pt"]), time=entry_ts.strftime("%H:%M"),
                       why=["stop", "target", "time stop", "session end"][how])
            if replay: rep.append(rec)
            elif is_open:
                rec["unreal_usd"] = float((side[i] * (float(C[0, int(np.nanmax(np.where(np.isfinite(C[0]))[0]))]) - xx[i, 3]) - sim.COST) * self.rules["usd_per_pt"])
                self.s["open_pos"] = rec
            elif (date, j) not in have:
                self.trades.append(rec); have.add((date, j)); self.save()
        if replay:
            self.s["replay"] = dict(date=date, bars=len(df), acct=account(rep, self.rules)); return
        self.s["acct"] = account(self.trades, self.rules)
        self.s["session"] = date; self.s["last_bar"] = df.index[-1].strftime("%H:%M")
        self.s["status"] = ("session closed, waiting for the next open" if session_over else "watching %s session (trend %s)" % (date, {1: "up", -1: "down", 0: "flat"}[trend]))

    def regime(self, date):
        d = fetch("1d", "3mo")
        d = d[d.index.strftime("%Y-%m-%d") < date]
        if len(d) < 21: return 0, 0.0
        sma = d.close.iloc[-20:].mean()
        rng = (d.high - d.low).values
        vr = 1.0 if rng[-1] > np.median(rng[-21:-1]) else -1.0
        return int(np.sign(d.close.iloc[-1] - sma)), vr
