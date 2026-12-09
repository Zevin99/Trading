#!/usr/bin/env python3
"""Solana trend bot (reconstructed skeleton).

Long-only daily trend on SOL (close vs its 50-day average). SAFE BY DEFAULT: `paper`
simulates on a paper book; live is gated behind `--live --i-understand` and routed
through a stub client that will not send real orders until wired in.

Usage:
  python solana_bot.py paper [--loop] [--interval 300] [--equity 500]
  python solana_bot.py live --i-understand        # refuses: live client not wired
"""
import sys
import time

import farmlib as F

MARKET = "SOL"


def run(argv):
    mode = argv[0] if argv else "paper"
    interval = F.arg_val(argv, "--interval", 300, int)
    equity = F.arg_val(argv, "--equity", 500.0, float)
    loop = "--loop" in argv
    live = mode == "live"
    if live and not F.live_confirmed(argv):
        print("refused: live mode needs BOTH --live and --i-understand. Nothing sent.")
        return 2
    client = F.LiveClientStub("solana") if live else None
    book = F.PaperBook(equity=equity)

    def cycle():
        if F.halted():
            print(f"[{F.now_iso()}] HALTED — flat")
            F.write_state("solana_live.json", {"status": "halted", **book.to_dict()})
            return
        closes, src = F.daily_closes(MARKET)
        vote = F.trend_vote(closes, 50)
        target = max(0, vote) * equity * 0.5     # long-only
        if live:
            try:
                client.submit(MARKET, target, closes[-1])
            except RuntimeError as exc:
                print(f"  {exc}")
        else:
            book.apply(target, closes[-1])
        F.write_state("solana_live.json", {
            "status": "paper" if not live else "live", "market": MARKET,
            "trend": "up" if vote > 0 else "down", "price": closes[-1], "source": src,
            "target_usd": round(target, 2), **book.to_dict()})
        print(f"[{F.now_iso()}] SOL {'LONG' if target>0 else 'flat'} @ {closes[-1]:.2f} ({src})  equity={book.equity:.2f}")

    cycle()
    while loop:
        time.sleep(interval)
        cycle()
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
