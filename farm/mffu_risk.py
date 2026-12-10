#!/usr/bin/env python3
"""MFFU futures risk monitor — READ-ONLY. Writes farm/state/tradovate_live.json.

It fetches the Tradovate cash-balance snapshot, works out how much room is left to each
MyFundedFutures limit, and writes a small JSON file that Jarvis reads to answer
"how close am I to my daily limit?" with real numbers. It NEVER places or cancels an
order and NEVER trips a kill switch — reading a balance is safe even on a live account.

The MFFU rule numbers below are ASSUMPTIONS and are overridable, because they differ
across plan variants (some 25K variants even show no daily limit). Confirm them against
your own MyFundedFutures dashboard:
    max loss (EOD trailing)   $1,000   FP_FUT_MAXLOSS
    trailing lock buffer      +$100    FP_FUT_LOCK     (floor locks at start+buffer)
    soft daily loss pause     $600     FP_FUT_DAILY
    profit target             +$1,500  FP_FUT_TARGET
    starting balance          (live)   FP_FUT_START    (else first equity observed)

Conservative by design: the trailing floor is trailed off the HIGHEST equity we have
observed, not strictly the end-of-day balance. That can only put the floor higher (less
room shown) than MFFU's end-of-day calculation, never lower — the tool never tells you
there is more room than you actually have.

Usage (on YOUR machine, where the Tradovate creds live):
    python mffu_risk.py selftest                 # offline, no creds, no network
    python mffu_risk.py once --equity 24850       # compute+write from a given number
    python mffu_risk.py poll [--interval 30]      # real Tradovate read loop
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state")
LIVE_FILE = os.path.join(STATE, "tradovate_live.json")
SESSION_FILE = os.path.join(STATE, "tradovate_session.json")

DEFAULT = {"max_loss": 1000.0, "lock_buffer": 100.0, "daily_limit": 600.0,
           "target": 1500.0, "start": None}


def _envf(name, default):
    try:
        v = os.environ.get(name)
        return float(v) if v not in (None, "") else default
    except (TypeError, ValueError):
        return default


def risk_config(argv=None):
    cfg = {
        "max_loss": _envf("FP_FUT_MAXLOSS", DEFAULT["max_loss"]),
        "lock_buffer": _envf("FP_FUT_LOCK", DEFAULT["lock_buffer"]),
        "daily_limit": _envf("FP_FUT_DAILY", DEFAULT["daily_limit"]),
        "target": _envf("FP_FUT_TARGET", DEFAULT["target"]),
        "start": _envf("FP_FUT_START", DEFAULT["start"]) if os.environ.get("FP_FUT_START") else None,
    }
    argv = argv or []
    for i, a in enumerate(argv):
        for key, flag in (("max_loss", "--max-loss"), ("lock_buffer", "--lock"),
                          ("daily_limit", "--daily"), ("target", "--target"),
                          ("start", "--start")):
            if a == flag and i + 1 < len(argv):
                try:
                    cfg[key] = float(argv[i + 1])
                except ValueError:
                    pass
    return cfg


def now_iso():
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def et_today():
    """ET calendar date as 'YYYY-MM-DD' (the day boundary for the daily limit)."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")
    except Exception:
        # tzdata missing: approximate ET as UTC-5 so the day still rolls sensibly.
        return datetime.fromtimestamp(time.time() - 5 * 3600, timezone.utc).strftime("%Y-%m-%d")


def _extract_equity(snap):
    """Net liquidation value from a Tradovate cashBalanceSnapshot. Returns (equity, open_pnl).

    equity = cash + open P&L. Returns (None, _) if no cash figure is present, so callers
    fail safe instead of inventing a number.
    """
    if not isinstance(snap, dict):
        return None, 0.0
    open_pnl = snap.get("openPnL", snap.get("openPnl", 0.0)) or 0.0
    try:
        open_pnl = float(open_pnl)
    except (TypeError, ValueError):
        open_pnl = 0.0
    for key in ("totalCashValue", "cashBalance", "amount"):
        if snap.get(key) is not None:
            try:
                return float(snap[key]) + open_pnl, open_pnl
            except (TypeError, ValueError):
                pass
    for key in ("netLiq", "netLiquidity", "totalPnL"):
        if snap.get(key) is not None:
            try:
                return float(snap[key]), open_pnl
            except (TypeError, ValueError):
                pass
    return None, open_pnl


def load_session(equity, cfg, path=SESSION_FILE):
    """Load or seed the session anchors. equity seeds a fresh session."""
    sess = None
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                sess = json.load(fh)
        except Exception:
            sess = None
    today = et_today()
    if not isinstance(sess, dict) or "start_equity" not in sess:
        start = float(cfg.get("start") or equity)
        # The trailing floor is anchored to the starting balance, so peak never starts
        # below it — otherwise a monitor started mid-drawdown would overstate the room.
        sess = {"start_equity": start, "peak_equity": max(start, float(equity)),
                "day": today, "day_start_equity": float(equity),
                "last_equity": float(equity), "created": now_iso()}
    return sess


