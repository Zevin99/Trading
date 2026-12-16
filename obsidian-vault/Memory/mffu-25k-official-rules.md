---
title: "mffu-25k-official-rules"
tags:
  - trading
  - memory
source: docs/memory/mffu-25k-official-rules.md
date: 2026-12-16
---

---
name: mffu-25k-official-rules
description: "Official MyFundedFutures 25K plan rules (Rapid, Rapid EOD, Builder) read from the help center, and candidate A's payouts under them"
metadata:
  node_type: memory
  type: reference
---

Read from help.myfundedfutures.com on 2026-12-11 (host had to be allowed in the `trading-data` environment). Third-party sites and the handoff notes disagreed; these are the vendor's own numbers.

- All three 25K plans: eval target **$1,500** (not $1,250), $1,000 EOD trailing max loss that locks at start+$100, funded account starts at $0 with a $1,000 trailing floor locking at +$100.
- **Rapid 25K**: funded drawdown is INTRADAY (unrealized profit counts), eval consistency 50%, 2 min days, 3 minis/30 micros, T1 news not allowed when funded, payouts daily after a $1,100 buffer, min $500, no cap stated, 90/10, funded accounts close after 7 calendar days without a trade.
- **Rapid EOD 25K**: funded EOD trailing, eval consistency 30%, 4 min days, 2 minis/20 micros, same payouts (then $250 net since last).
- **Builder 25K**: EOD trailing both stages, no eval consistency, 1 min day, $600 soft daily pause, news allowed, payout min $250, **$1,000 cap per payout, 5 payouts max, 50% consistency per cycle**, 80/20.
- Not on the pages: the evaluation price (script assumes $109) and whether a payout may dip below the buffer (modelled: it may not).
- Candidate A (gap-up opening-range long) at 1 MNQ: average payout per Rapid account ~$104 in year 1, ~$1,134 over 2 years, ~$2,737 over 3 (all starts); 2024+ holdout path $574 over 2 years with 30% of funded accounts blown. Use `backtest/prop_mffu25.py`; do not trust earlier assumed-rule sims.

## Position size decision (Dec 2026): 1 MNQ, fixed

Micros, not minis, and exactly one of them.

- **Why not minis.** 1 NQ mini = 10 MNQ micros = $20/point. Candidate A's stop is 0.25 x ATR; at the Nov/Dec 2026 ATR of ~885 points that is 221 points = **$4,425 on a single mini**, against a $1,000 trailing drawdown. Even at the calmest stops of the last decade (~50 points) one mini risked ~$1,000, the entire floor. Minis are untradeable on a 25K account; the ~$8.40 per round turn they save on commission is irrelevant.
- **Why not a risk budget that scales up.** A $150-$200 per-trade budget tested better on 2016-2023 (3-year median payout $3,189-$4,233 vs $2,935 fixed) but it is a quiet-market effect: 100% of 2016-19 trades had stops under $150 and **0% of 2026 trades do**, so it changes nothing on the 2024+ holdout and nothing today. Budgets of $250+ blow 46-73% of funded accounts.
- **Setting:** `.claude/skills/mnq-daytrade/mnq.config.json` -> `max_contracts: 1`, pinned by `test_config_is_one_micro` in `test_mnq.py`.

## Overnight findings (Dec 2026) - what to actually do with candidate A
- Eval stage: 3 MNQ (a failed eval costs ~$109); funded stage: 1 MNQ. Doubles the 1-year payout odds (11% -> 36%) and lifts net after fees $1,023 -> $1,525 in simulation.
- Stop = min(0.25 ATR, 125 pts) so one stop never exceeds $250 per MNQ whatever the volatility.
- Walk-forward: the 45-min opening-range long break on gap-up days persists out of sample (+0.108 R/trade, 7/8 years); six new trigger families did not.
- A mined strategy is not income by itself: top-by-t picks nets ~$0 per trader after eval fees; A's $1.5k is partly selection.
