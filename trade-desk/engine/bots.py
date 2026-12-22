"""Bots: Scalper, Trigger, Coin flip, Copy trade, Manual. PAPER ONLY: each bot trades its own simulated MFFU Builder
25K account on delayed 1-minute NQ quotes (fees + slippage included). Live is locked: nothing here sends an order.

Fills: a bot decides on a CLOSED 1-minute bar and fills at that bar's close plus slippage (the delayed feed's latest
price). An open position is managed on every later closed bar: stop first, then target (conservative)."""
import json, os, random, threading, time
import numpy as np, pandas as pd
from . import sim, prop
from .paper import account, NY
from . import safeio, volspike, orb30, gap45
from .desk import fetch, gate, Book, learn as learn_rules, blocked_by, regime, keeps as keep_rules, review, bucket_stats

KINDS = {
    "scalper": dict(name="Scalper", params=dict(auto_learn=True, acct="MFFU 25K", lookback=15, stop=16.0, target=24.0, max_trades=1, qty=1, rth_only=True, daily_target=0.0, daily_loss=0.0)),
    "trigger": dict(name="Trigger", params=dict(auto_learn=True, acct="MFFU 25K", price=0.0, when="above", side="long", stop=10.0, target=20.0, qty=1, daily_target=0.0, daily_loss=0.0)),
    "coinflip": dict(name="Coin flip", params=dict(auto_learn=True, acct="MFFU 25K", every_min=15, stop=10.0, target=10.0, max_trades=8, qty=1, rth_only=True, daily_target=0.0, daily_loss=0.0)),
    "copy": dict(name="Copy trade", params=dict(source="FVG 5m", mult=1.0, acct="MFFU 25K")),
    "manual": dict(name="Manual", params=dict(acct="MFFU 25K", qty=1, stop=10.0, target=20.0, daily_target=0.0, daily_loss=0.0)),
    "zonekiller": dict(name="FVG Zone Killer", params=dict(acct="MFFU 25K", qty=1, daily_target=0.0, daily_loss=0.0)),
    "volspike": dict(name="Volume Spike", params=dict(acct="MFFU 25K")),      # rules and size are locked on purpose
    "orb30": dict(name="Opening Range 30", params=dict(acct="MFFU 25K")),     # rules and size are locked on purpose
    "gap45": dict(name="Gap-Up Range 45", params=dict(acct="MFFU 25K")),      # rules and size are locked on purpose
}
LOCKED = {"volspike": volspike, "orb30": orb30, "gap45": gap45}                               # bots that replay a fixed rules module
NOTES = {
    "scalper": "Enters when a closed 1-minute bar breaks the high/low of the last N bars. Tested on 9 years of NQ (34,560 versions): every version lost after costs; the old 5-bar / 6-pt default lost 2.4-4.1 pts a trade. Defaults are now the least-bad version (15 bars, 16-pt stop, 24-pt target, 1 a day), which still lost on unseen data. Paper only.",
    "trigger": "Fires once when a closed 1-minute bar closes above/below your price, then disarms. Set the price and press Start.",
    "coinflip": "Random long/short. This is gambling: after fees and slippage it loses money on average.",
    "copy": "Copies another bot's or strategy book's closed trades (from when you press Start) into this account, times the multiplier.",
    "manual": "Your own trades: Buy, Sell, Flatten. Fills at the delayed price plus slippage.",
    "volspike": "Rules and size are locked (1 MNQ) so its record means something. Tested on 9 years of NQ: 660 trades, 41% wins, about +$13,500 on 1 MNQ, worst drawdown $1,718. With the $250 risk limit: about +$7,500, worst drawdown $1,626. It was the best of 6,480 versions, and on 2010-2017, years it was not picked from, it made almost nothing (+0.5 points a trade, 4 of 8 years up): the edge is probably mostly luck. Trades about 6 times a month. A trade whose stop costs more than your risk limit is skipped but still tracked, not counted. Paper only.",
    "orb30": "FAILED its last check: on 2010-2017 data it lost in all 8 years. It made about $12,700 on 2018-2026, but that was most likely luck, with a worst drawdown of $8,589. Kept only so its paper record can finish; you can remove it. Rules and size are locked (1 MNQ). Trades over your risk limit are skipped but still tracked, not counted. Paper only.",
    "gap45": "The best-supported rule so far, still not proven. Long only, 1 MNQ, rules locked. 2018-2026: 528 trades, 55% wins, about +$16,600, worst drawdown $1,524. It also made money in 7 of 8 years from 2010 to 2017. But it was the best of 120,000 versions, so expect less: on 2010-2015, which it was never picked on, it made about half as much per trade, and buying every gap-up day did just as well there. 2025 lost money. About 5 trades a month. Paper only.",
    "zonekiller": "Nasdaq fair value gaps only: 5-minute gap zones, entered on the 1-minute rejection, killed when price closes through. Tested on 9 years of NQ: NOT validated (best of 2,138 versions lost on unseen data; walk-forward -5.6 pt/trade). Paper only, to see how it does going forward.",
}


PLAN = dict(acct_size=25000.0, max_risk_usd=250.0, max_contracts=3, contract="MNQ",   # set from Settings
            vest_capital=500.0, vest_drawdown=10.0, vest_risk_usd=3.0, vest_max_lev=50.0, vest_fee_pct=0.0025)
ACCTS = ("MFFU 25K", "Topstep 50K", "Vest $500")
# What each website charges, set from Settings. fee: $ per MNQ round trip; slip: points per market fill; Vest charges % of
# the position per side instead. MyFundedFutures' $1.90 is from its own instrument list (Aug 2026).
COSTS = {"MFFU 25K": dict(site="MyFundedFutures", fee=1.90, slip=0.5), "Topstep 50K": dict(site="Topstep", fee=1.90, slip=0.5),
         "Vest $500": dict(site="Vest Markets", fee=0.0, slip=1.0)}
TOPSTEP = dict(prop.RULES, name="Topstep 50K", target=3000.0, mll=2000.0, lock=0.0, daily_pause=1e12)     # from memory: check on Topstep


class Source:
    """What a copy bot follows: the closed trades, and the costs already inside them so they can be swapped for its own."""
    def __init__(self, get, fee=None, slip=None, entry_market=True, vest=False):
        self.get, self._fee, self._slip, self.entry_market, self.vest = get, fee, slip, entry_market, vest
    def __call__(self): return self.get()
    fee = property(lambda s: sim.FEE if s._fee is None else s._fee())
    slip = property(lambda s: sim.SLIP if s._slip is None else s._slip())