def update_session(sess, equity):
    """Fold a new equity reading into the anchors (peak trails up; day resets on ET rollover)."""
    today = et_today()
    sess["peak_equity"] = max(float(sess.get("peak_equity", equity)), float(equity))
    if sess.get("day") != today:
        sess["day"] = today
        sess["day_start_equity"] = float(equity)
    sess["last_equity"] = float(equity)
    return sess


def save_session(sess, path=SESSION_FILE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(sess, fh, indent=2)
    os.replace(tmp, path)


def evaluate(equity, sess, cfg):
    """Pure risk math. Mirrors the perps risk block's keys so Jarvis reads both the same."""
    start = float(sess["start_equity"])
    day_start = float(sess["day_start_equity"])
    peak = max(start, float(sess.get("peak_equity", start)))  # floor never trails below start
    # EOD trailing floor, trailed off observed peak, locked at start+buffer (never above).
    floor_level = min(start + cfg["lock_buffer"], peak - cfg["max_loss"])
    target_level = start + cfg["target"]
    daily_floor = day_start - cfg["daily_limit"]
    if equity <= floor_level:
        action = "floor_breach"
    elif equity >= target_level:
        action = "target"
    elif equity <= daily_floor:
        action = "daily_pause"
    else:
        action = "trade"
    return {"action": action, "equity": round(equity, 2), "start_equity": round(start, 2),
            "peak_equity": round(peak, 2), "floor_level": round(floor_level, 2),
            "target_level": round(target_level, 2), "daily_floor": round(daily_floor, 2),
            "pnl": round(equity - start, 2), "day_pnl": round(equity - day_start, 2)}


def build_live(status, risk, env="demo", note=None):
    obj = {"status": status, "env": env, "updated": now_iso(),
           "assumptions": "MFFU 25K: $1,000 EOD trailing (locks +$100), $600 daily pause, "
                          "+$1,500 target — override via FP_FUT_* and confirm on your dashboard."}
    if risk is not None:
        obj["risk"] = risk
    if note:
        obj["note"] = note
    return obj


def write_live(obj, path=LIVE_FILE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2)
    os.replace(tmp, path)


def compute_and_write(equity, cfg, env="demo", status=None,
                      session_path=SESSION_FILE, live_path=LIVE_FILE):
    """Full path from an equity number to the written live file. Returns the risk dict."""
    sess = load_session(equity, cfg, session_path)
    update_session(sess, equity)
    save_session(sess, session_path)
    risk = evaluate(equity, sess, cfg)
    write_live(build_live(status or env, risk, env=env), live_path)
    append_history(risk, status or env, os.path.join(os.path.dirname(live_path), "tradovate_equity.jsonl"))
    return risk


def append_history(risk, status, path, cap=2000):
    """Append one equity point to the .jsonl time series. Best-effort; never raises."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        lines = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
        lines.append(json.dumps({"t": now_iso(), "equity": risk["equity"], "pnl": risk["pnl"],
                                 "day_pnl": risk["day_pnl"], "status": status}))
        if len(lines) > cap:
            lines = lines[-cap:]
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        os.replace(tmp, path)
    except Exception:
        pass


def poll_once(client, cfg, env="demo", session_path=SESSION_FILE, live_path=LIVE_FILE):
    """Read the account balance once and write the live file. Never raises on a read error."""
    try:
        accts = client.accounts()
        if not isinstance(accts, list) or not accts:
            write_live(build_live(env, None, env=env, note="no account returned"), live_path)
            return {"ok": False, "error": "no account"}
        snap = client.cash_balance(accts[0]["id"])
        equity, open_pnl = _extract_equity(snap)
        if equity is None:
            write_live(build_live(env, None, env=env,
                       note="balance snapshot had no cash figure"), live_path)
            return {"ok": False, "error": "no equity in snapshot"}
        risk = compute_and_write(equity, cfg, env=env, status=env,
                                 session_path=session_path, live_path=live_path)
        return {"ok": True, "risk": risk, "open_pnl": open_pnl}
    except Exception as exc:  # read-only loop must stay alive and never invent numbers
        write_live(build_live(env, None, env=env, note="read failed: %s" % exc), live_path)
        return {"ok": False, "error": str(exc)}


def poll_loop(interval=30, session_path=SESSION_FILE, live_path=LIVE_FILE):
    import tradovate_client as TC
    cfg = risk_config(sys.argv[2:])
    env = TC.env_name()
    print("MFFU risk monitor (READ-ONLY) env=%s interval=%ss -> %s" % (env, interval, live_path))
    fails = 0
    while True:
        try:
            cl = TC.TradovateClient()
            res = poll_once(cl, cfg, env=env, session_path=session_path, live_path=live_path)
            if res.get("ok"):
                fails = 0
                r = res["risk"]
                print("%s equity=%.0f pnl=%+.0f day=%+.0f floor=%.0f -> %s"
                      % (now_iso(), r["equity"], r["pnl"], r["day_pnl"],
                         r["floor_level"], r["action"]))
            else:
                fails += 1
                print("%s read issue: %s (wrote status only)" % (now_iso(), res.get("error")))
        except Exception as exc:
            fails += 1
            print("%s monitor error: %s" % (now_iso(), exc))
        # back off on repeated failures so a bad cred never hammers Tradovate's auth limit
        wait = max(5, interval) * (min(fails, 6) * 2 if fails else 1)
        time.sleep(min(wait, 900))


def selftest():
    ok = []
    cfg = risk_config([])
    ok.append(("defaults loaded", cfg["max_loss"] == 1000 and cfg["daily_limit"] == 600
               and cfg["target"] == 1500 and cfg["lock_buffer"] == 100))

    # fresh 25k account, flat: floor = 25000 - 1000 = 24000; daily floor = 24400; target 26500
    sess = load_session(25000.0, cfg, path="/tmp/_mffu_none_a")
    update_session(sess, 25000.0)
    r = evaluate(25000.0, sess, cfg)
    ok.append(("fresh floor 24000", r["floor_level"] == 24000.0))
    ok.append(("daily floor 24400", r["daily_floor"] == 24400.0))
    ok.append(("target 26500", r["target_level"] == 26500.0))
    ok.append(("fresh action trade", r["action"] == "trade"))

    # down $650 on the day -> soft daily pause (650 > 600), still above the floor
    sess2 = dict(sess, day_start_equity=25000.0, peak_equity=25000.0)
    r2 = evaluate(24350.0, sess2, cfg)
    ok.append(("daily pause fires", r2["action"] == "daily_pause" and r2["day_pnl"] == -650.0))

    # down to the floor -> floor_breach
    r3 = evaluate(24000.0, sess2, cfg)
    ok.append(("floor breach fires", r3["action"] == "floor_breach"))

    # peak trails the floor up, then locks at start+100 (never above)
    sess3 = dict(sess2, peak_equity=25500.0)   # peak-1000 = 24500
    ok.append(("floor trails up", evaluate(25500.0, sess3, cfg)["floor_level"] == 24500.0))
    sess4 = dict(sess2, peak_equity=28000.0)   # peak-1000 = 27000, but lock caps at 25100
    ok.append(("floor locks at +100", evaluate(26000.0, sess4, cfg)["floor_level"] == 25100.0))

    # target reached
    ok.append(("target fires", evaluate(26500.0, sess2, cfg)["action"] == "target"))

    # equity extraction = cash + openPnL
    eq, op = _extract_equity({"totalCashValue": 24900.0, "openPnL": -50.0})
    ok.append(("equity = cash + openPnL", eq == 24850.0 and op == -50.0))
    ok.append(("equity None when absent", _extract_equity({"foo": 1})[0] is None))

    # start override via config is respected over first equity
    cfg2 = dict(cfg, start=25000.0)
    s5 = load_session(24800.0, cfg2, path="/tmp/_mffu_none_b")
    ok.append(("start override honored", s5["start_equity"] == 25000.0))
    # monitor started mid-drawdown must not lower the floor below start - max_loss
    ok.append(("floor anchored to start, not first equity",
               s5["peak_equity"] == 25000.0 and evaluate(24800.0, s5, cfg2)["floor_level"] == 24000.0))

    # full compute_and_write round-trip writes a live file with a risk block
    lp, sp = "/tmp/_mffu_live.json", "/tmp/_mffu_sess.json"
    for p in (lp, sp):
        if os.path.exists(p):
            os.remove(p)
    compute_and_write(24850.0, cfg, env="demo", session_path=sp, live_path=lp)
    live = json.load(open(lp))
    ok.append(("live file has risk block", isinstance(live.get("risk"), dict)
               and live["risk"]["equity"] == 24850.0))
    ok.append(("live file carries assumptions", "assumptions" in live))
    for p in (lp, sp, "/tmp/_mffu_none_a", "/tmp/_mffu_none_b"):
        if os.path.exists(p):
            os.remove(p)

    allok = all(v for _, v in ok)
    for name, v in ok:
        print(("  PASS " if v else "  FAIL ") + name)
    print("SELFTEST:", "OK" if allok else "FAILED")
    return 0 if allok else 1


def _cmd_once(argv):
    cfg = risk_config(argv)
    equity = None
    for i, a in enumerate(argv):
        if a == "--equity" and i + 1 < len(argv):
            equity = float(argv[i + 1])
    if equity is None:
        print("usage: mffu_risk.py once --equity <number> [--start N --max-loss N --daily N ...]")
        return 2
    risk = compute_and_write(equity, cfg, env=os.environ.get("TRADOVATE_ENV", "demo"),
                             status="manual")
    print(json.dumps(risk, indent=2))
    print("wrote", LIVE_FILE)
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    if cmd == "selftest":
        sys.exit(selftest())
    elif cmd == "once":
        sys.exit(_cmd_once(sys.argv[2:]))
    elif cmd == "poll":
        interval = 30
        for i, a in enumerate(sys.argv):
            if a == "--interval" and i + 1 < len(sys.argv):
                interval = int(sys.argv[i + 1])
        sys.exit(poll_loop(interval=interval) or 0)
    else:
        print(__doc__)
        sys.exit(2)
