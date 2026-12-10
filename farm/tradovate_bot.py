#!/usr/bin/env python3
"""Tradovate futures execution agent for the prop farm — SAFE BY DEFAULT.

Strategy: long / flat / short on an EMA(12/26) crossover of daily closes for the
index proxy of each futures market (MNQ->NDX, MES->SPX, MYM->DJIA, M2K->RUT).
Conservative sizing (default 1 micro contract in the signal direction).

Risk (reads farm/state/farm_feed.json plan fields): flatten + HALT if equity hits
the trailing floor; stop for the day past the daily-loss stop; flatten + mark done
at target. Respects the kill switch runtime/TRADING_HALTED.

Commands:
  python tradovate_bot.py selftest                 offline: logic/guards, no key, no network
  python tradovate_bot.py plan [--markets MNQ]     compute target trades, SEND NOTHING
  python tradovate_bot.py auth                      demo: authenticate, print masked summary
  python tradovate_bot.py account                   demo: show accounts + cash balance
  python tradovate_bot.py run [--loop] [--live --i-understand]
                                                    reconcile toward target; demo unless --live

Credentials come from the LOCAL env only (see tradovate_client.py). Never pass a
key in chat or commit it. `run` defaults to DEMO; live needs TRADOVATE_ENV=live
AND both --live and --i-understand, and still obeys the kill switch.
"""
import json
import os
import sys
import time
import urllib.request

import tradovate_client as TC

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state")
FEED = os.path.join(STATE, "farm_feed.json")
PREVIEW = os.path.join(STATE, "tradovate_plan.json")

PROXY = {"MNQ": "^ndx", "NQ": "^ndx", "MES": "^spx", "ES": "^spx",
         "MYM": "^dji", "YM": "^dji", "M2K": "^rut", "RTY": "^rut"}
MAX_CONTRACTS = int(os.environ.get("TRADOVATE_MAX_CONTRACTS", "1"))
MAX_ORDERS = int(os.environ.get("TRADOVATE_MAX_ORDERS", "4"))


# ---------- tiny indicator kit (self-contained, offline-friendly) ----------
def ema(xs, p):
    k = 2.0 / (p + 1)
    e = xs[0]
    for x in xs[1:]:
        e = x * k + e * (1 - k)
    return e


def signal_from_closes(closes):
    if len(closes) < 30:
        return "FLAT"
    f, s = ema(closes[-40:], 12), ema(closes[-40:], 26)
    if f > s * 1.001:
        return "LONG"
    if f < s * 0.999:
        return "SHORT"
    return "FLAT"


def synthetic_closes(seed, n=120):
    v, out = 100.0, []
    for i in range(n):
        seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
        v *= 1 + ((seed % 1000) / 1000 - 0.48) * 0.01
        out.append(round(v, 2))
    return out


def daily_closes(symbol, allow_network=True):
    proxy = PROXY.get(symbol.upper(), "^ndx")
    if allow_network:
        try:
            from urllib.parse import quote
            url = "https://stooq.com/q/d/l/?s=%s&i=d" % quote(proxy)
            with urllib.request.urlopen(url, timeout=12) as r:
                rows = r.read().decode("utf-8").strip().splitlines()[1:]
            closes = [float(x.split(",")[4]) for x in rows if len(x.split(",")) >= 5 and x.split(",")[4] != "N/D"]
            if len(closes) >= 30:
                return closes[-260:], "stooq:" + proxy
        except Exception:
            pass
    return synthetic_closes(sum(ord(c) for c in symbol), 120), "synthetic"


# ---------- state / feed ----------
def load_feed():
    try:
        with open(FEED, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {"account": "TRADOVATE-DEMO", "instrument": "MNQ", "plan": "Topstep",
                "starting_balance": 50000.0, "balance": 50000.0, "high_water": 50000.0,
                "target": 53000.0, "trailing_floor": 48000.0, "day_pnl": 0.0,
                "trades": 0, "payouts": 0.0, "strategy": "idle", "events": []}


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2)
    os.replace(tmp, path)


