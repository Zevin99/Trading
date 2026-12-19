# OTE Range + iFVG Entry (Pine v6): test results

**Port:** `research/ote_ifvg.py`. It follows the script's logic, including its non-repainting 30m swings, the range-building replay, and the iFVG arrays.

**Data:** NQ 1-minute bars, Dec 2017 to Dec 2026, all sessions.

**Costs added:** 0.9 points fees per round trip, plus 0.5 points slippage on market fills. Your script sets both to 0.

## Your default settings
Range 30m, swing strength 3, iFVG on 15m, stop at the retracement low/high, target 3.2R.

- **All sessions:** 1,424 trades, 24% wins, -0.04R per trade (-2.0 points), t -0.63.
  - -$5,670 on 1 MNQ.
  - Worst drawdown $17,735 on 1 MNQ.
- **By year, points per trade:**

| Year | Result |
|---|---|
| 2018 | +4.2 |
| 2019 | -1.9 |
| 2020 | -0.2 |
| 2021 | -9.3 |
| 2022 | 0.0 |
| 2023 | -0.2 |
| 2024 | -15.1 |
| 2025 | -26.7 |
| **2026** | **+28.8** |

- **Since your script's start date (Oct 1, 2026):** 41 trades, +31.5 points per trade, +$2,581 on 1 MNQ (about $25.8k on 1 NQ).
- **Flat by 17:00 ET (prop-firm rules):** -0.02R per trade, 31% wins.

## Robustness: 108 versions
Range 15/30/60m, iFVG 5/15m, swing strength 2/3, target 2/3.2/4R, stop at retracement / iFVG / OTE.

- **Profitable over 2017-2025:** 24 of 108.
- **Profitable in 2026:** 76 of 108.
- **Chance bar:** t >= 3.06. None passed.
- **Most consistent family:** stop at the OTE low/high.
  - Best: 60m range, 15m iFVG, swing strength 2, 4R, at t 2.08 (8 of 10 years positive), and still only about +0.1R per trade.
  - Flattened by 17:00 for prop firms it drops to +0.01R, and loses in 2025 (-20 points per trade).

## Prop-firm odds (same method as `PROPFIRM_ODDS.md`, flat by 17:00)
**Odds of getting paid per purchase:**
- Defaults, 9 years: 1-17% on every account except Studio Instant (48-62%).
- Defaults, starting 2023+: 0-20% except Studio Instant.
- OTE-stop version: 2-14% except Studio Instant.
- Funded accounts are blown within a year in about 85-100% of runs.

Full tables:
- `propfirm_odds_ote*.csv`
- `ote_ifvg_grid.csv`

## Verdict
It works in 2026 (the period it was set up on) and not before.
