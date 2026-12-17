# FVG Zone Killer: odds on every prop-firm account

## The strategy
- Prop Pimpin's FVG Zone Killer, exactly as seeded in the app.
- 1-minute NQ, 5-minute FVG zones, rejection entry, 1.5R target.
- 1,256 trades over 9 years: 44% wins, +1.6 points per trade on average after costs.

## By year (points per trade, 1 MNQ)
| Year | Result |
|---|---|
| 2018 | +1.7 |
| 2019 | -1.4 |
| 2020 | +5.9 |
| 2021 | +3.6 |
| 2022 | +10.4 |
| 2023 | -2.7 |
| 2024 | +1.0 |
| 2025 | -2.2 |
| **2026** | **-3.6 (-$1,500)** |

- It made its money in 2020-2022, the years it was tuned on.
- It has lost in three of the last four years.
- Its own test verdict: no edge survived; walk-forward -5.6 points per trade.

## How the odds were tested
- **Method:** the same as `PROPFIRM_ODDS.md`: 120 trading days for the eval, then 1 year funded.
- **Start dates:** every 5th session, run twice: once over all 9 years and once from 2023 only.
- **Funded accounts:** blown within a year in about 100% of the runs that started from 2023.
- **Caveat:** the engine does not record best open profit, so intraday-trailing accounts are slightly flattered.

## Results (sorted by odds paid per purchase, 2023+)
| Firm | Account | ZK eval pass (2023+) | ZK odds paid per purchase (2023+) | ZK avg net per purchase (2023+) | ZK odds paid, all 9 yrs | Volume spike odds paid (2023+) | Rules |
|---|---|---|---|---|---|---|---|
| MyFundedFutures | Studio Instant #005 (10K) | instant | **69.1%** | $249 | 78.2% | 83.1% | verified |
| MyFundedFutures | Studio Instant #004 (5K) | instant | **58.5%** | $119 | 81.2% | 78.5% | verified |
| MyFundedFutures | Signature 5K | 20.7% | **13.3%** | $44 | 19.2% | 47.7% | verified |
| MyFundedFutures | Signature 20K | 18.6% | **12.2%** | $144 | 22.1% | 30.3% | verified |
| MyFundedFutures | Signature 10K | 23.9% | **9.6%** | $58 | 19.5% | 50.8% | verified |
| Tradeify | Lightning 50K (instant) | instant | **9.6%** | $201 | 31.9% | 16.9% | unverified |
| MyFundedFutures | Rapid 50K | 28.2% | **8%** | $194 | 13.4% | 23.6% | verified |
| Take Profit Trader | Test 25K -> PRO | 30.9% | **8%** | $157 | 13.8% | 25.1% | unverified |
| Take Profit Trader | Test 50K -> PRO | 25.5% | **7.4%** | $189 | 10.3% | 26.2% | unverified |
| MyFundedFutures | Rapid EOD 50K | 19.7% | **7.4%** | $297 | 11% | 8.2% | verified |
| Lucid Trading | LucidFlex 50K | 28.2% | **6.9%** | $220 | 11% | 31.3% | unverified |
| Topstep | Combine 50K | 28.2% | **6.9%** | $276 | 15.3% | 20% | unverified |
| Topstep | Combine 150K | 22.9% | **6.4%** | $489 | 12.4% | 17.4% | unverified |
| MyFundedFutures | Pro 150K | 22.9% | **6.4%** | $687 | 11% | 29.2% | verified |
| MyFundedFutures | Pro 50K | 28.2% | **6.4%** | $334 | 12% | 21.5% | verified |
| Tradeify | Select 50K (Flex) | 25% | **6.4%** | $165 | 13.8% | 25.6% | unverified |
| Alpha Futures | Standard 50K | 28.2% | **6.4%** | $337 | 8.9% | 19.5% | unverified |
| Topstep | Combine 100K | 22.9% | **6.4%** | $378 | 12.2% | 16.9% | unverified |
| MyFundedFutures | Pro 100K | 22.3% | **5.9%** | $430 | 10.8% | 27.7% | verified |
| Take Profit Trader | Test 150K -> PRO | 21.8% | **5.9%** | $337 | 7% | 27.2% | unverified |
| Earn2Trade | Gauntlet Mini 50K | 8.5% | **5.9%** | $137 | 23.5% | 14.4% | unverified |
| MyFundedFutures | Rapid 150K | 22.9% | **5.3%** | $354 | 6.6% | 27.7% | verified |
| MyFundedFutures | Builder 25K | 21.8% | **5.3%** | $39 | 9.2% | 30.3% | verified |
| MyFundedFutures | Rapid 25K | 27.1% | **5.3%** | $77 | 9.6% | 21.5% | verified |
| MyFundedFutures | Pro 50K One Day | 22.3% | **5.3%** | $279 | 9.4% | 28.2% | verified |
| Take Profit Trader | Test 100K -> PRO | 21.8% | **5.3%** | $215 | 6.3% | 26.7% | unverified |
| MyFundedFutures | Builder 50K | 20.2% | **5.3%** | $122 | 12.4% | 30.3% | verified |
| MyFundedFutures | Rapid EOD 25K | 19.1% | **5.3%** | $132 | 8.2% | 7.2% | verified |
| MyFundedFutures | Builder 150K | 12.2% | **4.8%** | $206 | 10.6% | 31.3% | verified |
| MyFundedFutures | Rapid 100K | 22.3% | **4.8%** | $225 | 6.3% | 27.2% | verified |
| Apex | Eval 25K | 28.2% | **4.8%** | $119 | 6.6% | 22.6% | unverified |
| MyFundedFutures | Builder 100K | 11.2% | **4.8%** | $110 | 12.4% | 29.7% | verified |
| Tradeify | Growth 50K | 21.8% | **4.3%** | $93 | 12% | 30.3% | unverified |
| Bulenox | 50K Option 1 (trailing) | 23.9% | **3.7%** | $69 | 9.6% | 20.5% | unverified |
| Apex | Eval 50K | 23.9% | **3.2%** | $93 | 6.6% | 17.9% | unverified |
| Apex | Eval 150K | 14.4% | **3.2%** | $122 | 3.5% | 4.6% | unverified |
| Apex | Eval 100K | 10.1% | **2.7%** | $74 | 3.1% | 4.6% | unverified |
| Bulenox | 50K Option 2 (EOD + DLL) | 15.4% | **1.6%** | $27 | 9.6% | 9.2% | unverified |
