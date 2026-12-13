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

## The speed limit (backtest/speed_limit.py, multimarket.py) — read 2026-12-13

Target: pass in 1-2 weeks, payout within six weeks. Three levers tested.

**Lever 1 - a different MFFU plan.** No Builder size has a friendlier target-to-drawdown ratio than the 25K's 1.5.
50K Default ties at 1.5; 50K Add-On, 100K and 150K are all 2.0, i.e. harder. The 25K is also the best size for a FAST
payout: lowest minimum payout ($250 vs $500/$1,000/$1,500), lowest buffer ($1,100), and 2 sim accounts per user
instead of 1. The user is already on the right plan. Prices are published only for the 50K ($153 Default / $125 Add-On);
the 25K price is not stated anywhere on the help centre.

**Lever 2 - a second market.** Candidate A on NQ and ES x4 together: frequency 0.21 -> 0.27 trades/session (they
overlap on 16% of sessions), and the results correlate **+0.79** on the days both fire. Risk-adjusted return moves
0.041 -> 0.044 per session. It is the same bet twice, not diversification.

**Lever 3 - the arithmetic itself.** The evaluation is a biased random walk: reach +$1,500 before a floor trailing
$1,000 under the peak. Only the per-session Sharpe decides it; size is a free dial, so each row below takes the best
size for that horizon.

| per-session Sharpe | 10 sessions | 21 sessions | 63 sessions |
|---|---|---|---|
| 0.041 Candidate A | 40% | 41% | 41% |
| 0.13 world-class fund (2.0/yr) | 47% | 48% | 58% |
| 0.25 four times world-class | 57% | 64% | 81% |
| 0.75 fantasy | 92% | 99% | 100% |

To pass inside 10 sessions at 75% confidence needs a per-session Sharpe of 0.45 — **7 annualised**. At 90%, 0.71 —
**11 annualised**. The best funds in history run about 2.

**The conclusion that matters.** At short horizons the pass rate is ~40% for Candidate A and ~40% for a zero-edge
trader, because 1000/2500 is the gambler's-ruin number and noise swamps an 0.041 drift over two weeks. **Passing fast
is not a strategy problem - it is a coin flip you buy for the price of an evaluation.** The strategy's edge does not
help you pass; it helps the funded account survive afterwards. The two goals need different things, and only the
first one is reachable quickly.

## Correction: the aggressive evaluation IS +EV, and beats its control (2026-12-13)

Earlier runs judged aggressive sizing on 32-63 session horizons and before the two-stage sizing fix. Re-run over a
two-year horizon with the funded account sized separately at 0.20 cushion, Candidate A, re-buying at $150:

| eval sizing | passed | med sessions to pass | fees | paid you | NET | beats coin-flip |
|---|---|---|---|---|---|---|
| 0.35 cushion | 81% | 141 | $244 | $298 | +$54 | 88% of 25 seeds |
| 1.0 cushion | 98% | 23 | $395 | $770 | **+$375** | 96% |
| 1.3 cushion | 98% | **14** | $407 | $842 | **+$435** | 96% |
| 2.0 cushion | 98% | 12 | $510 | $882 | +$372 | 96% |

Against 25 coin-flip-direction seeds the control averages **-$845 to -$1,007** at these sizings while the real rule
makes +$372 to +$435. The edge shows up exactly where it matters: the coin flip burns $1,599 of evaluations at 1.3
cushion against the real rule's $407, because it cannot survive. This is the first result in the project that is
positive out-of-sample AND clears its control.

**What it does not deliver.** First payout arrives at a median of **169 sessions (2016-23) / 202 sessions (2024+)** -
eight to ten months. Only 2% of accounts are paid within 32 sessions. Passing fast and getting paid fast remain
different problems.

**The sample caveat that matters most.** 2024+ holds 739 sessions and a two-year account consumes 504, so there are
only ~1.5 non-overlapping windows. The 2024+ column is close to a single observation and its start dates overlap
heavily. 2016-2023 agrees in direction (100% passed, 99% paid), which helps, but this is not 25 independent trials.

## Can it carry 10-20 micros? No - tight stops pass faster and then destroy the account (backtest/tight_stops.py)

The plan allows 20 micros, but at a 125-point stop that is a $5,000 loss against a $1,000 floor. Carrying 10-20 micros
needs a stop near 20-25 points, so the question is whether the edge survives one. Stops swept 125 -> 10 points.

Raw edge per trade falls as the stop tightens, mostly through the win rate: **54% at 125 points, 48% at 50, 33% at 20.**

