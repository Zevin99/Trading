#!/usr/bin/env python3
"""Vest "Harvest" agent — folds live equity + payouts into a harvest card feed.

`--once` (default) is a PURE TRANSFORM with no browser: it reads vest_live.json (equity
+ unrealized) and vest_payouts.json (the real withdrawn payouts) and writes
vest_harvest.json for the /harvest card. It never touches Chrome, so it can't disturb a
live trade. `--loop N` repeats every N seconds.

Headline is NET PAYOUTS (what is actually withdrawn), per the standing rule. The live
number is marked "snapshot paused" if vest_live.json is stale (> 360 s).
"""
import sys
import time
import os

import farmlib as F

BASE = 500.0
PAYOUT_TRIGGER = 25.0


def build():
    live = F.read_state_or_sample("vest_live.json", {}) or {}
    payouts = F.read_state_or_sample("vest_payouts.json", {}) or {}
    rows = payouts.get("rows", [])
    net_total = round(sum(r.get("net", 0) for r in rows), 2)
    equity = live.get("equity")
    # staleness
    stale = True
    upd = live.get("updated")
    if upd:
        try:
            age = time.time() - time.mktime(time.strptime(upd, "%Y-%m-%dT%H:%M:%S"))
            stale = age > 360
        except Exception:
            stale = True
    profit = (equity - BASE) if isinstance(equity, (int, float)) else None
    card = {
        "headline_net_payouts": net_total,
        "payout_rows": rows,
        "base": BASE,
        "live_equity": equity,
        "live_profit": None if profit is None else round(profit, 2),
        "live_status": "snapshot paused" if stale else "live",
        "growing_toward_next_payout": None if profit is None else round(
            max(0.0, min(1.0, profit / PAYOUT_TRIGGER)), 3),
        "updated": F.now_iso(),
    }
    F.write_state("vest_harvest.json", card)
    return card


def main(argv):
    once = "--loop" not in argv
    interval = F.arg_val(argv, "--loop", 60, int)
    card = build()
    print(f"harvest: net payouts ${card['headline_net_payouts']} "
          f"live equity {card['live_equity']} ({card['live_status']})")
    while not once:
        time.sleep(interval)
        build()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
