#!/usr/bin/env python3
"""TradingView -> Tradovate webhook bridge (the automated path) — SAFE BY DEFAULT.

TradingView fires an alert whose message is a JSON line; TradingView POSTs it to
this bridge; the bridge verifies a shared secret and routes it to the Tradovate
client as a position target (idempotent: re-sent alerts don't stack).

Alert message JSON (put this in the TradingView alert "Message" box):
  {"secret":"<TV_WEBHOOK_SECRET>","action":"long","symbol":"MNQ","qty":1,"strategy":"mnq-trend"}
  action: long | short | flat   (buy/sell accepted as aliases of long/short)

Run (on YOUR machine, where the key lives):
  set TV_WEBHOOK_SECRET=something-long-and-random
  python tradovate_webhook.py serve           # binds 127.0.0.1:8795 by default
  python tradovate_webhook.py poll             # only the READ-ONLY risk monitor
  python tradovate_webhook.py selftest         # offline: no key, no network

When Tradovate creds are present, `serve` also starts a READ-ONLY equity monitor
(mffu_risk.py) that writes farm/state/tradovate_live.json so Jarvis can report real
room-to-limit numbers. It only reads the balance; it never trades. Opt out with
FP_FUT_POLL=0; tune the cadence with FP_FUT_INTERVAL (seconds).

TradingView must reach this URL, so you expose 127.0.0.1:8795 with a tunnel
(e.g. cloudflared/ngrok) and use that https URL as the alert webhook. Keep the
bind on 127.0.0.1 and let the tunnel terminate TLS.

SAFE BY DEFAULT: TRADOVATE_ENV=demo unless set to live; even on live the bridge
refuses to execute unless TV_ALLOW_LIVE=1, and it always obeys the kill switch
(runtime/TRADING_HALTED) and clamps size to TRADOVATE_MAX_CONTRACTS.
"""
import hmac
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import mffu_risk
import tradovate_client as TC

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME = os.path.join(HERE, "runtime")
LOG = os.path.join(RUNTIME, "tv_alerts.log")

PORT = int(os.environ.get("TV_WEBHOOK_PORT", "8795"))
BIND = os.environ.get("TV_WEBHOOK_BIND", "127.0.0.1")
MAX_CONTRACTS = int(os.environ.get("TRADOVATE_MAX_CONTRACTS", "1"))
ALIASES = {"buy": "long", "sell": "short", "close": "flat", "exit": "flat"}


def _log(obj):
    os.makedirs(RUNTIME, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj) + "\n")


def _position_qty(positions, contract_id):
    for p in positions:
        if p.get("contractId") == contract_id:
            return int(p.get("netPos", 0))
    return 0


def execute(cl, action, symbol, qty, confirm_live):
    """Route one validated signal to Tradovate as a position target. Returns a dict."""
    if TC.is_halted():
        return {"ok": False, "error": "kill switch present — nothing sent"}
    action = ALIASES.get(action, action)
    if action not in ("long", "short", "flat"):
        return {"ok": False, "error": "bad action: " + str(action)}
    qty = max(0, min(MAX_CONTRACTS, int(qty or MAX_CONTRACTS)))
    accts = cl.accounts()
    if not isinstance(accts, list) or not accts:
        return {"ok": False, "error": "no account"}
    aid = accts[0]["id"]
    if action == "flat":
        cl.liquidate(aid, symbol, confirm_live=confirm_live)
        return {"ok": True, "action": "flat", "symbol": symbol}
    con = cl.contract_find(symbol)
    cid = (con[0]["id"] if isinstance(con, list) and con else con.get("id") if isinstance(con, dict) else None)
    if cid is None:
        return {"ok": False, "error": "contract not found: " + symbol}
    want = qty if action == "long" else -qty
    cur = _position_qty(cl.positions(), cid)
    delta = want - cur
    if delta == 0:
        return {"ok": True, "action": action, "symbol": symbol, "note": "already at target", "qty": want}
    cl.place_order(aid, symbol, "Buy" if delta > 0 else "Sell", abs(delta), confirm_live=confirm_live)
    return {"ok": True, "action": action, "symbol": symbol, "filled_delta": delta, "target": want}


