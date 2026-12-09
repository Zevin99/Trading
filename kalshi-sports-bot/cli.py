#!/usr/bin/env python3
"""Kalshi sports bot CLI (reconstructed skeleton).

De-vig sports strategy: compare the Kalshi price to the no-vig book consensus (The Odds
API) and trade the gap. PAPER by default; a live order requires mode live + env
LIVE_TRADING_ENABLED=true + the kill switch clear + real keys.

Commands:
  health                 config + key presence + a public Kalshi ping
  config                 print the loaded config
  discover               list candidate series tickers per enabled sport (public)
  odds <sport>           print the no-vig consensus for a sport (needs ODDS_API_KEY)
  markets [--series X]   list open markets (public)
  scan [--demo]          compute edges now; write runtime/last_scan.json
  run  [--mode paper|live] [--demo]   scan + record paper orders (live is gated)
  settle                 fetch results for open paper orders, score the ledger
  measure | edge         realized edge / P&L / ROI / Brier (forward-only guarded)
  orders                 show the paper ledger
  kill | resume          trip / clear the kill switch (runtime/TRADING_HALTED)
  farm [--port 8060]     serve the read-only /api/kalshi feed for the 3D farm

Env: ODDS_API_KEY, KALSHI_ACCESS_KEY, KALSHI_PRIVATE_KEY_PATH, LIVE_TRADING_ENABLED
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kalshi_sports_bot import config, engine, farm_feed  # noqa: E402
from kalshi_sports_bot.kalshi_client import KalshiClient, KalshiError  # noqa: E402
from kalshi_sports_bot import odds as oddsmod  # noqa: E402


def _arg(argv, flag, default=None):
    return argv[argv.index(flag) + 1] if flag in argv and argv.index(flag) + 1 < len(argv) else default


def cmd_health(cfg, argv):
    print("mode:", cfg.get("mode"))
    print("kalshi env:", config.env(cfg, "kalshi.env"))
    print("ODDS_API_KEY:", "set" if os.environ.get("ODDS_API_KEY") else "MISSING")
    print("KALSHI_ACCESS_KEY:", "set" if os.environ.get("KALSHI_ACCESS_KEY") else "MISSING")
    print("kill switch:", "SET (halted)" if engine.halted() else "clear")
    try:
        print("kalshi ping:", json.dumps(KalshiClient(cfg).ping()))
    except KalshiError as exc:
        print("kalshi ping: unreachable —", exc)


def cmd_config(cfg, argv):
    print(json.dumps(cfg, indent=2))


def cmd_discover(cfg, argv):
    for sp in config.enabled_sports(cfg):
        print(f"  {sp['key']:12s} candidate series: {sp.get('series')}")
    print("\n(Run `markets --series <TICKER>` on your account to confirm which resolve, "
          "then extend config aliases.)")


def cmd_odds(cfg, argv):
    if not argv:
        print("usage: cli.py odds <sport-key>"); return
    cons = oddsmod.consensus(argv[0], cfg)
    print("no ODDS_API_KEY or no data (edge not computable)" if cons is None
          else json.dumps(cons, indent=2))


def cmd_markets(cfg, argv):
    try:
        resp = KalshiClient(cfg).markets(series_ticker=_arg(argv, "--series"))
    except KalshiError as exc:
        print("unreachable:", exc); return
    for m in resp.get("markets", [])[:40]:
        print(f"  {m.get('ticker'):28s} yes_ask={m.get('yes_ask')}  {m.get('yes_sub_title') or m.get('title')}")


def cmd_scan(cfg, argv):
    print(json.dumps(engine.scan(cfg, demo="--demo" in argv), indent=2))


def cmd_run(cfg, argv):
    mode = _arg(argv, "--mode", cfg.get("mode", "paper"))
    print(json.dumps(engine.run(cfg, mode=mode, demo="--demo" in argv), indent=2))


def cmd_settle(cfg, argv):
    print(json.dumps(engine.settle(cfg), indent=2))


def cmd_measure(cfg, argv):
    print(json.dumps(engine.measure(cfg), indent=2))


def cmd_orders(cfg, argv):
    conn = engine.ensure()
    rows = conn.execute("SELECT id,ts,sport,ticker,side,kalshi_price,edge,status,result,pnl "
                        "FROM orders ORDER BY id DESC LIMIT 40").fetchall()
    conn.close()
    if not rows:
        print("(ledger empty)"); return
    for r in rows:
        print(f"  #{r[0]} {r[1]} {r[2]:10s} {r[3]:24s} {r[4]} @ {r[5]} edge {r[6]} "
              f"[{r[7]}] result={r[8]} pnl={r[9]}")


def cmd_kill(cfg, argv):
    print(engine.kill())


def cmd_resume(cfg, argv):
    print(engine.resume())


def cmd_farm(cfg, argv):
    farm_feed.serve(cfg, port=int(_arg(argv, "--port", 8060)))


COMMANDS = {"health": cmd_health, "config": cmd_config, "discover": cmd_discover,
            "odds": cmd_odds, "markets": cmd_markets, "scan": cmd_scan, "run": cmd_run,
            "settle": cmd_settle, "measure": cmd_measure, "edge": cmd_measure,
            "orders": cmd_orders, "kill": cmd_kill, "resume": cmd_resume, "farm": cmd_farm}


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__); return
    cfg = config.load()
    fn = COMMANDS.get(argv[0])
    if not fn:
        print("unknown command:", argv[0]); print(__doc__); return
    fn(cfg, argv[1:])


if __name__ == "__main__":
    main(sys.argv[1:])
