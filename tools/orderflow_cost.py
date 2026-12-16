#!/usr/bin/env python3
"""Price up real order-flow data from Databento before buying any of it. Downloads nothing.

Order flow needs the AGGRESSOR SIDE of each trade - whether the buyer lifted the offer or the seller hit the bid.
OHLCV bars do not carry it. On CME (GLBX.MDP3) these schemas do:

  trades    every trade: price, size, and the aggressor side the exchange publishes. This is all that true
            delta, cumulative delta and a footprint chart need. Cheapest route to real order flow.
  tbbo      the same trades, each stamped with the best bid and offer at that instant. Adds the context for
            absorption (size trading into a level without it moving) and for where in the spread trades print.
  mbp-10    ten levels of book depth, updated on every change. For DOM work, resting liquidity, iceberg hunting.
  mbo       every individual order event. The complete record, and by far the heaviest.

Run the estimate first - metadata.get_cost is free and downloads nothing:
    python tools/orderflow_cost.py
Then pick a schema and a short window before committing to years of it.
"""
import os, sys
import databento as db

DATASET = "GLBX.MDP3"
SYMBOLS = {"MNQ (what you trade)": "MNQ.c.0", "NQ (the big contract, deeper book)": "NQ.c.0"}
# Start small. Prove the signal exists on a few months before buying a decade.
WINDOWS = [("3 months", "2026-09-01", "2026-12-01"),
           ("1 year", "2026-01-01", "2026-12-01"),
           ("3 years", "2024-01-01", "2026-12-01")]
SCHEMAS = ["trades", "tbbo", "mbp-10"]


def main():
    key = os.environ.get("DATABENTO_API_KEY")
    if not key:
        sys.exit("DATABENTO_API_KEY is not set.\n"
                 "  Windows:  setx DATABENTO_API_KEY \"db-...\"   then open a NEW terminal\n"
                 "  Mac/Linux: export DATABENTO_API_KEY=\"db-...\"")
    c = db.Historical(key)
    print("Databento cost estimate. Nothing is downloaded.\n")
    for label, sym in SYMBOLS.items():
        print("=== %s  (%s)" % (label, sym))
        print("%-10s %12s %12s %12s" % ("schema", *[w[0] for w in WINDOWS]))
        for schema in SCHEMAS:
            row = []
            for _, start, end in WINDOWS:
                try:
                    usd = c.metadata.get_cost(dataset=DATASET, schema=schema, symbols=[sym],
                                              stype_in="continuous", start=start, end=end)
                    row.append("${:,.2f}".format(usd))
                except Exception as e:
                    row.append("n/a (%s)" % str(e)[:18])
            print("%-10s %12s %12s %12s" % (schema, *row))
        print()
    print("Guidance: start with `trades` over 3 months. That is enough to measure whether real delta predicts")
    print("the 09:45-10:00 move at all. If it does, buy more history. If it does not, you have saved the rest.")


if __name__ == "__main__":
    main()
