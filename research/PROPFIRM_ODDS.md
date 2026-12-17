# Volume spike breakout: odds on every prop-firm account

## The strategy
- 5-minute NQ bars, after 10:30 ET.
- The bar's volume is at least 3x normal for that time of day.
- The bar closes beyond the last 30 bars' high or low.
- Follow the breakout.
- Stop just beyond the spike bar; target 3R; flat by 15:55.
- Traded with micros, sized so one stop risks a set share of the account's drawdown (tested at 10%, 20%, 35% and 50%; the best is shown).

## How it was tested
- **Trades:** the strategy's real trades on 9 years of NQ (2017-2026), including fees and slippage. 660 trades, about one every 3.5 sessions.
- **Start dates:** each account was started on 441 different dates across the 9 years.
- **Evaluation:** given 120 trading days to pass.
- **Funded stage:** run for 250 trading days (about 1 year), taking every payout as soon as the rules allow.
- **Drawdown checks:** open (unrealized) losses are checked against intraday and static drawdowns, assuming the loss came before the gain.
- **"Odds of getting paid per purchase":** the chance that one account purchase ends up paying you at least once.

## Rule sources
- **MyFundedFutures:** read from help.myfundedfutures.com on 2026-12-17.
- **Every other firm:** from memory and NOT verified, because their sites are blocked from the test machine. Check them before buying.

## Results
Sorted by the odds of getting paid per purchase.

