"""Trade Desk: paper-trades FVG (1m and 5m), Supertrend and Order Block on live delayed NQ quotes against a simulated
MFFU Builder 25K account, learns from every paper trade, and keeps a locked Live section. A browser window for
Vest Markets, MyFundedFutures and Topstep docks to the right of the dashboard.

Run `python app.py`. Nothing in this app sends an order to a broker."""
import json, math, os, sys, threading, time, traceback, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
RES = getattr(sys, "_MEIPASS", HERE)
os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(HERE, ".numba_cache"))
sys.path.insert(0, RES)
import numpy as np
from engine import desk, search, prop, sim, updater, bots as botmod, data as D, doctor, safeio, vestfeed, calls as callmod
from engine import scorecard, realacct

STATE_DIR = os.path.join(HERE, "desk_state")
os.makedirs(STATE_DIR, exist_ok=True)
SITES = {"Vest Markets": "https://next.vestmarkets.com", "MyFundedFutures": "https://myfundedfutures.com", "Tradovate": "https://trader.tradovate.com",
         "Topstep": "https://topstepx.com"}
BOOK_SPEC = {"FVG 5m": (0, 5), "FVG 1m": (0, 1), "Supertrend 5m": (4, 5), "Order Block 5m": (3, 5)}
LOCK = threading.Lock()
LOG = []
IMP = dict(running=False, book=None, gen=0, gens=0, result=None)
LIVE = dict(killed=False, armed_book=None)
HIST = {}
SET_PATH = os.path.join(STATE_DIR, "settings.json")
DEFAULT_SETTINGS = dict(auto_improve=False, last_auto="", auto_report=True, auto_update=True, reported_upto=0, auto_start=False, fee_usd=1.90, slip_ticks=2.0, topstep_fee_usd=1.90, topstep_slip_ticks=2.0, vest_slip_pts=1.0, theme="Dark", home_site="MyFundedFutures", zoom=1.0, browser_zoom=0.0, mascot=True, read_tradovate=True, acct_size=25000.0, max_risk_usd=250.0, max_contracts=3, contract="MNQ", vest_capital=500.0, vest_drawdown=10.0, vest_risk_usd=3.0, vest_max_lev=50.0, vest_fee_pct=0.0025)
DOCTOR = dict(at=time.strftime("%H:%M"), found=doctor.run(HERE, DEFAULT_SETTINGS, botmod.KINDS), recent=[])   # repair saved files before anything reads them
SETTINGS = dict(DEFAULT_SETTINGS)
if os.path.exists(SET_PATH): SETTINGS.update(json.load(open(SET_PATH)))
if not os.path.exists(os.path.join(STATE_DIR, "auto_paper.on")):   # once: paper trading runs by itself; MyFundedFutures' real MNQ fee
    SETTINGS["auto_start"] = True
    if SETTINGS["fee_usd"] == 1.80: SETTINGS["fee_usd"] = 1.90
    safeio.dump(SETTINGS, SET_PATH); open(os.path.join(STATE_DIR, "auto_paper.on"), "w").close()
UPD = dict(checking=False, latest=None, error=None, installing=False, progress=0.0)


def save_settings(): safeio.dump(SETTINGS, SET_PATH)


def apply_costs():
    sim.FEE = float(SETTINGS["fee_usd"]) / prop.RULES["usd_per_pt"]
    sim.SLIP = float(SETTINGS["slip_ticks"]) * 0.25
    botmod.COSTS["MFFU 25K"].update(fee=float(SETTINGS["fee_usd"]), slip=sim.SLIP)
    botmod.COSTS["Topstep 50K"].update(fee=float(SETTINGS["topstep_fee_usd"]), slip=float(SETTINGS["topstep_slip_ticks"]) * 0.25)
    botmod.COSTS["Vest $500"].update(slip=float(SETTINGS["vest_slip_pts"]))
    botmod.PLAN.update(acct_size=float(SETTINGS.get("acct_size", 25000)), max_risk_usd=float(SETTINGS.get("max_risk_usd", 250)),
                       max_contracts=int(SETTINGS.get("max_contracts", 3)), contract=SETTINGS.get("contract", "MNQ"),
                       **{k: float(SETTINGS.get(k, DEFAULT_SETTINGS[k])) for k in ("vest_capital", "vest_drawdown", "vest_risk_usd", "vest_max_lev", "vest_fee_pct")})


def fvg_zones(df, min_gap=4.0):
    """Live 5-minute fair value gap zones of the latest session (not yet closed through)."""
    zones = []
    o, h, l, c = df.open.values, df.high.values, df.low.values, df.close.values
    for i in range(2, len(df)):
        if l[i] - h[i - 2] >= min_gap: zones.append(dict(side=1, lo=h[i - 2], hi=l[i], i=i))
        elif l[i - 2] - h[i] >= min_gap: zones.append(dict(side=-1, lo=h[i], hi=l[i - 2], i=i))
    live = []
    for z in zones:
        later = c[z["i"] + 1:]
        if z["side"] == 1 and (later < z["lo"]).any(): continue
        if z["side"] == -1 and (later > z["hi"]).any(): continue
        live.append(z)
    return live


MARKETS = {   # Vest market -> data the app reads for it
    "NAS100": dict(sym="NQ=F", name="NAS100-PERP", via="NQ futures", tested=True),
    "BTC": dict(sym="BTC-USD", name="BTC-PERP", via="BTC-USD", tested=False),
    "GOLD": dict(sym="GC=F", name="GOLD-PERP", via="gold futures", tested=False),
}


def market_of(m):
    m = (m or "").upper()
    if "XAU" in m: return "GOLD"
    for k in MARKETS:
        if k in m: return k
    return "NAS100"


def market_bars(key, delayed=False):
    """(closed 1-minute candles, where they came from, live?): Vest's own candles; the delayed feed when Vest can't be reached."""
    import pandas as pd
    now = pd.Timestamp.now(tz=desk.NY)
    try:
        if delayed: raise LookupError
        df = vestfeed.closed(vestfeed.bars(key, "1m"), "1m", now)
        return df, "Vest live", bool(len(df)) and now - df.index[-1] < pd.Timedelta(minutes=6)
    except Exception:
        df = desk.fetch("1m", "1d", MARKETS[key]["sym"])
        df = df[df.index + pd.Timedelta(minutes=1) <= now].tail(360)
        return df.iloc[:-1] if len(df) > 1 else df, MARKETS[key]["via"] + ", delayed", False


def live_zones(key, delayed=False):
    """Zone Killer logic on any market, from its last hours of closed 1-minute bars: live 5-minute FVG zones, and the
    newest rejection signal with its outcome so far. Gap size is relative to price (4 NQ points ~ 0.015%)."""
    import pandas as pd, numpy as np
    mk = MARKETS[key]; g = (SEED.get("FVG Zone Killer") or {}).get("g") or {}
    df, via, live = market_bars(key, delayed)
    if len(df) < 30: return None
    px = float(df.close.iloc[-1])
    gap = px * (float(g.get("min_gap", 4)) / 26800.0)                 # the NQ gap rule as a share of price
    pad = px * (float(g.get("pad", 0.5)) / 26800.0)
    ef, tries, rr = float(g.get("ef", 0.5)), int(g.get("zt", 2)), float(g.get("rr", 1.5))
    b5 = df.resample("5min", label="left", closed="left").agg(dict(open="first", high="max", low="min", close="last")).dropna()
    zones = []
    for i in range(2, len(b5)):
        born = b5.index[i] + pd.Timedelta(minutes=5)
        if b5.low.iloc[i] - b5.high.iloc[i - 2] >= gap: zones.append(dict(side=1, lo=float(b5.high.iloc[i - 2]), hi=float(b5.low.iloc[i]), born=born, alive=True, touches=0))
        elif b5.low.iloc[i - 2] - b5.high.iloc[i] >= gap: zones.append(dict(side=-1, lo=float(b5.high.iloc[i]), hi=float(b5.low.iloc[i - 2]), born=born, alive=True, touches=0))
    sig, sigs = None, []
    for ts, r in df.iterrows():
        if sig and sig["status"] == "open":                               # manage the latest signal
            s = sig["side"]
            if (s == 1 and r.low <= sig["stop"]) or (s == -1 and r.high >= sig["stop"]): sig.update(status="stopped", end=ts)
            elif (s == 1 and r.high >= sig["target"]) or (s == -1 and r.low <= sig["target"]): sig.update(status="target hit", end=ts)
        for z in zones:
            if not z["alive"] or ts < z["born"]: continue
            if z["side"] == 1:
                if r.close < z["lo"] - pad: z["alive"] = False; continue
                if r.low <= z["hi"]:
                    z["touches"] += 1
                    if r.close >= z["hi"] - ef * (z["hi"] - z["lo"]) and r.close > r.open:
                        if not sig or sig["status"] != "open":
                            stop = z["lo"] - pad; risk = r.close - stop
                            sig = dict(side=1, entry=float(r.close), stop=float(stop), target=float(r.close + rr * risk), at=ts, status="open", zone=(z["lo"], z["hi"])); sigs.append(sig)
                        z["alive"] = False
                    elif z["touches"] >= tries: z["alive"] = False
            else:
                if r.close > z["hi"] + pad: z["alive"] = False; continue
                if r.high >= z["lo"]:
                    z["touches"] += 1
                    if r.close <= z["lo"] + ef * (z["hi"] - z["lo"]) and r.close < r.open:
                        if not sig or sig["status"] != "open":
                            stop = z["hi"] + pad; risk = stop - r.close
                            sig = dict(side=-1, entry=float(r.close), stop=float(stop), target=float(r.close - rr * risk), at=ts, status="open", zone=(z["lo"], z["hi"])); sigs.append(sig)
                        z["alive"] = False
                    elif z["touches"] >= tries: z["alive"] = False
    alive = [z for z in zones if z["alive"]]
    return dict(px=px, zones=alive, sig=sig, sigs=sigs, rr=rr, last=df.index[-1], bars=df.tail(90), via=via, live=live)


