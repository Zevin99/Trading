#!/usr/bin/env python3
"""MFP perps bot — My Funded Perpetuals, built against the documented REST API.

Reconstructed skeleton from the session notes. SAFE BY DEFAULT: `plan` computes and
prints the target trades and the risk budget but sends nothing. `run` can place real
orders ONLY with a real key AND `--live --i-understand`; otherwise it refuses.

Endpoints (per the notes):
  live     https://developers.myfundedperpetuals.com/v1
  sandbox  https://sandbox.myfundedperpetuals.com/v1
  auth     Authorization: Bearer <FP_API_KEY>   (host chosen by key prefix fp_live_/fp_test_)

Risk guards (Elite plan): 5% STATIC floor (flatten+halt), 2.5% daily stop (inside 3%),
+10% target. Markets BTC/ETH, long/flat/short on a daily trend vote.

Usage:
  python mfp_bot.py paper [--loop] [--interval 120]    # SAFE: no key, writes mfp_live.json
  python mfp_bot.py plan [--markets BTC,ETH] [--equity 25000]
  python mfp_bot.py selftest
  python mfp_bot.py run --live --i-understand          # needs an MFP key (see below)

Credentials (NEVER in chat or git) come from the LOCAL environment only:
  FP_CREDS_FILE  path to a gitignored JSON {"api_key":"fp_test_…","account_id":"…"}
  or env vars    FP_API_KEY (fp_live_… / fp_test_…), FP_ACCOUNT_ID
A fp_test_ key routes to the sandbox host; fp_live_ to the live host.
"""
import json
import os
import sys
import urllib.request

import farmlib as F

MIN_SIZE = {"BTC": 0.001, "ETH": 0.001}


def _base(key):
    if key.startswith("fp_test_"):
        return "https://sandbox.myfundedperpetuals.com/v1"
    return "https://developers.myfundedperpetuals.com/v1"


def load_key():
    """Return (api_key, account_id) from a local gitignored file or env. Never logged."""
    path = os.environ.get("FP_CREDS_FILE")
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                c = json.load(fh)
            return (str(c.get("api_key", "")).strip(), c.get("account_id"))
        except Exception:
            pass
    return (os.environ.get("FP_API_KEY", "").strip(), os.environ.get("FP_ACCOUNT_ID"))


class MFPClient:
    def __init__(self, key, account_id=None):
        self.key = key
        self.base = _base(key)
        self.account_id = account_id

    def _call(self, method, path, body=None, timeout=15):
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"content-type": "application/json",
                     "authorization": f"Bearer {self.key}"},
            method=method)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def submit(self, market, signed_notional, price):
        side = "buy" if signed_notional > 0 else "sell"
        qty = round(abs(signed_notional) / price, 6)
        if qty < MIN_SIZE.get(market, 0.001):
            return {"skipped": "below min size", "market": market, "qty": qty}
        body = {"market": {"exchange": "binance", "symbol": f"{market}USDT"},
                "side": side, "type": "market", "quantity": qty}
        if self.account_id:
            body["account_id"] = self.account_id
        return self._call("POST", "/orders", body)


def build_plan(markets, equity):
    floor = equity * 0.95          # 5% static floor
    daily_stop = equity * 0.025    # 2.5% daily stop (inside the 3% rule)
    target = equity * 0.10         # +10% target
    legs = []
    per = equity * 0.12 / max(1, len(markets))   # low vol per the EV notes
    for m in markets:
        closes, src = F.daily_closes(m)
        vote = F.trend_vote(closes, 50)
        legs.append({"market": m, "vote": vote,
                     "side": "long" if vote > 0 else "short" if vote < 0 else "flat",
                     "target_notional": round(vote * per, 2), "price": closes[-1],
                     "source": src})
    return {"equity": equity, "static_floor": round(floor, 2),
            "daily_stop_usd": round(daily_stop, 2), "target_usd": round(target, 2),
            "legs": legs}


def cmd_plan(argv):
    markets = F.arg_val(argv, "--markets", "BTC,ETH").upper().split(",")
    equity = F.arg_val(argv, "--equity", 25000.0, float)
    plan = build_plan(markets, equity)
    F.write_state("mfp_live.json", {"status": "plan", **plan})
    print(json.dumps(plan, indent=2))
    return 0


def cmd_selftest(argv):
    plan = build_plan(["BTC", "ETH"], 25000.0)
    checks = [
        ("plan has 2 legs", len(plan["legs"]) == 2),
        ("floor is 95% of equity", abs(plan["static_floor"] - 23750.0) < 1e-6),
        ("target is 10%", abs(plan["target_usd"] - 2500.0) < 1e-6),
        ("votes in {-1,0,1}", all(l["vote"] in (-1, 0, 1) for l in plan["legs"])),
        ("sandbox base by test prefix", _base("fp_test_x").startswith("https://sandbox")),
        ("live base by live prefix", _base("fp_live_x").startswith("https://developers")),
    ]
    ok = sum(c[1] for c in checks)
    for name, good in checks:
        print(f"  [{'PASS' if good else 'FAIL'}] {name}")
    print(f"{ok}/{len(checks)} selftest checks passed")
    return 0 if ok == len(checks) else 1


def cmd_paper(argv):
    """Safe farm mode: compute the plan and publish mfp_live.json; place NOTHING."""
    import time
    markets = F.arg_val(argv, "--markets", "BTC,ETH").upper().split(",")
    equity = F.arg_val(argv, "--equity", 25000.0, float)
    interval = F.arg_val(argv, "--interval", 120, int)
    loop = "--loop" in argv
    while True:
        if F.halted():
            F.write_state("mfp_live.json", {"status": "halted", "note": "kill switch present", "updated": F.now_iso()})
            print(f"[{F.now_iso()}] HALTED — paper loop idle.")
        else:
            plan = build_plan(markets, equity)
            F.write_state("mfp_live.json", {"status": "paper", "updated": F.now_iso(), **plan})
            legs = " ".join(f"{l['market']}:{l['side']}" for l in plan["legs"])
            print(f"[{F.now_iso()}] paper {legs} equity={equity:.0f}")
        if not loop or F.halted():
            break
        time.sleep(interval)
    return 0


def cmd_run(argv):
    if not F.live_confirmed(argv):
        print("refused: run/live needs BOTH --live and --i-understand. Nothing sent.")
        return 2
    key, account_id = load_key()
    if not key:
        print("refused: no MFP API key (set FP_API_KEY or FP_CREDS_FILE). Nothing sent.")
        return 2
    markets = F.arg_val(argv, "--markets", "BTC,ETH").upper().split(",")
    equity = F.arg_val(argv, "--equity", 25000.0, float)
    if F.halted():
        print("HALTED (runtime/TRADING_HALTED present) — refusing to trade.")
        return 2
    client = MFPClient(key, account_id)
    plan = build_plan(markets, equity)
    results = []
    for leg in plan["legs"]:
        if leg["target_notional"] == 0:
            continue
        try:
            results.append(client.submit(leg["market"], leg["target_notional"], leg["price"]))
        except Exception as exc:
            results.append({"market": leg["market"], "error": str(exc)})
    print(json.dumps({"submitted": results}, indent=2))
    F.write_state("mfp_live.json", {"status": "live", **plan, "submitted": results})
    return 0


def main(argv):
    cmd = argv[0] if argv else "paper"
    handlers = {"paper": cmd_paper, "plan": cmd_plan, "selftest": cmd_selftest, "run": cmd_run}
    return handlers.get(cmd, lambda a: print(__doc__))(argv[1:] if cmd in handlers else argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