| Firm | Account | Eval pass | Funded: paid at least once | Funded: blown within 1 yr | **Odds of getting paid per purchase** | Avg net payout per purchase | Risk per trade | Rules |
|---|---|---|---|---|---|---|---|---|
| MyFundedFutures | Studio Instant #005 (10K) | no eval (instant) | 75.7% | 86.2% | **75.7%** | $615 | 35% of drawdown | verified |
| MyFundedFutures | Studio Instant #004 (5K) | no eval (instant) | 67.8% | 94.8% | **67.8%** | $333 | 50% of drawdown | verified |
| MyFundedFutures | Signature 20K | 41.7% | 74.5% | 96.7% | **31.1%** | $411 | 35% of drawdown | verified |
| MyFundedFutures | Signature 10K | 39.9% | 73.9% | 96.6% | **29.5%** | $234 | 35% of drawdown | verified |
| MyFundedFutures | Signature 5K | 34.7% | 80.4% | 64.7% | **27.9%** | $186 | 35% of drawdown | verified |
| MyFundedFutures | Pro 50K | 35.4% | 67.3% | 54.5% | **23.8%** | $745 | 20% of drawdown | verified |
| Lucid Trading | LucidFlex 50K | 35.4% | 67.3% | 59% | **23.8%** | $624 | 20% of drawdown | unverified |
| MyFundedFutures | Builder 25K | 48.5% | 46.3% | 59.8% | **22.4%** | $356 | 35% of drawdown | verified |
| MyFundedFutures | Builder 150K | 29.9% | 72.7% | 32.6% | **21.8%** | $1,208 | 20% of drawdown | verified |
| Tradeify | Select 50K (Flex) | 33.1% | 64.4% | 73.3% | **21.3%** | $686 | 20% of drawdown | unverified |
| Tradeify | Growth 50K | 48.3% | 43.7% | 55.9% | **21.1%** | $386 | 35% of drawdown | unverified |
| MyFundedFutures | Builder 100K | 29.3% | 72.1% | 33.3% | **21.1%** | $660 | 20% of drawdown | verified |
| MyFundedFutures | Pro 150K | 29.7% | 70.2% | 42% | **20.9%** | $1,742 | 20% of drawdown | verified |
| MyFundedFutures | Builder 50K | 46.7% | 42.7% | 68.4% | **20%** | $631 | 35% of drawdown | verified |
| MyFundedFutures | Pro 100K | 27.4% | 72.7% | 40.5% | **20%** | $1,046 | 20% of drawdown | verified |
| Take Profit Trader | Test 25K -> PRO | 42.9% | 42.9% | 66.1% | **18.4%** | $475 | 20% of drawdown | unverified |
| Tradeify | Lightning 50K (instant) | no eval (instant) | 17.7% | 54% | **17.7%** | $318 | 20% of drawdown | unverified |
| MyFundedFutures | Pro 50K One Day | 39% | 42.4% | 98.8% | **16.6%** | $624 | 35% of drawdown | verified |
| Take Profit Trader | Test 50K -> PRO | 35.1% | 45.2% | 76.8% | **15.9%** | $514 | 20% of drawdown | unverified |
| Take Profit Trader | Test 150K -> PRO | 34% | 45.3% | 100% | **15.4%** | $966 | 50% of drawdown | unverified |
| MyFundedFutures | Rapid 50K | 35.4% | 43.6% | 66.7% | **15.4%** | $573 | 20% of drawdown | verified |
| Take Profit Trader | Test 100K -> PRO | 32.9% | 46.9% | 100% | **15.4%** | $607 | 50% of drawdown | unverified |
| MyFundedFutures | Rapid 150K | 34.7% | 43.8% | 100% | **15.2%** | $1,062 | 50% of drawdown | verified |
| MyFundedFutures | Rapid 100K | 34.5% | 43.4% | 100% | **15%** | $662 | 50% of drawdown | verified |
| Bulenox | 50K Option 1 (trailing) | 40.4% | 34.8% | 61.2% | **14.1%** | $313 | 20% of drawdown | unverified |
| Apex | Eval 50K | 40.8% | 32.8% | 60.6% | **13.4%** | $302 | 20% of drawdown | unverified |
| MyFundedFutures | Rapid 25K | 34% | 38% | 100% | **12.9%** | $186 | 50% of drawdown | verified |
| Topstep | Combine 50K | 34.2% | 34.4% | 85.4% | **11.8%** | $1,648 | 50% of drawdown | unverified |
| Alpha Futures | Standard 50K | 34.2% | 33.8% | 99.3% | **11.6%** | $1,314 | 50% of drawdown | unverified |
| Earn2Trade | Gauntlet Mini 50K | 15% | 71.2% | 100% | **10.7%** | $170 | 20% of drawdown | unverified |
| Topstep | Combine 150K | 34.5% | 29.6% | 72.4% | **10.2%** | $1,933 | 50% of drawdown | unverified |
| Topstep | Combine 100K | 34.5% | 29.6% | 72.4% | **10.2%** | $1,864 | 50% of drawdown | unverified |
| Bulenox | 50K Option 2 (EOD + DLL) | 37.4% | 26.1% | 89.1% | **9.8%** | $135 | 20% of drawdown | unverified |
| MyFundedFutures | Rapid EOD 50K | 17.7% | 48.7% | 41% | **8.6%** | $335 | 20% of drawdown | verified |
| MyFundedFutures | Rapid EOD 25K | 15.2% | 35.8% | 100% | **5.4%** | $159 | 35% of drawdown | verified |
| Apex | Eval 25K | 38.1% | 13.7% | 85.7% | **5.2%** | $295 | 50% of drawdown | unverified |
| Apex | Eval 100K | 24% | 17.9% | 67.9% | **4.3%** | $97 | 20% of drawdown | unverified |
| Apex | Eval 150K | 28.6% | 11.9% | 87.3% | **3.4%** | $96 | 35% of drawdown | unverified |

## Reading it
- **Odds of getting paid per purchase:**
  - Most accounts land between 10% and 30%.
  - Studio Instant #005 is the highest at 76%, but you can only buy it after passing an MFFU evaluation, and its $400 static drawdown is small.
- **Evaluation pass rates:** about 30-48% on most. Rapid EOD (30% consistency, 4 days) and Earn2Trade (10 days, 30% consistency) are lower at about 15-18%.
- **Trailing intraday drawdowns:** Apex and the MFFU Rapid funded stage do poorly. The breakout's open swings eat the trailing drawdown.
- **The biggest averages** (Topstep 100K/150K, MFFU Pro 150K) come from a few large winning funded runs. Most attempts still pay $0.
- **Not included:**
  - eval fees or monthly subscriptions;
  - activation fees;
  - the chance that the strategy's edge is luck (t 2.7 after 6,480 versions tried).
