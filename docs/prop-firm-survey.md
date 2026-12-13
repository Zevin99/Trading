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
