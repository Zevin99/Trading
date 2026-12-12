# Strategy rules: KEPT STRATEGY = Candidate A (gap-up opening-range breakout, long only, MNQ)

Status: paper only. EXECUTION_LOCK stays `none`. Evidence: docs/mnq-100k-search.md, docs/builder25-practice.md, daybot/trade_log.json (key L|0.0015|125).
Replaces the draft v1 fair-value-gap rules, which failed the hold-out (profit factor 0.77, docs/fvg-rules-backtest.md).

1. ENTRY: day opened more than +0.15% above the prior close. Opening range = high of the first 45 minutes after 9:30 New York. Buy at the open of the next bar after
   the first 5-minute bar that CLOSES above that high. Earliest 10:20, latest entry 14:00. One trade a day. Long only.
2. STOP: 0.25 x ATR(14, daily) below the entry, capped at 125 points.
3. TARGET: none. Exit at 15:55.
4. SIZE (MFFU 25K Builder): Gear 1 evaluation: contracts = floor(min(0.6 x cushion above the floor, $540) / (1.3 x stop in dollars)), max 10 micros.
   Gear 2 funded: 1 MNQ (the dynamic buffer-percentage version is in daybot/optimizer; it did not beat 1 MNQ).
5. DO NOT TRADE: no gap-up filter hit, missing or stale data, outside the entry window, after the $600 soft pause, FOMC/CPI/NFP days (calendar not wired yet).

## Known limits
Selected from 120,000 settings, so expect a smaller live edge. Long-only in a bull decade; shorts and fades lose. 2025 was flat. 2026 stops are $220-$443 per micro.
With $150 per 21 sessions subscription, EV per attempt was +$120 (2016-2023), -$571 (2024-Nov 2025), -$495 (holdout): see the optimizer.

## Always true (enforced in guardrails.py, not here)
- 1% max risk per trade, 2.5% daily loss then done for the day
- No data or stale data = no trade
- Execution lock must be open (it is set to none)
- When in doubt, sit out
