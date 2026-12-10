#!/usr/bin/env python3
"""MNQ day-trade runner — the day-trader skills, narrowed to one instrument.

Micro E-mini Nasdaq-100 futures (MNQ, CME). The day-trader pack's signal skills
(entry, exit) are symbol-agnostic and run on MNQ straight away; its Time Machine
engine is reused here for the odds. The pack's budget / risk / broker skills are
equity-shaped (whole shares, cash position caps, Alpaca) and do NOT fit a futures
contract, so this module replaces them with MNQ contract math and Topstep-style
risk, aligned with the farm's 50K combine (trailing drawdown, daily-loss stop,
the runtime/TRADING_HALTED kill switch).

  MNQ: $2.00 per index point, minimum tick 0.25 pt = $0.50.

Nothing here places an order. Futures route through Topstep / Tradovate by hand;
paper is the default and the kill switch is honoured.

Subcommands
  signal   run the opening-range-breakout entry timer on MNQ (reuses entry.py)
  plan     build the stop/target plan (reuses exit.py)              -> trader/plan.json
  odds     replay the plan: Monte Carlo + history (reuses the Time Machine engine)
  size     size it in MNQ contracts against your max loss + Topstep -> trader/mnq_order.json
  run      signal -> plan -> odds -> size, in one go

Usage
  python3 mnq.py signal [--now "2026-12-10 10:15"] [--level N]
  python3 mnq.py plan   --entry N --or-high N --or-low N [--target 2R]
  python3 mnq.py odds   [--plan trader/plan.json] [--offline DIR]
  python3 mnq.py size   [--plan trader/plan.json] [--json]
  python3 mnq.py run    [--now ...] [--plan-ahead --entry N --or-high N --or-low N]
"""
import argparse
import datetime
import importlib.util
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(SKILLS))  # .claude/skills -> repo root
DEFAULT_CFG = os.path.join(HERE, "mnq.config.json")


class MNQError(Exception):
    pass


# ---------------------------------------------------------------- config / paths

def repo_path(*parts):
    return os.path.join(REPO, *parts)