Full Builder simulation (1.3 cushion eval, 0.20 funded, size also capped by the $600 soft daily pause):

| stop | 2024+ passed | med sessions to pass | evaluations bought | fees | paid you | NET |
|---|---|---|---|---|---|---|
| 125 pt (~7 micros) | 98% | 20 | 2.4 | $358 | $775 | **+$417** |
| 75 pt | 98% | 20 | 2.4 | $356 | $780 | **+$423** |
| 50 pt | 98% | 17 | 3.4 | $514 | $720 | +$206 |
| 40 pt | 98% | 15 | 5.2 | $777 | $638 | -$139 |
| 30 pt | 98% | 12 | 9.9 | $1,490 | $697 | -$793 |
| 25 pt (~15 micros) | 98% | 14 | 22.6 | $3,392 | $232 | -$3,159 |
| 20 pt (~19 micros) | 97% | 13 | 34.3 | $5,141 | $411 | **-$4,731** |

Tighter stops do pass faster per attempt - median 20 sessions down to 13. They also buy **34 evaluations instead of
2.4**, because a 33% win rate against a trailing floor produces losing runs the account cannot survive. In-sample the
tight stops still look fine (+$625 at 20 points over 2016-2023); out-of-sample they lose five thousand dollars. That
gap is the overfitting signature.

**The $600 soft daily pause also binds harder than expected**: it caps one loss at $600, which is 2 micros at a
125-point stop. Including it moves the median pass from 14 sessions to 20 - about four weeks, not three.

**Conclusion: 125 points at ~7 micros stays the configuration.** 75 points is statistically indistinguishable (+$423).
Everything below 50 points is worse out-of-sample, and below 40 it is catastrophic.

## 1 mini + micros, and a correction to the ATR figure (2026-12-13)

**Correction first.** Earlier notes quoted a daily ATR near 860 points, taken from TradingView's 23-hour session.
The cash-session ATR in this project's own data is **209 points**. So a 0.25 ATR stop is typically ~52 points and the
125-point cap almost never binds. Statements elsewhere that lean on the 860 figure overstate the stop.

**1 mini + micros (user request).** NQ mini = $20/point, MNQ micro = $2/point, so 1 mini + 5 micros = $30/point,
15 micro-equivalents. 2024+, fixed size, two-year accounts:

| size | $/pt | stop | passed | med sessions | paid <=32s | NET |
|---|---|---|---|---|---|---|
| 1 mini + 2 micro | 24 | 125pt | 98% | 14 | 6% | -$844 |
| 1 mini + 5 micro | 30 | 125pt | 97% | 13 | 6% | -$1,466 |
| 1 mini + 5 micro | 30 | 40pt | 97% | 13 | 4% | -$2,089 |
| 7 micro | 14 | 25pt | 98% | 18 | 4% | +$237 |
| **2 micro** | 4 | **25pt** | 84% | 84 | 1% | **+$1,020** |
| **2 micro** | 4 | **40pt** | 83% | 99 | 2% | +$798 |

One loss on 1 mini + 5 micros at a 125-point stop is $3,750 against a $1,000 drawdown. Every mini combination is
firmly negative. **Smaller won.**

**Control test, 25 coin-flip seeds.** The new leader is not an artifact:

| config | era | REAL | control mean | control best | beats |
|---|---|---|---|---|---|
| 2 micro / 25pt | 2016-23 | +$128 | -$462 | -$130 | 100% |
| 2 micro / 25pt | 2024+ | **+$1,020** | -$485 | +$428 | **100%** |
| 2 micro / 40pt | 2016-23 | +$1,387 | -$377 | +$406 | 100% |
| 2 micro / 40pt | 2024+ | +$798 | -$729 | +$238 | 100% |

2 micros at a 25-40 point stop beats **every one of 25** coin-flip seeds in both eras - the cleanest control result in
the project, and roughly double the +$435 from 1.3-cushion sizing at 125 points.

**It still misses the stated targets.** Median 84-99 sessions to pass against a 10-session target, and 1-2% paid
inside 32 sessions against a 6-week target. The configuration that makes the most money is the slowest one, and
every configuration that passes in ~13 sessions loses money. That trade-off has now survived every test applied to it.

## Funded sizing swept: protecting the account wins, and the 6-week payout tops out near 6%

Hypothesis: a funded account only costs ~$300 to replace (re-pass the evaluation), so maybe it should be pushed hard
for a fast payout rather than protected. Tested on the 2-micro / 25-point leader, eval size held constant:

