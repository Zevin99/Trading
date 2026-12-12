# MNQ 100k-config search: time frames and a candidate strategy

**Status: a lead, not a proven edge. Paper trade only. Nothing here places an order.**

## What was run
`backtest/data1m.py` (1-minute NQ == MNQ price, 2016-01 to 2026-11, 2,770 sessions, roll sessions dropped) -> `backtest/miner100k.py`
(numba trade simulator) -> `backtest/run100k.py` (120,000 randomly drawn configs: 75k level breaks, 25k fixed-time entries, 20k VWAP stretches).
Every config is one entry a day, filled on 1-minute bars with the usual pessimism (next-minute open + 1 tick, stop fills a tick worse and wins a
same-bar tie, $1.24 round turn), results in R. The simulator was hand-checked trade by trade (0 mismatches).

Splits: TRAIN 2016-2020 | VALIDATE 2021-2023 | HOLDOUT 2024-2026. A config passes the **gate** on train+validate only (>=100/60 trades, mean R>0
and PF>=1.15 in both, pooled t>=2.5). A **paired control** (same triggers, filters, stops, with a coin-flip side per day, independent draws)
goes through the same gate, so the false-positive rate is measured.

## Result of the search
| | configs | pass the gate | holdout profitable | holdout PF>=1.15 | holdout mean R/trade |
|---|---|---|---|---|---|
| real | 120,000 | 582 (0.48%) | 64.8% | 32.6% | +0.021 |
| random-direction control | 120,000 | 115 (0.10%) | 47.8% | 20.0% | +0.001 |
| all configs, no gate | 120,000 | - | 43.2% | - | -0.009 |

So the gate is ~4x enriched against chance, about a fifth of the passers are expected to be noise, and the rest keep a **small** edge out of
sample (about +0.02R a trade across the passers). This is not "100k backtests, here is the winner": one in five of the best-looking configs is luck.

## Which time frames work (marginals over the dense grids, `backtest/dense100k.py`)
* **Only follow-through survives.** 0 of 37,742 fade configs and 0 of 24,840 short-only configs passed. Fixed-time entries ("buy at 10:30") do
  no better than the control after holdout (43% profitable = the base rate). Overnight / prior-day level breaks did not hold up (37% / 51%).
* **Opening-range breakouts, long, held to the close** are where nearly all passers are (431 of 582 hold to 15:55; 30/60/120-minute exits
  rarely pass). The opening-range window barely matters (15-90 min all work; 45-60 min slightly best on train+validate).
* **Bar time frame:** 5-minute closes were best on the holdout (+0.040R), 15-minute and 1-minute close behind (+0.025/+0.024), 30-minute weakest (+0.016).
  Entry cutoff (11:30 / 12:30 / 14:00) barely matters; later cutoffs are marginally better. Tighter stops (0.15-0.25 ATR) beat 0.6-1.5 ATR.
* **The state filter does the work:** on **gap-up days (gap > +0.15%)** 90.6% of the 2,832 long opening-range-break configs were profitable in
  train, validate **and** holdout (mean R +0.106 / +0.129 / +0.055). Always buying at a fixed time on the same days earns ~0 (R -0.011..+0.021),
  so the breakout adds the edge, it is not just drift. Overnight-up days work nearly as well.
* **Plain time-of-day drift is nil:** no 30-minute block of the session has a meaningful average move (|t|<=2.1 for every block), so there is no
  "best clock time to buy"; the edge is conditional (gap-up + range break -> continuation).

## Candidate A (the middle of the plateau; not the maximum)
Long when a **5-minute bar closes above the 45-minute opening-range high** (first possible 10:20, median entry 10:45, 90% by 12:25, last 14:00) on a
day that **opened more than +0.15% above the prior close**; stop **0.25 ATR(14 daily)** below the entry; **no target**; exit 15:55. One MNQ, 1 trade a day at most.

