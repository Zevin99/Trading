---
title: "jarvis-command-center"
tags:
  - trading
  - memory
source: docs/memory/jarvis-command-center.md
date: 2026-12-16
---

---
name: jarvis-command-center
description: "Jarvis — the farm-wide control plane + voice brain; where it lives, its design, and the farm topology it controls"
metadata:
  node_type: memory
  type: project
  originSessionId: b4d55b3a-e83d-4a6e-a6e8-a24d95132474
  modified: 2026-12-03T05:02:11.242Z
---

**Jarvis** is a farm-wide control plane + voice operator built 2026-11-30. It is now a
**standalone app at `d:\jarvis\`** (moved out of the farm folder at the user's request on
2026-11-30; controls the farm remotely via `settings.farm_root = d:/prop-farm/prop-farm`
in `jarvis.config.json`). Pure Python stdlib, no pip deps.
Run: `python jarvis.py status|up|serve [--open]|ask "..."|halt|resume|watch`.
Server (`jarvis serve [--open]`) on **127.0.0.1:8788** = its **own website**: landing at `/` (home.html),
voice app at `/console` (console.html). Runs at login via a Startup shortcut (pythonw, logs to run\serve.log).

Voice (added 2026-12-01): **mic is always-on by default** — the "Hey Jarvis" wake word auto-arms on load
(browser Web Speech; first interaction grants the mic if a gesture was required; toggle to turn off, persisted).
**Jarvis voice pack = Piper** (installed): `voices\piper\piper.exe` + `voices\en_GB-alan-medium.onnx` (British male,
fetched by `get_voice.ps1`). Server exposes `/api/jarvis/tts` (`core/voice.py`); console uses Piper audio when
available, else a British Web Speech voice (picker in the header, persisted). All degrades gracefully. See [[JARVIS]].

Brain / self-improvement (2026-12-01→02): real Claude agent at `core/agent.py` (Anthropic Messages API via stdlib urllib,
default model `claude-opus-5-5`, `JARVIS_MODEL` overrides). Brain is rules by default, uses **real Claude for questions**
when a key is present (commands stay deterministic — LLM never executes farm actions). Key via `ANTHROPIC_API_KEY` env
OR `d:\jarvis\anthropic_key.txt` (sk-ant-...). `jarvis brain [--test]` checks/live-tests it; console shows a Brain pill;
status.summary has a `brain` field. **User still has NO valid Anthropic key** (kept pasting the `org_…` string, which is
not sk-ant- and won't work). Agent is inert+graceful until a real key is dropped in. **Declined to build unsupervised
self-rewriting/self-executing code** (controls trading infra; oversight risk). Instead: every turn is logged to
`run\conversations.jsonl`; "teach/improve" asks (remember…/from now on…/you should…) also to `run\requests.jsonl`.
CLI: `jarvis history`, `jarvis requests`. The improvement loop = the user tells Jarvis → logged → a Claude Code
session reads the logs and makes the reviewed change. This is also how "conversations go to this session."

Phone agent (2026-12-01): `core/phone.py` + `jarvis call <e164> ["purpose"] [--confirm]` = two-way AI phone agent via
**Bland.ai** (`BLAND_API_KEY`; Vapi stubbed). **Fenced:** only numbers on `JARVIS_PHONE_ALLOWLIST`, DRY-RUN unless
`--confirm`, agent always says it's automated (no impersonation), CLI-only (not voice/web). Inert with no key — the user
has NO valid telephony key (they kept pasting the Anthropic `org_…` id, which can't dial and was never stored).
User wants a two-way agent; needs to create a Bland.ai account + set env vars, then I verify/finish (+ inbound, Vapi).

Built because the user asked for "an advanced Jarvis that controls my sessions," referencing
the OpenJarvis repo (used only as architectural inspiration — a purpose-built tool, not that framework).
Decisions the user made: control the **whole farm + an AI brain**, **purpose-built**, **voice**.

**Design:** browser = ears+mouth (Web Speech API, like the existing Foreman), server = brain+hands.
Brain is a rules engine by default (offline, real numbers), auto-upgrades to Claude if
`ANTHROPIC_API_KEY` is set or opened as a Claude artifact. **Never starts a bot in live mode.**

**It is the grown-up Foreman:** the existing `foreman.html` (served at :8790/foreman by
`lucid_executor.py watch`) only *answered questions* about the one Topstep account. Jarvis sees
all three operations and can *act* (start/stop/restart/halt/resume). Did NOT modify Foreman/executor/bots.

**Farm topology it controls** (discovered during the build):
- **topstep**: `lucid_executor.py watch` at farm root → 3D farm page `/` + Foreman `/foreman` on **:8790**, `/api/farm` feed; reads `farm_feed.json` (LucidFlex 25K, odrive2 paper book).
- **crypto**: `crypto-perps-bot/dashboard.py` on **:8050** (`/api/dock`, `/api/state`); bots `solana_bot.py paper`, `perps_bot.py paper`, `mfp_bot.py plan`. See [[crypto-perps-dock]].
- **kalshi**: `kalshi-sports-bot/.venv` `cli.py farm --port 8060`; runner `cli.py run --mode paper --loop`; kill switch `runtime/TRADING_HALTED` via `cli.py kill`/`resume`. See [[kalshi-sports-bot]].

Registry is hand-editable at `jarvis\jarvis.config.json`. `jarvis selftest` = 13 checks.
