---
name: strategy-status-2026-12-22
description: "Read first: which strategies are alive or dead after the 2010-2017 check, and which old payout numbers not to repeat"
metadata:
  node_type: memory
  type: project
---

Live scores: [`strategies/RESULTS.md`](../../strategies/RESULTS.md).

**Still alive (paper only): gap-up 45-minute range, "candidate A"** (`strategies/ports/gap_up_range_45.py`, app bot `gap45`)
- 2018-26: 528 trades, +0.25R, +$16,611 on 1 MNQ, worst drawdown $1,524. 2010-17: +0.18R, 7 of 8 years.
- Truly unseen years 2010-15: +0.12R, and buying every gap-up day at 10:20 did as well there. Expect about half the headline.
- Best of 120,000 versions, t 4.38 against a bar of 4.85: not proven. 2025 lost money.
- MFFU 25K at 1 MNQ, 2024-26 starts: 49% pass within a year (median 147 trading days), 10% blow, 41% still open. Approximate: closed-trade balance, evaluation stage only, no payouts.

**Dead or probably luck:** 30-minute opening range (0 of 8 years in 2010-17), 3-bar FVG on 1-second data (0 of 48 settings in 2018-22), FVG zone killer, OTE iFVG, VWAP fade, noise area, real order-flow delta 09:45-10:00. Volume spike: almost nothing on 2010-17.

**Do not repeat without re-testing:** the Lucid / FundedNext projections from the Nov 2026 "AUTISm" chat ("75% ever paid", "+$64k by year 3 with 15 accounts"). They rest on Prop Farm Combo, chosen on 2016-21 and checked on 2022-26 only, never on 2010-15. Its code (`nt_replica.py`, `combo_strategy.py`) is on the other PC, not in this repo. Accounts running the same trades win and lose together, so 15 accounts are not 15 separate chances.
