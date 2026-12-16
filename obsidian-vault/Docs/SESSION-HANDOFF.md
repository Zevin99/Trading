---
title: "SESSION-HANDOFF"
tags:
  - trading
  - docs
source: docs/SESSION-HANDOFF.md
date: 2026-12-16
---

# Prop Farm — Session Handoff (ported)

> Ported 2026-12-09 from two session files created on the original Windows PC
> (`d:\prop-farm\prop-farm` + `d:\jarvis`). The raw originals are archived verbatim
> in [`../handoff/`](../handoff/). This repo is the **Linux re-integration** of that
> work. **NinjaTrader live-data pieces were intentionally left out** (see
> [Exclusions](#exclusions)).

## What this is

A paper-trading "prop farm": several bots and live dashboards, originally on Windows
(Python 3.12, PowerShell 5.1), all bound to `127.0.0.1`. The operator calls it a
"farm" with a crypto "marina" and a Kalshi "sports park". **Nothing trades real money**
unless a bot is deliberately put in a live mode with its own flags.

Standing preference: when asked for **"profit"**, show **payout numbers per account**
(what can actually be withdrawn), not raw trading P&L. See
[[report-profit-as-payouts|[[report-profit-as-payouts]]]].

## Components, ports, how to run

| Piece | Port | Where | Start | Notes |
|---|---|---|---|---|
| Farm executor + 3D farm + Foreman | 8790 | `farm/` | `python lucid_executor.py watch` | `/` 3D farm, `/foreman`. Feed `/api/farm` from `state/farm_feed.json`. |
| Crypto marina dashboard | 8050 | `crypto-perps-bot/` | `python dashboard.py` | Read-only. `/api/dock`, `/api/state`, `/harvest`. |
| Solana trend bot (paper) | — | same | `python solana_bot.py paper` | Live needs `--live --i-understand`. |
| Perps EMA bot (paper) | — | same | `python perps_bot.py paper` | Same live rule. |
| MFP perps bot (plan) | — | same | `python mfp_bot.py plan` | Needs `FP_API_KEY`; dry/sandbox default. |
| MFP cross-sectional momentum | — | same | `python mfp_xsmom.py decaycheck` | Decay gate blocks live; needs `FP_API_KEY` for `run`. |
| Kalshi sports feed | 8060 | `kalshi-sports-bot/` | `python cli.py farm --port 8060` | Kill switch `runtime/TRADING_HALTED` via `cli.py kill`/`resume`. |
| Kalshi paper runner | — | same | `python cli.py run --mode paper --loop --interval 120` | Live is always manual. |
| Jarvis | 8788 | `jarvis/` | `python jarvis.py serve [--open]` | Farm-wide control + voice. |
| Command-center desk (MNQ/ICT) | 8799 | `farm/desk/` | `python desk_server.py` | Real-data-only desk, coexists with the farm. |

## Jarvis

Standalone control plane, pure Python stdlib. Controls the farm through
`settings.farm_root` in `jarvis/jarvis.config.json`. Full docs in
[[JARVIS|[[JARVIS]]]].

```
cd jarvis
python jarvis.py status            # whole farm: up/down and P&L
python jarvis.py up                # start the read-only feeds (not the trading bots)
python jarvis.py serve --open      # website :8788 (landing /, console /console) + API
python jarvis.py start|stop|restart <name>
python jarvis.py halt              # trip kill switches, stop trading bots (feeds stay up)
python jarvis.py resume            # clear kill switches (does NOT start bots)
python jarvis.py ask "how's the farm?"
python jarvis.py selftest          # checks, touches nothing
```

- Brain goes to real Claude when an `sk-ant-…` key exists (`ANTHROPIC_API_KEY` or
  `jarvis/anthropic_key.txt`), otherwise deterministic offline rules. **The LLM never
  executes a farm action** — rules act, so a spoken prompt can never trip a kill switch.
- Phone agent (`core/phone.py`) is **built, fenced, and inert**: allowlist only, dry-run
  unless `--confirm`, discloses it is automated, CLI only. No telephony key present.

## State on the original machine (2026-12-08)

- **Up:** Jarvis (:8788), command-center desk (:8799).
- **Down:** executor (:8790), crypto dashboard (:8050), Kalshi feed (:8060), all bots.
- Farm was **HALTED** (a kill switch set). Brain was rules-only (no key). Phone inert.

## Safety boundaries (keep these)

1. **No live trading from Jarvis.** Start commands are paper/dry-run; bots need their own
   `--live` / `--i-understand` / `LIVE_TRADING_ENABLED` / `--mode live`, which Jarvis never passes.
2. **No autonomous self-rewriting.** Jarvis logs "teach me" requests; a reviewed Claude Code
   session makes the code change. The LLM answers, rules act.
3. **Never fabricate account data.** Dashboards read real state files only; null → dash.
4. **Phone agent fenced:** allowlist, dry-run default, disclosure, CLI only, no impersonation,
   no mass calling.
5. Everything binds `127.0.0.1` with a Host-header guard.

## Exclusions

Per the integration request, the **NinjaTrader live-data layer was NOT ported**:

- `PropFarmCombo.cs` (the NinjaScript strategy) and its live compile/enable flow.
- NT log parsing / `propfarm_diag.txt` reading in the desk.
- `bot_agent.ps1` watchdog, `nt_enable_strategy.ps1`, `nt_cleanup_windows.ps1` (Windows/UIA).
- `nt_replica.py` / `ict_ote.py` replica engine modules (so `research/mnq_audit.py` needs them supplied).

The topstep executor and the desk here read a **paper book** (`farm/state/farm_feed.json`),
not a NinjaTrader feed. The strategy research in [`memory/strategy-research-2026-11.md`](memory/strategy-research-2026-11.md)
is preserved as documentation.

## Caveat: this is a reconstruction

The original application source (jarvis.py, dashboard.py, lucid_executor.py, cli.py, the
HTML pages, the bots) was **not present in the session files** — only prose descriptions,
10 memory notes, and 3 research scripts. The code under `jarvis/`, `farm/`, `crypto-perps-bot/`,
and `kalshi-sports-bot/` was **re-written from those descriptions** to match the documented
architecture, ports, APIs, and safety rules. Treat trading logic as an approximate skeleton,
not the proven originals.