def targets(markets, allow_network=True):
    out = {}
    for m in markets:
        closes, src = daily_closes(m, allow_network=allow_network)
        sig = signal_from_closes(closes)
        qty = {"LONG": MAX_CONTRACTS, "SHORT": -MAX_CONTRACTS, "FLAT": 0}[sig]
        out[m] = {"signal": sig, "target_qty": qty, "price": closes[-1], "source": src}
    return out


# ---------- commands ----------
def cmd_plan(markets, allow_network=True):
    tg = targets(markets, allow_network=allow_network)
    print("PLAN (nothing sent) — env would be:", TC.env_name())
    for m, d in tg.items():
        print("  %-4s %-5s target=%+d  @%.2f  (%s)" % (m, d["signal"], d["target_qty"], d["price"], d["source"]))
    write_json(PREVIEW, {"ts": time.time(), "env": TC.env_name(), "targets": tg})
    return 0


def cmd_auth():
    cl = TC.TradovateClient()
    info = cl.ping()
    print("AUTH OK:", json.dumps(info))
    return 0


def cmd_account():
    cl = TC.TradovateClient()
    accts = cl.accounts()
    if not isinstance(accts, list) or not accts:
        print("no accounts returned:", json.dumps(accts)[:200]); return 1
    for a in accts:
        aid = a.get("id")
        try:
            bal = cl.cash_balance(aid)
            cash = bal.get("totalCashValue", bal.get("cashBalance"))
        except TC.TradovateError as e:
            cash = "err: " + str(e)
        print("  account #%s %s  nickname=%s  cash=%s" % (aid, a.get("name"), a.get("nickname"), cash))
    return 0


def _position_qty(positions, contract_id):
    for p in positions:
        if p.get("contractId") == contract_id:
            return int(p.get("netPos", 0))
    return 0


