# Strategy testing

Put strategies in `strategies/inbox/`, one file each. Every night Claude picks up new ones from any branch, tests them on 9 years of NQ and updates `RESULTS.md`.

## What each file needs
- The full Pine code, or the exact rules: entry, stop, target, timeframe, trading hours.
- At the top, if you have them:
  - `source:` where it came from
  - `market:` what it was made for
  - `claims:` win rate, profit and the dates tested
  - `picked from:` how many strategies you looked at to choose this one

Save the losing ones too. Bringing only the best-looking ones makes luck look like skill.

## The test (`harness.py`)
- NQ 1-minute data, December 2017 to December 2026, with $1.80 fees and half a point of slippage per market fill.
- First 60% of days: does it work? Next 20%: does it still? Last 20%: final check.
- 2010 to 2017 is a separate check on years nobody picked from, with prices scaled to today's level. A strategy must make money there too.
- The bar to beat rises with every strategy tested, because the more you try, the more look good by luck.
- A look-ahead check: with later data removed, earlier trades must not change.

Verdicts: **PASSED** (paper trade it), **WATCH** (positive in every period, but could be luck), **FAILED**, **CAN'T TEST** (rules missing, or it needs data we don't have).
