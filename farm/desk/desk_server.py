#!/usr/bin/env python3
"""Command-center desk (:8799) — MNQ / ICT, real-data-only.

Rebuilt from docs/memory/command-center-desk.md MINUS the NinjaTrader layer: it does NOT
read NT logs or propfarm_diag.txt. It reads the paper book (farm/state/farm_feed.json)
for the one 25K MNQ account and offers a read-only MNQ risk calculator and a "Morning
Plan" panel. The morning math is EXACT; the direction is a labelled SCAFFOLD, never a
prediction. Nothing here places orders. Coexists with the farm (:8790).

Routes (127.0.0.1, Host-guarded):
  GET  /              the desk (index.html)
  GET  /api/state     the MNQ book + derived buffer/progress (real data only)
  POST /api/morning   {levels, stop_points, price, risk_usd} -> computed plan
  GET  /healthz       "ok"
"""
import json
import math
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "..", "state")
PV = 2.0            # MNQ: $2 per index point per contract
TICK = 0.25
PORT = 8799


def book():
    for name in ("farm_feed.json", "farm_feed.sample.json"):
        p = os.path.join(STATE, name)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)
    return {}


def state_view():
    b = book()
    bal, start = b.get("balance"), b.get("starting_balance")
    target, floor = b.get("target"), b.get("trailing_floor")
    buffer_to_floor = (bal - floor) if isinstance(bal, (int, float)) and isinstance(floor, (int, float)) else None
    progress = None
    if all(isinstance(x, (int, float)) for x in (bal, start, target)) and target != start:
        progress = round((bal - start) / (target - start), 4)
    return {"account": b.get("account"), "instrument": b.get("instrument"),
            "plan": b.get("plan"), "balance": bal, "day_pnl": b.get("day_pnl"),
            "trades": b.get("trades"), "payouts": b.get("payouts"),
            "target": target, "trailing_floor": floor,
            "buffer_to_floor": round(buffer_to_floor, 2) if buffer_to_floor is not None else None,
            "progress_to_target": progress, "strategy": b.get("strategy"),
            "data_note": "Paper book only. No NinjaTrader live feed is attached in this build."}


def morning_plan(payload):
    """Exact ICT-style geometry from pasted levels. Direction is a labelled scaffold."""
    levels = {k: float(v) for k, v in (payload.get("levels") or {}).items()
              if _is_num(v)}
    price = _num(payload.get("price"))
    stop_points = _num(payload.get("stop_points")) or 0.0
    risk_usd = _num(payload.get("risk_usd"))

    st = state_view()
    buffer_to_floor = st["buffer_to_floor"]
    # risk budget: at most 15% of the remaining drawdown buffer (and the user's own cap)
    cap_from_buffer = round(0.15 * buffer_to_floor, 2) if buffer_to_floor else None
    budget = min([x for x in (risk_usd, cap_from_buffer) if x is not None], default=None)

    plan = {"inputs": {"price": price, "stop_points": stop_points, "risk_usd": risk_usd},
            "risk_budget_usd": budget, "cap_from_buffer_15pct": cap_from_buffer,
            "max_trades": 2, "scaffold_disclaimer":
            "Direction/zones are a mechanical SCAFFOLD from your levels, NOT a prediction."}

    # liquidity map: label each level buy-side (a high) or sell-side (a low)
    HIGHS = ("pdh", "onh", "asiah", "asia_high", "pmh", "lh", "high")
    liq = []
    for name, val in sorted(levels.items(), key=lambda kv: -kv[1]):
        side = "buy-side (resting above)" if any(h in name.lower() for h in HIGHS) else "sell-side (resting below)"
        liq.append({"level": name, "price": val, "liquidity": side})
    plan["liquidity_map"] = liq

    # equilibrium / premium-discount over the min..max of the provided levels
    if levels:
        hi, lo = max(levels.values()), min(levels.values())
        eq = round((hi + lo) / 2, 2)
        plan["range"] = {"high": hi, "low": lo, "equilibrium": eq,
                         "premium_zone": [eq, hi], "discount_zone": [lo, eq]}
        if price is not None:
            region = "premium" if price > eq else "discount" if price < eq else "equilibrium"
            plan["price_region"] = region
            # OTE 0.618-0.79 of the full range, from the near extreme
            leg = hi - lo
            if region == "discount":
                plan["ote_zone_long_scaffold"] = [round(lo + 0.5 * leg, 2), round(lo + 0.382 * leg, 2)]
                plan["bias_scaffold"] = "discount -> scaffold bias LONG toward EQ / buy-side liquidity"
            elif region == "premium":
                plan["ote_zone_short_scaffold"] = [round(hi - 0.5 * leg, 2), round(hi - 0.382 * leg, 2)]
                plan["bias_scaffold"] = "premium -> scaffold bias SHORT toward EQ / sell-side liquidity"
            else:
                plan["bias_scaffold"] = "at equilibrium -> no scaffold bias; wait for a sweep"

    # sizing: exact. contracts that keep the stop within the risk budget
    if stop_points > 0 and budget:
        risk_per_contract = stop_points * PV
        contracts = math.floor(budget / risk_per_contract) if risk_per_contract else 0
        plan["sizing"] = {"risk_per_contract_usd": round(risk_per_contract, 2),
                          "contracts": contracts,
                          "total_risk_usd": round(contracts * risk_per_contract, 2),
                          "note": f"floor(budget {budget} / ({stop_points} pts * ${PV}/pt))"}
    return plan


def _is_num(v):
    try:
        float(v); return True
    except (TypeError, ValueError):
        return False


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class Handler(BaseHTTPRequestHandler):
    server_version = "Desk/1.0"

    def _host_ok(self):
        return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost", "")

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._host_ok():
            self._send(403, {"error": "forbidden host"}); return
        if self.path in ("/", "/index.html"):
            p = os.path.join(HERE, "index.html")
            with open(p, "rb") as fh:
                self._send(200, fh.read().decode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self._send(200, state_view())
        elif self.path == "/healthz":
            self._send(200, "ok", "text/plain")
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._host_ok():
            self._send(403, {"error": "forbidden host"}); return
        if self.path == "/api/morning":
            n = int(self.headers.get("Content-Length") or 0)
            try:
                payload = json.loads(self.rfile.read(n).decode() or "{}")
            except ValueError:
                self._send(400, {"error": "bad json"}); return
            self._send(200, morning_plan(payload))
        else:
            self._send(404, {"error": "not found"})

    def log_message(self, *a):
        pass


def main(argv):
    port = int(argv[argv.index("--port") + 1]) if "--port" in argv else PORT
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Command-center desk http://127.0.0.1:{port}/")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\ndesk stopped")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    import sys
    main(sys.argv[1:])