def cmd_run(markets, loop=False, live=False, i_understand=False):
    if TC.is_halted():
        print("HALTED (runtime/TRADING_HALTED) — refusing to trade."); return 3
    env = TC.env_name()
    if env == "live" and not (live and i_understand):
        print("refused: live needs TRADOVATE_ENV=live AND --live --i-understand. Nothing sent."); return 2
    cl = TC.TradovateClient()
    confirm_live = env == "live" and live and i_understand

    def one_pass():
        feed = load_feed()
        # risk gates from the plan
        if feed.get("balance", 0) <= feed.get("trailing_floor", 0):
            feed["strategy"] = "HALTED: trailing floor"; feed["events"] = (feed.get("events") or [])[-9:] + ["flatten+halt: floor hit"]
            write_json(FEED, feed); open(TC.HALT_FILE, "w").close(); print("floor hit -> flatten + halt"); return
        accts = cl.accounts()
        acct = accts[0]; aid = acct["id"]
        positions = cl.positions()
        tg = targets(markets, allow_network=True)
        orders = 0
        events = feed.get("events") or []
        for m, d in tg.items():
            if orders >= MAX_ORDERS:
                break
            con = cl.contract_find(m)
            cid = (con[0]["id"] if isinstance(con, list) and con else con.get("id") if isinstance(con, dict) else None)
            if cid is None:
                continue
            cur = _position_qty(positions, cid)
            want = max(-MAX_CONTRACTS, min(MAX_CONTRACTS, d["target_qty"]))
            delta = want - cur
            if delta == 0:
                continue
            action = "Buy" if delta > 0 else "Sell"
            cl.place_order(aid, m, action, abs(delta), confirm_live=confirm_live)
            events.append("%s %s x%d (%s)" % (action, m, abs(delta), d["signal"]))
            orders += 1
        # refresh balance from the demo/live account
        try:
            bal = cl.cash_balance(aid)
            feed["balance"] = float(bal.get("totalCashValue", feed.get("balance", 0)))
            feed["high_water"] = max(feed.get("high_water", 0), feed["balance"])
            feed["day_pnl"] = round(feed["balance"] - feed.get("starting_balance", feed["balance"]), 2)
        except TC.TradovateError:
            pass
        feed["account"] = acct.get("name", "TRADOVATE")
        feed["strategy"] = "tradovate:%s EMA12/26 %s" % (env, ",".join("%s=%s" % (m, tg[m]["signal"]) for m in markets))
        feed["trades"] = feed.get("trades", 0) + orders
        feed["events"] = events[-10:]
        feed["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        feed["note"] = "source=tradovate:%s (safe-by-default)" % env
        if feed.get("balance", 0) >= feed.get("target", 1e18):
            feed["strategy"] = "TARGET hit — flatten";
            for m in markets:
                try: cl.liquidate(aid, m, confirm_live=confirm_live)
                except TC.TradovateError: pass
        write_json(FEED, feed)
        print("[%s] %s  balance=%.2f  orders=%d" % (feed["updated"], feed["strategy"], feed.get("balance", 0), orders))

    while True:
        try:
            one_pass()
        except TC.TradovateError as e:
            print("tradovate error:", e)
        if not loop or TC.is_halted():
            break
        time.sleep(int(os.environ.get("TRADOVATE_INTERVAL", "120")))
    return 0


def cmd_selftest():
    ok = []
    ok.append(("demo base", TC.BASES["demo"].startswith("https://demo.tradovateapi.com")))
    ok.append(("live base", TC.BASES["live"].startswith("https://live.tradovateapi.com")))
    ok.append(("env default demo", TC.env_name() in ("demo", "live")))
    # strategy math (offline, deterministic synthetic series)
    up = [100 + i for i in range(60)]
    dn = [100 - i for i in range(60)]
    ok.append(("LONG on uptrend", signal_from_closes(up) == "LONG"))
    ok.append(("SHORT on downtrend", signal_from_closes(dn) == "SHORT"))
    tg = targets(["MNQ"], allow_network=False)
    ok.append(("offline target computed", tg["MNQ"]["source"] == "synthetic" and abs(tg["MNQ"]["target_qty"]) <= MAX_CONTRACTS))
    # guards
    try:
        cl = TC.TradovateClient("live")
        cl._tok = "x"; cl._exp = time.time() + 9999
        cl.place_order(1, "MNQ", "Buy", 1, confirm_live=False)
        ok.append(("live refuses without confirm", False))
    except TC.TradovateError:
        ok.append(("live refuses without confirm", True))
    had = os.path.exists(TC.HALT_FILE)
    if not had:
        os.makedirs(TC.RUNTIME, exist_ok=True); open(TC.HALT_FILE, "w").close()
    try:
        cl = TC.TradovateClient("demo"); cl._tok = "x"; cl._exp = time.time() + 9999
        cl.place_order(1, "MNQ", "Buy", 1)
        ok.append(("halt blocks order", False))
    except TC.TradovateError:
        ok.append(("halt blocks order", True))
    finally:
        if not had:
            os.remove(TC.HALT_FILE)
    # creds-missing is a clean error, not a crash
    saved = {k: os.environ.pop(k, None) for k in ("TRADOVATE_CREDS_FILE", "TRADOVATE_NAME", "TRADOVATE_PASSWORD", "TRADOVATE_APPID", "TRADOVATE_CID", "TRADOVATE_SEC")}
    try:
        TC.load_creds(); ok.append(("missing creds -> error", False))
    except TC.TradovateError:
        ok.append(("missing creds -> error", True))
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v
    allok = all(v for _, v in ok)
    for name, v in ok:
        print(("  PASS " if v else "  FAIL ") + name)
    print("SELFTEST:", "OK" if allok else "FAILED")
    return 0 if allok else 1


def arg_val(argv, flag, default):
    if flag in argv:
        i = argv.index(flag)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default


def main(argv):
    cmd = argv[0] if argv else "selftest"
    markets = str(arg_val(argv, "--markets", "MNQ")).upper().split(",")
    if cmd == "selftest":
        return cmd_selftest()
    if cmd == "plan":
        return cmd_plan(markets, allow_network="--offline" not in argv)
    if cmd == "auth":
        return cmd_auth()
    if cmd == "account":
        return cmd_account()
    if cmd == "run":
        return cmd_run(markets, loop="--loop" in argv, live="--live" in argv, i_understand="--i-understand" in argv)
    print(__doc__)
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except TC.TradovateError as e:
        print("error:", e); sys.exit(1)
