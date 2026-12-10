#!/usr/bin/env python3
"""MFP perps bot — My Funded Perpetuals, built against the documented REST API.

SAFE BY DEFAULT: `paper` and `plan` compute the target trades, the risk budget and the
risk-gate decision but send nothing. `run` can place real orders ONLY with a real key AND
`--live --i-understand`; otherwise it refuses.

Funded-account RISK ENFORCEMENT (this is the point of a prop bot — confirm the numbers for
YOUR plan; defaults are the Elite plan from the session notes):
  * 5.0% STATIC floor  -> flatten everything + write the kill switch (hard stop)
  * 2.5% DAILY stop    -> go flat, pause new entries for the rest of the day
  * +10% profit TARGET -> stop trading, flag the account payout-ready
Equity/PnL are tracked across loop iterations in state/mfp_session.json (start-of-account
and start-of-day anchors). In `run`, equity is read from the live account before every
decision; if it cannot be read the bot REFUSES to trade (fail-safe).
Override any threshold with env FP_FLOOR_PCT / FP_DAILY_PCT / FP_TARGET_PCT or
--floor-pct / --daily-pct / --target-pct.

Endpoints (per the notes):
  live     https://developers.myfundedperpetuals.com/v1
  sandbox  https://sandbox.myfundedperpetuals.com/v1
  auth     Authorization: Bearer <FP_API_KEY>   (host chosen by key prefix fp_live_/fp_test_)

Markets BTC/ETH, long/flat/short on a daily trend vote.

Usage:
  python mfp_bot.py paper [--loop] [--interval 120] [--equity 25000] [--offline] [--reset]  # SAFE sim
  python mfp_bot.py plan  [--markets BTC,ETH] [--equity 25000]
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
import time
import urllib.request

import farmlib as F

MIN_SIZE = {"BTC": 0.001, "ETH": 0.001}

# Funded-account risk defaults (Elite plan per notes). Confirm for your plan before live.
DEFAULT_RISK = {"floor_pct": 0.05, "daily_pct": 0.025, "target_pct": 0.10, "gross_pct": 0.12}


def risk_config(argv=None):
    """Risk thresholds as fractions of starting equity. env < CLI flags override defaults."""
    def envf(name, d):
        try:
            return float(os.environ.get(name, d))
        except (TypeError, ValueError):
            return float(d)
    cfg = {"floor_pct": envf("FP_FLOOR_PCT", DEFAULT_RISK["floor_pct"]),
           "daily_pct": envf("FP_DAILY_PCT", DEFAULT_RISK["daily_pct"]),
           "target_pct": envf("FP_TARGET_PCT", DEFAULT_RISK["target_pct"]),
           "gross_pct": envf("FP_GROSS_PCT", DEFAULT_RISK["gross_pct"])}
    if argv:
        cfg["floor_pct"] = F.arg_val(argv, "--floor-pct", cfg["floor_pct"], float)
        cfg["daily_pct"] = F.arg_val(argv, "--daily-pct", cfg["daily_pct"], float)
        cfg["target_pct"] = F.arg_val(argv, "--target-pct", cfg["target_pct"], float)
    return cfg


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


def halt_now(reason):
    """Trip the shared kill switch (farmlib.halted() watches this file)."""
    F.ensure_dirs()
    with open(F.HALT_FILE, "w", encoding="utf-8") as fh:
        fh.write(f"{F.now_iso()} mfp_bot: {reason}\n")
    return F.HALT_FILE


def _extract_equity(data):
    """Best-effort pull of account equity from an unknown-shape JSON response."""
    keys = ("equity", "accountEquity", "account_equity", "balance", "totalEquity",
            "netLiquidation", "available")
    def scan(d):
        if isinstance(d, dict):
            for k in keys:
                if k in d:
                    try:
                        return float(d[k])
                    except (TypeError, ValueError):
                        pass
            for v in d.values():
                r = scan(v)
                if r is not None:
                    return r
        elif isinstance(d, list):
            for v in d:
                r = scan(v)
                if r is not None:
                    return r
        return None
    return scan(data)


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

    def account_equity(self):
        """Live account equity, or None if it can't be read (callers must fail safe)."""
        paths = []
        if self.account_id:
            paths.append(f"/accounts/{self.account_id}")
        paths += ["/account", "/accounts"]
        for p in paths:
            try:
                data = self._call("GET", p)
            except Exception:
                continue
            eq = _extract_equity(data)
            if eq is not None:
                return eq
        return None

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