def where_to_buy(market="NAS100"):
    """Data for the mascot's 'where to buy' chart: recent 1-minute candles, live zones, and the entry/stop/target."""
    key = market_of(market); mk = MARKETS[key]
    lz = live_zones(key)
    if not lz: return None
    b = lz["bars"]
    bars = [[t.strftime("%H:%M"), round(float(r.open), 2), round(float(r.high), 2), round(float(r.low), 2), round(float(r.close), 2)] for t, r in b.iterrows()]
    lo, hi = float(b.low.min()), float(b.high.max())
    zones = [dict(side=z["side"], lo=z["lo"], hi=z["hi"]) for z in lz["zones"] if z["hi"] >= lo - (hi - lo) * 0.3 and z["lo"] <= hi + (hi - lo) * 0.3]
    plan = None
    s = lz["sig"]
    if s and s["status"] == "open":
        plan = dict(kind="signal", side=s["side"], entry=s["entry"], stop=s["stop"], target=s["target"])
    else:                                                       # nearest zone: where a buy (or sell) would be taken
        g = (SEED.get("FVG Zone Killer") or {}).get("g") or {}
        pad = lz["px"] * float(g.get("pad", 0.5)) / 26800.0
        below = [z for z in lz["zones"] if z["side"] == 1 and z["hi"] <= lz["px"]]
        above = [z for z in lz["zones"] if z["side"] == -1 and z["lo"] >= lz["px"]]
        cand = []
        if below: z = max(below, key=lambda z: z["hi"]); cand.append((lz["px"] - z["hi"], dict(kind="plan", side=1, entry=z["hi"], stop=z["lo"] - pad, target=z["hi"] + lz["rr"] * (z["hi"] - z["lo"] + pad))))
        if above: z = min(above, key=lambda z: z["lo"]); cand.append((z["lo"] - lz["px"], dict(kind="plan", side=-1, entry=z["lo"], stop=z["hi"] + pad, target=z["lo"] - lz["rr"] * (z["hi"] - z["lo"] + pad))))
        if cand:
            cand.sort(key=lambda c: c[0])
            plan = cand[0][1]
            others = [c[1] for c in cand[1:]]
            return dict(market=mk["name"], via=lz["via"], px=lz["px"], bars=bars, zones=zones, plan=plan, others=others)
    return dict(market=mk["name"], via=lz["via"], px=lz["px"], bars=bars, zones=zones, plan=plan, others=[])


from engine.scanlearn import ScanLearner
SCANS = ScanLearner(os.path.join(STATE_DIR, "scan_obs.json"))
EDGE_CACHE = dict(t=0.0, rows=[])


def scan_market(key, call=None):
    """One scan: closed 1-minute bars and zones of the delayed feed (kept on one feed, so its record stays comparable)."""
    import pandas as pd
    lz = live_zones(key, delayed=True)
    if not lz: return None
    df = desk.fetch("1m", "1d", MARKETS[key]["sym"])
    df = df[df.index + pd.Timedelta(minutes=1) <= pd.Timestamp.now(tz=desk.NY)]
    if len(df) > 1: df = df.iloc[:-1]
    if call is None:
        s = lz.get("sig"); call = ("LONG" if s["side"] > 0 else "SHORT") if s and s.get("status") == "open" else "none"
    SCANS.record(key, df.tail(400), lz["zones"], call)
    return df


def edges_cached():
    if time.time() - EDGE_CACHE["t"] > 60:
        EDGE_CACHE["rows"] = SCANS.edges(15); EDGE_CACHE["t"] = time.time()
    return EDGE_CACHE["rows"]


def scan_loop():
    """Learns from every market every minute, even when Vest isn't open in the browser."""
    import pandas as pd
    for key in MARKETS:                                        # first: the last week of history, as if scanned
        try:
            df = desk.fetch("1m", "7d", MARKETS[key]["sym"])
            df = df[df.index + pd.Timedelta(minutes=1) <= pd.Timestamp.now(tz=desk.NY)]
            log("scan backfill %s: %d past bars" % (key, SCANS.backfill(key, df)))
        except Exception as ex: log("scan backfill %s:" % key, ex)
    while True:
        for key in MARKETS:
            try: scan_market(key)
            except Exception as ex: log("scan %s:" % key, ex)
        time.sleep(60)


SIGNAL = dict(book=None, t=0.0, data=None)
MJ_PATH = os.path.join(STATE_DIR, "mascot_journal.json")
MJ = json.load(open(MJ_PATH)) if os.path.exists(MJ_PATH) else []


CALLS = callmod.Calls(os.path.join(STATE_DIR, "mascot_calls.json"))
REAL = realacct.Real(os.path.join(STATE_DIR, "real_account.json"))      # what the user's Tradovate page shows; read only
WAIT = {}                                     # market -> what OTE + iFVG is waiting for


