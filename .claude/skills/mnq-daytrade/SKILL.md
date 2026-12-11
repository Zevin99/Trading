---
name: mnq-daytrade
description: >
  Day-trade MNQ (Micro E-mini Nasdaq-100 futures) only. Runs the opening-range
  breakout signal, a stop/target plan, a Time Machine replay of the odds, and
  sizes the trade in MNQ contracts against a max loss and Topstep-style rules
  (trailing drawdown, daily-loss stop, the TRADING_HALTED kill switch). Paper by
  default; never places an order. Use when the user says "trade MNQ", "MNQ
  setup", "size my MNQ trade", "Nasdaq futures day trade", "micro Nasdaq", or
  wants the day-trader flow narrowed to MNQ.
---

# MNQ day-trade

The day-trader skill pack, narrowed to one instrument: **MNQ**, the Micro
E-mini Nasdaq-100 future (CME). **$2.00 per index point, minimum tick 0.25 pt
($0.50).**

## Why this exists

The pack's `trader-entry` and `trader-exit` are symbol-agnostic and run on MNQ
as-is, and its `trader-timemachine` replay engine is reused here. But
`trader-budget`, `trader-risk` and `trader-broker` are **equity-shaped** — whole
shares, cash position caps, Alpaca — which is wrong for a futures contract. This
skill replaces those three with MNQ contract math and Topstep-style risk aligned
with the farm's 50K combine.

## Data

`MNQ=F` on Yahoo carries real CME data. `NQ=F` (the full E-mini) quotes the same
index and is often cleaner; set `"data_symbol"` in the config to use it for
signals while you still trade MNQ. The opening range is the **09:30 ET RTH
open** (the engine keeps regular-session bars only).

## The flow

```
signal  ->  plan  ->  odds  ->  size            (you decide, then route by hand)
```

```bash
python3 .claude/skills/mnq-daytrade/mnq.py signal                       # ORB entry timer on MNQ
python3 .claude/skills/mnq-daytrade/mnq.py plan --entry N --or-high N --or-low N
python3 .claude/skills/mnq-daytrade/mnq.py odds                         # 10,000 replays + history
python3 .claude/skills/mnq-daytrade/mnq.py size                         # -> contracts + ticket
python3 .claude/skills/mnq-daytrade/mnq.py run                          # all four
python3 .claude/skills/mnq-daytrade/mnq.py run --plan-ahead --entry N --or-high N --or-low N
```

`signal`/`plan` write `trader/entry.json` and `trader/plan.json` (shared with the
pack). `odds` writes `trader/mnq_timemachine.json`. `size` writes
`trader/mnq_order.json`.

## Sizing

```
risk_points  = entry - stop
$/contract   = risk_points * 2.00
contracts    = floor( smallest of:
                 max_loss_per_trade_usd / $-per-contract,
                 max_contracts,
                 daily-loss headroom / $-per-contract,
                 trailing-floor headroom / $-per-contract )
```

The ticket says which limit decided the size, the dollar loss at the stop and
gain at the target, and the account's room to its trailing floor. Stops round to
the 0.25 tick, away from the entry. A stop too far for the limits is **0
contracts and a BLOCK**, not a smaller trade with a wider stop.

## Config — `trader/mnq.config.json`

Copy `mnq.config.json` from this folder into `trader/` and edit it. Aligned to
the farm's Topstep 50K combine (size 50000, profit target 3000, trailing
drawdown 2000). It reads live account state from `account.state_file`
(`farm/state/tradovate.json`) when present, else the config numbers. Keys:
`max_loss_per_trade_usd`, `max_contracts`, `max_daily_loss_usd`,
`max_trades_per_day`, `min_reward_risk`, `flat_by`, `paper`.

## Backtest evidence (read before trusting a ticket)

10 years of NQ 5-minute bars (2016-2026), 1 MNQ, fees and slippage in, run by `backtest/orb_study.py`.
The default plan (15-minute range, stop at the range midpoint, 2R) has **no reliable edge**: average R was
negative in 2016-2020 and about zero in 2021+. Of 24 opening-range configs only 2 were positive in both
halves (long only, stop at the far side of the range), and by a thin margin. The Time Machine's 45-session
odds are a sanity check, not evidence of edge. Size small and paper-trade until a rule survives out of sample.

## Safety

- **Paper by default.** This tool never places an order. Day-trade futures route
  through **Topstep / Tradovate by hand**, only after you decide.
- **Kill switch.** While `runtime/TRADING_HALTED` exists, `size` and `run` BLOCK.
- **Trailing drawdown** is a hard cap on size; the daily-loss limit is a softer
  discipline cap.
- Not financial advice. Most day traders lose money. The Time Machine is a
  simulation from the last ~45 sessions, not a prediction: earnings, halts and
  news do things those sessions never did.

Tests: `python3 .claude/skills/mnq-daytrade/test_mnq.py` (offline).
