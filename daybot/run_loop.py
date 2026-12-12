"""Step 4: a plain Python loop (not a scheduled task).

Each cycle: pull fresh broker data -> manage exits FIRST -> then look for new setups.
Every order goes through guardrails.check_order(). Default mode is PAPER.

Plug your existing bot into the four functions marked HOOK. Nothing here talks to a
broker until you fill those in.
"""
from __future__ import annotations

import time
from datetime import datetime

import guardrails as g

PAPER = True            # flip to False only after weeks of clean paper results
CYCLE_SECONDS = 600     # every 10 minutes, as in the video. Use 300 for 5-minute entries.
LIM = g.Limits()        # edit the numbers in guardrails.Limits (account id, firm loss limit, FOMC windows)


# ---------------- HOOKS: connect your existing bot here ----------------

def get_account_state() -> g.AccountState:
    """HOOK: read fresh account data from your broker/API and return it."""
    raise NotImplementedError


def manage_exits(state: g.AccountState) -> list[g.Order]:
    """HOOK: return exit/stop-adjust orders for open positions (is_exit=True)."""
    return []


def find_setups(state: g.AccountState) -> list[g.Order]:
    """HOOK: apply RULES.md to current price data. Return [] when in doubt (sit out)."""
    return []


def send_order(order: g.Order) -> None:
    """HOOK: place the order with your broker. Paper mode never calls this."""
    raise NotImplementedError


# ------------------------------------------------------------------------

def handle(order: g.Order, state: g.AccountState) -> None:
    decision = g.check_order(order, state, LIM)
    g.log_decision("order", order.__dict__, decision)
    if not decision.allowed:
        print(f"BLOCKED {order.symbol} {order.side}: {'; '.join(decision.reasons)}")
        if decision.needs_review:
            print("  -> flagged for your review")
        return
    if PAPER:
        print(f"PAPER {order.side} {order.qty} {order.symbol} @ {order.entry} stop {order.stop}")
    else:
        send_order(order)


def cycle() -> None:
    try:
        state = get_account_state()
    except Exception as e:                      # missing data = no trade
        g.log_decision("data_error", {"error": str(e)})
        print(f"{datetime.now():%H:%M} data error, sitting out: {e}")
        return
    for order in manage_exits(state):           # exits first
        handle(order, state)
    for order in find_setups(state):            # then new setups
        handle(order, state)


if __name__ == "__main__":
    print(f"loop started | paper={PAPER} | lock={'OPEN' if g.lock_open() else 'CLOSED'}")
    while True:
        cycle()
        time.sleep(CYCLE_SECONDS)
