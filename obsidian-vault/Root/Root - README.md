---
title: "Root - README"
tags:
  - trading
  - root
source: README.md
date: 2026-12-16
---

# Trading — Prop Farm

A paper-trading "prop farm": a set of localhost dashboards and paper/dry-run trading
bots, coordinated by **Jarvis**, a pure-stdlib control plane. Re-integrated on Linux
from two Windows session handoffs (archived in [`handoff/`](handoff/)).

> **Nothing here trades real money by default.** Every bot is paper or dry-run and
> requires its own explicit live flag to do otherwise. The **NinjaTrader live-data
> layer was intentionally excluded** — see [[SESSION-HANDOFF|[[SESSION-HANDOFF]]]].

> **Reconstruction notice.** The original app source wasn't in the handoffs — only
> descriptions, memory notes, and 3 research scripts. The component code here was
> re-written from those descriptions to match the documented architecture, ports,
> APIs, and safety rules. Trading logic is an approximate skeleton, not the proven original.

## Layout

```
jarvis/            Control plane + voice website (:8788). Start/stop/halt the farm.
farm/              Topstep executor + 3D farm + Foreman (:8790); paper book in state/.
  desk/            MNQ/ICT command-center desk (:8799), real-data-only.
crypto-perps-bot/  Crypto "marina" dashboard (:8050) + paper/dry bots (solana, perps, MFP, xsmom, vest).
kalshi-sports-bot/ Kalshi de-vig sports "park" (:8060) + paper runner.
research/          Ported backtest/audit scripts (need market data + the NT replica modules).
docs/              Ported handoff + 10 memory notes.
handoff/           The raw session .txt files, verbatim.
```

## Quick start

Everything is Python 3 standard library (no pip install needed) **except** the bots
that hit real exchanges/data and the research scripts. From the repo root:

```bash
# 1. Control plane — see the whole farm at a glance
cd jarvis && python jarvis.py selftest        # sanity checks, touches nothing
python jarvis.py status                        # up/down + P&L across the farm
python jarvis.py serve --open                  # website on http://127.0.0.1:8788

# 2. Start the read-only feeds (dashboards), not the trading bots
python jarvis.py up
```

Or run any dashboard directly:

```bash
cd farm              && python lucid_executor.py watch     # http://127.0.0.1:8790
cd crypto-perps-bot  && python dashboard.py                # http://127.0.0.1:8050
cd kalshi-sports-bot && python cli.py farm --port 8060     # http://127.0.0.1:8060
cd farm/desk         && python desk_server.py              # http://127.0.0.1:8799
```

## Safety model

- **Paper/dry-run by default.** Live requires explicit per-bot flags
  (`--live --i-understand`, `LIVE_TRADING_ENABLED=true`, `--mode live`). Jarvis never passes them.
- **Jarvis acts by deterministic rules; the LLM only answers.** A spoken/typed prompt can
  never trip a trade or a kill switch.
- **Real data only.** Dashboards never invent accounts or P&L; missing values render as a dash.
- **Kill switches.** `python jarvis.py halt` trips them; `resume` clears them (does not start bots).
- **Localhost + Host-header guard** on every server.
- **"Profit" = payouts per account** (withdrawable), not raw trading P&L.

## Keys / secrets

Nothing is required to run the dashboards. Optional, only for the features that need them
(never commit these — see `.gitignore`):

| Feature | Where the key goes |
|---|---|
| Jarvis real-Claude brain | `ANTHROPIC_API_KEY` env, or `jarvis/anthropic_key.txt` (`sk-ant-…`) |
| MFP perps live/sandbox | `FP_API_KEY` (`fp_live_…` / `fp_test_…`) |
| Kalshi live orders | `.env` in `kalshi-sports-bot/` + The Odds API key |
| Jarvis phone agent | `BLAND_API_KEY` + `JARVIS_PHONE_ALLOWLIST` (inert without them) |

See [[SESSION-HANDOFF|[[SESSION-HANDOFF]]]] and [[Root - MEMORY|[[Root - MEMORY]]]] for the
full story, the strategy research, and the post-mortems.
