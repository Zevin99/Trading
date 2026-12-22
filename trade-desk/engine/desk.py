"""Trade Desk core: several paper 'books' (one strategy each) on live delayed NQ quotes, a trade journal that the
learner reads, and a live-readiness gate. Nothing here sends an order to any broker."""
import json, os, threading, time
import numpy as np, pandas as pd
from . import safeio, roll
from . import sim, prop
from .paper import fetch as _fetch, account, NY
from .search import to_params, describe

OPEN_MIN = 9 * 60 + 30
_CACHE, _CL = {}, threading.Lock()


def fetch(interval, range_, symbol="NQ=F"):
    """One network call per symbol and interval per 20 s, shared by everything in the app."""
    k = (symbol, interval, range_)
    with _CL:
        hit = _CACHE.get(k)
        if hit and time.time() - hit[0] < 20:
            return hit[1]
    df = _fetch(interval, range_, symbol)
    if symbol == "NQ=F" and interval in ("1m", "5m"): df = roll.clean(df, interval, range_, _fetch)      # no fake jump when the contract switches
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


def keeps(trades, min_n=20, t_keep=2.0):
    """The flip side of learn(): conditions that have MADE money by more than chance would explain. A trade in a kept
    condition is never skipped by a learned rule, so the bot keeps doing what it does right."""
    tables, _ = learn(trades, min_n=10 ** 9)
    return [dict(feature=f, value=r["value"], n=r["n"], avg=r["avg"], t=r["t"])
            for f, tab in tables.items() for r in tab if r["n"] >= min_n and r["t"] >= t_keep and r["value"] not in ("unknown", "None")]


def blocked_by(rec, rules, keep=()):
    if any(str(rec.get(k["feature"])) == k["value"] for k in keep):
        return []                                          # proven winner: never blocked
    return [r for r in rules if str(rec.get(r["feature"])) == r["value"]]


def bucket_stats(trades):
    """{(feature, value): (n, avg $, losers)} over counted trades: used to explain a trade."""
    out = {}
    for t in trades:
        if t.get("blocked"): continue
        for f in ("half_hour", "side", "with_trend", "day_type", "setup"):
            v = t.get(f)
            if v in (None, "", "unknown"): continue
            n, s, lo = out.get((f, str(v)), (0, 0.0, 0))
            out[(f, str(v))] = (n + 1, s + float(t["usd"]), lo + (t["usd"] <= 0))
    return {k: (n, s / n, lo) for k, (n, s, lo) in out.items()}


NAMES = dict(half_hour="the %s half hour", side="%s trades", with_trend="with-trend = %s", day_type="%s days", setup="the %s setup")


