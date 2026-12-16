"""Trade Desk core: several paper 'books' (one strategy each) on live delayed NQ quotes, a trade journal that the
learner reads, and a live-readiness gate. Nothing here sends an order to any broker."""
import json, os, threading, time
import numpy as np, pandas as pd
from . import sim, prop
from .paper import fetch as _fetch, account, NY
from .search import to_params, describe

OPEN_MIN = 9 * 60 + 30
_CACHE, _CL = {}, threading.Lock()


def fetch(interval, range_):
    """One network call per interval per 20 s, shared by every book."""
    k = (interval, range_)
    with _CL:
        hit = _CACHE.get(k)
        if hit and time.time() - hit[0] < 20:
            return hit[1]
    df = _fetch(interval, range_)
    with _CL:
        _CACHE[k] = (time.time(), df)
    return df


def regime(date):
    d = fetch("1d", "3mo")
    d = d[d.index.strftime("%Y-%m-%d") < date]
    if len(d) < 21:
        return 0, 0.0
    sma = d.close.iloc[-20:].mean()
    rng = (d.high - d.low).values
    return int(np.sign(d.close.iloc[-1] - sma)), (1.0 if rng[-1] > np.median(rng[-21:-1]) else -1.0)


# ------------------------------------------------------------------ learning
FEATURES = ("half_hour", "side", "with_trend", "day_type")


def learn(trades, min_n=20, t_block=-2.0):
    """Looks at every closed paper trade (including ones a rule already blocked, which are still tracked as 'shadow'
    trades) and finds conditions that have lost money by more than chance would explain. Returns the stats tables and
    the rules it would apply. Needs >= min_n trades in a bucket and t <= t_block before it blocks anything."""
    tables, rules = {}, []
    for f in FEATURES:
        rows = {}
        for t in trades:
            rows.setdefault(str(t.get(f)), []).append(t["usd"])
        tab = []
        for v, xs in sorted(rows.items()):
            x = np.array(xs); n = len(x)
            sd = x.std(ddof=1) if n > 2 else 0
            tt = float(x.mean() / (sd / np.sqrt(n))) if sd > 0 else 0.0
            tab.append(dict(value=v, n=n, avg=float(x.mean()), win=float((x > 0).mean()), t=tt))
            if n >= min_n and tt <= t_block:
                rules.append(dict(feature=f, value=v, n=n, avg=float(x.mean()), t=tt))
        tables[f] = tab
    return tables, rules


def blocked_by(rec, rules):
    return [r for r in rules if str(rec.get(r["feature"])) == r["value"]]


# ------------------------------------------------------------------ live gate
GATE = dict(min_trades=30, min_days=10, min_profit_factor=1.3, max_drawdown=600.0)


