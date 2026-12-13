# MFFU $25K Builder: practice runs (candidate A, MNQ)

Scripts: `backtest/builder25_practice.py` (real history), `daybot/builder25_mc.py` (Monte Carlo from your own win rate / R:R).
Also in the repo from the first (mistaken $50K) attempt: `backtest/eval50k_practice.py` (shared path and sizing helpers).
Fee assumed $150 per attempt. Keep-alive trade assumed so the 7-day inactivity close never happens (candidate A trades 21% of sessions).

| Version | Era | Starts | Pass | Blown | Pass->paid | Funded blown | EV per $150 |
|---|---|---|---|---|---|---|---|
| V1 (10 MNQ eval / 4 MNQ funded) | 2016-2025 | 820 | 48% | 52% | 51% | 75% | +$281 |
| V2 (cushion sizing, max 10 / 1 MNQ funded) | 2016-2025 | 820 | 73% | 0% | 70% | 0% | +$739 |
| V2 | starts 2016-2023 (era candidate A was picked on) | 677 | 80% | 0% | 67% | 0% | +$863 |
| V2 | starts 2024-01..2025-11 | 156 | 36% (64% still open, data ends) | 0% | 100% | 0% | +$130 |
| V2c (stop capped 125 pt) | hold-out starts 2025-12..2026-11 | 84 | 35% (rest open) | 0% | 48% | 86% | -$87 |

## V3 optimizer (artifact)

`daybot/build_trade_log.py` writes `daybot/trade_log.json` (real MNQ trade sequences, 55 variants of direction x gap x stop cap).
`daybot/optimizer/sim.js` replays them through the Builder rules (also used by the page); `daybot/optimizer/index.html` is the React + Tailwind dashboard.
Friction: $1.30 commission, 1.5 ticks per side (x2 when ATR > 1.25x its median), $150 per 21 eval sessions, abandon at 126 sessions.
Result for V2 (long, gap 0.15%, stop cap 125 pt): EV per attempt +$955 -> +$787 (costs) -> +$120 (subscription) in 2016-2023, and -$571 in 2024-Nov 2025, -$495 in the holdout.
Walk-forward (7 folds, 540 settings): mean in-sample EV +$234, mean next-year EV +$8, 4 of 7 folds flagged overfit. Long+Short and symmetric variants are worse (win rate 41-49%).
JS vs Python parity on the V2 defaults: pass 74.4% vs 73.0%, EV $714 vs $739 (the JS sizes with full costs in the stop).

## Fade test (the exact opposite side)
Short the 5-minute close above the opening range on gap-up days (FL), plus long below on gap-down days (FLS), or both ways every day (FSYM), same stop and exit.
Win rate 32-37%, net at 1 MNQ -$11.7k (FL), -$16.9k (FLS), -$5.2k (FSYM) over 2016-2026; EV per attempt negative in every era under both cost models. The breakout side has the drift; the fade pays the stop.

## Fresh-entry scan for a fast pass (backtest/newentry_scan.py)

New rules (calendar, prior-day structure, opening drive, 2-feature combos; 8 entry times x 2 sides x 4 stops), costs included.
Eras: train 2016-2020, validate 2021-2023, regime 2024-01..2025-11, hold-out 2025-12+ (not used to pick).
Double-check fixes: drive rules entering before 09:35 used bars not yet closed (look-ahead) and are now skipped; the "luck" baseline is a random-mask null
(same rule count and frequency, random days), not a 12.5% guess.
- Positive in all three eras: 156 real rules vs 123-159 for random masks (5 runs) -> no better than chance.
- Hold-out: only 57 of the 156 survivors are positive there (37%).
- Best look-alikes ("two down days", "first 3 days of the month", "Mondays", "prior close in bottom 20%"): $15-35 per trade at 1 MNQ, t-stat 1-2.5,
  0.13-0.19 trades per session. Hold-out: two-down -$61/trade; first-3-days +$103 (35 trades); Mondays +$7; prior-low +$27.
- A pass in under 20 sessions needs about $75 per session after costs. Best found: about $3-6 per session.

## Speed to pass: the frontier, and two-stage sizing (backtest/speed_frontier.py)

Target set by the user: pass an evaluation in 1-2 weeks, first payout within ~6 weeks.

**The arithmetic.** $/session = (cushion fraction x cushion / 1.3) x (trades per session) x (edge in R). Candidate A trades
0.21 sessions and earns 0.118R, so at a 0.6 cushion it makes ~$6.30/session. Passing in 10 sessions needs $150/session - 24x more.
Note the stop size cancels out: a tighter stop buys more contracts but each earns proportionally less, so only frequency
and edge move the number.

**Single-stage frontier** (Candidate A, stop cap 125, re-buy at $150):