| 1 MNQ, net of costs | trades | net | avg/trade | win | PF | max DD | t |
|---|---|---|---|---|---|---|---|
| train 2016-20 | 265 | $4,711 | $17.8 | 54% | 1.68 | $522 | 2.9 |
| validate 2021-23 | 160 | $7,231 | $45.2 | 58% | 1.92 | $649 | 3.5 |
| **holdout 2024-26** | 165 | $5,874 | $35.6 | 53% | 1.53 | $1,196 | 2.2 |
| all | 590 | $17,817 | $30.2 | 55% | 1.69 | $1,196 | 4.7 |

By year: 2016 +93, 2017 +560, 2018 +852, 2019 +427, 2020 +2,779, 2021 +2,341, 2022 +3,087, 2023 +1,804, 2024 +3,367, **2025 +54**, 2026 +2,453 (to Nov).
Excluding 2026 it still makes $15,363 (PF 1.71). Robustness: every gap threshold from 0% to 0.75% works (holdout PF 1.47-2.06, better for bigger gaps);
+$8 a trade of extra cost still leaves PF 1.33-1.70.

## Honest limits (read these before trusting it)
1. **Selection.** 120,000 configs were drawn and the plateau was found by looking. About 20% of gate passers are expected to be chance.
   The holdout is not pristine: I read it for the gate passers (once) and I looked at holdout columns of the dense grids and of five near-identical
   variants (A-E). The *region* (long opening-range break on gap-up days, held to the close) was picked from train+validate, the parameters
   (45 min, 5-min bars, 0.25 ATR) are middle values, but A is the best of the five variants I showed. Expect the live edge to be smaller.
2. **Long-only in a bull decade.** Shorts do not pass on train+validate (mean R -0.011 / +0.008). If the market turns, gap-up continuation could fail.
3. **Tiny edge per trade** (about +0.05R holdout on all 2,832 gap-up configs; about $30 a trade on A) and a flat 2025.
4. **Volatility is now the problem.** ATR(14) was 440 points over the last 60 sessions but 660-885 over the last 12 (885 on 11-26). A 0.25 ATR stop is
   about $220 a contract at the median and **$443 at 885**, which is 44% of a 25K account's $1,000 trailing floor. With a $250 per-trade cap only ~70%
   of recent sessions would trade, and almost none at today's ATR. Holdout max drawdown of A at 1 MNQ was $1,196, above that floor.
5. **Prop-account results are fragile** - and the first version used *assumed* rules (eval +$1,250, daily data, $85 fee). That is superseded by the
   official-rules simulation below.

## MFFU 25K under the OFFICIAL rules (`backtest/prop_mffu25.py`, tests in `backtest/test_prop_mffu25.py`)
Rules read from MyFundedFutures' own help center on 2026-12-11 (third-party summaries disagreed with each other and with the handoff notes):

| | Rapid 25K | Rapid EOD 25K | Builder 25K |
|---|---|---|---|
| Eval target / max loss | $1,500 / $1,000 EOD trailing, locks at start+$100 | same | same |
| Eval consistency, min days | 50% (eval only), 2 days | 30%, 4 days | none, 1 day |
| Max contracts | 3 minis / 30 micros | 2 / 20 | 2 / 20 |
| Sim-funded drawdown | **$1,000 INTRADAY trailing** (unrealized profit raises the high-water mark), locks at +$100 | $1,000 EOD, locks at +$100 | $1,000 EOD, locks at +$100 |
| Funded news trading | T1 news NOT allowed | NOT allowed | allowed |
| Payouts | $1,100 buffer first, min $500, daily (24 h after first trade), no cap stated, 90/10 | $1,100 buffer, min $500, then $250 net since last, no cap, 90/10 | $1,100 buffer, min $250, **$1,000 cap per payout, 5 payouts max**, 50% consistency, 2 days/cycle, 80/20 |
| Inactivity | funded account closes after 7 calendar days without a trade | not stated on page | 7 calendar days |