def build_plan(markets, equity, cfg=None, allow_network=True):
    cfg = cfg or DEFAULT_RISK
    floor = equity * (1 - cfg["floor_pct"])          # static floor
    daily_stop = equity * cfg["daily_pct"]           # daily stop budget
    target = equity * cfg["target_pct"]              # profit target
    legs = []
    per = equity * cfg.get("gross_pct", 0.12) / max(1, len(markets))   # low vol per the EV notes
    for m in markets:
        closes, src = F.daily_closes(m, allow_network=allow_network)
        vote = F.trend_vote(closes, 50)
        legs.append({"market": m, "vote": vote,
                     "side": "long" if vote > 0 else "short" if vote < 0 else "flat",
                     "target_notional": round(vote * per, 2), "price": closes[-1],
                     "source": src})
    return {"equity": equity, "static_floor": round(floor, 2),
            "daily_stop_usd": round(daily_stop, 2), "target_usd": round(target, 2),
            "legs": legs}


# ----------------------------------------------------------------- risk session
def load_session(equity):
    """Load (or seed) the account/day equity anchors from state/mfp_session.json."""
    sess = F.read_state("mfp_session.json")
    day = F.now_iso()[:10]
    if not isinstance(sess, dict) or "start_equity" not in sess:
        sess = {"start_equity": float(equity), "day": day,
                "day_start_equity": float(equity), "peak_equity": float(equity),
                "started": F.now_iso(), "open_legs": []}
    if sess.get("day") != day:                      # new trading day -> re-anchor daily stop
        sess["day"] = day
        sess["day_start_equity"] = float(equity)
    sess["peak_equity"] = max(float(sess.get("peak_equity", equity)), float(equity))
    sess.setdefault("open_legs", [])
    return sess


def save_session(sess):
    F.write_state("mfp_session.json", sess)


def evaluate_risk(equity, sess, cfg):
    """Decide trade / daily_stop / floor_halt / target from equity vs the anchors."""
    start = float(sess["start_equity"])
    day_start = float(sess["day_start_equity"])
    floor_level = start * (1 - cfg["floor_pct"])
    target_level = start * (1 + cfg["target_pct"])
    daily_floor = day_start - start * cfg["daily_pct"]
    if equity <= floor_level:
        action = "floor_halt"
    elif equity >= target_level:
        action = "target"
    elif equity <= daily_floor:
        action = "daily_stop"
    else:
        action = "trade"
    return {"action": action, "equity": round(equity, 2), "start_equity": round(start, 2),
            "floor_level": round(floor_level, 2), "target_level": round(target_level, 2),
            "daily_floor": round(daily_floor, 2), "pnl": round(equity - start, 2),
            "day_pnl": round(equity - day_start, 2)}


def flatten_run(client, sess):
    """Close every leg the agent last opened by submitting the opposite notional."""
    out = []
    for leg in sess.get("open_legs", []):
        try:
            out.append(client.submit(leg["market"], -float(leg["signed_notional"]), float(leg["price"])))
        except Exception as exc:
            out.append({"market": leg.get("market"), "error": str(exc)})
    sess["open_legs"] = []
    return out


# ----------------------------------------------------------------- paper simulator
PAPER_FILE = "mfp_paper.json"
PAPER_FEE = 0.0003  # 3 bps per side on traded notional


def fresh_paper(start_equity):
    return {"start_equity": float(start_equity), "realized": 0.0, "positions": {},
            "last_px": {}, "fills": 0, "price_source": None, "created": F.now_iso()}


def load_paper(start_equity):
    p = F.read_state(PAPER_FILE)
    if not isinstance(p, dict) or "start_equity" not in p:
        p = fresh_paper(start_equity)
    p.setdefault("positions", {})
    p.setdefault("last_px", {})
    return p


def paper_equity(paper):
    """(equity, unrealized) marking open positions at the last seen price."""
    unreal = 0.0
    for m, pos in paper["positions"].items():
        px = paper["last_px"].get(m, pos["entry_px"])
        unreal += pos["notional"] * (px / pos["entry_px"] - 1.0)
    return paper["start_equity"] + paper["realized"] + unreal, unreal


def paper_mark(paper, markets, allow_network=True):
    """Refresh last_px for every market we hold or might trade."""
    for m in sorted(set(list(markets) + list(paper["positions"].keys()))):
        px, src = F.spot_price(m, last=paper["last_px"].get(m), allow_network=allow_network)
        paper["last_px"][m] = px
        paper["price_source"] = src


def paper_target(paper, market, target_notional, price):
    """Move a position toward target signed notional; realize the old leg, book commission."""
    pos = paper["positions"].get(market)
    cur = pos["notional"] if pos else 0.0
    if abs(target_notional - cur) < 1e-9:
        return
    if pos:  # realize the existing leg at the mark before re-entering
        paper["realized"] += pos["notional"] * (price / pos["entry_px"] - 1.0)
    paper["realized"] -= abs(target_notional - cur) * PAPER_FEE
    paper["fills"] += 1
    if abs(target_notional) < 1e-9:
        paper["positions"].pop(market, None)
    else:
        paper["positions"][market] = {"notional": round(target_notional, 2), "entry_px": price}