| funded size | 2024+ got paid | med sessions to 1st payout | paid <=32 sessions | NET |
|---|---|---|---|---|
| **2 micro (protect)** | **79%** | 212 | 1% | **+$1,020** |
| 4 micro | 79% | 212 | 1% | +$1,074 |
| 7 micro | 20% | 121 | 0% | -$613 |
| 12 micro | 21% | 122 | 0% | -$603 |
| 20 micro (max push) | 18% | 126 | 0% | -$653 |

Pushing does shorten the wait for the few that survive (346 -> 121 sessions) but only a fifth of them survive, and the
net turns negative. **Protect the funded account.** 2-4 micros is the answer; they are indistinguishable.

**The 6-week payout, settled.** Across every configuration tested in this project - eval sizing 0.35 to 2.0 cushion,
fixed sizes from 2 micros to 1 mini + 5 micros, stops from 10 to 125 points, funded sizing 2 to 20 micros, a 19-strategy
portfolio and a second market - the highest share of accounts paid inside 32 sessions is **about 6%**, and every
configuration reaching it loses money. At the profitable settings it is **1-2%**.

The structure is why: a first payout needs the funded account to climb from $0 to $1,350 (the $1,100 buffer plus $250),
and the 32-session clock also has to contain passing the evaluation. Running the 25K's two permitted accounts does not
help - both trade the same signals on the same days, so they are perfectly correlated and behave as one account at
double size, which the table above shows is worse.

## Size resolved: 4 micros, not 2 — the binding limit is the losing streak

Three different ceilings apply at a 25-point stop ($50 a micro), and they disagree by 10x:

| ceiling | allows |
|---|---|
| the plan's rule | 20 micros |
| the $600 soft daily pause | 12 micros |
| a single loss against the $1,000 drawdown | 20 micros |
| **three losses in a row against $1,000** | **6 micros** |

Three losses in a row happened 26 times in 11 years and five in a row three times, so the streak - not any single-day
rule - is what actually binds. The plan's "20 micros" can never be used.

Sweep at the 25-point stop, two-year accounts:

| micros | 2016-23 NET | 2024+ NET | 2024+ med sessions to pass |
|---|---|---|---|
| 2 | +$128 | +$1,020 | 84 |
| **3** | +$694 | **+$1,097** | 51 |
| **4** | +$790 | **+$903** | **36** |
| 6 | +$1,097 | -$71 | 24 |
| 8 | +$1,216 | +$155 | 17 |
| 12 | +$736 | -$617 | 15 |
| 20 | -$1,216 | -$2,717 | 20 |

The eras disagree above 4 micros - in-sample likes 8, out-of-sample does not - which is the usual warning. Positive in
BOTH eras: 2, 3, 4 and 8. The consistent zone is **3-4 micros**, and the predicted streak ceiling of 6 lines up with
where the out-of-sample column turns negative.

**4 micros is the new recommendation**: 98% pass, median **36 sessions** out-of-sample against 84 at 2 micros, +$903 /
+$790 across the two eras. More than twice as fast as the previous leader for about the same money.

## Stop x contracts sweep (backtest/stop_sweep4.py): a plateau at 20-30 points, 3-5 micros

28 cells (stops 15-60 points, 3-6 micros), full Builder simulation, fixed size, two-year accounts, $150 per evaluation.
**17 of 28 are positive in both eras.** The eras agree in the 20-30 point band and diverge outside it: wide stops (40-60)
are the best cells in 2016-2023 ($1,300-2,150) and lose money in 2024+; the 6-micro column goes negative out-of-sample
at every stop.

Top cells by the weaker era, with the 20-seed coin-flip control:

| stop / micros | 2016-23 NET | 2024+ NET | 2024+ med sessions to pass | beats control (16-23 / 24+) |
|---|---|---|---|---|
| 30 pt / 3 | $1,255 | $1,148 | 38 | 100% / 95% |
| 20 pt / 3 | $813 | $986 | 60 | - |
| **25 pt / 4** | **$790** | **$903** | **36** | **100% / 100%** (control best -$56 / -$108) |
| 20 pt / 4 | $926 | $792 | 38 | 100% / 100% |
| 25 pt / 5 | $1,197 | $652 | 30 | - |

Eight adjacent cells are positive in both eras, so the result is a region, not a spike - the neighbourhood test this
project uses against overfitting. **25 pt / 4 micros stays the recommendation**: it beats every control seed in both
eras and passes in a median 36 sessions out-of-sample. Faster cells exist (5 micros: 30 sessions, 6 micros: 20-24) but
give up $250-$1,000 of 2024+ net each step.

Still unmet: the 10-session pass target. The fastest cell that makes money in both eras passes in ~30 sessions.
