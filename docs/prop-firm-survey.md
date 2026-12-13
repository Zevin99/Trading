# Prop firm survey (2026-12-13)

Goal: find a plan where a first payout inside ~32 sessions is realistic. Method: official help-centre pages where the
session could reach them (MFFU only), official-domain search snippets for everyone else, then a simulation of each
structural difference with Candidate A at 4 micros / 25 pt held fixed (`backtest/plan_compare.py`).

**Access limit.** Only help.myfundedfutures.com is on this session's network allowlist. Topstep, Apex, Tradeify, Take Profit
Trader, Bulenox, Lucid, FundedNext, Alpha Futures, TradeDay, Elite Trader Funding, Legends, Purdia, FundingTicks and Blue
Guardian all failed DNS from the fetch tool. For those, figures below come from search-result snippets restricted to each
firm's own domain, which are partial and in places contradict each other. None of them are verified against the full page.

## What each firm states (snippets, 25K or nearest size)

| firm | plan | target / drawdown | payout bar | notes |
|---|---|---|---|---|
| MFFU | Builder 25K | 1500 / 1000 EOD, locks +100 | buffer 1100 + 250, 2-day cycle, 50% consistency, 80/20, cap 1000, 5 payouts | read in full |
| MFFU | Rapid EOD 25K | 1500 / 1000 EOD | buffer 1100, min payout 500, no consistency, daily, 90/10, no cap | read in full; eval 30% consistency, 4 min days |
| MFFU | Rapid 25K | 1500 / 1000, funded drawdown INTRADAY | same as Rapid EOD | read in full |
| MFFU | Flex 25K | 1500 / 1000 EOD | no buffer, 5 winning days of $100+, $500 net, cap 1000, 80/20 | article says Flex is being discontinued; floor fixed at +$100 after first payout |
| MFFU | Pro 50K | 3000 / 2000 | 14 calendar days from first trade + buffer 2100, min payout 1000 | floor becomes static after first payout |
| Lucid | LucidFlex 25K | 1250 / 1000 EOD (ratio 1.25) | 5 profitable days of $100+, no buffer, 40% eval consistency, cap 1000 | snippet only |
| Take Profit Trader | PRO | ~6% target | buffer = drawdown, no winning-day or consistency rule, 80/20, PRO drawdown intraday | snippet only; sources conflict |
| Bulenox | 50K Master | 3000 / 2500 (ratio 1.2) | weekly payouts Wednesday, 90/10 | snippet only; drawdown figures conflict |
| Tradeify | Lightning 25K | instant funded, 1000 EOD, locks | profit goal 1500 for payout 1, 20% consistency, 90/10, no min days | snippet only |
| Alpha Futures | Zero | 1500 (25K) / EOD trailing, stops at start balance | 5 winning days of $200+, up to 4 payouts a month, 90/10 | snippet only |
| Topstep | Combine 50K | 3000 / 2000 | 5 winning days of $150+, 90/10, cap 2000 | snippet only |
| Apex | PA 50K | EOD or intraday | 5 qualifying days, safety net, 50% consistency, 6 payouts | snippet only; sources conflict |
| FundedNext | Rapid | 1500 (25K) | $250-cap by size, min $500 profit per cycle, 90/10 | snippet only |
| TradeDay | Quick Pay | 1500 (25K) | no buffer, $250 min, 30% consistency, 5-day min | snippet only; site cites a 36% pass rate |

Not reached at all: Legends, Purdia, Elite Trader Funding, FundingTicks, Blue Guardian (only affiliate lists mention them).

## Simulation: one structural difference at a time (Candidate A, 4 micros, 25 pt)

| plan | 2016-23 NET | 2024+ NET | 2024+ got paid | 2024+ median sessions to 1st payout | paid <=32 sessions |
|---|---|---|---|---|---|
| MFFU Builder 25K (baseline) | $790 | $903 | 80% | 186 | 2% |
| MFFU Rapid 25K (intraday funded) | $933 | $1,305 | 79% | 172 | 2% |
| MFFU Rapid EOD 25K | $622 | $1,419 | 55% | 286 | 0% |
| MFFU Flex 25K | $799 | $262 | 79% | 142 | 1% |
| Tradeify Lightning-like (assumed) | $448 | $174 | 55% | 303 | 0% |
| lower ratio only (1250/1000) | $956 | $906 | 80% | 166 | 2% |
| no buffer only | $897 | $903 | 80% | 186 | 2% |
| no evaluation only | $1,637 | $1,590 | 81% | 89 | 6% |
| no evaluation + no buffer + 5-day payout | $4,609 | $3,446 | 81% | 54 | 17% |

Findings:
- A lower target ratio alone, or no buffer alone, barely moves anything. The buffer is not what slows the payout.
- **Removing the evaluation is the big lever** (median first payout 186 -> 89 sessions), and combined with a no-buffer funded
  stage it reaches 17% paid inside 32 sessions. No firm in this survey offers exactly that combination; the nearest are
  instant-funded plans (Tradeify Lightning, Lucid Direct, Apex instant), whose payout bars are higher than MFFU's.
- Within MFFU, **Rapid 25K beats Builder in both eras** (+$143, +$402), mostly from 90/10 and no payout cap. Rapid EOD
  wins 2024+ and loses 2016-23, so the eras disagree and it should not be trusted. Flex's advantage is in 2016-23 only.
- No plan reaches the six-week payout target. The best plan-based number is 17%, for a plan that does not exist as modelled.