def paper_flatten(paper):
    """Realize and close every open position at the last mark."""
    for m, pos in list(paper["positions"].items()):
        px = paper["last_px"].get(m, pos["entry_px"])
        paper["realized"] += pos["notional"] * (px / pos["entry_px"] - 1.0)
        paper["fills"] += 1
    paper["positions"] = {}


def cmd_plan(argv):
    cfg = risk_config(argv)
    markets = F.arg_val(argv, "--markets", "BTC,ETH").upper().split(",")
    equity = F.arg_val(argv, "--equity", 25000.0, float)
    plan = build_plan(markets, equity, cfg)
    F.write_state("mfp_live.json", {"status": "plan", **plan})
    print(json.dumps(plan, indent=2))
    return 0


def cmd_selftest(argv):
    cfg = DEFAULT_RISK
    plan = build_plan(["BTC", "ETH"], 25000.0, cfg)
    sess = {"start_equity": 25000.0, "day_start_equity": 25000.0}
    checks = [
        ("plan has 2 legs", len(plan["legs"]) == 2),
        ("floor is 95% of equity", abs(plan["static_floor"] - 23750.0) < 1e-6),
        ("target is 10%", abs(plan["target_usd"] - 2500.0) < 1e-6),
        ("daily stop is 2.5%", abs(plan["daily_stop_usd"] - 625.0) < 1e-6),
        ("votes in {-1,0,1}", all(l["vote"] in (-1, 0, 1) for l in plan["legs"])),
        ("sandbox base by test prefix", _base("fp_test_x").startswith("https://sandbox")),
        ("live base by live prefix", _base("fp_live_x").startswith("https://developers")),
        ("risk normal -> trade", evaluate_risk(25000.0, sess, cfg)["action"] == "trade"),
        ("risk -2.8% day -> daily_stop", evaluate_risk(24300.0, sess, cfg)["action"] == "daily_stop"),
        ("risk -5.2% -> floor_halt", evaluate_risk(23700.0, sess, cfg)["action"] == "floor_halt"),
        ("risk +10.4% -> target", evaluate_risk(27600.0, sess, cfg)["action"] == "target"),
        ("floor beats daily at deep loss", evaluate_risk(23000.0, sess, cfg)["action"] == "floor_halt"),
        ("extract_equity reads nested", _extract_equity({"data": {"balance": "123.5"}}) == 123.5),
    ]
    # paper simulator math (deterministic: prices injected, no network)
    pp = fresh_paper(25000.0)
    pp["last_px"]["BTC"] = 100.0
    paper_target(pp, "BTC", 1000.0, 100.0)                 # long $1000 @100
    pp["last_px"]["BTC"] = 110.0                            # +10% move
    eq, unreal = paper_equity(pp)
    checks.append(("paper long marks +10% -> +100 unreal", abs(unreal - 100.0) < 1e-6))
    checks.append(("paper equity = start + unreal - fee",
                   abs(eq - (25000.0 + 100.0 - 1000.0 * PAPER_FEE)) < 1e-6))
    paper_flatten(pp)                                       # realize the +100
    eq2, unreal2 = paper_equity(pp)
    checks.append(("paper flatten realizes, no open pos",
                   not pp["positions"] and abs(unreal2) < 1e-9 and abs(eq2 - eq) < 1e-6))
    ps = fresh_paper(1000.0)
    ps["last_px"]["ETH"] = 50.0
    paper_target(ps, "ETH", -500.0, 50.0)                  # short $500 @50
    ps["last_px"]["ETH"] = 45.0                             # -10% move -> short profits
    _, us = paper_equity(ps)
    checks.append(("paper short profits when price falls", abs(us - 50.0) < 1e-6))
    ok = sum(c[1] for c in checks)
    for name, good in checks:
        print(f"  [{'PASS' if good else 'FAIL'}] {name}")
    print(f"{ok}/{len(checks)} selftest checks passed")
    return 0 if ok == len(checks) else 1


