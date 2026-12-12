"""Hard limits + execution lock for the day-trading bot.

Every order must pass `check_order()` before it reaches the broker.
Rules live in code, not in a prompt, so the bot cannot talk itself past them.
Default answer is NO: missing or stale data, a tripped daily limit, a closed
lock or a wrong account all block the order.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
LOCK_FILE = HERE / "EXECUTION_LOCK.md"
LOG_FILE = HERE / "decisions.jsonl"
NY = ZoneInfo("America/New_York")


@dataclass
class Limits:
    account_id: str = "FILL_ME_IN"          # must match the broker account on every order
    account_size: float = 25_000.0
    max_risk_pct_per_trade: float = 1.0     # video: 1% max risk per trade
    max_daily_loss_pct: float = 2.5         # video: 2.5% daily loss = done for the day
    max_trades_per_day: int = 3
    max_data_age_sec: int = 30              # "fresh broker data: yes/no"
    # Prop firm rule: MyFundedFutures 25K, $1,000 trailing max loss (their help-center pages, read 2026-12-11).
    firm_loss_limit_usd: float | None = 1000.0
    firm_buffer_usd: float = 300.0          # stay this far away from the firm's limit
    session_start: dtime = dtime(9, 30)
    session_end: dtime = dtime(15, 45)      # no new entries near the close
    blackout_windows: list[tuple[str, str]] = field(default_factory=list)
    # ISO datetimes in New York time, e.g. [("2026-12-16T13:45", "2026-12-16T15:00")] for FOMC


@dataclass
class Order:
    account_id: str
    symbol: str
    side: str                 # "buy" / "sell"
    qty: int
    entry: float
    stop: float
    point_value: float        # dollars per 1.0 price move per contract
    is_exit: bool = False     # exits and stop-outs are always allowed through the risk checks


@dataclass
class AccountState:
    account_id: str
    data_timestamp: float | None      # epoch seconds of the last broker snapshot
    realized_pnl_today: float
    open_pnl: float
    trades_today: int
    firm_loss_used_usd: float = 0.0   # how much of the firm's loss limit is already used


@dataclass
class Decision:
    allowed: bool
    reasons: list[str]
    needs_review: bool = False


# ---------- execution lock (step 5: the off switch) ----------

def lock_owner(path: Path = LOCK_FILE) -> str | None:
    """Returns the active_owner value, or None if the file is missing/unreadable."""
    try:
        text = path.read_text()
    except OSError:
        return None
    m = re.search(r"^active_owner:\s*(\S+)\s*$", text, re.MULTILINE)
    return m.group(1).strip().lower() if m else None


def lock_open(path: Path = LOCK_FILE) -> bool:
    # Only the literal owner "claude" can trade. "none", "me", missing file = locked.
    return lock_owner(path) == "claude"


# ---------- the checks (step 3: hard limits, in code) ----------

def check_order(order: Order, state: AccountState, lim: Limits,
                now: datetime | None = None, lock_path: Path = LOCK_FILE) -> Decision:
    now = now or datetime.now(NY)
    reasons: list[str] = []
    review = False

    if not lock_open(lock_path):
        reasons.append("execution lock is closed")

    if order.account_id != lim.account_id or state.account_id != lim.account_id:
        reasons.append("account mismatch")

    if state.data_timestamp is None or time.time() - state.data_timestamp > lim.max_data_age_sec:
        reasons.append("broker data missing or stale")

    # Exits only need the lock, the right account and fresh data. Never trap yourself in a position.
    if order.is_exit:
        return _finish(reasons, review)

    t = now.timetz().replace(tzinfo=None)
    if not (lim.session_start <= t <= lim.session_end):
        reasons.append("outside trading session")

    for start, end in lim.blackout_windows:
        s = datetime.fromisoformat(start).replace(tzinfo=NY)
        e = datetime.fromisoformat(end).replace(tzinfo=NY)
        if s <= now <= e:
            reasons.append("news blackout window")

    risk = abs(order.entry - order.stop) * order.point_value * order.qty
    max_risk = lim.account_size * lim.max_risk_pct_per_trade / 100
    if order.qty <= 0 or order.entry == order.stop:
        reasons.append("invalid size or no stop distance")
    elif risk > max_risk:
        reasons.append(f"risk ${risk:,.0f} over per-trade max ${max_risk:,.0f}")

    day_pnl = state.realized_pnl_today + state.open_pnl
    max_daily = lim.account_size * lim.max_daily_loss_pct / 100
    if day_pnl <= -max_daily:
        reasons.append(f"daily loss limit hit (${day_pnl:,.0f})")
        review = True

    if state.trades_today >= lim.max_trades_per_day:
        reasons.append("max trades for the day reached")

    if lim.firm_loss_limit_usd is not None:
        room = lim.firm_loss_limit_usd - state.firm_loss_used_usd
        if room - risk < lim.firm_buffer_usd:
            reasons.append("too close to the prop firm loss limit")
            review = True

    return _finish(reasons, review)


def _finish(reasons: list[str], review: bool) -> Decision:
    return Decision(allowed=not reasons, reasons=reasons, needs_review=review)


def log_decision(kind: str, detail: dict, decision: Decision | None = None,
                 path: Path = LOG_FILE) -> None:
    row = {"ts": datetime.now(NY).isoformat(timespec="seconds"), "kind": kind, **detail}
    if decision is not None:
        row.update(allowed=decision.allowed, reasons=decision.reasons,
                   needs_review=decision.needs_review)
    with path.open("a") as f:
        f.write(json.dumps(row) + "\n")
