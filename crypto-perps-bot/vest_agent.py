#!/usr/bin/env python3
"""Vest perps agent — venue-agnostic strategy + risk + paper sim (reconstructed skeleton).

Long/flat/short daily trend on a market (default BTC) with the documented guards:
a HARD max-loss floor, a soft stop at stop_frac*max_loss, an anti-chase entry filter,
and a post-take-profit cooldown. The browser (Playwright/CDP) execution path is NOT
ported — it needs the user's own Chrome and the 3 post-mortem fixes before any re-arm
(see docs/memory/vest-blow-postmortem.md). This module is observe/paper only.

Modes:
  observe [--market BTC]                 print the signal; place nothing (default)
  paper   [--loop] [--equity 500] [--max-loss 10] [--trade-usd 200]
  signal                                 one-shot machine-readable signal

The $500 / $10-max account blew on 2026-12-05. Before ANY live re-arm, all three fixes
in the post-mortem must hold. This skeleton refuses live by construction.
"""
import json
import sys
import time

import farmlib as F


def signal(market, allow_network=True):
    closes, src = F.daily_closes(market, allow_network=allow_network)
    vote = F.trend_vote(closes, 50)
    vol = F.realized_vol(closes, 30)
    # anti-chase: skip opening short into a fresh oversold drop, mirror for long
    chase = None
    if len(closes) > 2:
        chg = closes[-1] / closes[-2] - 1
        if vote < 0 and chg < -0.08:
            chase = "skip short: just fell >8% (oversold bounce risk)"
        if vote > 0 and chg > 0.08:
            chase = "skip long: just rose >8% (overbought chase risk)"
    return {"market": market, "vote": vote,
            "dir": "long" if vote > 0 else "short" if vote < 0 else "flat",
            "price": closes[-1], "source": src, "ann_vol": vol, "chase_filter": chase}


def cmd_observe(argv):
    s = signal(F.arg_val(argv, "--market", "BTC").upper())
    print(json.dumps(s, indent=2))
    F.write_state("vest_signal.json", {"status": "observe", **s, "updated": F.now_iso()})
    return 0


def cmd_signal(argv):
    print(json.dumps(signal(F.arg_val(argv, "--market", "BTC").upper()), separators=(",", ":")))
    return 0


def cmd_paper(argv):
    market = F.arg_val(argv, "--market", "BTC").upper()
    equity = F.arg_val(argv, "--equity", 500.0, float)
    max_loss = F.arg_val(argv, "--max-loss", 10.0, float)
    trade_usd = F.arg_val(argv, "--trade-usd", 200.0, float)
    loop = "--loop" in argv
    book = F.PaperBook(equity=equity, max_loss_usd=max_loss, stop_frac=0.7)

    def cycle():
        if F.halted():
            print(f"[{F.now_iso()}] HALTED — flat"); return
        s = signal(market)
        if s["chase_filter"]:
            target = book.position
            note = s["chase_filter"]
        else:
            target = s["vote"] * trade_usd
            note = "ok"
        book.apply(target, s["price"])
        state = {"status": "paper", **s, "trade_usd": trade_usd, "note": note, **book.to_dict()}
        F.write_state("vest_live.json", state)
        flag = " BREACHED!" if book.breached() else ""
        print(f"[{F.now_iso()}] {market} {s['dir']} @ {s['price']:.2f} ({s['source']})  "
              f"equity={book.equity:.2f} floor={book.floor}{flag}  [{note}]")

    cycle()
    while loop:
        time.sleep(F.arg_val(argv, "--interval", 120, int))
        cycle()
    return 0


def cmd_live(argv):
    print("refused: the Vest live/browser path is not ported. It needs the user's own Chrome "
          "(CDP) and the 3 post-mortem fixes (read REAL positions each cycle; every net "
          "position carries a stop or aborts; size dropped massively). See "
          "docs/memory/vest-blow-postmortem.md. Nothing was sent.")
    return 2


def main(argv):
    cmd = argv[0] if argv else "observe"
    rest = argv[1:] if argv else []
    return {"observe": cmd_observe, "paper": cmd_paper, "signal": cmd_signal,
            "live": cmd_live, "trade": cmd_live}.get(cmd, lambda a: print(__doc__))(rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