Sources: help.myfundedfutures.com articles 14116402 (Rapid 25K), 16727601 (Rapid EOD 25K), 17036130 (Builder 25K), 12802721 (intraday drawdown).
**Not on those pages / not modelled:** the evaluation price (I used $109, a third-party figure, for every plan), what a payout may take below the buffer
(modelled as: a payout withdraws profit ABOVE the $1,100 buffer), the T1-news ban on funded Rapid accounts (candidate A holds to 15:55, through 14:00
FOMC), the Builder $600 soft daily pause, and intrabar order (the bar high is assumed to come before the low, the worst case for a trailing floor).

Candidate A at 1 MNQ, one evaluation purchase per account, no resets, payouts = the trader's share (net of the split, before the fee):

| Rapid 25K official | median payout/acct | average | ever paid | eval passed | funded blown |
|---|---|---|---|---|---|
| 1 year, all start dates | $0 | **$104** | 14% | 54% | 1% |
| 2 years, all start dates | $935 | **$1,134** | 65% | 77% | 3% |
| 3 years, all start dates (2016-2023 starts) | $2,935 | **$2,737** | 78% | 100% | 1% |
| 2 years, holdout starts (2024; one path, 236 overlapping starts) | $617 | **$574** | 69% | 100% | 30% |

Rapid EOD 25K is about the same; Builder 25K pays less (3-year median $1,998 / average $1,724, 2-year holdout $304 / $316) because of its $1,000 cap and 80/20 split.
Averages are before the eval fee: subtract ~$109.

What the real rules change versus the assumed ones: the first $1,500 only buys the funded account and the next $1,100 is a buffer that stays in it, so an
account that earns ~$30 a trade on ~21% of sessions needs **about 1.5-2 years before it pays out** (median 191 sessions to the first payout in the 1-year
runs that got there). The earlier assumed-rule sim said holdout median $1,082; the official-rule sim says $617 on the same data.

Other findings:
* **Position size.** 1 MNQ is the only size that survives: with a fixed 2 MNQ, 24% of accounts blow in the eval and 63% more in the funded stage over 2 years
  (3 MNQ: 33% / 58%). Sizing each trade to a fraction of the cushion above the floor looked better on all history (fraction 0.25: 3-year median payout
  $4,095, average $4,002) but is *worse* on the holdout (58% of accounts blown while funded), so it is not adopted.
* **Inactivity.** Candidate A trades only ~21% of sessions. Under a strict reading of the 7-day rule 100% of funded accounts would be closed; it only works
  if you place a flat dummy trade at least weekly (assumed here; costs ~$2).
* **Breach tested on the close only** (if MFFU liquidates at the close, not intraday) moves holdout funded blowups from 30% to 12%.
* The 2024+ numbers are one path (2025 was flat, 2026 volatility doubled); 30% blown is the 2025-26 regime hitting a $443 stop on a thin cushion.

### Sizing up the small-stop trades (`backtest/sizing_mffu25.py`)
Contracts = floor(risk budget / one-contract stop risk), never below 1 MNQ, max 30.
* Edge per dollar risked is NOT lower on tight stops: avg net R +0.287 on the 423 trades with a stop under $150 vs +0.266 on the other 167
  (train+validate +0.267 vs +0.529; holdout +0.419 vs +0.123). So sizing to risk is reasonable.
* But tight stops only happen in quiet markets: 100% of trades in 2016-19 had a stop under $150, 19% in 2022, 25% in 2025, **0% in 2026**. A budget of
  $150-$200 changes **nothing on the 2024+ holdout** (same 1 MNQ) and nothing today.
* Dollars at 1 MNQ-minimum, train+validate: fixed 1 = $11,942 (max DD $649); $150 budget = $16,588 (DD $697); $200 = $21,290 (DD $962);
  $250 = $26,752 (DD $1,316, above the $1,000 account floor); $400 = $44,000 (DD $2,190).
* Official Rapid 25K, payout per account, 3 years, all start dates (median / ever paid / funded blown): fixed 1 $2,935 / 78% / 1%; **$150 $3,189 / 100% / 1%**;
  **$200 $4,233 / 87% / 14%**; $250 $3,962 / 58% / 46%; $300 $0 / 37% / 73%. Budgets of $250 and up blow the account.
