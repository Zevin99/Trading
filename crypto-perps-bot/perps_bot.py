#!/usr/bin/env python3
"""Perps EMA bot (reconstructed skeleton).

Long/flat/short on an EMA crossover of daily closes for a basket (default BTC,ETH).
SAFE BY DEFAULT: `paper` simulates on a paper book and never touches an exchange.
Live is gated behind `--live --i-understand` and, even then, routes through a stub
client that refuses to send real orders until a venue client is wired in.

Usage:
  python perps_bot.py paper [--loop] [--interval 120] [--markets BTC,ETH] [--equity 500]
  python perps_bot.py live --i-understand        # refuses: live client not wired

Respects the kill switch runtime/TRADING_HALTED (flattens + waits while present).
"""
import sys
import time

import farmlib as F


def decide(markets, allow_network=True):
    out = {}
    for m in markets:
        closes, src = F.daily_closes(m, allow_network=allow_network)
        out[m] = {"signal": F.ema_cross(closes, 12, 26), "price": closes[-1], "source": src}
    return out


def run(argv):
    mode = argv[0] if argv else "paper"
    markets = (F.arg_val(argv, "--markets", "BTC,ETH")).upper().split(",")
    interval = F.arg_val(argv, "--interval", 120, int)
    equity = F.arg_val(argv, "--equity", 500.0, float)
    loop = "--loop" in argv
    live = mode == "live"

    if live and not F.live_confirmed(argv):
        print("refused: live mode needs BOTH --live and --i-understand. Nothing sent.")
        return 2
    client = F.LiveClientStub("perps") if live else None
    book = F.PaperBook(equity=equity)

    def cycle():
        if F.halted():
            print(f"[{F.now_iso()}] HALTED — flat, waiting")
            F.write_state("perps_live.json", {"status": "halted", **book.to_dict(),
                                              "markets": markets})
            return
        sig = decide(markets, allow_network=not live or True)
        per = equity / max(1, len(markets))
        gross = 0.0
        for m, d in sig.items():
            target = d["signal"] * per * 0.5   # half-equity per leg, signed
            if live:
                try:
                    client.submit(m, target, d["price"])
                except RuntimeError as exc:
                    print(f"  {m}: {exc}")
            else:
                book.apply(target, d["price"])
            gross += abs(target)
        state = {"status": "paper" if not live else "live", "markets": markets,
                 "signals": sig, "gross_usd": round(gross, 2), **book.to_dict()}
        F.write_state("perps_live.json", state)
        print(f"[{F.now_iso()}] " + "  ".join(
            f"{m}:{'LONG' if d['signal']>0 else 'SHORT' if d['signal']<0 else 'flat'}@{d['price']:.2f}({d['source']})"
            for m, d in sig.items()) + f"  equity={book.equity:.2f}")

    cycle()
    while loop:
        time.sleep(interval)
        cycle()
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
