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

### The desk: mined setups, each step done by a town agent

```bash
python3 .claude/skills/mnq-daytrade/mnq.py desk --list                      # the three mined setups + their backtest numbers
python3 .claude/skills/mnq-daytrade/mnq.py desk --setup nq_1100_orb15_long_biggap            # today, live from Yahoo (NQ=F)
python3 .claude/skills/mnq-daytrade/mnq.py desk --setup nq_1100_orb15_long_biggap --date 2026-12-09   # a finished session
python3 .claude/skills/mnq-daytrade/mnq.py desk --setup ... --csv data/NQ_5m.csv --date 2026-11-20    # your own file (no odds)
```

`desk` evaluates a setup from `setups.json` on the day's bars (`setups.py`), writes `trader/plan.json`, replays the
odds (Time Machine, 10,000 sessions), sizes the ticket and runs the risk check — and logs one event per step to
`trader/mnq_events.jsonl`. Jarvis serves them at `/api/mnq/events`; the Christmas Agent Town acts them out (Jarvis opens
the desk, Sam pulls the bars and features, Max reads the signal and writes the plan, Quinn replays the odds, Mia writes the
ticket, Iris checks the risk, Rudy hands it over — and the sleigh goes up only on a READY ticket). Every line an agent says
is built from a number that step computed. Nothing is placed: Rudy hands the ticket to you to route by hand.

The three setups were mined from 10 years of NQ (`backtest/miner.py`, train <2022 / test 2022+, costs and slippage in):

| setup | train (pre-2022) | test (2022+) |
|---|---|---|
| `nq_1100_orb15_long_biggap` — 11:00 opening-range breakout, big-gap days, 0.3 ATR stop, 2R, out within 1 h | n 269, PF 1.31, t 1.64 | n 276, PF 1.33, t 1.79, 56% wins |
| `nq_1100_momopen_long_trend` — 11:00 above the day's open, uptrend, 0.3 ATR, 2R, hold to the close | n 564, PF 1.20, t 1.74 | n 367, PF 1.29, t 2.01, 52% wins |
| `nq_0945_orb15_long_trend` — 09:45 opening-range breakout, uptrend, 0.3 ATR, 2R, hold to the close | n 154, PF 1.27, t 1.27 | n 122, PF 1.48, t 1.85, 48% wins |

`test_setups.py` replays all 2,770 NQ sessions through the live evaluator and requires the same trades and the same P&L
(to 1e-6) as the miner. **Read these as modest and unproven**: none survives a multiple-testing (Bonferroni) bar, the edge is
long-only across a decade-long bull market, and 2022 (a bear year) is the only down year in the test half.

Two practical notes. (1) A 0.30 ATR stop on NQ is often $400+ per MNQ contract (the late-2026 ATR is ~700 points), so with
the default `max_loss_per_trade_usd` of 200 the desk will correctly BLOCK (0 contracts) rather than widen the risk; raise the
cap in `trader/mnq.config.json` only if you mean to. (2) Live ATR comes from Yahoo's ~47-session window; against the full
history that is within ~0.6% on average (1.2% worst case in the last 25 sessions). Yahoo also has the odd bad tick (one
NQ bar on 2026-10-30 spiked ~700 points above Databento's high): if a signal looks off, run it with `--csv` on your own file.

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

The grid miner (`backtest/miner.py`, 7,200 rules per symbol) finds a modest, concentrated signal on NQ — 10.5% of rules are
profitable in both halves with PF > 1.1 against 0.8% for random strategies (~13×) — but **0 survive a multiple-testing bar**, and the
numbers in the first version of the README were inflated by a lookahead bug (fixed; see `backtest/README.md`).

## Safety

- **Paper by default.** This tool never places an order. Day-trade futures route
  through **Topstep / Tradovate by hand**, only after you decide.
- **Kill switch.** While `runtime/TRADING_HALTED` exists, `size` and `run` BLOCK.
- **Trailing drawdown** is a hard cap on size; the daily-loss limit is a softer
  discipline cap.
- Not financial advice. Most day traders lose money. The Time Machine is a
  simulation from the last ~45 sessions, not a prediction: earnings, halts and
  news do things those sessions never did.

Tests: `python3 .claude/skills/mnq-daytrade/test_mnq.py` (offline sizing) and `test_setups.py` (evaluator unit tests, plus the
day-for-day match against the miner when `data/NQ_5m.csv` is present).