* **Minis vs micros.** 1 NQ mini = 10 MNQ micros = the same points; only the commission differs ($4.00 a mini round turn against $12.40 for the
  ten micros it replaces, so $8.40 saved per mini). MFFU caps both at the same exposure (3 minis OR 30 micros). At the budgets that survive the
  account rules the size is 1.4-2.4 micro-equivalents, so a mini is *never* usable at $150 and usable on 1% of trades at $200 (saves $50 over the
  whole 11 years). Minis only start paying at $300-$400 budgets ($521-$857), and those budgets blow 65-73% of funded accounts. Trade micros.
* Take-away: a $150-$200 per-trade budget is the most that survives, and it is a low-volatility-regime effect that the holdout cannot confirm.

## Next step (paper only)
The desk's evaluator (`.claude/skills/mnq-daytrade/setups.py`) checks fixed-time setups; candidate A needs a scanning "first 5-minute close above the
45-minute range between 10:20 and 14:00" rule added and tested against `backtest/miner100k.py` before it can run in the desk/town. Until then it is
research only. Re-run with `python backtest/run100k.py` (about 70 s), `python backtest/dense100k.py`, `python backtest/candidate100k.py`,
`python backtest/robust100k.py`; the data cache builds from `data/NQ_1m.parquet` (gitignored).

## 10,000 strategies run as real 25K accounts (`backtest/eval10k.py`, `analyse10k.py`, `build_eval10k_report.py`)

Not "is the strategy profitable" but "does the ACCOUNT pass and pay, and when". 10,000 configs drawn from the same three
families, **7,786,971 trades**, each config lived out from 454 start dates (one every 5 sessions) as a Rapid 25K account
on the official rules at 1 MNQ for 504 sessions = **4,540,000 simulated accounts**, against a paired random-direction control.
The driver reuses `prop_mffu25.attempt` (18 hand-checked rule tests) and `test_eval10k.py` re-simulates 1,140 of its accounts
one at a time against the single-account path: zero differences.

| of 4.54M accounts | real | random control |
|---|---|---|
| passed the evaluation | **10.56%** | 10.09% |
| ever got a payout | **1.49%** | 1.29% |
| breached during the eval | 51.60% | 51.95% |
| breached once funded | 7.23% | 7.21% |
| average payout per account | $19 | $16 |
| average net of the $109 fee | **-$90** | -$93 |
| median sessions to pass | 205 | 195 |
| median sessions to first payout | **276** (p25 171, p75 384) | 263 |

* **Strategy quality matters but does not rescue it.** By quintile of the strategy's own mean R per trade, accounts ever
  paid runs 0.1% / 0.5% / 0.9% / 1.9% / **4.0%**, and average payout $1 / $4 / $10 / $22 / **$58** - the best fifth still
  loses $51 an account after the fee.
* **The selection trap, measured.** Best of 10,000 real = $1,104 an account; **best of 10,000 coin-flip = $976**. Of the
  top 15 real strategies, **9 never got a single payout** from an account opened in 2024 or later.
* **2024+ starts:** real paid 2.13%, control 2.52% - the control won. One overlapping stretch of market, so not a trend,
  but not an edge either.
* This does NOT contradict candidate A (65% of accounts paid over 2 years). A was selected on 2016-2023 and read on the
  holdout once; everything in this table is an unselected average over mostly-junk strategies, or a best-of-10,000 pick.

Report: `backtest/out/eval10k_report.html` (gitignored; built by `build_eval10k_report.py` from `eval10k_template.html`).

### Doing the opposite (`backtest/eval10k_inverse.py`, `flip_test.py`)
Same 10,000 strategies, same start dates, **side of every trade flipped** (7,404,887 trades). Blanket inversion is not an
improvement: 9.92% of accounts pass (as written 10.56%), 1.37% ever pay (1.49%), average net -$91 against -$90.
Summing each strategy with its mirror gives **-0.0315 R a trade**: the round trip paid twice. That is the toll on any flip,
so a strategy has to lose by more than that before inverting gains anything.