def make_calls(key):
    """Reads Vest's live candles once: follows open calls, then writes down new LONG / SHORT entries of the two strategies."""
    import pandas as pd
    now = pd.Timestamp.now(tz=desk.NY)
    fr = {m: vestfeed.closed(vestfeed.bars(key, "%dm" % m), "%dm" % m, now) for m in (15, 5, 1)}
    px = float(vestfeed.bars(key, "1m").close.iloc[-1])
    slip = float(SETTINGS["vest_slip_pts"]) * px / 28000.0                    # the NAS100 setting, as a share of price
    for r in CALLS.follow(key, fr, float(SETTINGS["vest_fee_pct"]), slip):
        if r["r"] is not None and not any(j["id"] == r["id"] for j in MJ):
            t = pd.Timestamp(r["at"]); hh = t.hour * 60 + t.minute
            MJ.append(dict(id=r["id"], market=key, strat=r["strat"], side="LONG" if r["side"] > 0 else "SHORT", half_hour="%02d:%02d" % (hh // 60, 30 * ((hh % 60) // 30)),
                           date=t.strftime("%Y-%m-%d"), slot=int(t.timestamp()), usd=r["r"], lesson=r["lesson"], result="%s%s: %s" % ("skipped, " if r.get("skip") else "", callmod.NAMES[r["strat"]], r["status"])))
            del MJ[:-2000]; safeio.dump(MJ, MJ_PATH)
    sigs, WAIT[key] = callmod.ote_signals(fr[15])
    CALLS.update(key, "ote", sigs, fr[15].index[-1] + pd.Timedelta(minutes=15), now, fr[15])
    lz = live_zones(key)
    if lz and lz["via"] == "Vest live":
        CALLS.update(key, "zone", [dict(strat="zone", side=s["side"], entry=s["entry"], stop=s["stop"], target=s["target"], at=s["at"] + pd.Timedelta(minutes=1)) for s in lz["sigs"]], lz["last"] + pd.Timedelta(minutes=1), now, fr[15])
    if fr[1].index[-1] > now - pd.Timedelta(minutes=6): BOTS.vest_tick(key, px)     # Vest paper positions keep their stops without the browser


def calls_loop():
    """All day, also when Vest isn't open: NAS100 every 10 seconds, Bitcoin and Gold every minute."""
    n, bad = 0, {}
    while True:
        for key in MARKETS:
            if key != "NAS100" and n % 6: continue
            try: make_calls(key); bad.pop(key, None)
            except Exception as ex:
                if bad.get(key) != str(ex): log("calls %s:" % key, ex); bad[key] = str(ex)
        n += 1; time.sleep(10)


def mascot_signal(market="NAS100"):
    """What the mascot says now: LONG or SHORT from the user's two strategies on Vest's live candles (cached 5 s)."""
    import pandas as pd
    key = market_of(market); c = SIGNAL.setdefault("by", {}).get(key)
    if c and time.time() - c[0] < 5: return c[1]
    mk = MARKETS[key]; fmt = lambda v: "{:,.2f}".format(v); now = pd.Timestamp.now(tz=desk.NY); data = None
    ops, last = CALLS.open(key), CALLS.last(key); score = {s["strat"]: s for s in CALLS.score(key)}
    def track(k): s = score[k]; return "Live score: %d won of %d, %+.2fR a trade (%s)" % (s["won"], s["n"], s["avg"], s["verdict"]) if s["n"] else "Live score: first calls, nothing proven"
    if ops:
        c0 = ops[0]; sd = c0["side"]; name = callmod.NAMES[c0["strat"]]; word = "LONG" if sd > 0 else "SHORT"; col = "#4ade80" if sd > 0 else "#f87171"
        age = max(0, int((now - pd.Timestamp(c0["at"])).total_seconds() // 60)); at = pd.Timestamp(c0["at"]).strftime("%H:%M")
        try: px = float(vestfeed.bars(key, "1m").close.iloc[-1]); live = market_bars(key)[2]
        except Exception: px, live = None, False
        risk = abs(c0["entry"] - c0["stop"]); ran = sd * (px - c0["entry"]) / risk if px else 0.0
        levels = "stop <b>%s</b> &middot; target <b>%s</b>" % (fmt(c0["stop"]), fmt(c0["target"]))
        if not live: data = dict(id=c0["id"] + "-stale", side="WAIT", html="Vest's live prices are paused, so I can't time a trade. My open call: %s from %s." % (word, fmt(c0["entry"])))
        elif c0.get("skip"): data = dict(id=c0["id"] + "-skip", side="SKIP", html="<b style='color:#fbbf24'>SKIP</b> this %s at %s. I learned that %s." % (word, fmt(c0["entry"]), c0["skip"]))
        elif age <= callmod.FRESH[c0["strat"]] and abs(ran) < 0.35:
            v = botmod.trade_plan(sd, c0["entry"], c0["stop"], "Vest $500")
            data = dict(id=c0["id"], side=word, now=True, html="<b style='color:%s;font-size:20px'>%s NOW</b> %s at <b>%s</b><br>%s<br>Your $500 Vest account: %.3f units (%.1fx), risking $%.2f<br><span style='opacity:.75'>%s, %s. %s</span>"
                        % (col, word, mk["name"], fmt(c0["entry"]), levels, v["contracts"], v["leverage"], v["risk_usd"], name, at, track(c0["strat"])))
        else:
            data = dict(id=c0["id"] + "-hold", side="HOLD", html="<b style='color:%s'>%s since %s</b> from %s, now %+.1fR<br>%s<br><b>Too late to enter.</b> Wait for my next call. <span style='opacity:.75'>%s</span>" % (col, word, at, fmt(c0["entry"]), ran, levels, name))
    elif last and now - pd.Timestamp(last["end"]) < pd.Timedelta(minutes=20):
        data = dict(id=last["id"] + "-" + last["status"], side="DONE", html="My last %s from %s: <b>%s</b>, %+.2fR after costs.<br>%s" % ("LONG" if last["side"] > 0 else "SHORT", fmt(last["entry"]), last["status"], last["r"], last.get("lesson", "")))
    SIGNAL["by"][key] = (time.time(), data)
    return data


def paper_marks(key):
    """The user's own paper trades on this market for Vest's chart: when and where they bought and sold, and today's tally."""
    import pandas as pd
    now = time.time(); today = pd.Timestamp.now(tz=desk.NY).strftime("%Y-%m-%d"); out = []; n = won = 0; usd = 0.0
    try: vb = vestfeed.bars(key, "1m").close
    except Exception: vb = None
    def at(ts, price, vest):                                  # NQ accounts fill at NQ prices: put the mark on Vest's candle instead
        if vest: return price
        if vb is None: return None
        i = vb.index.searchsorted(pd.Timestamp(ts, unit="s", tz="UTC"), side="right") - 1
        return float(vb.iloc[i]) if i >= 0 and ts - vb.index[i].timestamp() < 900 else None
    def add(i, ts, buy, price, vest, text, **k):
        y = at(ts, price, vest)
        if y is not None: out.append(dict(id=i, t=int(ts), buy=buy, price=round(y, 2), fill=round(price, 2), text=text, **k))
    for bid, b in list(BOTS.bots.items()):
        if b.kind != "manual": continue
        lab, vest = BOTS.meta[bid]["label"], b.vest()
        for t in b.trades[-60:]:
            if t.get("mkt", "NAS100") != key or t.get("mins") is None: continue
            if t["date"] == today: n += 1; won += t["usd"] > 0; usd += t["usd"]
            if now - t["slot"] > 3 * 86400: continue
            long = t["side"] == "LONG"; i = "%s-%s" % (bid, t["slot"]); res = "%s$%.2f" % ("+" if t["usd"] >= 0 else "-", abs(t["usd"]))
            add(i + "-in", t["slot"] - 60 * t["mins"], long, t["entry"], vest, lab)
            add(i + "-out", t["slot"], not long, t["exit"], vest, lab, result=res)
        p = b.pos
        if p and p.get("market", "NAS100") == key:
            add("%s-open-%s" % (bid, p["ts"]), pd.Timestamp(p["ts"]).timestamp(), p["side"] > 0, p["entry"], vest, lab)
    return dict(marks=out[-60:], today=dict(n=n, won=int(won), usd=round(usd, 2)))


def ote_line(key):
    w = WAIT.get(key)
    if not w or not all(math.isfinite(w[k]) for k in ("high", "low", "trigger")): return None
    up = w["side"] > 0; word = "<b style='color:%s'>%s</b>" % (("#4ade80", "LONG") if up else ("#f87171", "SHORT")); fmt = lambda v: "{:,.2f}".format(v)
    if w["state"] == 1: return "%s setup (OTE + iFVG): not yet. Price must %s to <b>%s</b> first." % (word, "dip" if up else "bounce", fmt(w["trigger"]))
    if w["fired"]: return "OTE + iFVG already gave its one trade in this range. Waiting for a new range."
    return "%s setup (OTE + iFVG) is close: price reached the pullback. I call it when a 15-minute candle closes %s a %s gap. Off if it breaks %s." % (word, "above" if up else "below", "bearish" if up else "bullish", fmt(w["low"] if up else w["high"]))


def score_lines(key):
    return ["%s live score: <b>%d won of %d</b>, %+.2fR a trade over %d day%s: %s" % (s["name"], s["won"], s["n"], s["avg"], s["days"], "" if s["days"] == 1 else "s", s["verdict"]) for s in CALLS.score(key) if s["n"]] + [
            "Learned: I skip %s because they lose (%d calls, %+.2fR each)." % (d["words"], d["n"], d["avg"]) for s in CALLS.score(key) for d in s["skips"][:1]]


def mascot_lines(market="NAS100"):
    """What the orange assistant says on the Vest chart: real numbers from the app, never made up."""
    lines = []
    key = market_of(market); mk = MARKETS[key]
    try:
        lz = live_zones(key)
        if not lz: raise RuntimeError("no recent bars for %s" % mk["name"])
        px = lz["px"]
        head = "<b>%s %s</b> (%s)" % (mk["name"], "{:,.2f}".format(px), lz["via"])
        try:
            d = desk.fetch("1d", "3mo", mk["sym"])
            tr = int(np.sign(d.close.iloc[-1] - d.close.iloc[-20:].mean())) if len(d) >= 20 else 0
            head += " &middot; trend <b>%s</b>" % {1: "up", -1: "down", 0: "flat"}[tr]
        except Exception: pass
        if not lz["live"]: head += "<br>Prices are not live right now, so no calls."
        elif not CALLS.open(key): head += "<br><b>No trade yet.</b> I'll say LONG or SHORT when it's time."
        lines.append(head)
        ot = ote_line(key)
        if ot: lines.append(ot)
        zk = (SEED.get("FVG Zone Killer") or {}).get("g") or {}
        zs = lz["zones"]
        below = [z for z in zs if z["side"] == 1 and z["hi"] <= px]
        above = [z for z in zs if z["side"] == -1 and z["lo"] >= px]
        near_pts = px * 15.0 / 26800.0
        near = [z for z in zs if (z["side"] == 1 and 0 <= px - z["hi"] <= near_pts) or (z["side"] == -1 and 0 <= z["lo"] - px <= near_pts)]
        for z in near[:1]:
            if z["side"] == 1:
                lines.insert(1, "<b style='color:#fbbf24'>Get ready:</b> price is near a bullish zone <b>%s&ndash;%s</b>. LONG only if a 1-minute candle dips in and closes back above <b>%s</b>; skip it if a candle closes below %s."
                             % ("{:,.2f}".format(z["lo"]), "{:,.2f}".format(z["hi"]), "{:,.2f}".format(z["hi"]), "{:,.2f}".format(z["lo"])))
            else:
                lines.insert(1, "<b style='color:#fbbf24'>Get ready:</b> price is near a bearish zone <b>%s&ndash;%s</b>. SHORT only if a 1-minute candle pokes in and closes back below <b>%s</b>; skip it if a candle closes above %s."
                             % ("{:,.2f}".format(z["lo"]), "{:,.2f}".format(z["hi"]), "{:,.2f}".format(z["lo"]), "{:,.2f}".format(z["hi"])))
        if below:
            z = max(below, key=lambda z: z["hi"])
            pl = botmod.trade_plan(1, z["hi"], z["lo"] - px * float(zk.get("pad", 0.5)) / 26800.0, "MFFU 25K" if key == "NAS100" else "Vest $500")
            lines.append("Bullish FVG zone below: <b>%s&ndash;%s</b> (%.0f pts away)" % ("{:,.2f}".format(z["lo"]), "{:,.2f}".format(z["hi"]), px - z["hi"]))
            if pl: lines.append(plan_text("If it rejects that zone", pl))
        if above:
            z = min(above, key=lambda z: z["lo"])
            pl = botmod.trade_plan(-1, z["lo"], z["hi"] + px * float(zk.get("pad", 0.5)) / 26800.0, "MFFU 25K" if key == "NAS100" else "Vest $500")
            lines.append("Bearish FVG zone above: <b>%s&ndash;%s</b> (%.0f pts away)" % ("{:,.2f}".format(z["lo"]), "{:,.2f}".format(z["hi"]), z["lo"] - px))
            if pl: lines.append(plan_text("If it rejects that zone", pl))
        if not below and not above:
            lines.append("No live %s FVG zones near price right now." % mk["name"])
    except Exception as ex:
        lines.append("I can't reach the prices right now (%s)." % str(ex)[:80])
    for b in BOTS.bots.values():
        if b.pos and (b.pos.get("market", "NAS100") if b.pos.get("acct") == "vest" else "NAS100") != key: continue
        v = b.view(BOTS.price_for(b))
        if v["pos"]:
            p = v["pos"]
            lines.append("<b>%s</b> is %s from %s (%s)" % (BOTS.meta[b.id]["label"], "LONG" if p["side"] > 0 else "SHORT", "{:,.2f}".format(p["entry"]), ("+$%.0f" if p["unreal_usd"] >= 0 else "-$%.0f") % abs(p["unreal_usd"])))
            lines.append("Its size: <b>%s %s</b>" % (("%.3f" % p["qty"]) if p.get("acct") == "vest" else p["qty"], "units on Vest" if p.get("acct") == "vest" else botmod.PLAN.get("contract", "MNQ")))
    try:
        sm = SCANS.summary(); E = edges_cached()
        now = [o for o in SCANS.obs[-60:] if o["m"] == key]
        if now:
            f = now[-1]["f"]
            for e in [e for e in E if e["market"] == key and e["verdict"] in ("EDGE", "watching") and f.get(e["feature"]) == e["value"]][:2]:
                lines.append("%s: when %s = <b>%s</b>, %s moved <b>%s%.2f ATR</b> in 15 min on average (%d scans, %d%% up, t %.1f vs bar %.1f)%s"
                             % ("<b style='color:#4ade80'>EDGE I found</b>" if e["verdict"] == "EDGE" else "<b style='color:#fbbf24'>Watching</b>",
                                e["feature"].replace("_", " "), e["value"], mk["name"], "+" if e["avg_atr"] >= 0 else "", e["avg_atr"], e["n"], round(100 * e["up"]), e["t"], e["bar"],
                                "" if e["verdict"] == "EDGE" else " &middot; not proven yet"))
        ne = sum(1 for e in E if e["verdict"] == "EDGE")
        lines.append("Learning from every scan: %d scans, %d scored. %s" % (sm["scans"], sm["resolved"],
                     ("%d edge%s beat chance so far." % (ne, "" if ne == 1 else "s")) if ne else "No edge has beaten chance yet."))
    except Exception:
        pass
    lines += score_lines(key)
    lines.append("I only show calls. Neither strategy is proven: practise on paper")
    return lines


def plan_text(prefix, p):
    if p.get("vest"):
        return ("%s: %s at %s, stop %s = %.1f pts &rarr; <b>%.3f units</b> on Vest, risk $%.2f, position $%s = <b>%.1fx leverage</b> on $%s"
                % (prefix, p["side"], "{:,.2f}".format(p["entry"]), "{:,.2f}".format(p["stop"]), p["risk_pts"], p["contracts"], p["risk_usd"],
                   "{:,.0f}".format(p["notional"]), p["leverage"], "{:,.0f}".format(p["acct_size"])))
    if p["too_wide"]:
        return "%s: stop %s is %.1f pts ($%.0f per %s), too wide for your $%.0f max risk, so no trade." % (prefix, "{:,.2f}".format(p["stop"]), p["risk_pts"], p["risk_per_contract"], p["contract"], PLAN_MAX())
    return ("%s: %s at %s, stop %s = %.1f pts ($%.0f per %s) &rarr; <b>%d %s</b>%s, risk $%.0f, notional $%s = <b>%.1fx leverage</b> on $%s"
            % (prefix, p["side"], "{:,.2f}".format(p["entry"]), "{:,.2f}".format(p["stop"]), p["risk_pts"], p["risk_per_contract"], p["contract"],
               p["contracts"], p["contract"], " (capped)" if p["capped"] else "", p["risk_usd"], "{:,.0f}".format(p["notional"]), p["leverage"], "{:,.0f}".format(p["acct_size"])))


def PLAN_MAX():
    return float(SETTINGS.get("max_risk_usd", 250))


BACKUP_DIR = os.path.join(HERE, "backups")


def backups():
    if not os.path.isdir(BACKUP_DIR): return []
    return sorted([f for f in os.listdir(BACKUP_DIR) if f.endswith(".zip")], reverse=True)


def make_backup():
    import zipfile
    os.makedirs(BACKUP_DIR, exist_ok=True)
    base = time.strftime("backup_%Y-%m-%d_%H%M%S")
    name, i = base + ".zip", 1
    while os.path.exists(os.path.join(BACKUP_DIR, name)):    # never overwrite an existing backup
        i += 1; name = "%s_%d.zip" % (base, i)
    with zipfile.ZipFile(os.path.join(BACKUP_DIR, name), "w", zipfile.ZIP_DEFLATED) as z:
        for f in os.listdir(STATE_DIR):
            p = os.path.join(STATE_DIR, f)
            if os.path.isfile(p): z.write(p, f)
    log("backup saved:", name)
    return name


def restore_backup(name):
    import zipfile
    name = os.path.basename(str(name or ""))
    p = os.path.join(BACKUP_DIR, name)
    if not (name.endswith(".zip") and os.path.isfile(p)): return False
    try:
        with zipfile.ZipFile(p) as z:
            members = [m for m in z.namelist() if "/" not in m and "\\" not in m and not m.startswith(".")]
            data = {m: z.read(m) for m in members}
    except zipfile.BadZipFile:
        return False
    make_backup()                                            # safety copy of the current state first
    DESK.stop()
    for f in os.listdir(STATE_DIR):                          # the backup replaces the state exactly
        fp = os.path.join(STATE_DIR, f)
        if os.path.isfile(fp) and not f.startswith("ledger_"): os.remove(fp)
    for m, b in data.items():
        open(os.path.join(STATE_DIR, m), "wb").write(b)
    SETTINGS.clear(); SETTINGS.update(DEFAULT_SETTINGS)
    if os.path.exists(SET_PATH): SETTINGS.update(json.load(open(SET_PATH)))
    new, _ = strategies()
    STRATS.clear(); STRATS.update(new)
    for n in BOOK_SPEC:
        BOOKS[n] = desk.Book(n, STRATS[n]["g"], STATE_DIR)
    DESK.books = BOOKS
    IMP["result"] = None
    apply_costs()
    log("restored", name, "(the current state was backed up first)")
    return True


def connections():
    errs = [b.s.get("error") for b in BOOKS.values() if b.s.get("error")]
    with desk._CL:
        last = max([t for t, _ in desk._CACHE.values()], default=0)
    feed = ("error" if errs else "ok" if DESK.running and last and time.time() - last < 300 else "idle")
    lt = UPD.get("latest")
    gh = "error" if UPD.get("error") else "ok" if lt else "idle"
    return dict(engine="ok", feed=feed, feed_detail=(errs[0] if errs else ("last quote %ds ago" % (time.time() - last) if last else "not polling (paper trading paused)")),
                github=gh, github_detail={"error": UPD.get("error") or "", "ok": "working: newest build is #%s, you have #%s" % ((lt or {}).get("run"), updater.current(HERE).get("run")), "idle": "checking..."}[gh])


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    with LOCK:
        LOG.append(line); del LOG[:-300]
    if "Traceback" in line:                                # errors also go to the file the bug reporter sends
        try:
            with open(os.path.join(HERE, "trade-desk-error.log"), "a") as f: f.write(time.strftime("%Y-%m-%d ") + line + "\n")
        except Exception: pass


def clean(o):
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.integer): return int(o)
    if isinstance(o, np.ndarray): return clean(o.tolist())
    return o


def strategies():
    """Current strategy per book: the adopted one if the user adopted an improvement, else the shipped seed."""
    seed = json.load(open(os.path.join(RES, "seed_strategies.json")))
    path = os.path.join(STATE_DIR, "adopted.json")
    adopted = json.load(open(path)) if os.path.exists(path) else {}
    return {n: adopted.get(n, seed[n]) for n in BOOK_SPEC}, seed  # seed also holds 'FVG Zone Killer' for the bot


STRATS, SEED = strategies()
BOOKS = {n: desk.Book(n, STRATS[n]["g"], STATE_DIR) for n in BOOK_SPEC}
DESK = desk.Desk(BOOKS)


def _book_sources():
    src = {n: botmod.Source(lambda b=b: b.trades, entry_market=n.startswith("Supertrend")) for n, b in BOOKS.items()}
    for bid, b in list(BOTS.bots.items()):
        if b.kind != "copy": src[BOTS.meta[bid]["label"]] = botmod.Source(lambda b=b: b.trades, lambda b=b: b.fee, lambda b=b: b.slip, b.kind != "zonekiller", b.vest())
    return src


BOTS = botmod.Bots(STATE_DIR, _book_sources, zk_genome=(SEED.get("FVG Zone Killer") or {}).get("g"))


def history():
    if "d5" not in HIST:
        p = next((x for x in (os.path.join(HERE, "data", "NQ_1m.parquet"), os.path.join(RES, "data", "NQ_1m.parquet")) if os.path.exists(x)), None)
        if not p: raise RuntimeError("historical data missing (data/NQ_1m.parquet)")
        log("loading 9 years of NQ history (1m and 5m)...")
        HIST["d5"], HIST["d1"] = D.load_sessions(p, None, log, both=True)
    return HIST["d5"], HIST["d1"]


def improve(name, gens):
    """Restricted search for this book's strategy family on history; reports the best candidate and whether it passed
    validation. It is only used if the user adopts it."""
    try:
        IMP.update(running=True, book=name, gen=0, gens=gens, result=None)
        d5, d1 = history()
        su, tf = BOOK_SPEC[name]
        led = os.path.join(STATE_DIR, "ledger_%s.jsonl" % name.replace(" ", "_").lower())
        e = search.Engine(d5, ledger_path=led, seed=int(time.time()) % 1000, data1=d1, setups=[su], log=log)
        e.grid["tf"] = [tf]
        e.log = lambda *m: log(*[str(z).replace("gen  1/1", "gen %2d/%d" % (IMP["gen"] + 1, gens)) for z in m])
        for g in range(gens):
            e.search(generations=1, pop=80); IMP["gen"] = g + 1
        r = e.gauntlet(k=8)
        cur = e.metrics(BOOKS[name].g)[0]
        rows = sorted([x for x in e.led.rows if x["n_tr"] >= search.MIN_TRAIN_TRADES], key=lambda x: -x["t_tr"])
        best = rows[0] if rows else None
        IMP["result"] = clean(dict(book=name, trials=r["trials"], chance_bar=r["chance_bar"], verdict=r["verdict"],
                                   current=dict(desc=search.describe(BOOKS[name].g), t_tr=cur["t_tr"], t_va=cur["t_va"], m_va=cur["m_va"]),
                                   best=dict(g=best["g"], desc=search.describe(best["g"]), t_tr=best["t_tr"], t_va=best["t_va"], m_va=best["m_va"]) if best else None,
                                   survivors=[s["desc"] for s in r["survivors"]]))
        if best:
            log("improve %s: %s, best train t %+.2f / validate t %+.2f (current %+.2f / %+.2f)" % (
                name, r["verdict"], best["t_tr"], best["t_va"], cur["t_tr"], cur["t_va"]))
        else:
            log("improve %s: no candidate reached enough trades; keeping the current strategy" % name)
    except Exception:
        log(traceback.format_exc())
    finally:
        IMP["running"] = False


def auto_improve_loop():
    """After each close: improve every book, and switch only when the new strategy is clearly better on data the
    search never saw (validation t >= 2 and at least 0.5 above the current one)."""
    import pandas as pd
    while True:
        time.sleep(60)
        try:
            now = pd.Timestamp.now(tz=desk.NY)
            if not SETTINGS["auto_improve"] or now.weekday() >= 5 or now.strftime("%H%M") < "1615": continue
            day = now.strftime("%Y-%m-%d")
            if SETTINGS["last_auto"] == day or IMP["running"]: continue
            SETTINGS["last_auto"] = day; save_settings()
            log("auto-improve: starting the after-close run")
            for n in BOOK_SPEC:
                while IMP["running"]: time.sleep(5)
                improve(n, 15)
                r = IMP.get("result")
                if r and r["best"] and r["best"]["t_va"] >= 2.0 and r["best"]["t_va"] >= (r["current"]["t_va"] or -9) + 0.5:
                    adopt(n)
                else:
                    log("auto-improve: kept the current %s strategy (nothing clearly better on unseen data)" % n)
        except Exception:
            log(traceback.format_exc())


def adopt(name):
    res = IMP.get("result")
    if not res or res["book"] != name or not res["best"]: return False
    path = os.path.join(STATE_DIR, "adopted.json")
    adopted = json.load(open(path)) if os.path.exists(path) else {}
    adopted[name] = dict(g=res["best"]["g"], t_tr=res["best"]["t_tr"], t_va=res["best"]["t_va"])
    safeio.dump(adopted, path)
    old = BOOKS[name]
    if os.path.exists(old.path):                                     # a new strategy starts a fresh paper record
        os.replace(old.path, old.path.replace(".json", "_retired_%d.json" % int(time.time())))
    BOOKS[name] = desk.Book(name, res["best"]["g"], STATE_DIR)
    DESK.books = BOOKS
    if DESK.running and BOOKS[name].t0 is None:
        import pandas as pd
        BOOKS[name].t0 = pd.Timestamp.now(tz=desk.NY).isoformat(); BOOKS[name].save()
    STRATS[name] = adopted[name]
    IMP["result"] = None
    log("adopted a new %s strategy; its paper record starts fresh" % name)
    return True


JOURNAL_CSV = os.path.join(HERE, "trade_journal.csv")
JOURNAL_DIR = os.path.join(HERE, "journal")              # one file per day: everything the mascot reads
MREADS = dict(last={}, rows=[], lock=threading.Lock())
READ_COLS = ["time", "market", "feed", "feed_price", "vest_price", "last_bar", "zones", "call", "plan", "leverage", "paper", "said"]


def _strip(h):
    import re, html as _h
    return _h.unescape(re.sub(r"<[^>]+>", "", str(h or ""))).replace("\n", " ").strip()


def _append_csv(name, cols, row):
    import csv
    os.makedirs(JOURNAL_DIR, exist_ok=True)
    p = os.path.join(JOURNAL_DIR, name)
    new = not os.path.exists(p)
    with open(p, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        if new: w.writeheader()
        w.writerow(row)


def journal_tick(market, price):
    """Every live Vest price the paper chart sends the mascot."""
    try:
        import pandas as pd
        t = pd.Timestamp.now(tz=desk.NY)
        _append_csv("vest_ticks_%s.csv" % t.strftime("%Y-%m-%d"), ["time", "market", "price"], dict(time=t.strftime("%H:%M:%S"), market=market, price=price))
    except Exception as ex:
        log("tick journal:", ex)


def journal_read(mkt, sig, wtb, lines, paper):
    """One row per mascot reading: the price it saw, the candle, the zones, its call, the plan and leverage, the paper
    account and everything it said. Written when anything changes, and at least once a minute per market."""
    try:
        import pandas as pd
        key = market_of(mkt); t = pd.Timestamp.now(tz=desk.NY); fmt = lambda v: "%.2f" % v if isinstance(v, (int, float)) else ""
        vp = BOTS.vest_px.get(key)
        row = dict(time=t.strftime("%Y-%m-%d %H:%M:%S"), market=MARKETS[key]["name"], feed=MARKETS[key]["via"],
                   feed_price=fmt((wtb or {}).get("px")), vest_price=fmt(vp[0]) if vp and time.time() - vp[1] < 120 else "",
                   last_bar=(lambda b: "%s O%s H%s L%s C%s" % tuple(b) if b else "")(((wtb or {}).get("bars") or [None])[-1]),
                   zones="; ".join("%s %s-%s" % ("BUY" if z["side"] > 0 else "SELL", fmt(z["lo"]), fmt(z["hi"])) for z in (wtb or {}).get("zones", [])),
                   call=("%s: %s" % (sig.get("side"), _strip(sig.get("html")))) if sig else "",
                   plan=(lambda p: "%s %s entry %s stop %s target %s" % (p["kind"], "BUY" if p["side"] > 0 else "SELL", fmt(p["entry"]), fmt(p["stop"]), fmt(p["target"])) if p else "")((wtb or {}).get("plan")),
                   leverage="", paper="", said=" | ".join(_strip(l) for l in (lines or [])))
        p = (wtb or {}).get("plan")
        if p:
            v = botmod.trade_plan(p["side"], p["entry"], p["stop"], "Vest $500")
            if v: row["leverage"] = "%.3f units = %.1fx on $%g (risk $%.2f)" % (v["contracts"], v["leverage"], v["acct_size"], v["risk_usd"])
        if paper:
            ps = paper.get("pos")
            row["paper"] = "capital $%s, %s left%s" % (paper.get("capital"), paper.get("left"), (" | %s %s @ %s" % ("LONG" if ps["side"] > 0 else "SHORT", ps.get("qty"), ps.get("entry"))) if ps else "")
        sigkey = tuple(row[k] for k in ("zones", "call", "plan", "paper"))
        with MREADS["lock"]:
            last = MREADS["last"].get(key)
            if last and last[0] == sigkey and time.time() - last[1] < 60: return
            MREADS["last"][key] = (sigkey, time.time())
            MREADS["rows"].append(row); del MREADS["rows"][:-500]
            _append_csv("mascot_reads_%s.csv" % t.strftime("%Y-%m-%d"), READ_COLS, row)
    except Exception as ex:
        log("mascot journal:", ex)


def mascot_reads_today():
    if MREADS["rows"]: return list(reversed(MREADS["rows"]))
    import csv, glob
    fs = sorted(glob.glob(os.path.join(JOURNAL_DIR, "mascot_reads_*.csv")))
    if not fs: return []
    try: return list(reversed(list(csv.DictReader(open(fs[-1], encoding="utf-8")))[-500:]))
    except Exception: return []
JSTATE = dict(sig=None, t=0.0)


def _with_lessons(trades):
    st = desk.bucket_stats(trades)
    for t in trades:
        if not t.get("lesson"): t = dict(t, lesson=desk.review(t, st))
        yield t


def journal_rows():
    """Every paper trade the app has: bots, strategy books (incl. trades a learned rule skipped, as shadows) and the
    mascot's BUY/SELL calls. Newest first."""
    rows = []
    for bid, b in BOTS.bots.items():
        acct = b.params.get("acct", "MFFU 25K")
        for t in _with_lessons(b.trades):
            rows.append(dict(date=t["date"], time=t.get("time", ""), source=BOTS.meta[bid]["label"], kind="copy" if b.kind == "copy" else "bot", account=acct,
                             market=(b.pos or {}).get("market", "NAS100") if False else ("NAS100" if b.kind != "manual" or not b.vest() else t.get("market", "NAS100")),
                             side=t.get("side", ""), qty=t.get("qty", ""), entry=t.get("entry"), exit=t.get("exit"), pts=t.get("pts"), usd=t["usd"],
                             result=t.get("why", ""), counted="no: " + t["blocked"] if t.get("blocked") else "yes",
                             half_hour=t.get("half_hour", ""), with_trend=t.get("with_trend", ""), day_type=t.get("day_type", ""), slot=t.get("slot", 0),
                             lesson=t.get("lesson", ""), mfe=t.get("mfe", ""), mae=t.get("mae", ""), mins=t.get("mins", "")))
    for n, bk in BOOKS.items():
        for t in _with_lessons(bk.trades):
            rows.append(dict(date=t["date"], time=t.get("time", ""), source=n, kind="strategy book", account="MFFU 25K", market="NAS100",
                             side=t.get("side", ""), qty=1, entry=t.get("entry"), exit=t.get("exit"), pts=t.get("pts"), usd=t["usd"],
                             result=t.get("why", ""), counted="no: " + t["blocked"] if t.get("blocked") else "yes",
                             half_hour=t.get("half_hour", ""), with_trend=t.get("with_trend", ""), day_type=t.get("day_type", ""), slot=t.get("slot", 0),
                             lesson=t.get("lesson", ""), mfe=t.get("mfe", ""), mae=t.get("mae", ""), mins=t.get("mins", "")))
    for j in MJ:
        rows.append(dict(date=j.get("date", ""), time="", source="Mascot call", kind="signal", account="-", market=j.get("market", ""),
                         side=j.get("side", ""), qty="", entry=None, exit=None, pts=None, usd=j.get("usd"), result=j.get("result", "") + " (in R)",
                         counted="call", half_hour=j.get("half_hour", ""), with_trend="", day_type="", slot=j.get("slot", 0),
                         lesson=j.get("lesson") or ("RIGHT: the call reached its target. Kept." if j.get("usd", 0) > 0 else "WRONG: price hit the stop before the target%s." % (
                             "; %s calls in the %s half hour keep losing" % (j.get("market", ""), j.get("half_hour", "")) if sum(1 for k in MJ if k.get("market") == j.get("market") and k.get("half_hour") == j.get("half_hour") and k.get("usd", 0) <= 0) >= 3 else ""))))
    rows.sort(key=lambda r: (r["date"], r.get("time") or "", r.get("slot") or 0), reverse=True)
    return rows


def write_journal(force=False):
    """Keep trade_journal.csv (next to the app) in step with the in-app journal."""
    if not force and time.time() - JSTATE["t"] < 20: return
    JSTATE["t"] = time.time()
    rows = journal_rows()
    sig = (len(rows), rows[0]["date"] + str(rows[0].get("slot")) if rows else "")
    if sig == JSTATE["sig"] and not force: return
    import csv
    cols = ["date", "time", "source", "kind", "account", "market", "side", "qty", "entry", "exit", "pts", "usd", "result", "counted", "lesson", "mfe", "mae", "mins", "half_hour", "with_trend", "day_type"]
    try:
        with open(JOURNAL_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
        JSTATE["sig"] = sig
    except Exception as ex:
        log("journal file not written:", ex)


def day_meter():
    """Every paper trade taken today, across all bots and strategy books."""
    import pandas as pd
    today = pd.Timestamp.now(tz=desk.NY).strftime("%Y-%m-%d")
    rows = []
    for bid, b in BOTS.bots.items():
        tt = [t for t in b.counted() if t["date"] == today]
        rows.append(dict(name=BOTS.meta[bid]["label"], kind="copy" if b.kind == "copy" else "bot", trades=len(tt), wins=sum(1 for t in tt if t["usd"] > 0),
                         losses=sum(1 for t in tt if t["usd"] < 0), pl=round(sum(t["usd"] for t in tt), 2),
                         skipped=b.day_stats(today).get("skipped", 0), open=bool(b.pos)))
    for n, bk in BOOKS.items():
        tt = [t for t in bk.trades if t["date"] == today and not t.get("blocked")]
        rows.append(dict(name=n, kind="book", trades=len(tt), wins=sum(1 for t in tt if t["usd"] > 0), losses=sum(1 for t in tt if t["usd"] < 0),
                         pl=round(sum(t["usd"] for t in tt), 2), skipped=sum(1 for t in bk.trades if t["date"] == today and t.get("blocked")), open=bool(bk.s.get("open_pos"))))
    calls = [j for j in MJ if j.get("date") == today]
    own = [r for r in rows if r["kind"] != "copy"]          # copies repeat trades already counted
    return dict(date=today, trades=sum(r["trades"] for r in own), wins=sum(r["wins"] for r in own), losses=sum(r["losses"] for r in own),
                pl=round(sum(r["pl"] for r in own), 2), skipped=sum(r["skipped"] for r in own), open=sum(1 for r in own if r["open"]),
                rows=sorted(rows, key=lambda r: -r["trades"]), calls=len(calls), calls_won=sum(1 for j in calls if j["usd"] > 0))


def journal_view(q=""):
    rows = journal_rows()
    sources = sorted({r["source"] for r in rows})
    return dict(rows=rows[:800], total=len(rows), sources=sources, file=JOURNAL_CSV, reads=mascot_reads_today()[:300], folder=JOURNAL_DIR)


def state():
    books = []
    for n, b in BOOKS.items():
        s = dict(b.s); s["seed"] = {k: STRATS[n].get(k) for k in ("t_tr", "t_va")}
        s["trades"] = b.trades[-200:]
        s["n_trades"] = len(b.trades)
        if not DESK.running and s.get("status") and not s["status"].startswith("paused"):
            s["status"] = "paused · " + s["status"]
        books.append(s)
    any_ready = [b["name"] for b in books if b["gate"]["ready"]]
    upd = dict(UPD, current=updater.current(HERE), bug=BUG, doctor=DOCTOR)
    try: write_journal()
    except Exception as ex: log("journal:", ex)          # one odd record must not blank the dashboard
    return clean(dict(meter=day_meter(), strategies=scorecard.rows(), real=REAL.view(), calls=dict(score=CALLS.score("NAS100"), rows=[r for r in CALLS.rows[-400:] if r["market"] == "NAS100"][-12:][::-1]), bots=BOTS.view(), books=books, running=DESK.running, improve=IMP, settings=SETTINGS, update=upd, conn=connections(), backups=backups()[:20], log=LOG[-150:], sites=list(SITES),
                      live=dict(LIVE, ready_books=any_ready, gate_rules=desk.GATE), rules=prop.RULES, last_poll=time.time()))


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, body, ct="application/json", code=200):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/api/edges"):
            return self.send(json.dumps(clean(dict(summary=SCANS.summary(), edges=edges_cached()[:150]))))
        if self.path.startswith("/api/journal"):
            return self.send(json.dumps(clean(journal_view())))
        if self.path.startswith("/api/mascot"):
            on = bool(SETTINGS.get("mascot", True))
            sig = None
            mkt = self.path.split("m=")[1].split("&")[0] if "m=" in self.path else "NAS100"
            if on:
                try: sig = mascot_signal(mkt)
                except Exception: sig = None
            wtb = None
            if on:
                try: wtb = where_to_buy(mkt)
                except Exception: wtb = None
            vb = BOTS.bots.get("vest500")
            paper = None
            if vb:
                v = vb.view(BOTS.price_for(vb))
                paper = dict(pos=v["pos"], capital=v["acct"].get("capital"), left=v["acct"].get("drawdown_left"), day=v["day"], status=v["acct"]["status"],
                             risk=float(SETTINGS.get("vest_risk_usd", 3)), stop_pts=float(vb.params.get("stop", 10)), target_pts=float(vb.params.get("target", 20)))
            marks = None
            try: marks = paper_marks(market_of(mkt))
            except Exception as ex: log("paper marks:", ex)
            lines = mascot_lines(mkt) if on else []
            if on:
                journal_read(mkt, sig, wtb, lines, paper)
                try: scan_market(market_of(mkt), (sig or {}).get("side") if sig and sig.get("side") in ("LONG", "SHORT") else None)
                except Exception: pass
            return self.send(json.dumps(clean(dict(enabled=on, lines=lines, signal=sig, chart=wtb, paper=paper, marks=marks, market=market_of(mkt), read_tv=bool(SETTINGS.get("read_tradovate", True))))))
        if self.path.startswith("/api/ping"):                  # how long since a dashboard last asked (does not count as asking)
            return self.send(json.dumps(dict(since=time.time() - STAMP.get("t", 0))))
        if self.path.startswith("/api/state"):
            STAMP["t"] = time.time()
            return self.send(json.dumps(state()))
        path = self.path.split("?")[0]
        if path == "/":
            return self.send(open(os.path.join(RES, "ui", "index.html"), "rb").read(), "text/html")
        if path == "/icon.png":
            return self.send(open(os.path.join(RES, "assets", "icon.png"), "rb").read(), "image/png")
        self.send("{}", code=404)

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0)); q = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(q, dict): raise ValueError("body must be a JSON object")
            return self._post(q)
        except Exception as ex:
            return self.send(json.dumps(dict(ok=False, error=str(ex))), code=400)

    def _post(self, q):
        p, ok = self.path, True
        if p == "/api/desk/start": DESK.start(); log("paper trading started")
        elif p == "/api/desk/stop": DESK.stop(); log("paper trading paused")
        elif p == "/api/desk/replay": threading.Thread(target=DESK.replay, daemon=True).start()
        elif p == "/api/book/reset":
            if q.get("name") not in BOOKS: ok = False
            else: BOOKS[q["name"]].reset(); log("reset", q["name"])
        elif p == "/api/book/autolearn":
            if q.get("name") not in BOOKS: ok = False
            else:
                b = BOOKS[q["name"]]; b.auto_learn = q.get("on") is True or str(q.get("on")).lower() in ("true", "1", "on"); b.save(); b.refresh()
        elif p == "/api/improve":
            if IMP["running"]: ok = False
            elif q.get("name") not in BOOK_SPEC: ok = False
            else: threading.Thread(target=improve, args=(q["name"], max(1, min(100, int(q.get("gens", 15))))), daemon=True).start()
        elif p == "/api/adopt": ok = adopt(q["name"])
        elif p == "/api/live/kill": LIVE["killed"] = True; LIVE["armed_book"] = None; log("LIVE KILL SWITCH pressed")
        elif p == "/api/live/unkill": LIVE["killed"] = False
        elif p == "/api/settings":
            for k in ("auto_improve", "auto_report", "auto_start", "auto_update"):
                if k in q: SETTINGS[k] = q[k] is True or str(q[k]).lower() in ("true", "1", "on", "yes")
            if "read_tradovate" in q: SETTINGS["read_tradovate"] = q["read_tradovate"] is True or str(q["read_tradovate"]).lower() in ("true", "1", "on", "yes")
            if "mascot" in q: SETTINGS["mascot"] = q["mascot"] is True or str(q["mascot"]).lower() in ("true", "1", "on", "yes")
            if q.get("contract") in ("MNQ", "NQ"): SETTINGS["contract"] = q["contract"]
            if "max_contracts" in q:
                try: SETTINGS["max_contracts"] = max(1, min(50, int(float(q["max_contracts"]))))
                except Exception: pass
            for k, lo, hi in (("fee_usd", 0, 20), ("slip_ticks", 0, 20), ("topstep_fee_usd", 0, 20), ("topstep_slip_ticks", 0, 20), ("vest_slip_pts", 0, 50), ("zoom", 0.6, 2.0), ("browser_zoom", 0.0, 2.0), ("acct_size", 100, 10000000), ("max_risk_usd", 1, 100000),
                             ("vest_capital", 10, 1000000), ("vest_drawdown", 1, 1000000), ("vest_risk_usd", 0.1, 100000), ("vest_max_lev", 1, 100), ("vest_fee_pct", 0, 1)):
                if k in q:
                    try: SETTINGS[k] = min(hi, max(lo, float(q[k])))
                    except Exception: pass
            if q.get("theme") in ("Dark", "Midnight", "Carbon", "Light"): SETTINGS["theme"] = q["theme"]
            if isinstance(q.get("home_site"), str) and q["home_site"] in SITES: SETTINGS["home_site"] = q["home_site"]
            save_settings(); apply_costs()
        elif p.startswith("/api/bots/"):
            act, bid = p.split("/")[-1], q.get("id")
            b = BOTS.bots.get(bid)
            if act == "copy_all":
                ok = str(q.get("source")) in _book_sources() and BOTS.follow(str(q["source"]))
            elif act == "add": ok = bool(BOTS.add(q.get("kind"), q.get("label"), q.get("acct")))
            elif b is None: ok = False
            elif act == "remove": ok = BOTS.remove(bid)
            elif act == "rename": ok = BOTS.rename(bid, q.get("label"))
            elif act == "start": b.start(); log("bot started:", BOTS.meta[bid]["label"])
            elif act == "stop": b.stop(BOTS.price_for(b) if b.pos and b.pos.get("acct") == "vest" else (BOTS.price or BOTS.quote())); log("bot stopped:", BOTS.meta[bid]["label"])
            elif act == "reset": b.reset()
            elif act == "params": b.set_params(q.get("params") or {})
            elif act == "manual":
                px = None
                if q.get("price") is not None:                   # a live Vest price from the paper chart
                    try: px = float(q["price"])
                    except Exception: px = None
                    if px is not None and not (math.isfinite(px) and px > 0): px = None; ok = False
                mk = market_of(q.get("market")) if q.get("market") else (b.pos or {}).get("market")
                if not px and ok and b.vest():
                    v = BOTS.vest_px.get(mk or "NAS100")          # the last live Vest tick for that market
                    px = v[0] if v and time.time() - v[1] < 120 else (BOTS.quote() if (mk or "NAS100") == "NAS100" else None)
                px = px if px or not ok else BOTS.quote()
                if px is None: ok = False
                else: b.manual(str(q.get("action")), px, market_of(q.get("market")) if q.get("market") else None)
            elif act == "selftest": b.self_test(BOTS.price or BOTS.quote())
            elif act == "live": ok = False                 # Live is locked: no broker connection exists
            else: ok = False
        elif p == "/api/journal/open":
            write_journal(force=True)
            try:
                os.makedirs(JOURNAL_DIR, exist_ok=True)
                if hasattr(os, "startfile"): os.startfile(JOURNAL_DIR if q.get("what") == "folder" else JOURNAL_CSV)
                else: ok = False
            except Exception: ok = False
        elif p == "/api/tradovate":                            # numbers read off the user's own Tradovate page
            if SETTINGS.get("read_tradovate", True): REAL.update(q)
            else: ok = False
        elif p == "/api/vest/price":
            try:
                vp = float(q["price"])
                if not (math.isfinite(vp) and vp > 0): raise ValueError
                BOTS.vest_tick(market_of(q.get("market")), vp); journal_tick(market_of(q.get("market")), vp)
            except Exception: ok = False
        elif p == "/api/stop_all":
            for b in BOTS.bots.values():
                if b.running: b.stop(BOTS.price_for(b) if b.pos and b.pos.get("acct") == "vest" else BOTS.price)
            DESK.stop(); LIVE["killed"] = True; LIVE["armed_book"] = None; log("STOP ALL: paper trading paused, live kill switch on")
        elif p == "/api/backup/create": make_backup()
        elif p == "/api/backup/restore": ok = restore_backup(q.get("name", ""))
        elif p == "/api/doctor": fix_problems()
        elif p == "/api/bug/copy":
            text = save_bug(str(q.get("title") or "Bug report").strip(), str(q.get("note", "")))
            BUG["crash"] = False
            return self.send(json.dumps(dict(ok=True, text=text, file=BUG_TXT)))
        elif p == "/api/bug/open":
            try:
                if hasattr(os, "startfile") and os.path.exists(BUG_TXT): os.startfile(BUG_TXT)
                else: ok = False
            except Exception: ok = False
        elif p == "/api/update/check": threading.Thread(target=check_update, daemon=True).start()
        elif p == "/api/update/install": threading.Thread(target=install_update, daemon=True).start()
        else: return self.send("{}", code=404)
        self.send(json.dumps(dict(ok=bool(ok))))


STAMP = {}


BUG = dict(saved=None, crash=False)
ERRLOG = os.path.join(HERE, "trade-desk-error.log")
BUG_TXT = os.path.join(HERE, "bug_report.txt")


def save_bug(title, note):
    """The full report goes to bug_report.txt (and the UI copies it) to paste to Claude."""
    text = "Prop Pimpin' bug report: %s\n\n%s" % (title or "Bug report", bug_body(note))
    with open(BUG_TXT, "w", encoding="utf-8") as f: f.write(text)
    BUG["saved"] = time.strftime("%H:%M")
    return text


def fix_problems(auto=False):
    """The Fix problems button: the start-up checks, plus the running bots. What is in memory is the good copy, so it is
    written out first; a file damaged on disk is replaced by it."""
    found = []
    if BOTS.revive(): found.append(dict(what="the bots had stopped responding", fix="restarted", ok=True))
    if DESK.revive(): found.append(dict(what="the strategy books had stopped responding", fix="restarted", ok=True))
    for bid, b in list(BOTS.bots.items()):
        if not b._lock.acquire(timeout=5): continue           # mid-calculation: next time
        try:
            for k in ("pos", "shadow"):
                if getattr(b, k) is not None and not doctor.good_pos(getattr(b, k)):
                    setattr(b, k, None); found.append(dict(what="%s had an open paper position with impossible numbers" % BOTS.meta[bid]["label"], fix="closed without counting it", ok=True))
            n = len(b.trades); b.trades = [t for t in b.trades if doctor.good_trade(t)]
            if len(b.trades) != n: found.append(dict(what="%s had %d trade record(s) with impossible numbers" % (BOTS.meta[bid]["label"], n - len(b.trades)), fix="removed", ok=True))
        finally: b._lock.release()
    saves = [(BOTS.meta[i]["label"], b.save) for i, b in list(BOTS.bots.items())] + [(n, b.save) for n, b in BOOKS.items()]
    for name, f in saves + [("settings", save_settings), ("bot list", BOTS._save)]:
        try: f()
        except Exception as ex: found.append(dict(what="%s could not be saved (%s)" % (name, ex), fix="copy a bug report for Claude", ok=False))
    found += doctor.run(HERE, DEFAULT_SETTINGS, botmod.KINDS)
    for bid, b in list(BOTS.bots.items()):
        if b.error: found.append(dict(what="%s reports: %s" % (BOTS.meta[bid]["label"], b.error), fix="if it stays, copy a bug report for Claude", ok=False))
    try: desk.fetch("1m", "1d")
    except Exception as ex: found.append(dict(what="the price feed can't be reached (%s)" % str(ex)[:120], fix="check the internet connection, VPN or firewall", ok=False))
    remember(found)
    log_doctor(only_new=auto)


def remember(found):
    """The panel shows the latest check, and what was fixed earlier."""
    fixed = [dict(d, at=time.strftime("%b %d %H:%M")) for d in found if d["ok"]]
    DOCTOR.update(at=time.strftime("%H:%M"), found=found, recent=(fixed + DOCTOR.get("recent", []))[:8])


def fixer_loop():
    """Automatic: checks and repairs every 10 minutes while the app is open."""
    while True:
        time.sleep(600)
        try: fix_problems(auto=True)
        except Exception as ex: log("bug fixer:", ex)


def log_doctor(only_new=False):
    for d in DOCTOR["found"]:
        if d["ok"] or not only_new: log("bug fixer:", d["what"], "->", d["fix"])


def bug_body(note):
    v = updater.current(HERE)
    tail = ""
    if os.path.exists(ERRLOG):
        tail = open(ERRLOG, errors="replace").read()[-15000:]
    return ("**Version:** build #%s (%s)\n**Windows:** %s\n\n**What happened (from the user):**\n%s\n\n**Error log (last part):**\n```\n%s\n```\n\n**Bug fixer:**\n%s\n\n**App log:**\n```\n%s\n```\n"
            % (v.get("run"), v.get("sha"), sys.getwindowsversion().major if hasattr(sys, "getwindowsversion") else "n/a",
               note or "(automatic crash report)", tail or "(empty)", "\n".join("- %s: %s" % (d["what"], d["fix"]) for d in DOCTOR["found"]) or "nothing found", "\n".join(LOG[-60:])))


def auto_crash_report():
    """At start: if the error log grew since the last look, keep a report ready to copy for Claude."""
    try:
        if not (SETTINGS.get("auto_report") and os.path.exists(ERRLOG)): return
        size = os.path.getsize(ERRLOG)
        if size <= SETTINGS.get("reported_upto", 0): return
        save_bug("Crash report (automatic)", ""); BUG["crash"] = True
        SETTINGS["reported_upto"] = size; save_settings()
    except Exception: pass


def check_update():
    UPD.update(checking=True, error=None)
    try:
        UPD["latest"] = updater.latest()
    except Exception as ex: UPD["error"] = str(ex)
    UPD["checking"] = False; UPD["checked_at"] = time.strftime("%H:%M")


def auto_update():
    """When the app opens: install a newer build by itself. Never with a paper trade open, and each build is tried once,
    so a failed update can't loop; the Update button stays there for that."""
    check_update()
    lt, cur = UPD.get("latest"), int(updater.current(HERE).get("run") or 0)
    if not (FROZEN and SETTINGS.get("auto_update") and lt and lt["run"] > cur > 0): return
    mark = os.path.join(STATE_DIR, "auto_update.tried")
    try:
        if os.path.exists(mark) and open(mark).read().strip() == str(lt["run"]): return
    except OSError: pass
    time.sleep(8)                                            # let the window appear first
    busy = [BOTS.meta[i]["label"] for i, b in list(BOTS.bots.items()) if b.pos] + [n for n, b in BOOKS.items() if b.s.get("open_pos")]
    if busy: log("build #%d is ready; waiting because %s has a paper trade open. Press Update when you want it." % (lt["run"], busy[0])); return
    if UPD.get("installing") or not SETTINGS.get("auto_update"): return
    with open(mark, "w") as f: f.write(str(lt["run"]))
    log("updating by itself to build #%d" % lt["run"])
    install_update()


def install_update():
    UPD.update(installing=True, error=None, progress=0.0)
    try:
        if not FROZEN: raise RuntimeError("updates install into the .exe build, not when running from source")
        updater.install(HERE, log, progress=lambda f: UPD.__setitem__("progress", f))
        time.sleep(1.5); os._exit(3)                         # 3 tells the window to close too
    except Exception as ex:
        UPD["error"] = str(ex); log("update failed:", ex)
    UPD["installing"] = False





def serve(port=None):
    """The engine: HTTP API + paper trading + learning + auto-improve. Runs in its own process so the windows never
    freeze while it computes. Exits by itself when the dashboard stops asking for updates."""
    port = port or int(os.environ.get("PORT", 8766))
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=auto_improve_loop, daemon=True).start()
    threading.Thread(target=scan_loop, daemon=True).start()
    threading.Thread(target=calls_loop, daemon=True).start()
    threading.Thread(target=auto_update, daemon=True).start()    # checks now, so the button can say Update right away
    threading.Thread(target=fixer_loop, daemon=True).start()
    remember(DOCTOR["found"]); log_doctor()
    threading.Thread(target=auto_crash_report, daemon=True).start()
    sim.run(dict(O=np.full((1, 78), 1.0), H=np.full((1, 78), 2.0), L=np.full((1, 78), 0.0), C=np.full((1, 78), 1.0),
                 FL=np.full((1, 78), np.nan), trend=np.zeros(1)), [4, 3, 2, 0, 0, 6, 0, 77, 0, 0, 3, 0, 0, 100])
    apply_costs()
    def catch_up():                                        # bring every book's balance up to date on open
        for b in BOOKS.values():
            if b.t0:
                try: b.poll(); b.s["error"] = None
                except Exception as ex: b.s["error"] = "feed: %s" % ex
    threading.Thread(target=catch_up, daemon=True).start()
    if SETTINGS.get("auto_start"): DESK.start(); log("paper trading started automatically (Settings)")
    log("engine ready")
    t0 = time.time()
    while True:
        time.sleep(5)
        last = STAMP.get("t")
        if os.environ.get("NO_BROWSER"): continue
        if (last and time.time() - last > 90) or (not last and time.time() - t0 > 600):
            os._exit(0)                                  # the dashboard is gone