def gate(trades, acct):
    live = [t for t in trades if not t.get("blocked")]
    usd = np.array([t["usd"] for t in live]) if live else np.zeros(0)
    gains, losses = usd[usd > 0].sum(), -usd[usd < 0].sum()
    pf = float(gains / losses) if losses > 0 else (float("inf") if gains > 0 else 0.0)
    eq = np.cumsum(usd) if len(usd) else np.zeros(1)
    dd = float((np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max())
    days = len({t["date"] for t in live})
    checks = [
        ("At least %d paper trades" % GATE["min_trades"], len(live) >= GATE["min_trades"], "%d" % len(live)),
        ("At least %d trading days" % GATE["min_days"], days >= GATE["min_days"], "%d" % days),
        ("Net profit after fees and slippage", float(usd.sum()) > 0, "$%.0f" % usd.sum()),
        ("Profit factor >= %.1f" % GATE["min_profit_factor"], pf >= GATE["min_profit_factor"], "%.2f" % pf if np.isfinite(pf) else "inf"),
        ("Worst drawdown under $%d" % GATE["max_drawdown"], dd < GATE["max_drawdown"], "$%.0f" % dd),
        ("Simulated account never blown", acct.get("status") == "ok", acct.get("status")),
    ]
    return dict(checks=[dict(name=a, ok=bool(b), value=c) for a, b, c in checks], ready=all(b for _, b, _ in checks))


# ------------------------------------------------------------------ one paper book
class Book:
    def __init__(self, name, genome, folder, rules=prop.RULES, risk_dollars=250, auto_learn=True):
        self.name, self.g, self.rules = name, genome, rules
        self.tf = genome.get("tf", 5)
        self.slots = 390 if self.tf == 1 else 78
        self.max_risk = prop.max_risk_points(rules, risk_dollars)
        self.path = os.path.join(folder, "book_%s.json" % name.replace(" ", "_").lower())
        st = json.load(open(self.path)) if os.path.exists(self.path) else {}
        self.trades, self.t0 = st.get("trades", []), st.get("t0")
        self.auto_learn = st.get("auto_learn", auto_learn)
        self.s = dict(name=name, strategy=describe(genome), status="idle", error=None, open_pos=None, last_bar=None,
                      price=None, replay=None)
        self.refresh()

    def save(self):
        json.dump(dict(trades=self.trades, t0=self.t0, auto_learn=self.auto_learn), open(self.path, "w"))

    def refresh(self):
        tables, rules = learn(self.trades)
        self.rules_learned = rules if self.auto_learn else []
        live = [t for t in self.trades if not t.get("blocked")]
        acct = account(live, self.rules)
        self.s.update(acct=acct, learn=dict(tables=tables, rules=rules, auto=self.auto_learn), gate=gate(self.trades, acct),
                      n_shadow=sum(1 for t in self.trades if t.get("blocked")))

    def reset(self):
        self.trades, self.t0 = [], pd.Timestamp.now(tz=NY).isoformat(); self.save(); self.refresh()

    def session(self, replay=False):
        now = pd.Timestamp.now(tz=NY)
        df = fetch("1m", "2d") if self.tf == 1 else fetch("5m", "5d")
        price = float(df.close.iloc[-1])
        mins = df.index.hour * 60 + df.index.minute
        df = df[(mins >= OPEN_MIN) & (mins < OPEN_MIN + self.slots * self.tf)]
        if df.empty:
            return None, price, now
        date = df.index[-1].strftime("%Y-%m-%d")
        df = df[df.index.strftime("%Y-%m-%d") == date]
        df = df[df.index + pd.Timedelta(minutes=self.tf) <= now]
        return (df if len(df) >= 3 else None), price, now

    def poll(self, replay=False):
        df, price, now = self.session(replay)
        self.s["price"] = price
        if df is None:
            self.s["status"] = "waiting for the 09:30 ET open"; return
        date = df.index[0].strftime("%Y-%m-%d")
        slot = ((df.index.hour * 60 + df.index.minute - OPEN_MIN) // self.tf).astype(int)
        O, H, L, C = (np.full((1, self.slots), np.nan) for _ in range(4))
        O[0, slot], H[0, slot], L[0, slot], C[0, slot] = df.open.values, df.high.values, df.low.values, df.close.values
        trend, vr = regime(date)
        data = dict(O=O, H=H, L=L, C=C, FL=np.full((1, self.slots), np.nan), trend=np.array([trend]), vr=np.array([vr]))
        pnl, day, risk, mae, side, conf, xx = sim.run(data, to_params(self.g, self.max_risk), full="detail")
        over = replay or now.strftime("%H%M") >= "1600" or date != now.strftime("%Y-%m-%d")
        t0 = pd.Timestamp(self.t0) if self.t0 else now
        have = {(t["date"], t["slot"]) for t in self.trades}
        rep, self.s["open_pos"] = [], (None if not replay else self.s["open_pos"])
        for i in range(len(pnl)):
            j, how = int(xx[i, 0]), int(xx[i, 2])
            ets = df.index[0].normalize() + pd.Timedelta(minutes=OPEN_MIN + j * self.tf)
            if ets < t0 and not replay:
                continue
            hh = ets.hour * 60 + ets.minute
            rec = dict(date=date, slot=j, time=ets.strftime("%H:%M"), side="LONG" if side[i] == 1 else "SHORT",
                       entry=float(xx[i, 3]), exit=float(xx[i, 4]), pts=float(pnl[i]), usd=float(pnl[i] * self.rules["usd_per_pt"]),
                       risk_pts=float(risk[i]), mae_usd=float(mae[i] * self.rules["usd_per_pt"]),
                       why=("trailing stop" if how == 0 and pnl[i] > 0 else ["stop", "target", "time stop", "session end"][how]),
                       half_hour="%02d:%02d" % (hh // 60, 30 * ((hh % 60) // 30)),
                       with_trend=("yes" if trend == side[i] else "no" if trend else "flat"),
                       day_type={1.0: "after wide day", -1.0: "after narrow day"}.get(vr, "unknown"))
            hit = blocked_by(rec, self.rules_learned)
            if hit:
                rec["blocked"] = "learned rule: %s = %s" % (hit[0]["feature"], hit[0]["value"])
            if replay:
                rep.append(rec)
            elif how == 3 and not over:
                rec["unreal_usd"] = float((side[i] * (float(C[0][np.isfinite(C[0])][-1]) - xx[i, 3]) - sim.FEE) * self.rules["usd_per_pt"])
                self.s["open_pos"] = rec
            elif (date, j) not in have:
                self.trades.append(rec); have.add((date, j)); self.save(); self.refresh()
        if replay:
            live = [t for t in rep if not t.get("blocked")]
            self.s["replay"] = dict(date=date, bars=len(df), trades=rep, usd=float(sum(t["usd"] for t in live)))
            return
        self.s["last_bar"] = df.index[-1].strftime("%H:%M")
        self.s["status"] = "session closed, waiting for the next open" if over else "watching %s (trend %s)" % (date, {1: "up", -1: "down", 0: "flat"}[trend])


class Desk:
    """Runs every book on one timer."""
    def __init__(self, books):
        self.books = books
        self.running, self.stop_evt = False, threading.Event()

    def start(self):
        if self.running: return
        for b in self.books.values():
            if b.t0 is None: b.t0 = pd.Timestamp.now(tz=NY).isoformat(); b.save()
        self.running = True; self.stop_evt.clear()
        threading.Thread(target=self.loop, daemon=True).start()

    def stop(self):
        self.running = False; self.stop_evt.set()
        for b in self.books.values(): b.s["status"] = "paused"

    def loop(self):
        while not self.stop_evt.is_set():
            for b in self.books.values():
                try: b.poll(); b.s["error"] = None
                except Exception as ex: b.s["error"] = "%s (retrying)" % ex
            self.stop_evt.wait(30)

    def replay(self):
        for b in self.books.values():
            try: b.poll(replay=True); b.s["error"] = None
            except Exception as ex: b.s["error"] = "feed failed: %s" % ex