Picking the losers in hindsight looks great (worst in-sample tier goes from 0.19% paid to 2.90%), so the test was redone
honestly - losers chosen on **2016-2023 only**, judged on 2024-26:

| picked on 2016-23 because they... | n | 2024-26 as written | 2024-26 flipped | paid, flipped |
|---|---|---|---|---|
| lost more than the 0.0315R cost | 3,209 | -0.0193 R | **+0.0005 R** | 3.38% (vs 1.27%) |
| lost more than 0.05R | 1,989 | -0.0238 R | **+0.0007 R** | 3.54% (vs 1.06%) |
| every strategy (reference) | 8,428 | -0.0071 R | -0.0056 R | 2.48% |

So flipping a *proven* loser does beat the base rate out of sample - and lands on **zero**. +0.0005 R and $43 an account
against a $109 fee is not a business. Edge persists weakly across the split (**r = +0.178**), and the decisive comparison is:

**best in-sample fifth traded as written = +0.0100 R vs worst in-sample fifth flipped = +0.0004 R, about 26x better.**
Backing winners keeps the round trip; flipping losers hands it back twice.

## Search v2 (Dec 2026): score by simulated MFFU 25K payouts, then try portfolios

`backtest/payout_search.py` drew 300,000 new configs, gated them loosely on 2016-23 per-trade edge (3,787 passed; a coin-flip
control passed 1,349), lived each as a Rapid 25K account from start dates whose 2-year run ended before 2024, and ranked by average
payout. `payout_search3.py` then ran the top 300 on accounts opened 2024+ and on ES x4 (a second market).

* Best in-sample average payout: real $2,488 per account vs $1,724 for the best of the coin-flip control. Barely above noise.
* Of the top 300, 49 had positive holdout payouts AND positive ES edge in both periods. Most top-ranked configs paid $0 on 2024+ accounts.
* The "best new strategy" (a short ORB break below the 20-day average) is a lucky pocket: only 13% of its 200+ neighbour configs are
  positive in 2016-20 (positive after 2021). Its in-sample payout is 53% from one year (2022: $8.6k of $16.2k).
* Family level (configs grouped by trigger/filter): the control's best family has 16% of configs positive in all three periods; real
  families reach 35-58% (gap-up long ORB, overnight-range and prior-day breaks on Mon/Tue or low-vol days, VWAP stretch longs).
  All are long-breakout variants - the same edge as A.
* `portfolio_v2.py`: one config per surviving family (chosen on 2016-23 only), greedy portfolio on in-sample payout with a $600
  day-risk cap. In-sample: avg payout $4,562 vs A's $1,129. On accounts opened 2024+ (not used to choose anything):
  31% paid, 50% eval blown, 50% funded blown, avg $684 vs A alone 73% paid, 0% eval blown, 27% funded blown, avg $607.
  Pairing A with each of 18 components, every pair had worse holdout blow-up rates than A alone.

Verdict: nothing found beats candidate A. Extra setups at 1 MNQ each add stop risk faster than they add payouts against a $1,000
trailing drawdown, and the in-sample gains are selection.

## Overnight round (Dec 2026): walk-forward, six new trigger families, stage sizing, stop cap

**Walk-forward of the mining procedure** (`backtest/walkforward.py`, 150k configs of the original grid; every January pick the top K by
t-stat on sessions before that year and trade that year): K=50 gives **+0.108 R/trade out of sample over 21,256 trades, 7 of 8 years
positive** (2025 was −0.085); the coin-flip control gives −0.005 R (3 of 8). By 2021 the top-50 are ~60-75% the same thing: the
opening-range long break on gap-up (or overnight-up) days - candidate A's family. So the family is real, and A is a representative of it.

**Miner v3** (`miner_v3.py`, verified against an independent re-implementation: 24,000 config-days, 7,063 trades, 0 mismatches): six new
trigger families (Donchian, pullback-resume, failed break, momentum bar, inside-bar break, VWAP reclaim), up to 3 entries a day,
trailing exits. 200,000 configs, 162M trades. Walk-forward K=50: **+0.017 R/trade** (control −0.016). Only 5.1% of configs are
positive in train, validate and holdout (control 3.2%); every family's mean R is about −0.04 in 2016-20 (costs) and ~0 after. More trades
a day, trailing stops and shorter bars did not help. None of the new triggers beats trading costs on MNQ.

