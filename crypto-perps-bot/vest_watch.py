#!/usr/bin/env python3
"""Vest signal watcher — browser-free daily signal checker (reconstructed skeleton).

Checks the daily trend signal for the configured markets and writes a flag file when a
market clears its rebalance band (i.e. a trend flip worth acting on). No browser, no
orders — this is the thing you schedule daily; a human acts on the flag.

Usage:
  python vest_watch.py [--markets BTC,ETH] [--once]
Writes: state/vest_signal.log (append), state/vest_SIGNAL_NOW.json when a flip is seen.
"""
import json
import os
import sys
import time

import farmlib as F
import vest_agent


def check(markets):
    prev = F.read_state("vest_watch_prev.json", {}) or {}
    now = {}
    flips = []
    for m in markets:
        s = vest_agent.signal(m)
        now[m] = s["dir"]
        if prev.get(m) and prev[m] != s["dir"]:
            flips.append({"market": m, "from": prev[m], "to": s["dir"], "price": s["price"]})
    F.write_state("vest_watch_prev.json", now)
    line = f"{F.now_iso()}  " + "  ".join(f"{m}:{d}" for m, d in now.items())
    F.ensure_dirs()
    with open(os.path.join(F.STATE_DIR, "vest_signal.log"), "a", encoding="utf-8") as fh:
        fh.write(line + ("  FLIP " + json.dumps(flips) if flips else "") + "\n")
    print(line + (f"  -> FLIP: {flips}" if flips else "  (no flip)"))
    if flips:
        F.write_state("vest_SIGNAL_NOW.json", {"flips": flips, "at": F.now_iso()})
    return flips


def main(argv):
    markets = F.arg_val(argv, "--markets", "BTC,ETH").upper().split(",")
    check(markets)
    while "--once" not in argv:
        time.sleep(F.arg_val(argv, "--interval", 3600, int))
        check(markets)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
