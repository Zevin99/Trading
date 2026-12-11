"""Mined MNQ setups: evaluate one on a trading day, replay it, and size it.

The rules come from backtest/miner.py (see setups.json for the evidence). This module is the
LIVE side of the same logic, written to produce the exact trades the miner scored:

  * features use PRIOR sessions only: daily ATR(14, Wilder, seeded with the mean of the first 14
    true ranges after the first session) and the 20-session mean of closes
  * gap = today's RTH open vs the prior RTH close, as a fraction of that close
  * the signal is tested once, at the close of a FIXED entry bar (not "any time after")
  * entry = that close +/- 1 tick; stop = stop_atr x ATR away; target = target_r x the stop distance
  * stop is assumed hit first when a bar touches both; exits at the stop (-1 tick), the target, or
    the close of the holding-cap bar (1h = 12 bars later, eod = the 15:55 bar, i.e. 16:00 ET)

`test_setups.py` replays the whole NQ history through evaluate()+replay() and requires the same
trades and P&L as the miner, so the two cannot drift apart silently.

Pure functions: no network, no files except setups.json.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TICK = 0.25
POINT = 2.0                     # $ per index point (MNQ; NQ price == MNQ price)
FEE_RT = 1.24                   # $ per contract round trip (backtest costs)
OPEN_MIN = 9 * 60 + 30
FLAT_SLOT = 77                  # the 15:55 bar, closes 16:00 ET
HOLD_BARS = {"1h": 12, "2h": 24, "eod": 999}
NAN = float("nan")


class SetupError(Exception):
    pass


def load(path=None):
    with open(path or os.path.join(HERE, "setups.json"), encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["by_id"] = {s["id"]: s for s in doc["setups"]}
    return doc


def slot_of(hhmm):
    h, m = hhmm.split(":")
    return (int(h) * 60 + int(m) - OPEN_MIN) // 5


def clock(slot, close=False):
    t = OPEN_MIN + 5 * (slot + (1 if close else 0))
    return "%02d:%02d" % (t // 60, t % 60)


def clock12(hhmm):
    h, m = hhmm.split(":")
    h = int(h)
    return "%d:%s %s" % (h if h <= 12 else h - 12, m, "AM" if h < 12 else "PM")


def exit_slot(setup, ke):
    return FLAT_SLOT if setup["exit"] == "eod" else min(ke + HOLD_BARS[setup["exit"]], FLAT_SLOT)


# ------------------------------------------------------------------ daily features (prior sessions)

def daily_of(slots):
    """One session {slot: bar} -> daily dict, or None if the 09:30 bar is missing."""
    if not slots or 0 not in slots:
        return None
    bars = [slots[s] for s in sorted(slots)]
    return {"open": slots[0]["o"], "high": max(b["h"] for b in bars), "low": min(b["l"] for b in bars),
            "close": bars[-1]["c"]}


def features(daily):
    """ATR(14, Wilder) and SMA(20) of closes THROUGH each session i (index-aligned with `daily`)."""
    n = len(daily)
    tr = []
    for i, d in enumerate(daily):
        hl = d["high"] - d["low"]
        tr.append(hl if i == 0 else max(hl, abs(d["high"] - daily[i - 1]["close"]), abs(d["low"] - daily[i - 1]["close"])))
    atr = [NAN] * n
    if n >= 15:
        atr[14] = sum(tr[1:15]) / 14.0
        for i in range(15, n):
            atr[i] = (atr[i - 1] * 13 + tr[i]) / 14.0
    sma = [NAN] * n
    for i in range(19, n):
        sma[i] = sum(d["close"] for d in daily[i - 19:i + 1]) / 20.0
    return {"atr": atr, "sma20": sma}


# ------------------------------------------------------------------ the signal

def _signal(setup, slots, ke, d_open):
    """(direction, condition at the entry bar close). Only the signals the selected setups use."""
    sig = setup["signal"]
    c = slots[ke]["c"]
    if sig.startswith("orb"):
        nb = int(sig[3:5]) // 5
        rng = [slots[s] for s in range(nb) if s in slots]      # a halt can leave holes: use the bars there are
        if not rng:
            return 0, False
        oh = max(b["h"] for b in rng)
        ol = min(b["l"] for b in rng)
        return (1, c > oh) if sig.endswith("+") else (-1, c < ol)
    if sig == "mom_open+":
        return 1, c > d_open
    raise SetupError("signal %r is not implemented in setups.py" % sig)


def evaluate(setup, prior_daily, today_slots, gap_thr, feats=None):
    """Decide one day. prior_daily: sessions BEFORE today (oldest first). today_slots: {slot: bar}.

    Returns a dict with status in WAITING | NO_DATA | SKIPPED | NO_SIGNAL | TRIGGERED, a `why`, the
    feature values used, and for TRIGGERED the entry/stop/target/exit plan."""
    ke = slot_of(setup["entry_bar_start"])
    out = {"setup": setup["id"], "entry_bar": setup["entry_bar_start"], "entry_time": clock(ke, True)}
    n = len(prior_daily)
    if n < 20:
        return dict(out, status="NO_DATA", why="needs at least 20 prior sessions (have %d)" % n)
    if 0 not in today_slots:
        return dict(out, status="WAITING", why="today's 09:30 bar is not in yet")
    if ke not in today_slots:
        if max(today_slots) < ke:
            return dict(out, status="WAITING", why="the %s bar closes at %s ET" % (clock(ke), clock(ke, True)))
        return dict(out, status="NO_DATA", why="the %s entry bar is missing from the feed (halt or gap)" % clock(ke))
    if len(today_slots) <= ke:
        return dict(out, status="NO_DATA", why="too many bars missing before %s to trust the day" % clock(ke, True))
    F = feats or features(prior_daily)
    atr, sma = F["atr"][n - 1], F["sma20"][n - 1]
    pc = prior_daily[-1]["close"]
    d_open = today_slots[0]["o"]
    gap_pct = (d_open - pc) / pc
    out.update(atr=round(atr, 2), sma20=round(sma, 2), gap_pct=round(gap_pct * 100, 3), day_open=d_open,
               prior_close=pc, close_at_entry=today_slots[ke]["c"])
    direction, cond = _signal(setup, today_slots, ke, d_open)
    flt = setup["filter"]
    if flt == "biggap":
        passes = abs(gap_pct) >= gap_thr
        why_f = "the opening gap is %+.2f%% (%s the %.2f%% big-gap bar)" % (gap_pct * 100, "at or over" if passes else "under", gap_thr * 100)
    elif flt == "with_trend":
        up = d_open > sma
        passes = up if direction == 1 else not up
        why_f = "the open %.2f is %s the 20-session mean %.2f" % (d_open, "above" if up else "at or below", sma)
    elif flt == "none":
        passes, why_f = True, "no filter"
    else:
        raise SetupError("filter %r is not implemented in setups.py" % flt)
    if not passes:
        return dict(out, status="SKIPPED", why="filter failed: " + why_f)
    if not cond:
        return dict(out, status="NO_SIGNAL", why="signal not met at the %s close (%.2f). %s" % (clock(ke, True), today_slots[ke]["c"], why_f))
    stop_dist = setup["stop_atr"] * atr
    if not stop_dist > 4 * TICK:
        return dict(out, status="SKIPPED", why="stop distance %.2f is under 4 ticks" % stop_dist)
    entry = today_slots[ke]["c"] + direction * TICK
    stop = entry - direction * stop_dist
    target = entry + direction * setup["target_r"] * stop_dist if setup["target_r"] > 0 else None
    return dict(out, status="TRIGGERED", why="signal met at the %s close. %s" % (clock(ke, True), why_f),
                direction=direction, entry=entry, stop=stop, target=target, stop_dist=stop_dist,
                exit_bar=clock(exit_slot(setup, ke), True), exit_rule=setup["exit"])


# ------------------------------------------------------------------ replay (backtest semantics)

def replay(setup, ev, today_slots, risk_usd=100.0):
    """Walk the bars after entry exactly as the miner does. Returns {took, exit_px, pnl} for `ev`
    (an evaluate() result with status TRIGGERED). pnl is for max(1, floor(risk/($ stop))) contracts."""
    ke = slot_of(setup["entry_bar_start"])
    d, entry, stop, target = ev["direction"], ev["entry"], ev["stop"], ev["target"]
    xs = exit_slot(setup, ke)
    exit_px = None
    for j in range(ke + 1, xs + 1):
        b = today_slots.get(j)
        if b is None:
            continue
        hit_stop = (b["l"] <= stop) if d == 1 else (b["h"] >= stop)
        if hit_stop:
            exit_px = stop - d * TICK
            break
        if target is not None and ((b["h"] >= target) if d == 1 else (b["l"] <= target)):
            exit_px = target
            break
    if exit_px is None:
        if xs not in today_slots:
            return {"took": False}
        exit_px = today_slots[xs]["c"] - d * TICK
    contracts = max(1, math.floor(risk_usd / (ev["stop_dist"] * POINT)))
    pts = (exit_px - entry) * d
    return {"took": True, "exit_px": exit_px, "contracts": contracts, "pnl": contracts * pts * POINT - contracts * FEE_RT}


# ------------------------------------------------------------------ bars -> sessions

def sessions_from_bars(bars):
    """[{date, slot, o,h,l,c}] (RTH, any order) -> [(date, {slot: bar})] oldest first."""
    days = {}
    for b in bars:
        days.setdefault(b["date"], {})[b["slot"]] = b
    return [(d, days[d]) for d in sorted(days)]


def _tick(x, direction):
    """Round to the 0.25 tick: direction -1 down, +1 up (the same rule `mnq.py size` uses)."""
    q = round(x, 2) / TICK
    n = math.floor(q + 1e-9) if direction < 0 else math.ceil(q - 1e-9)
    return round(n * TICK, 10)


def plan_from(setup, ev, date, trade_symbol="MNQ=F"):
    """TRIGGERED evaluate() -> the plan dict `mnq.py size` / odds / Jarvis read (trader/plan.json shape).

    The stop and target are put on the tick here, the way the ticket will have them (stop away from the
    entry, target out), so the odds, the ticket and Jarvis all describe the same levels."""
    long = ev["direction"] == 1
    stop = _tick(ev["stop"], -1 if long else +1)
    target = _tick(ev["target"], +1 if long else -1) if ev["target"] is not None else None
    return {"created_by": "mnq-setup", "symbol": trade_symbol, "side": "buy" if long else "sell", "date": date,
            "setup": setup["id"], "setup_id": setup["id"], "setup_label": setup["label"],
            "entry": round(ev["entry"], 2), "entry_time": clock12(ev["entry_time"]), "interval": "5m",
            "stop": stop, "target": target,
            "stop_rule": "atr", "stop_atr": setup["stop_atr"], "atr": ev["atr"], "target_r": setup["target_r"],
            "reward_risk": setup["target_r"], "exit_by": ev["exit_bar"], "exit_rule": ev["exit_rule"],
            "flat_by": "16:00", "evidence": setup["evidence"],
            "note": "Exit at the %s close at the latest. A stop is a plan, not a guarantee." % ev["exit_bar"]}


def bars_from_csv(path, upto=None, last_sessions=None):
    """Read a 5-minute `ts,o,h,l,c,v` CSV (unix seconds UTC) into RTH bar dicts {date, slot, o,h,l,c}.
    `upto` (YYYY-MM-DD) drops later days; `last_sessions` keeps only the newest N sessions."""
    import pandas as pd
    df = pd.read_csv(path)
    idx = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert("America/New_York")
    df.index = idx
    mins = df.index.hour * 60 + df.index.minute
    df = df[(mins >= OPEN_MIN) & (mins < 16 * 60)]
    if upto:
        df = df[df.index.strftime("%Y-%m-%d") <= upto]
    if last_sessions:
        keep = sorted(set(df.index.strftime("%Y-%m-%d")))[-last_sessions:]
        df = df[df.index.strftime("%Y-%m-%d").isin(keep)]
    slot = ((df.index.hour * 60 + df.index.minute) - OPEN_MIN) // 5
    dates = df.index.strftime("%Y-%m-%d")
    return [{"date": d, "slot": int(sl), "o": o, "h": h, "l": l, "c": c}
            for d, sl, o, h, l, c in zip(dates, slot, df["o"], df["h"], df["l"], df["c"])]
