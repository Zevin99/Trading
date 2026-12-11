"""MNQ day-trade summary for the Jarvis dashboard.

Reads what the mnq-daytrade skill wrote under <repo>/trader/ (plan, sized order,
Time Machine odds) and the kill switch, and returns a plain JSON summary. Read
only: it never computes a trade or places anything.

`events()` serves the desk log (trader/mnq_events.jsonl) that `mnq.py desk` appends to as each
agent finishes a step; the town acts those steps out. Still read only.
"""
import json
import os

from . import config

REPO = os.path.dirname(config.HERE)          # repo root (parent of jarvis/)
TRADER = os.path.join(REPO, "trader")
HALT = os.path.join(REPO, "runtime", "TRADING_HALTED")


def _read(name):
    path = os.path.join(TRADER, name)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def summary(cfg=None):
    order = _read("mnq_order.json")
    plan = _read("plan.json")
    tm = _read("mnq_timemachine.json")
    halted = os.path.exists(HALT)

    out = {
        "instrument": "MNQ — Micro E-mini Nasdaq-100 (CME, $2/pt)",
        "halted": halted,
        "paper": bool(order.get("paper", True)) if order else True,
        "has_order": order is not None,
        "has_plan": plan is not None,
        "has_odds": tm is not None,
    }

    if order and order.get("setup_id"):
        out["setup"] = {"id": order.get("setup_id"), "label": order.get("setup_label"), "evidence": order.get("evidence"),
                        "exit_by": order.get("exit_by"), "exit_rule": order.get("exit_rule")}
    if order:
        out["order"] = {
            "symbol": order.get("symbol"), "side": order.get("side"),
            "date": order.get("date"), "status": order.get("status"),
            "contracts": order.get("contracts"), "decided_by": order.get("decided_by"),
            "entry": order.get("entry"), "stop": order.get("stop"), "target": order.get("target"),
            "risk_points": order.get("risk_points"), "reward_points": order.get("reward_points"),
            "reward_risk": order.get("reward_risk"),
            "total_risk_usd": order.get("total_risk_usd"), "total_reward_usd": order.get("total_reward_usd"),
            "risk_per_contract_usd": order.get("risk_per_contract_usd"),
            "blocks": order.get("blocks", []), "notes": order.get("notes", []),
            "route": order.get("route"), "created_at": order.get("created_at"),
            "account": order.get("account", {}),
        }
    elif plan:
        out["order"] = {
            "symbol": plan.get("symbol"), "side": plan.get("side"), "date": plan.get("date"),
            "status": "PLAN (not sized)", "entry": plan.get("entry"),
            "stop": plan.get("stop"), "target": plan.get("target"),
            "reward_risk": plan.get("reward_risk"),
        }

    if tm:
        mc = tm.get("mc", {}) or {}
        hist = tm.get("history", {}) or {}
        out["odds"] = {
            "target_first": mc.get("p_target"), "stop_first": mc.get("p_stop"),
            "neither": mc.get("p_neither"), "green": mc.get("p_green"),
            "avg_R": mc.get("avg_R"), "replays": mc.get("replays"),
            "pool_sessions": mc.get("pool_sessions"),
            "median_close": mc.get("median_close"),
            "verdict": tm.get("verdict"),
            "history": {"sessions": hist.get("sessions"), "triggered": hist.get("triggered"),
                        "target": hist.get("target"), "stop": hist.get("stop"),
                        "close": hist.get("close"), "avg_R": hist.get("avg_R")},
            "data_last_bar": (tm.get("data", {}) or {}).get("last_bar"),
        }
        tp = tm.get("plan", {}) or {}
        out["odds"]["plan"] = {k: tp.get(k) for k in ("date", "entry", "stop", "target", "entry_time")}
        cur = order or plan or {}
        # the odds only describe THIS trade if the levels and date match
        same = all(cur.get(k) is not None and tp.get(k) is not None and abs(float(cur[k]) - float(tp[k])) < 0.01
                   for k in ("entry", "stop", "target")) and cur.get("date") == tp.get("date")
        out["odds"]["matches_order"] = bool(same)
    return out


EVENTS = os.path.join(TRADER, "mnq_events.jsonl")


def events(after=0, run=None, path=None, limit=400):
    """The newest desk run's events with seq > `after` (lines of the log, 1-based).

    Returns {run, runs, events, last}. `run` picks an older run by id; `last` is the highest seq in
    the file, so a poller passes it back as `after` and only ever sees fresh steps."""
    path = path or EVENTS
    rows = []
    try:
        with open(path, encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    rec["seq"] = i
                    rows.append(rec)
    except OSError:
        pass
    runs = []
    for r in rows:
        if r.get("run") and r["run"] not in runs:
            runs.append(r["run"])
    pick = run if run in runs else (runs[-1] if runs else None)
    mine = [r for r in rows if r.get("run") == pick]
    try:
        after = int(after)
    except (TypeError, ValueError):
        after = 0
    fresh = [r for r in mine if r["seq"] > after][:limit]
    return {"run": pick, "runs": runs[-10:], "events": fresh, "last": rows[-1]["seq"] if rows else 0}