def cmd_paper(argv):
    """SAFE paper simulator: holds positions, marks them to live (or synthetic) spot each
    tick, moves a simulated equity, and enforces the same risk gates as live. Places NOTHING.

    --equity seeds the starting balance; --offline forces synthetic prices (no network);
    --reset clears the sim and the session anchors. The moving equity is logged to the
    chart (mfp_equity.jsonl) and gated by the floor / daily-stop / target rules."""
    cfg = risk_config(argv)
    markets = F.arg_val(argv, "--markets", "BTC,ETH").upper().split(",")
    start_equity = F.arg_val(argv, "--equity", 25000.0, float)
    interval = F.arg_val(argv, "--interval", 120, int)
    loop = "--loop" in argv
    allow_net = "--offline" not in argv
    if "--reset" in argv:
        save_session({})
        F.write_state(PAPER_FILE, fresh_paper(start_equity))
    while True:
        paper = load_paper(start_equity)
        if F.halted():                              # kill switch: flatten the sim, idle
            paper_flatten(paper)
            F.write_state(PAPER_FILE, paper)
            F.write_state("mfp_live.json", {"status": "halted", "note": "kill switch present",
                                            "updated": F.now_iso()})
            print(f"[{F.now_iso()}] HALTED — paper sim flat and idle.")
        else:
            paper_mark(paper, markets, allow_network=allow_net)
            equity, _ = paper_equity(paper)
            sess = load_session(equity)
            risk = evaluate_risk(equity, sess, cfg)
            plan = build_plan(markets, start_equity, cfg, allow_network=allow_net)   # size off the starting budget
            status = "paper" if risk["action"] == "trade" else risk["action"]
            if risk["action"] == "trade":
                for leg in plan["legs"]:
                    paper_target(paper, leg["market"], leg["target_notional"],
                                 paper["last_px"][leg["market"]])
            else:                                   # gate tripped -> flatten, show flat
                paper_flatten(paper)
                for leg in plan["legs"]:
                    leg["side"] = "flat"
                    leg["target_notional"] = 0.0
            equity, unreal = paper_equity(paper)    # re-mark after fills
            risk = evaluate_risk(equity, sess, cfg)
            save_session(sess)
            F.write_state(PAPER_FILE, paper)
            book = {"positions": paper["positions"], "unrealized": round(unreal, 2),
                    "realized": round(paper["realized"], 2), "fills": paper["fills"],
                    "price_source": paper["price_source"]}
            F.write_state("mfp_live.json", {"status": status, "updated": F.now_iso(),
                                            "risk": risk, "paper": book, **plan})
            F.append_history("mfp_equity.jsonl", {"t": F.now_iso(), "equity": risk["equity"],
                                                  "pnl": risk["pnl"], "day_pnl": risk["day_pnl"],
                                                  "status": status})
            legs = " ".join(f"{l['market']}:{l['side']}" for l in plan["legs"])
            print(f"[{F.now_iso()}] {status} {legs} equity={equity:.2f} "
                  f"pnl={risk['pnl']:+.2f} day={risk['day_pnl']:+.2f} "
                  f"(real {paper['realized']:+.2f} / unreal {unreal:+.2f}, "
                  f"{paper['price_source']})")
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
    if F.halted():
        print("HALTED (runtime/TRADING_HALTED present) — refusing to trade.")
        return 2
    cfg = risk_config(argv)
    markets = F.arg_val(argv, "--markets", "BTC,ETH").upper().split(",")
    client = MFPClient(key, account_id)

    equity = client.account_equity()
    if equity is None:
        print("refused: could not read live account equity from the MFP API "
              "(account endpoint unverified). Nothing sent.")
        return 2
    sess = load_session(equity)
    risk = evaluate_risk(equity, sess, cfg)

    if risk["action"] != "trade":                   # enforce the funded-account rules
        flat = flatten_run(client, sess)
        if risk["action"] == "floor_halt":
            halt_now("5% static floor breached — flattened and halted")
        save_session(sess)
        F.write_state("mfp_live.json", {"status": risk["action"], "updated": F.now_iso(),
                                        "risk": risk, "flattened": flat})
        print(json.dumps({"action": risk["action"], "risk": risk, "flattened": flat}, indent=2))
        return 0

    plan = build_plan(markets, equity, cfg)
    results, open_legs = [], []
    for leg in plan["legs"]:
        if leg["target_notional"] == 0:
            continue
        try:
            results.append(client.submit(leg["market"], leg["target_notional"], leg["price"]))
            open_legs.append({"market": leg["market"], "signed_notional": leg["target_notional"],
                              "price": leg["price"]})
        except Exception as exc:
            results.append({"market": leg["market"], "error": str(exc)})
    sess["open_legs"] = open_legs
    save_session(sess)
    print(json.dumps({"submitted": results, "risk": risk}, indent=2))
    F.write_state("mfp_live.json", {"status": "live", "risk": risk, **plan, "submitted": results})
    return 0


def main(argv):
    cmd = argv[0] if argv else "paper"
    handlers = {"paper": cmd_paper, "plan": cmd_plan, "selftest": cmd_selftest, "run": cmd_run}
    return handlers.get(cmd, lambda a: print(__doc__))(argv[1:] if cmd in handlers else argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