def vest_account(trades):
    """Vest-style paper account: starts at the capital, closes when equity falls to capital - drawdown ($500 -> $490)."""
    cap, dd = float(PLAN["vest_capital"]), float(PLAN["vest_drawdown"])
    bal, eq, labels, kept, status = 0.0, [], [], [], "ok"
    for t in sorted(trades, key=lambda t: (t["date"], t["slot"])):
        if status != "ok":
            kept.append(dict(t, skipped="account closed")); continue
        bal += t["usd"]; eq.append(bal); labels.append("%s %s" % (t["date"][5:], t.get("time", ""))); kept.append(dict(t, skipped=False))
        if bal <= -dd: status = "BLOWN (closed at $%.2f)" % (cap - dd)
    counted = sum(1 for t in kept if not t["skipped"])
    return dict(balance=round(bal, 2), floor=-dd, peak=max([0.0] + eq), status=status, equity=eq, labels=labels, trades=kept,
                n_counted=counted, n_skipped=len(kept) - counted, target=0.0, to_target=0.0,
                capital=round(cap + bal, 2), start_capital=cap, drawdown_left=round(max(0.0, dd + bal), 2), closes_at=cap - dd, profile="Vest $500")


def vest_units(entry, stop):
    """NAS100 perp units ($1 per point per unit) so the stop costs at most the Vest risk, capped by max leverage."""
    risk_pts = abs(entry - stop)
    if risk_pts <= 0: return 0.0
    units = float(PLAN["vest_risk_usd"]) / risk_pts
    units = min(units, float(PLAN["vest_max_lev"]) * float(PLAN["vest_capital"]) / max(1.0, entry))
    return round(units, 4)