**Account-level honesty** (`procedure_accounts.py`): "run the search every January and trade the top-5 by t" as real Rapid 25K accounts
(restart after breach, $109 eval): at 1 MNQ only 21% ever get paid and the net after fees is -$60 per trader; with 3 MNQ in the eval, $15.
A mined winner is not an income stream by itself. A's own all-starts net ($1,525) is flattered by having been chosen with 2016-23 in view.

**Day filter** (`filter_variants.py`): the 45-minute-opening-range long break works on EVERY day (1,425 trades, +0.079 R, positive in all three
periods and on ES x4), and the edge rises smoothly with the gap size (R: gap>0 0.204 | >0.10% 0.229 | >0.15% 0.282 | >0.30% 0.295, with 71 / 60 / 54 / 41
trades a year). Sum of R per year is flat across these (14.5 vs 15.2), so a looser filter buys trades but not speed. On ES x4, A is positive in all 11 years (mean +0.178 R).

**Stage-specific sizing** (`stage_sizing.py`; account sim now takes szp[2]=eval contracts, szp[3]=funded contracts, szp[4..5]=funded cushion
rule; 23 hand-worked tests). Failing an evaluation costs $109, failing a funded account costs the buffer, so trade bigger only in the eval:

| A, Rapid 25K, restart after breach | paid by 1 yr | paid by 2 yr | median weeks to 1st payout | net after fees (avg per trader) |
|---|---|---|---|---|
| 1 MNQ throughout | 11% | 65% | 64 | $1,023 |
| 3 MNQ in the eval, 1 funded | 36% | 72% | 51 | $1,525 |
| 3 in the eval, funded cushion rule 0.20 (max 2) | 39% | 74% | 49 | $1,772 |
| 3 in the eval, funded cushion rule 0.30 (max 2) | 50% | 70% | 41 | $2,124 |

Accounts opened 2024+ (one overlapping path): 3-in-eval/1-funded pays 100% within 2 years, net $1,019 vs $477 at 1 MNQ, but the median
stays 80 weeks. The funded cushion rule gains nothing there (net $1,014-1,103), so treat it as unproven; the eval-stage sizing is the robust part.

**Stop cap** (`stop_cap.py`): A's stop is 0.25 ATR, and ATR is 885 pts now ($443 per MNQ, 44% of the $1,000 floor). Capping it at min(0.25 ATR, 125 pts)
changes total profit by <2% ($17.45k vs $17.82k), cuts the worst trade from -$341 to -$252 and the maximum stop to $250 in any volatility, and
leaves account outcomes unchanged ($1,523 vs $1,525 net). Costless safety: adopt it.

**Mirror short and smoothness search.**
* `ab_pair.py`: A's mirror (short 45-minute opening-range break on high-volatility days; ES x4 positive in all three periods too) adds profit
  ($10.7k over 11 years, correlation -0.04 with A) but its closed-P&L drawdown is $1.9-2.3k, so against a $1,000 trailing floor it kills accounts opened 2024+
  (A+short: 33-52% paid, net -$300 to -$1,500; A alone 75-100% paid). All-history numbers look better (1-year payout odds 11% -> 28%). The floor, not profit, is the binding constraint.
* `dd_search.py`: ranking all 300k configs by 2016-23 profit divided by max drawdown (DD <= $800, n >= 150) returns A's family again at the top
  (best Calmar 22 vs 14.7 for the coin-flip control); 2024-26 drawdowns of the same configs are $1.2-3.0k because volatility doubled.
* Net: the best thing found is still candidate A. What changed tonight is HOW to trade it (3 MNQ in the eval, 1 funded; stop capped at 125 pts), plus evidence
  that the family persists out of sample and on ES. Expect a first payout in roughly 40-50 weeks, not days.

## Beta and trend-filter checks (from docs/external/awesome-claude-trading)

