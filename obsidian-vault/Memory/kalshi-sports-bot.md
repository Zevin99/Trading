---
title: "kalshi-sports-bot"
tags:
  - trading
  - memory
source: docs/memory/kalshi-sports-bot.md
date: 2026-12-16
---

---
name: kalshi-sports-bot
description: "Kalshi sports betting bot build — location, strategy, stack, and the Kalshi v2 API corrections"
metadata:
  node_type: memory
  type: project
  originSessionId: 2982918d-9a8a-4217-8d3f-fbb8ee46d687
  modified: 2026-12-01T03:26:45.236Z
---

Built a Kalshi **sports betting** trading bot at `d:\prop-farm\prop-farm\topstep-bot-live\kalshi-sports-bot\` (Python package `kalshi_sports_bot`, entry `cli.py`, `.venv` there). Started 2026-11-30.

**Decisions the user made:**
- Strategy = **sportsbook de-vig**: compare Kalshi price to no-vig consensus from real books via **The Odds API** (free tier). Chosen over LLM-directional and Kalshi-internal options.
- Target sports = **NFL, NBA, NHL, soccer (EPL + UCL)**.
- Python chosen because this machine has no Node/Bun (the two reference repos' stacks); user already codes Python here.

**Reference repos** (user gave both): `OctagonAI/kalshi-trading-bot-cli` (TS/Bun, paid Octagon API, no sports) and `ryanfrigo/kalshi-ai-trading-bot` (Python; reused its Kalshi auth/order/risk shape). Neither trades sports — both skip it — so the de-vig sports strategy is original. ryanfrigo's order code was **outdated**.

**Verified current Kalshi v2 API facts baked into the client** (docs.kalshi.com, confirmed Nov 2026):
- Order endpoint is `POST /portfolio/events/orders` with `side: bid|ask` (YES leg only) and **dollar-string prices** like "0.5600". Legacy `/portfolio/orders` is **410 Gone**. Buy NO = `ask` at `1-price`.
- Base URLs include `/trade-api/v2`; demo `demo-api.kalshi.co`, prod `api.elections.kalshi.com`.
- Auth signs `timestamp(ms)+METHOD+path`, RSA-PSS/SHA-256 or Ed25519, headers `KALSHI-ACCESS-KEY/-TIMESTAMP/-SIGNATURE`.
- Numeric fields come as `*_dollars`/`*_fp` strings now (client also parses legacy int cents).

**Open caveat:** Kalshi sports **series tickers and the team-name field are NOT documented**. `config.yaml` has best-guess series candidates; user must run `python cli.py discover` on their account to confirm which work, then `markets --debug` to check `yes_sub_title` and extend `aliases:`. Safety: demo-first, paper default, live needs `--mode live` + `LIVE_TRADING_ENABLED=true` + kill switch clear. Has a measurement workflow: `cli.py settle` (fetch Kalshi market results, score won/lost, credit paper ledger) + `cli.py measure`/`edge` (realized edge-vs-book, P&L/ROI, Brier/log-loss, calibration, with a forward-only guard of `measure.min_settled`=10). CLI: health/discover/odds/markets/scan/run/settle/measure/kill/resume/orders/config. config.yaml has 4 enabled sports + more opt-in (enabled:false) leagues. 23 unit tests pass.

**Automation (set up 2026-11-30):** two Windows Task Scheduler tasks under folder `\KalshiSportsBot\` run for the current user — `Settle` hourly and `PaperRun` every 8h (paper only, never live). They are credential-gated (no-op until `.env` has real keys) and log to `runtime/logs/`. Scripts: `scripts/cycle.ps1`, `register_tasks.ps1`, `unregister_tasks.ps1`. Remove with `scripts\unregister_tasks.ps1`. Cloud `/schedule` was NOT used — a cloud agent can't reach the local machine's files/keys.

**Prop-farm 3D integration (2026-11-30):** the bot is built into `d:\prop-farm\prop-farm\prop_farm_3d.html` as a "sports park" — a row of little stadiums (one per enabled sport) on the grass between the crops and the crypto marina, mirroring the crypto-dock pattern. Feed: `python cli.py farm` serves `http://127.0.0.1:8060/api/kalshi` (read-only paper snapshot from the SQLite ledger + `runtime/last_scan.json` written by each scan/run; CORS `*`, no network/keys). Scene polls it every 10s, falls back to a default row if off, shows a `Kalshi:` pill. Stadium states: idle=grey, scanning=lit, edge=gold glow, live(open position)=green glow+bouncing ball. New code: `kalshi_sports_bot/farm_feed.py` (server), `engine.farm_feed()` + `engine._write_scan_snapshot()` + `sport_display_name()`; cli `farm` command. prop_farm_3d.html edited additively (all try/caught); backup at `prop_farm_3d.pre-kalshi.html`. Related: [[crypto-perps-dock]].