def trade_plan(side, entry, stop, acct="MFFU 25K"):
    """Leverage and size for a trade: contracts so the stop costs at most the max risk, capped by max contracts;
    notional and leverage against the account size. For the Vest account: units and leverage on its capital."""
    if entry is None or stop is None:
        return None
    if acct == "Vest $500":
        rp = abs(entry - stop); cap = float(PLAN["vest_capital"])
        if rp <= 0: return None
        u = vest_units(entry, stop)
        return dict(side="LONG" if side == 1 else "SHORT", entry=round(entry, 2), stop=round(stop, 2), risk_pts=round(rp, 2),
                    risk_per_contract=1.0, contract="units", contracts=u, capped=u < float(PLAN["vest_risk_usd"]) / rp - 1e-3,
                    too_wide=False, risk_usd=round(u * rp, 2), notional=round(u * entry, 2), leverage=round(u * entry / cap, 2),
                    leverage_1=round(entry / cap, 2), acct_size=cap, vest=True)
    usd_pt = 20.0 if PLAN.get("contract") == "NQ" else 2.0
    risk_pts = abs(entry - stop)
    if risk_pts <= 0:
        return None
    per_ct = risk_pts * usd_pt
    by_risk = int(PLAN["max_risk_usd"] // per_ct)
    qty = max(0, min(int(PLAN["max_contracts"]), by_risk))
    notional_1 = entry * usd_pt
    return dict(side="LONG" if side == 1 else "SHORT", entry=round(entry, 2), stop=round(stop, 2), risk_pts=round(risk_pts, 2),
                risk_per_contract=round(per_ct, 2), contract=PLAN.get("contract", "MNQ"), contracts=qty,
                capped=qty < by_risk, too_wide=by_risk == 0, risk_usd=round(per_ct * qty, 2),
                notional=round(notional_1 * qty, 0), leverage=round(notional_1 * qty / max(1.0, PLAN["acct_size"]), 2),
                leverage_1=round(notional_1 / max(1.0, PLAN["acct_size"]), 2), acct_size=PLAN["acct_size"])


def _bars():
    """Closed 1-minute NQ bars of the last two days (the newest, possibly forming bar dropped)."""
    df = fetch("1m", "2d")
    now = pd.Timestamp.now(tz=NY)
    df = df[df.index + pd.Timedelta(minutes=1) <= now]
    return df.iloc[:-1] if len(df) > 1 else df


class Bot:
    def __init__(self, bid, kind, folder, rules=prop.RULES, genome=None):
        self.id, self.kind, self._rules = bid, kind, rules
        self.book = Book("zonekiller_" + bid, genome, folder) if kind == "zonekiller" and genome else None
        self.path = os.path.join(folder, "bot_%s.json" % bid)
        st = json.load(open(self.path)) if os.path.exists(self.path) else {}
        self.params = dict(KINDS[kind]["params"]); self.params.update(st.get("params", {}))
        self.trades = st.get("trades", [])
        self.pos = st.get("pos")                     # open position {side, entry, stop, target, qty, ts}
        self.shadow = st.get("shadow")               # a trade a learned rule skipped, played out to keep learning honest
        self.running = st.get("running", False)
        self.started = st.get("started")
        self.last_ts = st.get("last_ts")             # last bar this bot looked at
        self.armed = st.get("armed", True)
        self.next_flip = st.get("next_flip")
        self.log = st.get("log", [])[-80:]           # what the bot is thinking: newest last
        self.seen = st.get("seen", {})              # setups seen / skipped per day
        self._last_watch = None
        self.status, self.error = "idle", None
        self._lock = threading.RLock()

    # ---------------------------------------------------------------- persistence / view
    gone = False                                     # removed: nothing may write its file again

    def save(self):
        if self.gone: return
        safeio.dump(dict(kind=self.kind, params=self.params, trades=self.trades, pos=self.pos, running=self.running,
                       started=self.started, last_ts=self.last_ts, armed=self.armed, next_flip=self.next_flip,
                       log=self.log[-80:], shadow=self.shadow, seen={k: v for k, v in self.seen.items() if k >= (pd.Timestamp.now(tz=NY) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")}),
                  self.path)

    @property
    def rules(self): return TOPSTEP if self.params.get("acct") == "Topstep 50K" else self._rules

    @property
    def cost(self): return COSTS.get(self.params.get("acct"), COSTS["MFFU 25K"])

    @property
    def slip(self): return float(self.cost["slip"])

    @property
    def fee(self): return 0.0 if self.vest() else float(self.cost["fee"]) / self._rules["usd_per_pt"]      # points per round trip

    def fees_usd(self, entry, exitp, qty):
        return float(PLAN["vest_fee_pct"]) / 100.0 * (entry + exitp) * qty if self.vest() else float(self.cost["fee"]) * qty

    def slip_usd(self, why, qty, entry_market=True):
        fills = int(entry_market) + (0 if str(why).startswith("target") else 1)
        return self.slip * fills * qty * (1.0 if self.vest() else self._rules["usd_per_pt"])

    def recost(self, t, src, mult=1.0):
        """Another strategy's closed trade as it would have come out on this bot's website: its costs out, these in."""
        fills = int(src.entry_market) + (0 if str(t.get("why", "")).startswith("target") else 1)
        pts = t["pts"] + src.fee - (self.slip - src.slip) * fills
        stop = float(t.get("stop_pts") or t.get("risk_pts") or 10.0)
        q = round((vest_units(t["entry"], t["entry"] - stop) if self.vest() else max(1, int(t.get("qty") or 1)) if not src.vest else 1) * mult, 4)
        fee = self.fees_usd(t["entry"], t["exit"], q)
        usd = pts * q * (1.0 if self.vest() else self._rules["usd_per_pt"]) - fee
        return dict(t, qty=q, pts=round(pts if self.vest() else pts - self.fee, 2), usd=round(usd, 2), fee_usd=round(fee, 2),
                    slip_usd=round(self.slip_usd(t.get("why", ""), q, src.entry_market), 2), stop_pts=stop)

    def vest(self):
        return self.params.get("acct") == "Vest $500"

    def counted(self):
        return [t for t in self.trades if not t.get("blocked")]

    def acct_state(self):
        if self.vest(): return vest_account(self.counted())
        return dict(account(self.counted(), self.rules), profile=self.params.get("acct", "MFFU 25K"))

    def features(self, side, ts, why):
        """What the bot learns from: time of day, side, trend, day type, setup."""
        t = pd.Timestamp(ts); hh = t.hour * 60 + t.minute
        f = dict(half_hour="%02d:%02d" % (hh // 60, 30 * ((hh % 60) // 30)), side="LONG" if side == 1 else "SHORT",
                 setup=str(why).split(" (")[0], with_trend="unknown", day_type="unknown")
        try:
            tr, vr = regime(t.strftime("%Y-%m-%d"))
            f["with_trend"] = "yes" if tr == side else "no" if tr else "flat"
            f["day_type"] = {1.0: "after wide day", -1.0: "after narrow day"}.get(vr, "unknown")
        except Exception:
            pass
        return f

    def learned(self):
        tables, rules = learn_rules(self.trades)
        active = rules if (self.params.get("auto_learn") and self.kind != "manual") else []
        return tables, rules, active

    def view(self, price=None):
        acct = self.acct_state()
        op = None
        if self.pos:
            price = price or self.pos["entry"]                 # no live tick yet: value it at entry
            per = 1.0 if self.pos.get("acct") == "vest" else self.rules["usd_per_pt"]
            op = dict(self.pos, unreal_usd=self.pos["side"] * (price - self.pos["entry"]) * per * self.pos["qty"])
        acct["open_usd"] = op["unreal_usd"] if op else 0.0
        if op: op["plan"] = trade_plan(op["side"], op["entry"], op.get("stop"), self.params.get("acct", "MFFU 25K"))
        acct["total"] = acct["balance"] + acct["open_usd"]
        from .search import describe
        return dict(id=self.id, kind=self.kind, name=KINDS[self.kind]["name"], note=NOTES[self.kind], params=self.params,
                    strategy=describe(self.book.g) if self.book else LOCKED[self.kind].RULES if self.kind in LOCKED else None,
                    running=self.running, status=self.status, error=self.error, pos=op, armed=self.armed,
                    costs=dict(site=self.cost["site"], fees=round(sum(t.get("fee_usd") or 0 for t in self.counted()), 2), slip=round(sum(t.get("slip_usd") or 0 for t in self.counted()), 2)),
                    trades=self.trades[-100:], n_trades=len(self.trades), acct=acct, gate=gate(self.trades, acct), mode="paper",
                    log=list(reversed(self.log[-60:])), day=self.day_stats(),
                    learn=(lambda L: dict(tables=L[0], rules=L[1], active=L[2], keeps=keep_rules(self.trades), auto=bool(self.params.get("auto_learn")), shadows=sum(1 for t in self.trades if t.get("blocked"))))(self.learned()))

    # ---------------------------------------------------------------- trading primitives
    def note(self, kind, text, ts=None):
        t = pd.Timestamp(ts) if ts is not None else pd.Timestamp.now(tz=NY)
        self.log.append(dict(t=t.strftime("%m-%d %H:%M"), k=kind, m=text)); del self.log[:-80]

    def day_stats(self, d=None):
        d = d or pd.Timestamp.now(tz=NY).strftime("%Y-%m-%d")
        tt = [t for t in self.counted() if t["date"] == d]
        streak, sgn = 0, 0
        for t in reversed(self.counted()):
            s = 1 if t["usd"] > 0 else -1 if t["usd"] < 0 else 0
            if s == 0: break
            if sgn == 0: sgn = s
            if s != sgn: break
            streak += 1
        sn = self.seen.get(d, {})
        return dict(pl=round(sum(t["usd"] for t in tt), 2), trades=len(tt), max=int(self.params.get("max_trades", 0) or 0),
                    streak=("%dW" % streak if sgn > 0 else "%dL" % streak if sgn < 0 else "-"),
                    setups=sn.get("seen", 0), skipped=sn.get("skipped", 0))

    def _limit_reason(self, d):
        p, st = self.params, self.day_stats(d)
        if float(p.get("daily_loss", 0) or 0) > 0 and st["pl"] <= -float(p["daily_loss"]): return "daily loss limit hit ($%.0f)" % float(p["daily_loss"])
        if float(p.get("daily_target", 0) or 0) > 0 and st["pl"] >= float(p["daily_target"]): return "daily profit target reached ($%.0f)" % float(p["daily_target"])
        if st["max"] and st["trades"] >= st["max"]: return "max %d trades today" % st["max"]
        if self.blown(): return "account blown"
        return None

    def _try_open(self, side, price, ts, why):
        d = pd.Timestamp(ts).strftime("%Y-%m-%d")
        sn = self.seen.setdefault(d, {"seen": 0, "skipped": 0}); sn["seen"] += 1
        why_not = self._limit_reason(d)
        if why_not:
            sn["skipped"] += 1
            self.note("SKIP", "%s %s setup at %.2f skipped: %s" % ("LONG" if side == 1 else "SHORT", why, price, why_not), ts)
            return False
        feat = self.features(side, ts, why)
        _, _, active = self.learned()
        hit = blocked_by(feat, active, keep_rules(self.trades))
        if hit:
            sn["skipped"] += 1
            r = hit[0]
            self.note("SKIP", "%s %s setup at %.2f skipped by a learned rule: %s = %s (%d trades, avg $%.2f). Tracked as a shadow trade."
                      % ("LONG" if side == 1 else "SHORT", why, price, r["feature"].replace("_", " "), r["value"], r["n"], r["avg"]), ts)
            if not self.shadow:                              # play it out without counting it
                real, self.pos = self.pos, None
                self._open(side, price, ts, why); self.pos["feat"] = feat; self.pos["shadow"] = True
                self.shadow, self.pos = self.pos, real
            return False
        self._open(side, price, ts, why)
        self.pos["feat"] = feat
        pl = trade_plan(side, self.pos["entry"], self.pos.get("stop"), self.params.get("acct", "MFFU 25K"))
        self.note("ENTER", "%s %s @ %.2f (%s)%s%s" % ("LONG" if side == 1 else "SHORT", ("%.3f units" % self.pos["qty"]) if self.vest() else str(self.pos["qty"]), self.pos["entry"], why,
                  (", stop %.2f" % self.pos["stop"]) if self.pos.get("stop") else "", (", plan: %s %s, %.1fx leverage" % (("%.3f" % pl["contracts"]) if pl.get("vest") else pl["contracts"], pl["contract"], pl["leverage"])) if pl and not pl["too_wide"] else ""), ts)
        return True

    def self_test(self, price):
        """Dry run: what order would this bot send right now. Nothing is sent anywhere."""
        p = self.params
        side = {"long": 1, "short": -1}.get(p.get("side"), 1)
        stop_pts = float(p.get("stop", 0) or 0) or 10.0
        if self.book and self.book.g:
            stop_pts = float(self.book.g.get("min_risk", 10))
        entry = (price or 0) + side * self.slip
        pl = trade_plan(side, entry, entry - side * stop_pts, self.params.get("acct", "MFFU 25K"))
        if pl and price and pl.get("vest"):
            msg = ("SELF-TEST (dry run, nothing sent): %s %.3f units @ %.2f on the Vest $%.0f account, stop %.2f (%.1f pts), risk $%.2f, $%s = %.1fx leverage; fee %.4f%% per side"
                   % (pl["side"], pl["contracts"], pl["entry"], pl["acct_size"], pl["stop"], pl["risk_pts"], pl["risk_usd"], "{:,.0f}".format(pl["notional"]), pl["leverage"], PLAN["vest_fee_pct"]))
        else: msg = ("SELF-TEST (dry run, nothing sent): %s %d %s @ %.2f, stop %.2f (%.1f pts, $%.0f each), risk $%.0f, $%s = %.1fx leverage on $%s; fees $%.2f/round turn, slippage %.2f pts"
               % (pl["side"], pl["contracts"], pl["contract"], pl["entry"], pl["stop"], pl["risk_pts"], pl["risk_per_contract"], pl["risk_usd"],
                  "{:,.0f}".format(pl["notional"]), pl["leverage"], "{:,.0f}".format(pl["acct_size"]), float(self.cost["fee"]), self.slip)) if pl and price else "SELF-TEST: no price yet (feed not reachable)"
        why_not = self._limit_reason(pd.Timestamp.now(tz=NY).strftime("%Y-%m-%d"))
        if why_not: msg += "; it would be SKIPPED now: " + why_not
        self.note("TEST", msg); self.save()
        return msg

    def _today_trades(self, d):
        return sum(1 for t in self.counted() if t["date"] == d)

    def _open(self, side, price, ts, why):
        p, slip = self.params, self.slip
        fill = price + side * slip
        stop = fill - side * float(p.get("stop", 10)) if float(p.get("stop", 0)) > 0 else None
        tgt = fill + side * float(p.get("target", 10)) if float(p.get("target", 0)) > 0 else None
        qty = max(1, int(p.get("qty", 1)))
        if self.vest():                                   # Vest: units sized by the small risk budget
            qty = vest_units(fill, stop if stop is not None else fill - side * 10.0) or 0.0001
        self.pos = dict(side=side, entry=fill, stop=stop, target=tgt, qty=qty, ts=str(ts), why=why, acct="vest" if self.vest() else "mffu")

    def _close(self, price, ts, why, slip=True):
        ps = self.pos
        exitp = price - ps["side"] * (self.slip if slip else 0.0)
        t = pd.Timestamp(ts)
        if ps.get("acct") == "vest":                      # $1/point/unit, fee is a % of notional on each side
            raw = ps["side"] * (exitp - ps["entry"])
            fee = float(PLAN["vest_fee_pct"]) / 100.0 * ps["qty"] * (ps["entry"] + exitp)
            usd = raw * ps["qty"] - fee; pts = raw
        else:
            pts = ps["side"] * (exitp - ps["entry"]) - self.fee; usd = pts * self.rules["usd_per_pt"] * ps["qty"]
        rec = dict(date=t.strftime("%Y-%m-%d"), slot=int(t.timestamp()), time=t.strftime("%H:%M"),
                   side="LONG" if ps["side"] == 1 else "SHORT", entry=round(ps["entry"], 2), exit=round(exitp, 2),
                   pts=round(pts, 2), usd=round(usd, 2), qty=ps["qty"], why="%s (%s)" % (why, ps.get("why", "")))
        rec.update(fee_usd=round(self.fees_usd(ps["entry"], exitp, ps["qty"]), 2), slip_usd=round(self.slip_usd(why, ps["qty"]), 2))
        rec.update({k: v for k, v in (ps.get("feat") or {}).items() if k != "side"})
        try: mins = int((t - pd.Timestamp(ps["ts"])).total_seconds() // 60)
        except Exception: mins = None
        rec.update(mfe=round(max(ps.get("mfe", 0.0), ps["side"] * (exitp - ps["entry"])), 2), mae=round(min(max(ps.get("mae", 0.0), -ps["side"] * (exitp - ps["entry"])), abs(exitp - ps["entry"]) if why == "stop" else 1e9), 2), mins=mins,
                   stop_pts=abs(ps["entry"] - ps["stop"]) if ps.get("stop") is not None else None,
                   target_pts=abs(ps["target"] - ps["entry"]) if ps.get("target") is not None else None)
        if ps.get("market", "NAS100") != "NAS100": rec["mkt"] = ps["market"]
        rec["lesson"] = review(rec, bucket_stats(self.trades))
        if ps.get("shadow"):
            rec["blocked"] = "learned rule (shadow trade)"
            self.trades.append(rec); self.pos = None
            self.note("SHADOW", "a skipped setup would have made %s$%.2f (kept for learning, not counted)" % ("+" if usd >= 0 else "-", abs(usd)), ts)
            return
        self.trades.append(rec)
        self.note("EXIT", "%s closed at %.2f (%s): %s$%.2f" % ("LONG" if ps["side"] == 1 else "SHORT", exitp, why, "+" if self.trades[-1]["usd"] >= 0 else "-", abs(self.trades[-1]["usd"])), ts)
        self.note("LESSON", rec["lesson"], ts)
        self.pos = None

    @staticmethod
    def track(ps, hi, lo):
        """Best (MFE) and worst (MAE) points the open trade has seen: used to explain how it played out."""
        s, e = ps["side"], ps["entry"]
        ps["mfe"] = max(ps.get("mfe", 0.0), s * ((hi if s == 1 else lo) - e))
        ps["mae"] = max(ps.get("mae", 0.0), -s * ((lo if s == 1 else hi) - e))

    def _manage(self, bar_ts, o, h, l, c):
        ps = self.pos
        if not ps or str(bar_ts) <= ps["ts"]:
            return
        if ps.get("acct") == "vest" and (ps.get("market", "NAS100") != "NAS100" or ps.get("manual_vest")):
            return                                           # Vest prices come from Vest ticks, not NQ bars
        s = ps["side"]
        self.track(ps, h, l)
        if ps["stop"] is not None and ((s == 1 and l <= ps["stop"]) or (s == -1 and h >= ps["stop"])):
            px = o if ((s == 1 and o < ps["stop"]) or (s == -1 and o > ps["stop"])) else ps["stop"]
            self._close(px, bar_ts, "stop")
        elif ps["target"] is not None and ((s == 1 and h >= ps["target"]) or (s == -1 and l <= ps["target"])):
            self._close(ps["target"], bar_ts, "target", slip=False)

    def blown(self):
        return str(self.acct_state()["status"]).startswith("BLOWN")

    # ---------------------------------------------------------------- one step on new bars
    def step(self, df, books):
        with self._lock:
            if self.kind in LOCKED:
                self._locked_rules(); return
            if df.empty:
                return
            new = df if not self.last_ts else df[df.index > pd.Timestamp(self.last_ts)]
            if self.kind == "copy":
                self._copy(books); self.last_ts = str(df.index[-1]); self.save(); return
            if self.kind == "zonekiller":
                self._zone_killer(); return
            if not self.running:
                if self.kind == "manual" and self.pos and self.pos.get("acct") != "vest":   # manual stops/targets still work
                    for ts, r in new.iterrows(): self._manage(ts, r.open, r.high, r.low, r.close)
                    self.save()
                self.last_ts = str(df.index[-1]); return
            for ts, r in new.iterrows():
                if self.shadow:                               # play out the skipped trade
                    real, self.pos = self.pos, self.shadow
                    self._manage(ts, r.open, r.high, r.low, r.close)
                    self.shadow, self.pos = self.pos, real
                self._manage(ts, r.open, r.high, r.low, r.close)
                if not self.pos and not self.blown():
                    self._signal(df, ts, r)
            self.last_ts = str(df.index[-1])
            self.status = ("in a %s position" % ("long" if self.pos["side"] == 1 else "short")) if self.pos else ("blown: stopped" if self.blown() else "watching")
            if self.blown() and self.running and not self.pos:
                self.running = False
            self.save()

    def _rth(self, ts):
        m = ts.hour * 60 + ts.minute
        return 9 * 60 + 30 <= m < 15 * 60 + 55

    def _signal(self, df, ts, r):
        p, d = self.params, ts.strftime("%Y-%m-%d")
        if self.started and ts < pd.Timestamp(self.started):
            return
        if self.kind == "scalper":
            if p.get("rth_only") and not self._rth(ts): return
            n = int(p["lookback"])
            prev = df[df.index < ts].tail(n)
            if len(prev) < n: return
            hi_, lo_ = prev.high.max(), prev.low.min()
            if r.close > hi_: self._try_open(1, r.close, ts, "breakout up")
            elif r.close < lo_: self._try_open(-1, r.close, ts, "breakout down")
            elif self._last_watch is None or ts - self._last_watch >= pd.Timedelta(minutes=5):
                self._last_watch = ts
                self.note("WATCH", "breakout above %.2f (%.1f away) or below %.2f (%.1f away)" % (hi_, hi_ - r.close, lo_, r.close - lo_), ts)
        elif self.kind == "trigger":
            if not self.armed or float(p["price"]) <= 0: return
            hit = r.close > float(p["price"]) if p["when"] == "above" else r.close < float(p["price"])
            if hit:
                if self._try_open(1 if p["side"] == "long" else -1, r.close, ts, "trigger %s %g" % (p["when"], float(p["price"]))):
                    self.armed = False
            elif self._last_watch is None or ts - self._last_watch >= pd.Timedelta(minutes=5):
                self._last_watch = ts
                self.note("WATCH", "waiting for a close %s %.2f (now %.2f, %.1f away)" % (p["when"], float(p["price"]), r.close, abs(float(p["price"]) - r.close)), ts)
        elif self.kind == "coinflip":
            if p.get("rth_only") and not self._rth(ts): return
            if self.next_flip and ts < pd.Timestamp(self.next_flip): return
            self._try_open(random.choice((1, -1)), r.close, ts, "coin flip")
            self.next_flip = str(ts + pd.Timedelta(minutes=int(p["every_min"])))

    def _zone_killer(self):
        """Runs the tested Zone Killer rules through the same live paper engine as the strategy books."""
        if not self.book:
            self.status = "no strategy loaded"; return
        if not self.running:
            self.status = "stopped"; return
        if not self.book.t0 or (self.started and self.book.t0 < self.started):
            self.book.t0 = self.started; self.book.save()
        self.book.poll()
        q = max(1, int(self.params.get("qty", 1)))
        before = {(t["date"], t["slot"]) for t in self.trades}
        src = Source(None, entry_market=False)            # the book fills at the zone (limit) with MyFundedFutures costs
        self.trades = [self.recost(dict(t, qty=1), src, 1.0 if self.vest() else q) for t in self.book.trades]   # the book learns; blocked ones stay as shadows
        for t in self.trades:
            if (t["date"], t["slot"]) not in before:
                self.note("TRADE", "%s %s %s @ %.2f -> %.2f (%s): %s$%.2f" % (t["date"][5:], t["time"], t["side"], t["entry"], t["exit"], t["why"], "+" if t["usd"] >= 0 else "-", abs(t["usd"])))
        if not self.log or self.log[-1]["m"] != "status: " + self.book.s.get("status", ""):
            self.note("WATCH", "status: " + self.book.s.get("status", ""))
        op = self.book.s.get("open_pos")
        if op and not op.get("blocked"):
            sd = 1 if op["side"] == "LONG" else -1
            stp = op["entry"] - sd * op.get("risk_pts", 0)
            self.pos = dict(side=sd, entry=op["entry"], stop=stp, target=None, qty=vest_units(op["entry"], stp) if self.vest() else q,
                            ts=op["date"] + " " + op["time"], why="zone", acct="vest" if self.vest() else "mffu")
        else:
            self.pos = None
        self.status = self.book.s.get("status", "")
        self.error = self.book.s.get("error")
        self.save()

    def _locked_rules(self):
        """Replays the locked rules over the feed's closed 5-minute bars, so nothing is missed while the app was closed."""
        if not self.running or not self.started:
            self.status = "stopped"; return
        if time.time() - getattr(self, "_vs_t", 0) < 55: return
        df = fetch("5m", "60d").iloc[:-1]                    # the newest bar may still be forming
        self._vs_t = time.time()
        t0 = pd.Timestamp(self.started)
        mod, orb = LOCKED[self.kind], self.kind != "volspike"
        closed, live, watch = mod.trades(df, self.fee, self.slip, since=t0)
        limit, vest = float(PLAN["max_risk_usd"]), self.vest()
        size = lambda x: vest_units(x["entry"], x["stop"]) if vest else 1
        def risk_usd(x): return (abs(x["entry"] - x["stop"]) + self.slip + self.fee) * (size(x) if vest else self.rules["usd_per_pt"])
        too_big = lambda x: not vest and risk_usd(x) > limit
        name = lambda x: "LONG" if x["side"] == 1 else "SHORT"
        have = {t.get("key") for t in self.trades}
        for x in closed:
            key = str(x["ts"])
            if x["ts"] < t0 or key in have: continue
            if self.blown(): break
            q, d = size(x), x["ts"].strftime("%Y-%m-%d")
            if vest:
                usd = (x["exit"] - x["entry"]) * x["side"] * q - self.fees_usd(x["entry"], x["exit"], q)
            else: usd = x["pts"] * self.rules["usd_per_pt"]
            rec = dict(key=key, date=d, slot=int(x["ts"].timestamp()), time=x["ts"].strftime("%H:%M"), side=name(x), entry=round(x["entry"], 2),
                       exit=round(x["exit"], 2), pts=round(x["pts"], 2), usd=round(usd, 2), qty=q, why=("%s (%.0f-pt range)" if orb else "%s (%.1fx volume)") % (x["why"], x["ratio"]),
                       mfe=round(x["mfe"], 2), mae=round(x["mae"], 2), mins=int((x["out"] - x["ts"]).total_seconds() // 60),
                       stop_pts=round(abs(x["entry"] - x["stop"]), 2), target_pts=round(abs(x["target"] - x["entry"]), 2) if x["target"] is not None else None)
            rec.update({k: v for k, v in self.features(x["side"], x["ts"], "opening range" if orb else "volume spike").items() if k != "side"})
            rec.update(fee_usd=round(self.fees_usd(x["entry"], x["exit"], q), 2), slip_usd=round(self.slip_usd(x["why"], q) * (mod.SLIP / self.slip if hasattr(mod, "SLIP") and self.slip else 1), 2))
            rec["lesson"] = review(rec, bucket_stats(self.trades))
            sn = self.seen.setdefault(d, {"seen": 0, "skipped": 0}); sn["seen"] += 1
            if too_big(x):
                rec["blocked"] = "risk limit: the stop costs $%.0f, limit $%.0f" % (risk_usd(x), limit); sn["skipped"] += 1
                self.note("SKIP", "%s @ %.2f skipped, %s. It would have made %s$%.2f (tracked, not counted)" % (name(x), x["entry"], rec["blocked"], "+" if usd >= 0 else "-", abs(usd)), x["out"])
            else:
                self.note("EXIT", "%s %.2f -> %.2f (%s): %s$%.2f" % (name(x), x["entry"], x["exit"], x["why"], "+" if usd >= 0 else "-", abs(usd)), x["out"])
                self.note("LESSON", rec["lesson"], x["out"])
            self.trades.append(rec)
        old = (self.pos or {}).get("ts"); self.pos = None
        if self.blown():
            self.running, self.status = False, "blown: stopped"; self.note("STOP", "the paper account is blown: reset it to start again"); self.save(); return
        if live and live["ts"] >= t0 and not too_big(live):
            self.pos = dict(side=live["side"], entry=live["entry"], stop=live["stop"], target=live["target"], qty=size(live), ts=str(live["ts"]),
                            why="opening range" if orb else "volume spike", acct="vest" if vest else "mffu", mfe=live["mfe"], mae=live["mae"], manual_vest=True)
            if old != self.pos["ts"]:
                self.note("ENTER", "%s @ %.2f, stop %.2f, out at 15:55: broke the %.0f-pt opening range" % (name(live), live["entry"], live["stop"], live["ratio"]) if orb else
                          "%s @ %.2f, stop %.2f, target %.2f: %.1fx normal volume and a breakout" % (name(live), live["entry"], live["stop"], live["target"], live["ratio"]), live["ts"])
        self.status = "in a %s position" % ("long" if self.pos["side"] == 1 else "short") if self.pos else "watching"
        if watch and not self.pos and (orb or mod.W0 <= watch["at"].hour * 60 + watch["at"].minute < mod.W1):
            m = watch["at"].floor("30min")
            if self._last_watch != m:
                self._last_watch = m
                if watch["lo"] is None: self.note("WATCH", "gap up today; buys a 5-minute close above %.2f" % watch["hi"], watch["at"])
                else: self.note("WATCH", ("opening range %.0f pts; breakout above %.2f or below %.2f" if orb else "volume %.1fx normal (needs 3x); breakout above %.2f or below %.2f") % (watch["ratio"], watch["hi"], watch["lo"]), watch["at"])
        self.save()

    def _copy(self, books):
        if not self.running or not self.started:
            self.status = "stopped"; return
        src = books.get(self.params["source"])
        if src is None:
            self.status = "its leader %s was removed: pick another" % self.params["source"]; return
        have = {(t.get("src_date"), t.get("src_slot")) for t in self.trades}
        if self.blown(): self.running, self.status = False, "blown: stopped"; return
        t0 = pd.Timestamp(self.started)
        m = float(self.params.get("mult", 1))
        for t in src():
            when = pd.Timestamp("%s %s" % (t["date"], t.get("time", "00:00")), tz=NY)
            if when < t0 or t.get("blocked") or (t["date"], t["slot"]) in have:
                continue
            if t.get("mkt", "NAS100") != "NAS100" and not self.vest(): continue        # Bitcoin or Gold can't be copied to an MNQ account
            self.trades.append(dict(self.recost(t, src, m), src_date=t["date"], src_slot=t["slot"],
                                    slot=int(when.timestamp()), key=None, why="%s, copied from %s" % (t.get("why", ""), self.params["source"])))
            n = self.trades[-1]
            self.note("COPY", "%s %s @ %.2f -> %.2f: %s$%.2f after $%.2f fees (%s)" % (self.params["source"], n["side"], n["entry"], n["exit"], "+" if n["usd"] >= 0 else "-", abs(n["usd"]), n["fee_usd"], self.cost["site"]), when)
        self.status = "copying %s x%g at %s costs" % (self.params["source"], m, self.cost["site"])

    # ---------------------------------------------------------------- user actions
    def start(self):
        with self._lock:
            self.note("START", "started (paper)")
            self.running, self.error = True, None
            self.started = pd.Timestamp.now(tz=NY).isoformat()
            if self.kind == "trigger": self.armed = True
            self._vs_t = 0
            self.save()

    def stop(self, price=None):
        with self._lock:
            self.note("STOP", "stopped")
            self.running = False
            if self.kind == "zonekiller": self.pos = None      # its open simulated trade is not counted
            elif self.pos and price: self._close(price, pd.Timestamp.now(tz=NY), "stopped by you")
            self.status = "stopped"; self.save()

    def manual(self, action, price, market=None):
        with self._lock:
            now = pd.Timestamp.now(tz=NY)
            if action == "flatten":
                if self.pos: self._close(price, now, "flatten")
            elif action in ("buy", "sell"):
                side = 1 if action == "buy" else -1
                if self.pos and self.pos["side"] != side: self._close(price, now, "reversed")
                if not self.pos:
                    if self.blown(): self.error = "account blown: reset it first"; return
                    if self._try_open(side, price, now, "manual " + action):
                        self.pos["ts"] = str(now.floor("min"))
                        if market: self.pos["market"] = market
                        if self.pos.get("acct") == "vest": self.pos["manual_vest"] = True
            self.status = ("in a %s position" % ("long" if self.pos["side"] == 1 else "short")) if self.pos else "flat"
            self.save()

    def set_params(self, q):
        with self._lock:
            if "acct" in q and q["acct"] in ACCTS and q["acct"] != self.params.get("acct"):
                self.params["acct"] = q["acct"]; self.trades, self.pos, self.shadow, self.seen = [], None, None, {}
                if self.book: self.book.reset()
                if self.kind == "copy" and self.running: self.started = pd.Timestamp.now(tz=NY).isoformat()
                if self.kind in LOCKED: self.started, self._vs_t = pd.Timestamp.now(tz=NY).isoformat(), 0
                self.note("ACCT", "now trading the %s paper account (fresh record)" % q["acct"])
            for k, v in q.items():
                if k not in self.params or k == "acct": continue
                cur = self.params[k]
                if self.kind == "copy" and k == "source" and str(v)[:40] != cur:      # a new leader starts a fresh record
                    self.trades, self.seen = [], {}
                    if self.running: self.started = pd.Timestamp.now(tz=NY).isoformat()
                try:
                    if isinstance(cur, bool): self.params[k] = v is True or str(v).lower() in ("true", "1", "on", "yes")
                    elif isinstance(cur, int): self.params[k] = max(0, int(float(v)))
                    elif isinstance(cur, float): self.params[k] = max(0.0, float(v))
                    else: self.params[k] = str(v)[:40]
                except (TypeError, ValueError):
                    pass
            if self.kind == "trigger": self.armed = True
            self.save()

    def reset(self):
        with self._lock:
            self.shadow, self.seen = None, {}
            if self.book: self.book.reset()
            self.trades, self.pos, self.running, self.started, self.armed = [], None, False, None, True
            self.status = "idle"; self.save()


class Bots:
    """All bot instances. Several of the same kind are allowed (e.g. two Scalpers or several manual accounts)."""
    def __init__(self, folder, books_fn, zk_genome=None):
        self.folder, self.books_fn, self.zk = folder, books_fn, zk_genome
        self.index = os.path.join(folder, "bots_index.json")
        ids = json.load(open(self.index)) if os.path.exists(self.index) else None
        if not ids:
            ids = [dict(id=k, kind=k, label=KINDS[k]["name"]) for k in KINDS]
        if not any(m.get("id") == "vest500" for m in ids):
            ids.append(dict(id="vest500", kind="manual", label="Vest $500"))
            os.makedirs(folder, exist_ok=True)
            p_ = os.path.join(folder, "bot_vest500.json")
            if not os.path.exists(p_):
                safeio.dump(dict(kind="manual", params=dict(KINDS["manual"]["params"], acct="Vest $500", stop=10.0, target=20.0)), p_)
        if zk_genome and not any(m["kind"] == "zonekiller" for m in ids):
            ids.insert(0, dict(id="zonekiller", kind="zonekiller", label="FVG Zone Killer"))
        os.makedirs(folder, exist_ok=True)
        for k in LOCKED:                                     # added once, already running; stays gone if you remove it
            added = os.path.join(folder, k + ".added")
            if os.path.exists(added): continue
            if not any(m["kind"] == k for m in ids): ids.insert(0, dict(id=k, kind=k, label=KINDS[k]["name"]))
            p_ = os.path.join(folder, "bot_%s.json" % k)
            if not os.path.exists(p_): safeio.dump(dict(kind=k, params=dict(KINDS[k]["params"]), running=True, started=pd.Timestamp.now(tz=NY).isoformat()), p_)
            open(added, "w").close()
        auto10 = os.path.join(folder, "copy10.added")        # once: ten copy accounts, already running; removed ones stay gone
        if not os.path.exists(auto10):
            old = os.path.join(folder, "bot_copy.json"); free = True
            try: free = not json.load(open(old)).get("started")
            except (OSError, ValueError): pass
            leaders = ("Volume Spike", "Opening Range 30", "FVG Zone Killer"); plan = [(s, a) for s in leaders for a in ACCTS] + [("FVG 5m", ACCTS[0])]
            for n, (s, a) in enumerate(plan, 1):
                bid = "copy" if n == 1 and free else "copy_%d" % n
                while bid != "copy" and any(m["id"] == bid for m in ids): bid += "0"
                ids = [m for m in ids if m["id"] != bid] + [dict(id=bid, kind="copy", label="Copy %d" % n)]
                safeio.dump(dict(kind="copy", params=dict(source=s, mult=1.0, acct=a), running=True, started=pd.Timestamp.now(tz=NY).isoformat()), os.path.join(folder, "bot_%s.json" % bid))
            open(auto10, "w").close(); self.first_auto = True
        self.meta = {m["id"]: m for m in ids}
        self.bots = {m["id"]: Bot(m["id"], m["kind"], folder, genome=zk_genome) for m in ids}
        self.price, self.error = None, None
        self.vest_px = {}
        self._save()
        if getattr(self, "first_auto", False):               # the Zone Killer leads three of them, so it has to run too
            for x in self.bots.values():
                if x.kind == "zonekiller" and not x.started: x.start()
        self.beat, self.gen = time.time(), 0
        threading.Thread(target=self.loop, args=(0,), daemon=True).start()

    def revive(self, after=300):
        """Restarts the loop that runs the bots when it has not finished a round for a while. The old one stops itself."""
        if time.time() - self.beat < after: return False
        self.gen += 1; self.beat = time.time()
        threading.Thread(target=self.loop, args=(self.gen,), daemon=True).start()
        return True

    def _save(self):
        safeio.dump(list(self.meta.values()), self.index)

    def leader(self):
        """The one account every copy follows, or None when they follow different ones."""
        s = {b.params["source"] for b in self.bots.values() if b.kind == "copy"}
        return s.pop() if len(s) == 1 else None

    def follow(self, source):
        """Makes one strategy or account the leader: every copy follows it and runs, and copies added later do too."""
        safeio.dump(dict(source=source), os.path.join(self.folder, "copy_leader.json"))
        lead = next((x for x in self.bots.values() if x.kind != "copy" and self.meta[x.id]["label"] == source), None)
        if lead and lead.kind != "manual" and not lead.running: lead.start()
        for x in list(self.bots.values()):
            if x.kind != "copy": continue
            if x.params.get("source") != source: x.set_params(dict(source=source))
            if not x.running: x.start()
        return True

    def add(self, kind, label=None, acct=None):
        if kind not in KINDS: return None
        n = 1
        while "%s_%d" % (kind, n) in self.bots: n += 1
        bid = "%s_%d" % (kind, n)
        if kind == "copy":
            used, k = {m["label"] for m in self.meta.values()}, 1
            while "Copy %d" % k in used: k += 1
            label = label or "Copy %d" % k; src = self.leader()
            if not src:
                try: src = json.load(open(os.path.join(self.folder, "copy_leader.json")))["source"]
                except (OSError, ValueError, KeyError, TypeError): src = KINDS["gap45"]["name"]
            safeio.dump(dict(kind="copy", params=dict(source=str(src), mult=1.0, acct=acct if acct in ACCTS else ACCTS[0]), running=True, started=pd.Timestamp.now(tz=NY).isoformat()),
                        os.path.join(self.folder, "bot_%s.json" % bid))
        self.meta[bid] = dict(id=bid, kind=kind, label=(str(label)[:30] if label else "%s %d" % (KINDS[kind]["name"], n + 1)))
        self.bots[bid] = Bot(bid, kind, self.folder, genome=self.zk)
        self._save()
        return bid

    def remove(self, bid):
        if bid in ("vest500", "zonekiller"): return False    # the app needs these two and would add them again
        b = self.bots.pop(bid, None)
        if not b: return False
        b.gone, b.running = True, False
        self.meta.pop(bid, None); self._save()
        try: os.remove(b.path)
        except OSError: pass
        return True

    def rename(self, bid, label):
        if bid in self.meta and label:
            was, self.meta[bid]["label"] = self.meta[bid]["label"], str(label)[:30]; self._save()
            for x in self.bots.values():                     # copies keep following a renamed leader
                if x.kind == "copy" and x.params.get("source") == was: x.params["source"] = str(label)[:30]; x.save()
            try:
                p = os.path.join(self.folder, "copy_leader.json")
                if json.load(open(p))["source"] == was: safeio.dump(dict(source=str(label)[:30]), p)
            except (OSError, ValueError, KeyError, TypeError): pass
            return True
        return False

    def loop(self, gen):
        while gen == self.gen:
            self.beat = time.time()
            if any(b.running or (b.kind == "manual" and b.pos and b.pos.get("acct") != "vest") for b in list(self.bots.values())):
                try:
                    df = _bars()                                     # cached by the feed, so this is cheap
                    if len(df): self.price = float(df.close.iloc[-1])
                    for b in list(self.bots.values()):
                        if gen != self.gen: return
                        if not b._lock.acquire(timeout=20): b.error = "busy for too long; trying again"; continue
                        try: b.step(df, self.books_fn()); b.error = None
                        except Exception as ex: b.error = str(ex)
                        finally: b._lock.release()
                    self.error = None
                except Exception as ex:
                    msg = str(ex)
                    if "CERTIFICATE" in msg.upper(): msg = "can't verify the quote server's certificate (antivirus HTTPS scanning, VPN or firewall?)"
                    elif "urlopen" in msg or "getaddrinfo" in msg or "timed out" in msg: msg = "no connection to the price feed; retrying"
                    self.error = "price feed: " + msg
                    for b_ in list(self.bots.values()):
                        if b_.running: b_.error = self.error
            time.sleep(20)

    def vest_tick(self, market, price):
        """A live Vest price from the paper chart over Vest's chart: marks Vest positions and runs their stops/targets."""
        self.vest_px[market] = (float(price), time.time())
        for b in list(self.bots.values()):
            ps = b.pos
            if b.kind in LOCKED or not ps or ps.get("acct") != "vest" or ps.get("market", "NAS100") != market: continue
            with b._lock:
                s = ps["side"]; px = float(price); b.track(ps, px, px)
                if ps.get("stop") is not None and ((s == 1 and px <= ps["stop"]) or (s == -1 and px >= ps["stop"])):
                    b._close(min(ps["stop"], px) if s == 1 else max(ps["stop"], px), pd.Timestamp.now(tz=NY), "stop", slip=True); b.save()
                elif ps.get("target") is not None and ((s == 1 and px >= ps["target"]) or (s == -1 and px <= ps["target"])):
                    b._close(ps["target"], pd.Timestamp.now(tz=NY), "target", slip=False); b.save()

    def price_for(self, b):
        if b.pos and b.pos.get("acct") == "vest":
            v = self.vest_px.get(b.pos.get("market", "NAS100"))
            if v and time.time() - v[1] < 120: return v[0]
        return self.price

    def quote(self):
        try:
            df = _bars()
            self.price = float(df.close.iloc[-1]); return self.price
        except Exception as ex:
            self.error = "feed: %s" % ex; return None

    def view(self):
        out = []
        for bid, b in list(self.bots.items()):
            v = b.view(self.price_for(b)); v["label"] = self.meta.get(bid, {}).get("label", v["name"]); out.append(v)
        return dict(price=self.price, error=self.error, bots=out, leader=self.leader(), kinds={k: v["name"] for k, v in KINDS.items()})