| eval sizing | pass <=10d | blown | median sessions | EV/attempt IS | EV/attempt HO |
|---|---|---|---|---|---|
| 0.3 cushion | 1% | 1% | 101 | +$218 | -$5 |
| 0.6 cushion / 10 max (kept) | 8% | 22% | 53 | +$179 | +$57 |
| 1.3 cushion | 25% | 61% | 7 | -$20 | -$121 |

**Two-stage sizing** (new): the kernel now lets the funded account size itself (prop_mffu25 `attempt`, ff/fk now win over
frac/kmax). An evaluation only risks $150, so size it aggressively; the funded account is the asset, so size it to survive.

| eval / funded | passed | got paid in 63 sessions | median sessions to pass | evals bought | net $ |
|---|---|---|---|---|---|
| 1.3 / 0.5 cushion IS | 88% | 11% | 13 | 2.2 | -$247 |
| 1.3 / 0.5 cushion HO | 95% | 18% | 14 | 2.7 | -$292 |
| 2.0 / 0.5 cushion HO | 95% | 22% | 12 | 3.3 | -$329 |

Pass rate went from 24% to 88-95% and the median pass from 53 sessions to 13. **The evaluation is no longer the bottleneck.**
The funded stage is: a first payout needs $1,350 of profit plus a 2-day cycle with the best day <= 50%, and at a survivable
size Candidate A makes ~$13/session, so it takes ~100 sessions. Net stays negative because 2-3 evaluations are burned at $150.

## Portfolio + two-stage sizing: a positive result that did NOT survive its control

Chasing frequency (the only lever the equation leaves), 19 family-picked components were run as ONE Builder account
(backtest/portfolio_speed.py, portfolio_validate.py). Frequency rose from 0.21 to 0.80 trades/session.

With a tight same-day risk cap ($150) and gentle two-stage sizing (eval 0.35 cushion, funded 0.20):

| market | passed | paid in 63 sessions | median sessions to pass | net $/attempt |
|---|---|---|---|---|
| NQ 2016-2023 (components chosen here) | 100% | 66% | 7 | +$408 |
| NQ 2024+ | 98% | 66% | 8 | +$278 |
| ES x4 2024+ (never used to choose anything) | 99% | 56% | 9 | +$260 |

**It fails its control.** The identical pipeline with coin-flip trade directions scores BETTER: 98% passed, 70% paid,
**+$473** on 2024+. The strategies subtract value. ES also nets +$260 while its raw edge is NEGATIVE (-$3.86/session).
So the money is not an edge; it is an artifact of how the plan is modelled: risk $150 against a near-driftless climb to the
payout buffer, with the floor locking at +$100.

**The load-bearing assumption is unverified.** The MFFU Builder page (read 2026-12-13) does NOT state what happens to the
balance or to the trailing MLL after an approved payout. This simulation assumes the floor stays locked at +$100 while the
balance drops to the buffer, which hands back a full $1,000 cushion for every subsequent payout cycle. That assumption is
what generates the positive number, and it is exactly the assumption the rules do not cover. Also unreconciled on that page:
the buffer is "$1,100" in the table but "MLL + $100" in the text.

**What survives.** Only this: a portfolio raises trades/session ~4x, and two-stage sizing passes evaluations in a median of
7-9 sessions at a 98-100% rate, out-of-sample and on a second market. Passing fast is real. Converting to a payout is not
demonstrated, and nothing here beats a coin flip.

## "Make it learn from its mistakes" (backtest/adaptive_test.py, daybot/postmortem.py)

Seven policies that react to the previous trade, run over Candidate A's real 590-trade sequence. None of them peeks.

| policy | 2016-2023 | 2024+ | vs the plain rule |
|---|---|---|---|
| the plain rule (no learning) | $11,939 | $5,509 | - |
| skip the trade after any loss | -$31 | $0 | **-$17,479** |
| half size after a loss | $8,182 | $3,278 | -$5,988 |
| sit out 4 trades after 2 losses | -$61 | $0 | **-$17,509** |
| stop 10 trades when 3 of the last 5 lost | $6,577 | $1,618 | -$9,254 |
| double while on a 2+ win streak | $12,315 | $6,232 | +$1,098 |
| double after a loss (martingale) | $19,454 | $9,971 | +$11,978 |

Every policy that pulls back after a loss destroys the edge, because **the correlation between one trade's result and the
next is -0.09**. A loss carries no information about the next trade, so reacting to it only removes good trades.

The martingale "wins" and is the dangerous row. Started at each of the 590 trades it passes in a median of 28 trades
against the plain rule's 49 - but it blows the account **6%** of the time, and the longest losing run in 11 years is 5,
which would put $4,032 on the last trade against a $1,000 floor. It is buying speed with ruin.

**What can legitimately be learned** is in `daybot/postmortem.py`: rule breaks (late entry, wrong size, a widened stop, a
missed exit, a skipped signal, a trade with no signal), cost drift (fills worse than the modelled 0.25 pt), and edge decay
(a z-test on the running total, which needs ~148 trades before it means anything). Those are mistakes with right answers.
A losing trade is not one.