def review(t, stats=None):
    """Plain-English post-mortem of one closed trade. Losers: exactly what went wrong. Winners: what went right (kept)."""
    stats = stats or {}
    usd, why = float(t.get("usd") or 0), str(t.get("why", ""))
    mfe, mae, mins = t.get("mfe"), t.get("mae"), t.get("mins")
    tgt, stp = t.get("target_pts"), t.get("stop_pts")
    bad = [k for k in ("half_hour", "day_type", "side", "setup") if stats.get((k, str(t.get(k))), (0, 0, 0))[0] >= 5
           and stats[(k, str(t.get(k)))][1] < 0]
    good = [k for k in ("half_hour", "day_type", "side", "setup") if stats.get((k, str(t.get(k))), (0, 0, 0))[0] >= 5
            and stats[(k, str(t.get(k)))][1] > 0]
    def bucket(k):
        n, avg, lo = stats[(k, str(t.get(k)))]
        return "%s: %d trades, %d lost, avg %s$%.2f" % (NAMES[k] % t.get(k), n, lo, "+" if avg >= 0 else "-", abs(avg))
    if usd > 0:
        out = []
        if why.startswith("target"): out.append("hit its target")
        elif "trailing" in why: out.append("trailed the stop and locked profit")
        if t.get("with_trend") == "yes": out.append("traded with the day's trend")
        if mins is not None and mins <= 5 and why.startswith("target"): out.append("worked right away (%d min)" % mins)
        if mae is not None and mae <= 1: out.append("never went against it")
        out += [bucket(k) for k in good[:2]]
        return "RIGHT: " + ("; ".join(out) if out else "the plan worked") + ". Kept."
    out = []
    raw = t.get("pts")
    if raw is not None and t.get("entry") is not None and t.get("exit") is not None:
        gross = (1 if t.get("side") == "LONG" else -1) * (float(t["exit"]) - float(t["entry"]))
        if gross > 0: out.append("right direction, but fees and slippage turned it into a loss")
    if t.get("with_trend") == "no": out.append("traded AGAINST the day's trend")
    if mfe is not None:
        if mfe <= 1: out.append("never went its way (best +%.1f pts): wrong side or bad entry from the start" % mfe)
        elif tgt and mfe >= 0.5 * tgt: out.append("was up +%.1f pts (%d%% of the way to target) and gave it all back: a break-even stop or a closer target would have saved it" % (mfe, round(100 * mfe / tgt)))
        else: out.append("went +%.1f pts its way, then reversed" % mfe)
    if mins is not None and why.startswith("stop") and mins <= 3: out.append("stopped out in %d min: chased the move / entered into a reversal" % mins)
    if why.startswith("stop") and stp and stp < 8: out.append("stop was tight (%g pts), inside normal noise" % stp)
    if why.startswith(("time stop", "session end")): out.append("ran out of time without reaching target or stop")
    out += ["losing condition, " + bucket(k) for k in bad[:2]]
    if not out: out.append("normal loss: the setup failed and the stop did its job")
    return "WRONG: " + "; ".join(out) + "."


# ------------------------------------------------------------------ live gate
GATE = dict(min_trades=30, min_days=10, min_profit_factor=1.3, max_drawdown=600.0)


def gate(trades, acct):
    # the same trades the account counted: not blocked by a learned rule, not skipped by the daily pause / blown account
    live = [t for t in acct.get("trades", trades) if not t.get("blocked") and not t.get("skipped")]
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
        ("Simulated account never blown", not str(acct.get("status", "")).startswith("BLOWN"), acct.get("status")),
    ]
    return dict(checks=[dict(name=a, ok=bool(b), value=c) for a, b, c in checks], ready=all(b for _, b, _ in checks))


