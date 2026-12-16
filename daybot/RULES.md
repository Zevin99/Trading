# Strategy rules

Status: **empty — no strategy defined.** Reset 2026-12-16 at the user's request.
Everything before the reset is in git at commit `dd401cd` (branch `claude/eager-cray-tir2r9`), local tag `archive/candidate-a`.

Nothing may be traded, on paper or otherwise, until this file describes a rule and `EXECUTION_LOCK.md` is opened by hand.

## 1. Entry
_not defined_

## 2. Stop
_not defined_

## 3. Target / exit
_not defined_

## 4. Size
_not defined_

## 5. Do not trade when
_not defined_

## Evidence
_No backtest has been run against this file. Record here: trades, period, net, profit factor, win rate,
performance in each era, and the result against a random-direction control._

## Always true (enforced in guardrails.py, not here)
- Max risk per trade and daily loss limit as set in `guardrails.py`
- No data or stale data = no trade
- Execution lock must be open (it is `none`)
- When in doubt, sit out