`backtest/beta_trend.py`. Same stop (0.25 ATR), exit (15:55), fills and costs; only the entry rule changes. Baselines use only
information available at entry time (A's own days are NOT a fair sample: whether a day breaks out is only known later that day).

| entry rule | trades | avg R | net $ (1 MNQ) | 2016-20 | 2021-23 | 2024-26 |
|---|---|---|---|---|---|---|
| A: break of the 45-min high on gap-up days | 590 | +0.282 | 17,817 | +0.273 | +0.354 | +0.225 |
| buy 10:20 on every gap-up day | 1,128 | +0.082 | 8,025 | +0.124 | +0.105 | -0.006 |
| random minute 10:20-14:00, every gap-up day (300 draws) | 1,128 | +0.038 (best draw +0.096) | 3,139 | | | |
| buy 10:20 every day (pure long exposure) | 2,586 | +0.021 | 4,357 | +0.019 | +0.054 | -0.010 |

Being long Nasdaq in a bull decade is worth ~+0.02 R a trade; gap-up days add ~+0.06; the breakout timing adds ~+0.20 R and beats all 300
random-timing draws. In 2024-26 the exposure baselines are flat while A stays at +0.225 R. A's profit is mostly timing, not beta.

**Trend filter** (rules fixed in advance from the repo's trend pages, nothing tuned): taking A's trades only when NQ is above its 10-month
average, 200-day average, or 12-month-ago close makes it WORSE on NQ and on ES x4. The trades the filters remove are the better ones
(NQ: +0.40 R removed vs +0.24 R kept for the 10-month rule; ES x4: +0.50 vs +0.04 in 2016-20). Accounts: 10-month filter net $432 vs $1,525
(paid 53% vs 72%); 12-month momentum $885. A works at least as well after sell-offs. Rejected; A stays unfiltered.

## Can anything pay within a month? (`fast_payout.py`, `fast_analyse.py`)

80,000 strategies (40k one-entry-a-day from miner100k, 40k multi-entry from miner_v3) x 6 sizes (eval/funded MNQ 3/1 ... 20/8), each lived
from 635 start dates (2016-2023, chosen so the 6-month window ends before 2024): buy an eval, restart after any breach ($109 each), score
"first payout within 21 sessions" and the 6-month net after fees. Identical coin-flip control. 2024+ starts and ES x4 read afterwards.

| plan | best P(paid <= 1 month), real | coin-flip best | best with 6-month net >= 0, real / control | the picks on accounts opened 2024+ |
|---|---|---|---|---|
| Rapid 25K | 12.6% | 12.8% | 7.7% / 5.0% | paid <= 1 month 0-8%; every top pick loses $650-4,000 over 6 months |
| Builder 25K | 31.8% | 30.9% | 20.6% / 18.9% | paid <= 1 month 9-32%; every top pick loses $500-2,700 over 6 months |

Averaged over all strategies the odds rise with size (Builder 20/8: 2.7% in-sample) while the 6-month net falls (-$1,283). Fast payouts
are a size lottery: coin-flip direction does as well as any real rule, and it costs more in eval fees and blown funded accounts than it
pays. To be paid in 21 sessions you need ~$2,850-3,100 of profit with a $1,000 trailing floor; candidate A makes ~$150 a month at 1 MNQ.

Fastest honest path found: candidate A, 3-5 MNQ in the eval, 1 funded. Builder 25K: paid within 3 months 0.9-1.5%, within a year
49-53%, median 39-43 weeks, 2-year net $1,207-1,211. Rapid 25K: within a year 36-37%, median 50-51 weeks, net $1,525-1,535.
Builder pays sooner, Rapid pays more.

## Live-data tests via the TradingView feed (Dec 2026)

**Feed check first.** `CME_MINI:NQ1!` RTH 1-minute bars against the Databento history on 13 overlapping sessions:
5,070 minutes, mean |close difference| 0.0004 pts, 100% identical. The two feeds are the same data.

**Forward test** (`backtest/forward_tv.py`). The Databento history every search used ends 2026-11-26, so the 11 sessions
from 2026-11-27 to 2026-12-11 were never seen by any search, gate or parameter choice. Candidate A on them: **2 trades,
both winners, +$393 at 1 MNQ** (+$140, +$252, both held to 15:55, neither stopped). It stood aside on the other 9: seven
had no qualifying gap, one gapped up but never broke the 45-minute range, one was a holiday half-session. Two trades
prove nothing; it is a reality check on live bars, not evidence. One session (2026-12-04, gap -1.71%) was checked by
hand on the Globex hourly bars: the price traded continuously through the move, so it was a real sell-off, not a roll.

**A 5-minute version reproduces the 1-minute engine** (`backtest/validate_5m.py`): 599 vs 590 trades, $17,690 vs
$17,817, correlation of daily results 0.997. So markets where only 5-minute history is deep enough can be tested the same way.

**The rule on index futures the search never saw** (`backtest/crossmarket_tv.py`), 2026-07-24 to 2026-12-11, ~98 sessions
each, each market's own tick size and micro value, results in R:

| market | trades | % of sessions | avg R | net $ (1 micro) |
|---|---|---|---|---|
| NQ Nasdaq-100 | 22 | 22.2% | -0.053 | -316 |
| ES S&P 500 | 24 | 24.5% | -0.062 | -178 |
| YM Dow Jones | 17 | 17.3% | +0.057 | +87 |
| RTY Russell 2000 | 14 | 14.3% | -0.292 | -148 |

Pooled: 77 trades, -0.075 R. NQ's trade rate (22.2%) matches the historical 22%, and our own 1-minute engine agrees on
the overlapping window (22 trades, -0.134 R, -$410), so the script is right: **this recent stretch is genuinely flat to
negative in all four US index futures at once.**

**Has the edge decayed?** Split at 2025: 2016-2024 **+0.324 R** (n=486, $15,310) vs 2025-2026 **+0.081 R** (n=104,
$2,507) - a drop of 0.243 R, 2.1 standard errors. Suggestive, not conclusive. Against that: the rolling 60-trade average
has never been negative (worst +0.004 R, now +0.200 R), and the last 80 trades made **+0.134 R, +$2,699**.

**It is not a volatility problem.** By ATR quintile A earns +0.32 / +0.29 / +0.42 / +0.15 / +0.23 R - positive in all of
them - and 51 of the last 53 trades were in the highest quintile, averaging +0.196 R and +$2,422. But today's ATR (885)
is more than twice the median of even the highest quintile (425), i.e. outside anything in the 10-year history. That is
the case for the 125-point stop cap, not for standing aside.

## "Bottom tick" calls: sell-side sweep + bullish FVG (`backtest/sweep_fvg.py`)

The recording behind the chart mascot idea ("First Claude to bottom tick NQ") shows no rules, so this tests the concept: a 5-minute bar
that sweeps a level (prior-day low, overnight low, or the session low so far) and closes back above it, followed within 3 bars by a
bullish fair value gap; buy the next open, stop one tick under the swept low, 1 MNQ, full costs. 1,544 NQ signals 2016-2026.

* **Location is real.** The swept low is the exact low of the day 11.9% of the time (a random 5-minute bar: 1.0%), within 0.10 ATR 42.2% of
  the time (random: 10.2%), median distance 0.13 ATR (random: 0.35). Same on ES x4: 10.9% vs 1.2%.
* **Trading it is not an edge.** Holding to 15:55: -0.026 R a trade, PF 0.98, -$2,067 over 11 years (2016-20 +0.038, 2021-23 -0.096, 2024-26 -0.056).
  1R target: -0.010 R. 2R target: -0.008 R. ES x4: -0.003 / +0.013 / -0.001 R. The sweep without the gap is worse (-0.03 to -0.08 R), a random entry
  minute with the same stop is far worse (-0.07 to -0.27 R), so the gap confirmation is worth about +0.05 to +0.07 R - and that is
  roughly what the costs take back.
* So an alert from the mascot is a good map of where the low probably was, not a trade by itself.