# ------------------------------------------------------------------ one paper book
class Book:
    def __init__(self, name, genome, folder, rules=prop.RULES, risk_dollars=250, auto_learn=True):
        self.name, self.g, self.rules = name, genome, rules
        self._lock = threading.RLock()
        self.tf = genome.get("tf", 5)
        self.slots = 390 if self.tf == 1 else 78
        self.max_risk = prop.max_risk_points(rules, risk_dollars)
        self.path = os.path.join(folder, "book_%s.json" % name.replace(" ", "_").lower())
        st = json.load(open(self.path)) if os.path.exists(self.path) else {}
        self.trades, self.t0 = st.get("trades", []), st.get("t0")
        self.auto_learn = st.get("auto_learn", auto_learn)
        self.s = {}
        self.s = dict(name=name, strategy=describe(genome), status="idle", error=None, open_pos=None, last_bar=None,
                      price=None, replay=None)
        self.refresh()

    def save(self):
        seen, uniq = set(), []
        for t in self.trades:
            k = (t["date"], t["slot"])
            if k not in seen: seen.add(k); uniq.append(t)
        self.trades = uniq
        safeio.dump(dict(trades=self.trades, t0=self.t0, auto_learn=self.auto_learn), self.path)

    def refresh(self):
        tables, rules = learn(self.trades)
        self.rules_learned = rules if self.auto_learn else []
        live = [t for t in self.trades if not t.get("blocked")]
        acct = account(live, self.rules)
        op = self.s.get("open_pos") if hasattr(self, "s") else None
        acct["open_usd"] = float(op["unreal_usd"]) if op and not op.get("blocked") else 0.0
        acct["total"] = acct["balance"] + acct["open_usd"]
        self.s.update(acct=acct, learn=dict(tables=tables, rules=rules, keeps=keeps(self.trades), auto=self.auto_learn), gate=gate(self.trades, acct),
                      n_shadow=sum(1 for t in self.trades if t.get("blocked")))

    def reset(self):
        self.trades, self.t0 = [], pd.Timestamp.now(tz=NY).isoformat(); self.save(); self.refresh()

    def bars(self):
        """Regular-hours bars of every session the free feed still has (about a week), closed bars only."""
        now = pd.Timestamp.now(tz=NY)
        df = fetch("1m", "7d") if self.tf == 1 else fetch("5m", "5d")
        price = float(df.close.iloc[-1])
        mins = df.index.hour * 60 + df.index.minute
        df = df[(mins >= OPEN_MIN) & (mins < OPEN_MIN + self.slots * self.tf)]
        df = df[df.index + pd.Timedelta(minutes=self.tf) <= now]
        if len(df) and now.strftime("%H%M") < "1600" and df.index[-1].strftime("%Y-%m-%d") == now.strftime("%Y-%m-%d"):
            df = df.iloc[:-1]                                # the delayed feed's newest bar may still be forming
        return df, price, now

    def run_day(self, day_df, trend, vr):
        slot = ((day_df.index.hour * 60 + day_df.index.minute - OPEN_MIN) // self.tf).astype(int)
        O, H, L, C = (np.full((1, self.slots), np.nan) for _ in range(4))
        O[0, slot], H[0, slot], L[0, slot], C[0, slot] = day_df.open.values, day_df.high.values, day_df.low.values, day_df.close.values
        data = dict(O=O, H=H, L=L, C=C, FL=np.full((1, self.slots), np.nan), trend=np.array([trend]), vr=np.array([vr]))
        return sim.run(data, to_params(self.g, self.max_risk), full="detail"), C

    def record(self, date, day_df, trend, vr, pnl, side, risk, mae, xx, i):
        j, how = int(xx[i, 0]), int(xx[i, 2])
        ets = day_df.index[0].normalize() + pd.Timedelta(minutes=OPEN_MIN + j * self.tf)
        hh = ets.hour * 60 + ets.minute
        rec = dict(date=date, slot=j, time=ets.strftime("%H:%M"), side="LONG" if side[i] == 1 else "SHORT",
                   entry=float(xx[i, 3]), exit=float(xx[i, 4]), pts=float(pnl[i]), usd=float(pnl[i] * self.rules["usd_per_pt"]),
                   risk_pts=float(risk[i]), mae_usd=float(mae[i] * self.rules["usd_per_pt"]),
                   why=("trailing stop" if how == 0 and pnl[i] > 0 else ["stop", "target", "time stop", "session end"][how]),
                   half_hour="%02d:%02d" % (hh // 60, 30 * ((hh % 60) // 30)),
                   with_trend=("yes" if trend == side[i] else "no" if trend else "flat"),
                   day_type={1.0: "after wide day", -1.0: "after narrow day"}.get(vr, "unknown"))
        hit = blocked_by(rec, self.rules_learned, keeps(self.trades))
        rec["lesson"] = review(rec, bucket_stats(self.trades))
        if hit:
            rec["blocked"] = "learned rule: %s = %s" % (hit[0]["feature"], hit[0]["value"])
        return ets, how, rec

    def poll(self, replay=False):
        with self._lock:                                     # one poll at a time per book (no duplicate trades)
            return self._poll(replay)

    def _poll(self, replay=False):
        df, price, now = self.bars()
        self.s["price"] = price
        if df.empty:
            self.s["status"] = "waiting for the 09:30 ET open"; return
        dates = sorted(set(df.index.strftime("%Y-%m-%d")))
        if replay:
            dates = dates[-1:]
        t0 = pd.Timestamp(self.t0) if self.t0 else now
        today = now.strftime("%Y-%m-%d")
        have = {(t["date"], t["slot"]) for t in self.trades}
        open_pos, rep, added, last_df = None, [], 0, None
        for date in dates:
            if not replay and date < t0.strftime("%Y-%m-%d"):
                continue                                     # never before you first pressed Start
            day_df = df[df.index.strftime("%Y-%m-%d") == date]
            if len(day_df) < 3:
                continue
            last_df = day_df
            trend, vr = regime(date)
            (pnl, day, risk, mae, side, conf, xx), C = self.run_day(day_df, trend, vr)
            over = replay or date != today or now.strftime("%H%M") >= "1600"
            for i in range(len(pnl)):
                ets, how, rec = self.record(date, day_df, trend, vr, pnl, side, risk, mae, xx, i)
                if replay:
                    rep.append(rec); continue
                if ets < t0:
                    continue
                if how == 3 and not over:                    # still open right now
                    last_c = float(C[0][np.isfinite(C[0])][-1])
                    rec["unreal_usd"] = float((side[i] * (last_c - xx[i, 3]) - sim.FEE - sim.SLIP) * self.rules["usd_per_pt"])
                    open_pos = rec
                elif (date, rec["slot"]) not in have:
                    self.trades.append(rec); have.add((date, rec["slot"])); added += 1
        if replay:
            if last_df is None: self.s["status"] = "no session to replay"; return
            live = [t for t in rep if not t.get("blocked")]
            self.s["replay"] = dict(date=dates[-1], bars=len(last_df), trades=rep, usd=float(sum(t["usd"] for t in live)))
            return
        self.trades.sort(key=lambda t: (t["date"], t["slot"]))
        if added:
            self.save()
        self.s["open_pos"] = open_pos
        self.refresh()
        if last_df is not None:
            self.s["last_bar"] = last_df.index[-1].strftime("%m-%d %H:%M")
        live_now = dates and dates[-1] == today and now.strftime("%H%M") < "1600"
        self.s["status"] = ("watching today's session" if live_now else "market closed; waiting for the next open") + (" (caught up %d trade%s)" % (added, "s" if added != 1 else "") if added else "")

class Desk:
    """Runs every book on one timer."""
    def __init__(self, books):
        self.books, self.beat = books, time.time()
        self.running, self.stop_evt = False, threading.Event()

    def start(self):
        if self.running: return
        for b in self.books.values():
            if b.t0 is None: b.t0 = pd.Timestamp.now(tz=NY).isoformat(); b.save()
        self.running, self.beat = True, time.time()
        self.stop_evt = evt = threading.Event()              # each run gets its own stop flag: a quick Pause/Start can't leave two loops
        threading.Thread(target=self.loop, args=(evt,), daemon=True).start()

    def stop(self):
        self.running = False; self.stop_evt.set()
        for b in self.books.values(): b.s["status"] = "paused"

    def loop(self, evt):
        while not evt.is_set():
            self.beat = time.time()
            for b in list(self.books.values()):
                if evt.is_set(): break
                try: b.poll(); b.s["error"] = None
                except Exception as ex: b.s["error"] = "%s (retrying)" % ex
                if evt.is_set(): b.s["status"] = "paused"
            evt.wait(30)

    def revive(self, after=600):
        if not self.running or time.time() - self.beat < after: return False
        self.stop_evt.set(); self.running = False; self.beat = time.time(); self.start()
        return True

    def replay(self):
        for b in self.books.values():
            try: b.poll(replay=True); b.s["error"] = None
            except Exception as ex: b.s["error"] = "feed failed: %s" % ex