def load_cfg(path=None):
    path = path or os.environ.get("MNQ_CONFIG") or repo_path("trader", "mnq.config.json")
    if not os.path.exists(path):
        path = DEFAULT_CFG
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_plan(path):
    if not os.path.exists(path):
        raise MNQError("no plan at %s — run `mnq.py plan` (or `signal` then `plan`) first" % path)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_tm():
    """Import the vendored Time Machine as a module, to reuse its replay engine."""
    tm_path = os.path.join(SKILLS, "trader-timemachine", "timemachine.py")
    if not os.path.exists(tm_path):
        raise MNQError("trader-timemachine not found next to this skill (%s)" % tm_path)
    spec = importlib.util.spec_from_file_location("tm_engine", tm_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- futures helpers

def round_to_tick(x, tick, direction):
    """Round price x to the contract tick. direction -1 = down, +1 = up, 0 = nearest."""
    q = x / tick
    n = math.floor(q) if direction < 0 else math.ceil(q) if direction > 0 else round(q)
    return round(n * tick, 10)


def normalize_futures_plan(raw, tm):
    """Like the Time Machine's normalize_plan but allows a futures symbol (MNQ=F, NQ=F).

    Reuses the engine's own number / date / bar checks so the replay stays identical."""
    sym = str(raw.get("symbol") or "").strip().upper()
    if not sym:
        raise MNQError("the plan has no symbol")
    # hand the engine a placeholder ticker so its regex passes, then restore the
    # real futures symbol (the engine only uses it for the Yahoo URL + messages).
    tmp = dict(raw, symbol="MNQ")
    plan = tm.normalize_plan(tmp, src="mnq")
    plan["symbol"] = sym
    return plan


# ---------------------------------------------------------------- kill switch

def halted(cfg):
    hf = repo_path(cfg.get("halt_file", "runtime/TRADING_HALTED"))
    return hf if os.path.exists(hf) else None


# ---------------------------------------------------------------- account state

def account_state(cfg):
    """Topstep headroom from the farm's state file, if present, else from config."""
    acct = cfg.get("account", {})
    size = float(acct.get("size", 50000))
    tdd = float(acct.get("trailing_drawdown", 2000))
    state = {"source": "config", "balance": size, "high_water": size,
             "trailing_floor": size - tdd, "day_pnl": 0.0}
    sf = acct.get("state_file")
    if sf:
        p = repo_path(sf)
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as fh:
                    d = json.load(fh)
                feed = d.get("MNQ", d) if isinstance(d, dict) else {}
                for k in ("balance", "high_water", "trailing_floor", "day_pnl"):
                    if feed.get(k) is not None:
                        state[k] = float(feed[k])
                state["source"] = sf
            except (OSError, ValueError, TypeError):
                pass
    state["floor_headroom"] = round(state["balance"] - state["trailing_floor"], 2)
    return state


# ---------------------------------------------------------------- size + risk

def size_order(plan, cfg, state):
    pv = float(cfg["point_value"])
    tick = float(cfg["tick"])
    side = plan.get("side", "buy")
    long = side == "buy"
    entry = float(plan["entry"])
    stop = round_to_tick(float(plan["stop"]), tick, -1 if long else +1)
    target = round_to_tick(float(plan["target"]), tick, +1 if long else -1)

    risk_pts = (entry - stop) if long else (stop - entry)
    reward_pts = (target - entry) if long else (entry - target)
    blocks, notes = [], []
    if risk_pts <= 0:
        raise MNQError("stop is on the wrong side of entry (entry %.2f, stop %.2f)" % (entry, stop))

    risk_per = risk_pts * pv            # $ risk per contract at the stop
    reward_per = reward_pts * pv
    rr = round(reward_pts / risk_pts, 2) if risk_pts else 0.0

    max_loss = float(cfg["max_loss_per_trade_usd"])
    max_ct = int(cfg["max_contracts"])
    by_loss = math.floor(max_loss / risk_per) if risk_per > 0 else 0

    # daily-loss headroom (soft discipline limit) and Topstep trailing floor (hard)
    day_pnl = float(state.get("day_pnl", 0.0))
    daily_cap = float(cfg.get("max_daily_loss_usd", 1e9))
    daily_left = max(0.0, daily_cap + min(0.0, day_pnl))   # a loss so far eats into it
    by_daily = math.floor(daily_left / risk_per) if risk_per > 0 else 0
    floor_room = float(state.get("floor_headroom", 1e9))
    by_floor = math.floor(floor_room / risk_per) if risk_per > 0 else 0

    limits = {"max loss / trade": by_loss, "max contracts": max_ct,
              "daily loss left": by_daily, "trailing floor": by_floor}
    contracts = max(0, min(limits.values()))
    decided_by = [k for k, v in limits.items() if v == contracts]

    if contracts == 0:
        blocks.append("stop is too far for the risk limits — 0 contracts (%s)"
                      % ", ".join("%s %s" % (k, v) for k, v in limits.items()))
    if rr < float(cfg.get("min_reward_risk", 1.0)):
        blocks.append("reward:risk %.2f below the %.2f minimum" % (rr, cfg["min_reward_risk"]))

    # entry-window / flat-by are advisory for a plan-ahead (no fill time yet)
    if plan.get("entry_time"):
        notes.append("entry at %s; flat by %s ET, win or lose" % (plan["entry_time"], cfg.get("flat_by")))

    order = {
        "created_by": "mnq-daytrade",
        "created_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "symbol": plan["symbol"], "contract": "MNQ (Micro E-mini Nasdaq-100)",
        "side": side, "date": plan.get("date"),
        "entry": round(entry, 2), "stop": stop, "target": target,
        "risk_points": round(risk_pts, 2), "reward_points": round(reward_pts, 2),
        "point_value": pv, "reward_risk": rr,
        "contracts": contracts, "decided_by": decided_by,
        "risk_per_contract_usd": round(risk_per, 2), "reward_per_contract_usd": round(reward_per, 2),
        "total_risk_usd": round(risk_per * contracts, 2),
        "total_reward_usd": round(reward_per * contracts, 2),
        "limits_contracts": limits, "account": state,
        "paper": bool(cfg.get("paper", True)), "route": cfg.get("route"),
        "status": "BLOCK" if blocks else ("READY" if contracts > 0 else "BLOCK"),
        "blocks": blocks, "notes": notes,
    }
    return order


def ticket_text(o):
    L = []
    L.append("MNQ day-trade ticket — %s %s, %s" % (o["symbol"], o["side"].upper(), o.get("date")))
    L.append("  Contracts   %d   (limited by: %s)" % (o["contracts"], ", ".join(o["decided_by"])))
    L.append("  Entry       %.2f" % o["entry"])
    L.append("  Stop        %.2f   (%.2f pts = $%.2f / contract)" %
             (o["stop"], o["risk_points"], o["risk_per_contract_usd"]))
    L.append("  Target      %.2f   (%.2f pts = $%.2f / contract, %.2fR)" %
             (o["target"], o["reward_points"], o["reward_per_contract_usd"], o["reward_risk"]))
    L.append("  At the stop you lose  $%.2f   |   at the target you make  $%.2f"
             % (o["total_risk_usd"], o["total_reward_usd"]))
    a = o["account"]
    L.append("  Account     bal $%.0f, trailing floor $%.0f (room $%.0f) [%s]"
             % (a.get("balance", 0), a.get("trailing_floor", 0), a.get("floor_headroom", 0), a.get("source")))
    for n in o.get("notes", []):
        L.append("  note: " + n)
    for b in o.get("blocks", []):
        L.append("  BLOCK: " + b)
    L.append("  %s" % ("PAPER" if o["paper"] else "LIVE"))
    L.append("  Route: %s" % o.get("route"))
    L.append("  Status: %s" % o["status"])
    L.append("  Nothing was placed. Day-trade futures go through Topstep / Tradovate by hand,")
    L.append("  only after you decide, and never while runtime/TRADING_HALTED exists.")
    return "\n".join(L)


# ---------------------------------------------------------------- subcommands

def cmd_signal(args):
    cfg = load_cfg(args.config)
    entry_py = os.path.join(SKILLS, "trader-entry", "entry.py")
    sym = args.symbol or cfg["symbol"]
    cmd = [sys.executable, entry_py, "check", sym, "--setup", args.setup]
    if args.level is not None:
        cmd += ["--level", str(args.level)]
    if args.now:
        cmd += ["--now", args.now]
    if args.offline:
        cmd += ["--offline", args.offline]
    return subprocess.call(cmd)


def cmd_plan(args):
    cfg = load_cfg(args.config)
    exit_py = os.path.join(SKILLS, "trader-exit", "exit.py")
    sym = args.symbol or cfg["symbol"]
    cmd = [sys.executable, exit_py, "plan", "--symbol", sym, "--setup", "orb",
           "--target", args.target, "--flat-by", cfg.get("flat_by", "15:55"),
           "--or-minutes", str(cfg.get("or_minutes", 15)), "--write", repo_path("trader", "plan.json")]
    if args.entry is not None:
        cmd += ["--entry", str(args.entry)]
    if args.or_high is not None:
        cmd += ["--or-high", str(args.or_high)]
    if args.or_low is not None:
        cmd += ["--or-low", str(args.or_low)]
    if args.now:
        cmd += ["--now", args.now]
    if args.offline:
        cmd += ["--offline", args.offline]
    return subprocess.call(cmd)


def cmd_odds(args):
    tm = load_tm()
    cfg = load_cfg(args.config)
    plan_raw = load_plan(args.plan)
    if plan_raw.get("entry_bar") is None and not plan_raw.get("entry_time"):
        raise MNQError("the plan has no entry bar yet — the odds need a real fill time.\n"
                       "Run `mnq.py signal` during the session so entry.py records the breakout bar,\n"
                       "or pass a backtested day with --now and a triggered plan.")
    plan = normalize_futures_plan(plan_raw, tm)
    sym = plan["symbol"]
    now_utc = tm.parse_now(args.now) if args.now else datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    if args.offline:
        text = tm.read_offline(args.offline, sym)
    else:
        text = tm.fetch_chart(sym)
    doc = tm.time_machine(text, plan, now_utc, replays=args.replays, seed=args.seed)
    rep = tm.report(doc)
    print(rep if isinstance(rep, str) else "\n".join(rep))
    out = repo_path("trader", "mnq_timemachine.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    print("Wrote %s" % out)
    return 0


def cmd_size(args):
    cfg = load_cfg(args.config)
    plan = load_plan(args.plan)
    state = account_state(cfg)
    order = size_order(plan, cfg, state)
    hf = halted(cfg)
    if hf:
        order["status"] = "BLOCK"
        order["blocks"] = ["kill switch is on (%s) — trading halted" % os.path.relpath(hf, REPO)] + order["blocks"]
    if args.json:
        print(json.dumps(order, indent=2))
    else:
        print(ticket_text(order))
    out = repo_path("trader", "mnq_order.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(order, fh, indent=2)
    if not args.json:
        print("Wrote %s" % out)
    return 0 if order["status"] != "ERROR" else 1


def cmd_run(args):
    cfg = load_cfg(args.config)
    print("== MNQ day-trade (%s) ==" % cfg["symbol"])
    hf = halted(cfg)
    if hf:
        print("Kill switch on (%s). Stopping." % os.path.relpath(hf, REPO))
        return 0
    if args.plan_ahead:
        print("\n-- plan (ahead) --")
        if cmd_plan(args) != 0:
            return 1
    else:
        print("\n-- signal --")
        cmd_signal(args)
        print("\n-- plan --")
        if cmd_plan(args) != 0:
            return 1
    print("\n-- odds --")
    try:
        cmd_odds(args)
    except tm_or_mnq_error() as e:
        print("odds skipped: %s" % e)
    print("\n-- size --")
    return cmd_size(args)


def tm_or_mnq_error():
    try:
        tm = load_tm()
        return (MNQError, tm.TMError)
    except Exception:
        return (MNQError,)


# ---------------------------------------------------------------- cli

def build_parser():
    p = argparse.ArgumentParser(description="MNQ day-trade runner (paper by default; never places an order)")
    p.add_argument("--config", help="path to mnq.config.json")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--symbol")
        sp.add_argument("--now")
        sp.add_argument("--offline")
        sp.add_argument("--config")

    s = sub.add_parser("signal", help="opening-range-breakout entry timer on MNQ")
    common(s); s.add_argument("--setup", default="orb"); s.add_argument("--level", type=float)
    s.set_defaults(func=cmd_signal)

    s = sub.add_parser("plan", help="stop/target plan on MNQ")
    common(s)
    s.add_argument("--entry", type=float); s.add_argument("--or-high", type=float)
    s.add_argument("--or-low", type=float); s.add_argument("--target", default="2R")
    s.set_defaults(func=cmd_plan)

    s = sub.add_parser("odds", help="replay the plan (Monte Carlo + history)")
    common(s)
    s.add_argument("--plan", default=None); s.add_argument("--replays", type=int, default=10000)
    s.add_argument("--seed", type=int, default=19)
    s.set_defaults(func=cmd_odds)

    s = sub.add_parser("size", help="size in MNQ contracts + Topstep risk")
    common(s); s.add_argument("--plan", default=None); s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_size)

    s = sub.add_parser("run", help="signal -> plan -> odds -> size")
    common(s)
    s.add_argument("--setup", default="orb"); s.add_argument("--level", type=float)
    s.add_argument("--entry", type=float); s.add_argument("--or-high", type=float)
    s.add_argument("--or-low", type=float); s.add_argument("--target", default="2R")
    s.add_argument("--plan", default=None); s.add_argument("--plan-ahead", action="store_true")
    s.add_argument("--replays", type=int, default=10000); s.add_argument("--seed", type=int, default=19)
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_run)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    # subparser --config overrides the top-level one; --plan defaults here
    if getattr(args, "config", None) is None:
        args.config = None
    if getattr(args, "plan", None) is None and args.cmd in ("odds", "size", "run"):
        args.plan = repo_path("trader", "plan.json")
    try:
        return args.func(args)
    except MNQError as e:
        print("mnq.py: %s" % e, file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001 — surface engine errors cleanly
        name = type(e).__name__
        if name == "TMError":
            print("mnq.py: %s" % e, file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    sys.exit(main())
