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
    if plan.get("setup_id"):
        notes.append("setup: %s" % plan.get("setup_label", plan["setup_id"]))
        notes.append("entry at the %s bar close; out by %s ET at the latest (%s hold cap)" % (
            plan.get("entry_time"), plan.get("exit_by"), plan.get("exit_rule")))
    elif plan.get("entry_time"):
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
    for k in ("setup_id", "setup_label", "exit_by", "exit_rule", "evidence"):
        if plan.get(k) is not None:
            order[k] = plan[k]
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


# ---------------------------------------------------------------- the desk: each step done by a town agent

def _mod(name):
    path = os.path.join(HERE, name + ".py")
    spec = importlib.util.spec_from_file_location("mnq_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mnq_" + name] = mod
    spec.loader.exec_module(mod)
    return mod


def _jarvis_summary():
    """The same JSON Jarvis serves at /api/mnq, read from the files written so far."""
    sys.path.insert(0, repo_path("jarvis"))
    try:
        from core import mnq as jm
        return jm.summary()
    finally:
        sys.path.pop(0)


def cmd_desk(args):
    """Run a mined setup through the desk. Each step is done by a named town agent and logged as an
    event (trader/mnq_events.jsonl) that the Christmas Agent Town acts out live."""
    SM, EV = _mod("setups"), _mod("events")
    doc = SM.load()
    if args.list:
        for sid, st in doc["by_id"].items():
            e = st["evidence"]
            print("%-30s %s\n%30s stop %.2f ATR · %.1fR · exit %s · backtest train PF %.2f (n=%d) / test PF %.2f (n=%d)" % (
                sid, st["label"], "", st["stop_atr"], st["target_r"], st["exit"], e["train_pf"], e["train_n"], e["test_pf"], e["test_n"]))
        return 0
    setup = doc["by_id"].get(args.setup)
    if not setup:
        raise MNQError("unknown setup %r — choose one of: %s" % (args.setup, ", ".join(doc["by_id"])))
    cfg = load_cfg(args.config)
    tm = load_tm()
    run = EV.new_run_id()
    data_sym, trade_sym = doc.get("data_symbol", "NQ=F"), doc.get("trade_symbol", "MNQ=F")
    now_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

    def E(**kw):
        return EV.emit(run, **kw)

    team = ["sam", "max", "quinn", "mia", "iris", "rudy"]
    E(stage="kickoff", agent="jarvis", state="working", where="hq", task="MNQ desk — " + setup["label"], to="sam", dur=8,
      reply="On it. Pulling %s 5-minute bars and the last sessions for the averages." % data_sym,
      message="Desk is open. Testing “%s”. Limits: $%.0f a trade, $%.0f a day, paper." % (
          setup["label"], cfg["max_loss_per_trade_usd"], cfg["max_daily_loss_usd"]),
      view={"setup": {"id": setup["id"], "label": setup["label"], "evidence": setup["evidence"]}, "paper": True, "halted": bool(halted(cfg))})

    # ---- Sam: data + features
    try:
        if args.csv:
            bars = SM.bars_from_csv(args.csv, upto=args.date, last_sessions=args.window)
            src, text = "local file", None
        else:
            text = tm.read_offline(args.offline, data_sym) if args.offline else tm.fetch_chart(data_sym)
            _, bars, _ = tm.parse_bars(tm.chart_result(text, data_sym), now_utc)
            src = "offline file" if args.offline else "Yahoo"
    except Exception as e:  # noqa: BLE001 — a feed problem is a result, not a crash
        E(stage="data", agent="sam", state="thinking", where="archive", task="Pull %s 5-minute bars" % data_sym, dur=9,
          message="I couldn't load the data: %s" % str(e)[:140])
        E(stage="done", agent="jarvis", state="idle", where="hq", message="No decision: the data feed is down. Nothing to trade.", release=team, dur=6)
        return 2
    sessions = SM.sessions_from_bars(bars)
    ny_today = datetime.datetime.now(__import__("zoneinfo").ZoneInfo("America/New_York")).date().isoformat()
    date = args.date or ny_today
    by_date = dict(sessions)
    prior = [d for d in (SM.daily_of(sl) for dd, sl in sessions if dd < date) if d is not None]
    today = by_date.get(date, {})
    last_prior = max((dd for dd, _ in sessions if dd < date), default="n/a")
    E(stage="data", agent="sam", state="working", where="archive", task="Pull %s 5-minute bars" % data_sym, dur=10,
      message="Loaded %d prior sessions of %s from %s (latest %s) and %d bars for %s." % (len(prior), data_sym, src, last_prior, len(today), date))
    ev = SM.evaluate(setup, prior, today, doc["gap_thr_pct"])
    if "atr" in ev:
        sd = setup["stop_atr"] * ev["atr"]
        E(stage="features", agent="sam", state="working", where="archive", task="ATR, gap and trend", to="max", dur=9,
          reply="Thanks. A %.2f ATR stop is %.0f points here, and I'll read the %s close for the signal." % (setup["stop_atr"], sd, SM.clock12(ev["entry_time"])),
          message="ATR(14) %.0f pts · gap %+.2f%% · open %.0f vs 20-session mean %.0f." % (ev["atr"], ev["gap_pct"], ev["day_open"], ev["sma20"]))
    # ---- Max: the signal
    E(stage="signal", agent="max", state="working", where="foundry", task="Test the %s signal at the %s close" % (setup["signal"], ev["entry_time"]), dur=10,
      message="%s — %s" % (ev["status"].replace("_", " "), ev["why"]), view={"signal": {"status": ev["status"], "why": ev["why"]}})
    if ev["status"] != "TRIGGERED":
        lead = {"WAITING": "Not yet", "NO_DATA": "No decision"}.get(ev["status"], "No trade today")
        E(stage="done", agent="jarvis", state="idle", where="hq", dur=6, release=team,
          message="%s: %s. Nothing placed." % (lead, ev["why"]))
        return 0

    plan = SM.plan_from(setup, ev, date, trade_sym)
    os.makedirs(repo_path("trader"), exist_ok=True)
    for stale in ("mnq_order.json", "mnq_timemachine.json"):
        try:
            os.remove(repo_path("trader", stale))
        except OSError:
            pass
    with open(repo_path("trader", "plan.json"), "w", encoding="utf-8") as fh:
        json.dump(plan, fh, indent=2)
    risk_pts = abs(plan["entry"] - plan["stop"])
    E(stage="plan", agent="max", state="working", where="foundry", task="Build the plan", to="quinn", dur=10,
      reply="Got it. Replaying a %s from %.2f, stop %.2f, target %.2f, out by %s ET." % ("buy" if plan["side"] == "buy" else "sell", plan["entry"], plan["stop"], plan["target"], plan["exit_by"]),
      message="Plan: %s %.2f, stop %.2f (%.0f pt), target %.2f (%.1fR), out by %s ET at the latest." % (
          "buy" if plan["side"] == "buy" else "sell", plan["entry"], plan["stop"], risk_pts, plan["target"], plan["target_r"], plan["exit_by"]))

    # ---- Quinn: the odds
    ev_s = setup["evidence"]
    back = "Backtest: PF %.2f over %d out-of-sample trades (%.0f%% wins); train PF %.2f." % (ev_s["test_pf"], ev_s["test_n"], ev_s["test_win_pct"], ev_s["train_pf"])
    odds_msg, odds_note = None, None
    if args.csv or args.no_odds or text is None:
        odds_note = "replay skipped (%s)" % ("local-file run" if args.csv else "offline/--no-odds")
    else:
        try:
            tm_plan = normalize_futures_plan(dict(plan, symbol=data_sym, target=plan["target"]), tm)
            until = None if setup["exit"] == "eod" else SM.clock12(plan["exit_by"])
            tm_doc = tm.time_machine(text, tm_plan, now_utc, replays=10000, seed=19, until=until)
            with open(repo_path("trader", "mnq_timemachine.json"), "w", encoding="utf-8") as fh:
                json.dump(tm_doc, fh, indent=2)
            mc = tm_doc["mc"]
            odds_msg = "%s replays of the rest of the session: target first %.1f%%, stop first %.1f%%, average %+.2fR." % (
                format(mc["replays"], ","), 100 * mc["p_target"], 100 * mc["p_stop"], mc["avg_R"])
        except Exception as e:  # noqa: BLE001
            odds_note = "replay unavailable (%s)" % str(e).splitlines()[0][:100]
    per0 = risk_pts * float(cfg["point_value"])
    areply = ("Thanks. The stop comes first %.0f%% of the time, so I size on the stop: $%.0f a contract." % (100 * mc["p_stop"], per0)) if odds_msg \
        else ("Noted, there is no replay this time. Sizing on the stop: $%.0f a contract." % per0)
    E(stage="odds", agent="quinn", state="working", where="foundry", task="Replay 10,000 sessions", to="mia", dur=12, reply=areply,
      message=(odds_msg + " " if odds_msg else (odds_note.capitalize() + ". " if odds_note else "")) + back, view=_jarvis_summary())

    # ---- Mia: the ticket (sizing)
    acct = account_state(cfg)
    order = size_order(dict(plan), cfg, acct)
    hf = halted(cfg)
    if hf:
        order["status"] = "BLOCK"
        order["blocks"] = ["kill switch is on (%s) — trading halted" % os.path.relpath(hf, REPO)] + order["blocks"]
    with open(repo_path("trader", "mnq_order.json"), "w", encoding="utf-8") as fh:
        json.dump(order, fh, indent=2)
    per = order["risk_per_contract_usd"]
    if order["contracts"] > 0:
        tmsg = "Ticket: %d MNQ (limited by %s). $%.0f at risk at the stop, $%.0f at the target." % (
            order["contracts"], ", ".join(order["decided_by"]), order["total_risk_usd"], order["total_reward_usd"])
    else:
        tmsg = "0 contracts: the stop is $%.0f per contract, over the $%.0f max-loss cap." % (per, cfg["max_loss_per_trade_usd"])
    ireply = ("Checking %d MNQ ($%.0f at risk) against the $%.0f cap, the $%.0f day limit and the trailing floor." % (
        order["contracts"], order["total_risk_usd"], cfg["max_loss_per_trade_usd"], cfg["max_daily_loss_usd"])) if order["contracts"] > 0 else (
        "Checking: one contract is $%.0f at the stop and the cap is $%.0f." % (per, cfg["max_loss_per_trade_usd"]))
    E(stage="ticket", agent="mia", state="working", where="studio", task="Write the ticket", to="iris", dur=10, message=tmsg, reply=ireply, view=_jarvis_summary())

    # ---- Iris: the risk check
    if order["status"] == "READY":
        imsg = "READY. $%.0f of risk is inside the $%.0f cap, $%.0f of room to the trailing floor, kill switch clear, %s." % (
            order["total_risk_usd"], cfg["max_loss_per_trade_usd"], acct["floor_headroom"], "paper" if order["paper"] else "LIVE")
    else:
        if order["contracts"] == 0 and per > 0:
            imsg = "BLOCK. One contract risks $%.0f at the stop and the cap is $%.0f a trade, so no size fits. Nothing goes out." % (per, cfg["max_loss_per_trade_usd"])
        else:
            imsg = "BLOCK. " + "; ".join(order["blocks"])
    rreply = "Understood. Loading the ticket for the trader." if order["status"] == "READY" else "Understood. The gate stays shut and nothing leaves the tower."
    E(stage="risk", agent="iris", state="working", where="hq", task="Check the risk limits", to="rudy", dur=10, message=imsg, reply=rreply, view=_jarvis_summary())

    # ---- Rudy: dispatch (hands over; never places an order)
    ready = order["status"] == "READY"
    E(stage="dispatch", agent="rudy", state="working", where="tower", task="Hand over the ticket", launch=ready, dur=14, to="jarvis",
      reply=("Thanks, Rudy. Logged as READY, paper only. Nothing was placed." if ready else "Thanks, Rudy. Logged as blocked. Nothing was placed."),
      message=("Ticket handed to the trader. Route it by hand via Topstep/Tradovate (%s). I placed nothing." % ("paper" if order["paper"] else "LIVE"))
      if ready else "Held at the gate: this ticket does not go out.")
    E(stage="done", agent="jarvis", state="idle", where="hq", dur=6, release=team, view=_jarvis_summary(),
      message="Desk closed: %s → %s (%d MNQ, $%.0f at risk). Paper only." % (setup["id"], order["status"], order["contracts"], order["total_risk_usd"]))
    return 0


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

    s = sub.add_parser("desk", help="run a mined setup through the desk (each step a town agent) and log events")
    common(s)
    s.add_argument("--setup", default="nq_1100_orb15_long_biggap"); s.add_argument("--date", help="session date (default: today, New York)")
    s.add_argument("--csv", help="read bars from a local 5-minute CSV instead of Yahoo")
    s.add_argument("--window", type=int, default=45, help="with --csv: how many sessions to keep (Yahoo gives ~41)")
    s.add_argument("--no-odds", action="store_true"); s.add_argument("--list", action="store_true")
    s.set_defaults(func=cmd_desk)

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