class Handler(BaseHTTPRequestHandler):
    server_version = "TVBridge/1.0"

    def _send(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            self._send(200, {"ok": True, "env": TC.env_name(), "halted": TC.is_halted()})
        else:
            self._send(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        secret = os.environ.get("TV_WEBHOOK_SECRET", "")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n).decode("utf-8") if n else ""
            msg = json.loads(raw)
        except Exception:
            self._send(400, {"ok": False, "error": "bad json"}); return
        if not secret or not hmac.compare_digest(str(msg.get("secret", "")), secret):
            _log({"ts": time.time(), "reject": "bad secret", "path": self.path})
            self._send(401, {"ok": False, "error": "unauthorized"}); return
        env = TC.env_name()
        confirm_live = env == "live" and os.environ.get("TV_ALLOW_LIVE") == "1"
        if env == "live" and not confirm_live:
            self._send(423, {"ok": False, "error": "live locked: set TV_ALLOW_LIVE=1 to arm"}); return
        try:
            cl = TC.TradovateClient()
            res = execute(cl, str(msg.get("action", "")).lower(), str(msg.get("symbol", "MNQ")).upper(),
                          msg.get("qty"), confirm_live)
        except TC.TradovateError as e:
            res = {"ok": False, "error": str(e)}
        _log({"ts": time.time(), "env": env, "in": {k: msg.get(k) for k in ("action", "symbol", "qty", "strategy")}, "out": res})
        self._send(200 if res.get("ok") else 502, res)

    def log_message(self, *a):
        pass


def _creds_present():
    if os.environ.get("TRADOVATE_CREDS_FILE") and os.path.exists(os.environ["TRADOVATE_CREDS_FILE"]):
        return True
    return bool(os.environ.get("TRADOVATE_NAME"))


def _start_risk_monitor():
    """Spawn the READ-ONLY equity monitor if creds are present (opt out with FP_FUT_POLL=0)."""
    if os.environ.get("FP_FUT_POLL") == "0":
        return
    if not _creds_present():
        print("risk monitor idle: no Tradovate creds yet (set TRADOVATE_CREDS_FILE to enable "
              "live room-to-limit numbers for Jarvis).")
        return
    interval = int(os.environ.get("FP_FUT_INTERVAL", "30"))
    t = threading.Thread(target=mffu_risk.poll_loop, kwargs={"interval": interval}, daemon=True)
    t.start()
    print("risk monitor (READ-ONLY) started -> %s" % mffu_risk.LIVE_FILE)


def serve():
    if not os.environ.get("TV_WEBHOOK_SECRET"):
        print("refusing to serve: set TV_WEBHOOK_SECRET first (a long random string)."); return 2
    _start_risk_monitor()
    httpd = ThreadingHTTPServer((BIND, PORT), Handler)
    print("TV->Tradovate bridge on http://%s:%d  env=%s  (POST /tv/webhook, GET /healthz)" % (BIND, PORT, TC.env_name()))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


def selftest():
    ok = []

    class FakeClient:
        def __init__(self, pos=0): self._pos = pos; self.sent = []
        def accounts(self): return [{"id": 99, "name": "DEMO"}]
        def positions(self): return [{"contractId": 7, "netPos": self._pos}]
        def contract_find(self, s): return [{"id": 7, "name": s}]
        def place_order(self, aid, sym, action, qty, confirm_live=False): self.sent.append((action, qty)); return {"orderId": 1}
        def liquidate(self, aid, sym, confirm_live=False): self.sent.append(("LIQ", 0)); return {"ok": True}

    # long from flat -> Buy 1
    c = FakeClient(0); r = execute(c, "long", "MNQ", 1, False)
    ok.append(("long from flat buys", r["ok"] and c.sent == [("Buy", 1)]))
    # long again -> idempotent, no new order
    c = FakeClient(1); r = execute(c, "long", "MNQ", 1, False)
    ok.append(("long when long is idempotent", r.get("note") == "already at target" and c.sent == []))
    # flip long->short -> Sell 2
    c = FakeClient(1); r = execute(c, "short", "MNQ", 1, False)
    ok.append(("flip long to short sells 2", c.sent == [("Sell", 2)]))
    # flat -> liquidate
    c = FakeClient(1); r = execute(c, "flat", "MNQ", 0, False)
    ok.append(("flat liquidates", c.sent == [("LIQ", 0)]))
    # bad action
    ok.append(("bad action rejected", execute(FakeClient(0), "yolo", "MNQ", 1, False)["ok"] is False))
    # qty clamp
    c = FakeClient(0); execute(c, "long", "MNQ", 99, False)
    ok.append(("qty clamped to max", c.sent == [("Buy", MAX_CONTRACTS)]))
    # halt gate
    had = os.path.exists(TC.HALT_FILE)
    if not had:
        os.makedirs(TC.RUNTIME, exist_ok=True); open(TC.HALT_FILE, "w").close()
    try:
        ok.append(("halt blocks", execute(FakeClient(0), "long", "MNQ", 1, False)["ok"] is False))
    finally:
        if not had: os.remove(TC.HALT_FILE)
    allok = all(v for _, v in ok)
    for name, v in ok:
        print(("  PASS " if v else "  FAIL ") + name)
    print("SELFTEST:", "OK" if allok else "FAILED")
    return 0 if allok else 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if cmd == "selftest":
        sys.exit(selftest())
    elif cmd == "poll":
        interval = int(os.environ.get("FP_FUT_INTERVAL", "30"))
        sys.exit(mffu_risk.poll_loop(interval=interval) or 0)
    else:
        sys.exit(serve())
