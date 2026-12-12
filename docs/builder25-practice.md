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