Caveats: every fee is assumed at $150 (MFFU's pages give none), post-payout drawdown rules are unstated on most pages, and
several snippet figures conflict. Re-run `backtest/plan_compare.py` with real vectors once a firm's page is read in full.

## Vest Markets / Vest Capital instant account (user request, 2026-12-13)

**Every term here is from review and affiliate pages; no official Vest page was read.** The same pages disagree on key points.
Reported: Instant account with no evaluation and no target; price equal to the maximum drawdown ($10-$2,000); static drawdown of
about 6% that never trails; 95% split on instant accounts; on-demand claims, ~$1 minimum, no stated cap, paid in USDC within
~24h. Trades are on Vest's **perpetual** NQ/ES (not CME contracts): taker fee 0.25 bp of notional a side plus hourly funding.
Open questions: the docs reportedly say "real Vest capital" while the terms say all accounts including Instant are
simulated; the terms let Vest "modify, suspend, or terminate any aspect of the Program at any time in its sole discretion";
Trustpilot shows zero reviews; US eligibility is unclear.

Simulation (`backtest/vest_sim.py`): Candidate A, 25-point stop, claim all profit when the balance reaches W, re-buy after a breach, one-year horizon,
funding NOT modelled, extra perp fee ~$0.34 per micro-equivalent per trade.

| | 2016-23 | 2024+ |
|---|---|---|
| positive NET in every one of 27 settings (3 sizes x 3 claim levels x 3 sizing fractions) | yes | yes |
| $25K account, claim at $250, size fraction 0.6: NET per year | +$1,392 | +$9,441 |
| same, share of runs with a first claim inside 32 sessions | 69% | 71% |
| same, median sessions to the first claim | 9 | 8 |

**The coin-flip control also makes money.** 20 random-direction seeds on the same account average +$303 (2016-23) and +$464
(2024+) for the $25K / $250 / 0.6 setting; at size fraction 1.0 the real rule beats only 65-75% of seeds and the $10K and $5K
accounts beat 50%. The structure (pay a fixed price, losses capped at the price, profit claimable at 95% with no cap) is
generous enough that a random trader profits too. The real rule's edge is clear only at the smaller size fraction
(0.6: beats 100% of seeds in both eras), so the headline numbers are mostly the account structure, not the strategy.

Cost of the volume: at size fraction 1.0 the simulation buys ~20 accounts a year (the 2024+ era); at 0.6, about 5.

### Vest 1-Step evaluation (user pointed out Vest also sells evaluations), simulated with `backtest/vest_eval_sim.py`

Reported $25K terms (review sites only): target 10% = $2,500 (builder offers 5/10/15/20%), static drawdown 6% = $1,500,
no minimum days, no time limit, no consistency rule, split 80%, price $210-$430 by source. 2-Step reportedly removed from the
builder 2026-11-23. Funded-stage claim rules are not in the snippets (assumed to mirror the Instant account: claim at $250).
Fee assumed $375. Funding on the perpetual NOT modelled.

| target | size fraction | 2024+ pass <=10 sessions | median sessions to pass | first claim <=32 sessions | NET per year 2016-23 / 2024+ |
|---|---|---|---|---|---|
| 5% ($1,250) | 0.3 | 26% | 20 | 27% | +$1,353 / +$2,453 |
| 5% | 0.6 | 45% | 10 | 34% | +$1,135 / +$893 |
| 5% | 1.0 | 42% | 12 | 37% | +$670 / +$394 |
| 10% ($2,500) | 0.6 | 32% | 15 | 26% | +$737 / +$430 |
| 20% ($5,000) | 0.6 | 17% | 23 | 15% | +$245 / -$1,497 |

Control (20 coin-flip seeds): the real rule beats the control in 85-100% of seeds on the 5% rows. The control's mean NET is
negative in 2024+ (-$185 to -$3,365), unlike the Instant account where the control profited, so the Evaluation structure
rewards the strategy more than the Instant one. Pass within 10 sessions: real 25-45% vs control 18-28%.

### 2026 only (`backtest/year2026.py`): accounts started in 2026, followed to the last data day (2026-11-26)

231 starting days. The rule at 1 micro with the 25-point stop made +$2,780 across 52 trades in 2026, about 1.75x its 11-year average
(~$1,586), so a 2026-only read flatters every row. Late-year starts are cut off before they can finish (censoring).

| account | passed | got paid | paid <=32 sessions | accounts bought | NET per account |
|---|---|---|---|---|---|
| MFFU Builder 25K, 4 micro | 94% | 36% | 6% | 3.5 | -$139 |
| MFFU Rapid 25K, 4 micro | 40% | 34% | 8% | 5.0 | -$112 |
| Vest 1-Step 5%, size 0.3 | 55% | 50% | 39% | 1.2 | +$1,734 |
| Vest 1-Step 5%, size 0.6 | 81% | 55% | 46% | 8.3 | +$1,332 |
| Vest Instant $25K, size 0.3 | n/a | 68% | 65% | 1.2 | +$2,016 |
| Vest Instant $25K, size 0.6 | n/a | 82% | 77% | 8.3 | +$13,835 |

Account bought 2026-01-02: MFFU Builder passed 2026-03-04, first payout 2026-04-30, received $1,600 for $150 in fees. Vest 1-Step 5%
size 0.3 passed 2026-03-04, first claim 2026-03-31, 7 claims, received $6,822 for $375.
