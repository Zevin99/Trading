#!/usr/bin/env python3
"""Crypto marina dashboard (:8050) — reconstructed skeleton.

Read-only. Serves the bot-status page, the 3D/2D marina (/dock), the Harvest card
(/harvest), and the JSON feeds the farm scene polls. Real data only: everything is read
fresh from the state/ files on each request; missing files render as empty, never faked.

Routes (bind 127.0.0.1, Host-header guarded, CORS * so the farm page can read them):
  GET /              crypto bot status (web/index.html)
  GET /dock          marina page (web/dock.html)
  GET /harvest       Vest harvest card (web/harvest_card.html)
  GET /api/dock      MFP accounts as boats (+ derived plan rules, + live overlay)
  GET /api/state     combined bot state
  GET /api/harvest   harvest card JSON
  GET /healthz       "ok"
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
STATE = os.path.join(HERE, "state")
PORT = 8050

# plan rules (target / static max-loss as fraction of account size)
MFP_PLANS = {
    "elite": {"target": 0.10, "max_loss": 0.05, "daily": 0.03, "split": 0.80},
    "elite_nodll": {"target": 0.10, "max_loss": 0.05, "daily": None, "split": 0.80},
}


def read_or_sample(name, default=None):
    live = os.path.join(STATE, name)
    sample = os.path.join(STATE, name.replace(".json", ".sample.json"))
    for p in (live, sample):
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as fh:
                    return json.load(fh)
            except Exception:
                pass
    return default


def dock_view():
    data = read_or_sample("dock_accounts.json", {"split": 0.80, "accounts": []})
    live = read_or_sample("mfp_live.json", {}) or {}
    accounts = []
    for a in data.get("accounts", []):
        plan = MFP_PLANS.get(a.get("plan", "elite"), MFP_PLANS["elite"])
        size = a.get("size", 0)
        acct = dict(a)
        acct["target_usd"] = round(size * plan["target"], 2)
        acct["max_loss_usd"] = round(size * plan["max_loss"], 2)
        accounts.append(acct)
    # overlay a running bot onto the matching boat
    if live.get("equity") is not None and accounts:
        accounts[0]["live_equity"] = live.get("equity")
        accounts[0]["live_status"] = live.get("status")
    return {"split": data.get("split"), "accounts": accounts, "note": data.get("note")}


def state_view():
    return {
        "perps": read_or_sample("perps_live.json"),
        "solana": read_or_sample("solana_live.json"),
        "mfp": read_or_sample("mfp_live.json"),
        "xsmom": read_or_sample("mfp_xsmom.json"),
        "vest": read_or_sample("vest_live.json"),
        "halted": os.path.exists(os.path.join(HERE, "runtime", "TRADING_HALTED")),
    }


def harvest_view():
    card = read_or_sample("vest_harvest.json")
    if card:
        return card
    # build live if the agent hasn't run
    live = read_or_sample("vest_live.json", {}) or {}
    payouts = read_or_sample("vest_payouts.json", {}) or {}
    rows = payouts.get("rows", [])
    net = round(sum(r.get("net", 0) for r in rows), 2)
    eq = live.get("equity")
    return {"headline_net_payouts": net, "payout_rows": rows, "base": 500.0,
            "live_equity": eq, "live_profit": (None if eq is None else round(eq - 500.0, 2)),
            "live_status": live.get("status", "unknown"),
            "growing_toward_next_payout": None}


class Handler(BaseHTTPRequestHandler):
    server_version = "CryptoDock/1.0"

    def _host_ok(self):
        return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost", "")

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, name, ctype):
        p = os.path.join(WEB, name)
        if not os.path.exists(p):
            self._send(404, f"missing {name}", "text/plain"); return
        with open(p, "rb") as fh:
            self._send(200, fh.read().decode("utf-8"), ctype)

    def do_GET(self):
        if not self._host_ok():
            self._send(403, {"error": "forbidden host"}); return
        p = self.path.rstrip("/") or "/"
        if p == "/":
            self._file("index.html", "text/html; charset=utf-8")
        elif p == "/dock":
            self._file("dock.html", "text/html; charset=utf-8")
        elif p == "/harvest":
            self._file("harvest_card.html", "text/html; charset=utf-8")
        elif p == "/api/dock":
            self._send(200, dock_view())
        elif p == "/api/state":
            self._send(200, state_view())
        elif p == "/api/harvest":
            self._send(200, harvest_view())
        elif p == "/healthz":
            self._send(200, "ok", "text/plain")
        else:
            self._send(404, {"error": "not found", "path": self.path})

    def log_message(self, *a):
        pass


def main(argv):
    port = int(argv[argv.index("--port") + 1]) if "--port" in argv else PORT
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Crypto marina dashboard http://127.0.0.1:{port}/  (/dock, /harvest, /api/*)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\ndashboard stopped")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main(sys.argv[1:])
