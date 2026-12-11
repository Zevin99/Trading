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
