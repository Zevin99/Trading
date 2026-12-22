---
title: "JARVIS"
tags:
  - trading
  - docs
source: docs/JARVIS.md
date: 2026-12-16
---

# JARVIS

Farm-wide control plane + voice brain. Pure Python standard library — nothing to install.
Lives in [`../jarvis/`](../jarvis/); controls the farm through `settings.farm_root` in
`jarvis/jarvis.config.json`.

## Run

```bash
cd jarvis
python jarvis.py status            # whole farm: up/down + payouts
python jarvis.py up                # start the read-only feeds (NOT the trading bots)
python jarvis.py serve --open      # website :8788 (landing /, console /console) + API
python jarvis.py start|stop|restart <name>   # name = component, group (feeds/bots/all), or 'all'
python jarvis.py halt              # trip kill switches + stop trading bots (feeds stay up)
python jarvis.py resume            # clear kill switches (does NOT start bots)
python jarvis.py ask "how's the farm?"
python jarvis.py history | requests
python jarvis.py brain [--test]    # is the Claude brain on?
python jarvis.py watch [--once]
python jarvis.py selftest          # read-only checks, touches nothing
python jarvis.py call <e164> ["purpose"] [--confirm]   # fenced phone agent (inert by default)
```

## Code layout (`jarvis/core/`)

| Module | Role |
|---|---|
| `config.py` | Registry loader (`jarvis.config.json`); resolves paths against `farm_root`. |
| `proc.py` | Cross-platform detached start/stop; pidfiles + logs in `jarvis/run/`. Windows uses CREATE_NO_WINDOW; POSIX uses `start_new_session`. |
| `status.py` | Polls each component's health URL, falls back to pidfile + state file. Never fabricates numbers. |
| `control.py` | `start/stop/restart/halt/resume` + `up`. The only thing that acts; plain rules. |
| `brain.py` | Router: answers questions, logs turns to `run/conversations.jsonl`, logs teach-me asks to `run/requests.jsonl`. Refuses to act. |
| `agent.py` | Optional real-Claude answers via the Anthropic Messages API (stdlib urllib). |
| `phone.py` | Fenced, inert two-way phone agent (Bland.ai). |
| `server.py` | HTTP website + API with a Host-header guard. |
| `selftest.py` | ~13 read-only checks. |

Entry `jarvis.py` is pythonw-safe (redirects output to `run/serve.log` when there is no console).
Registry: `jarvis/jarvis.config.json`.

## Website & voice

- Landing `http://127.0.0.1:8788/`, console `http://127.0.0.1:8788/console`.
- The browser does ears + mouth (Web Speech API); the server does brain + hands.
- "Hey Jarvis" wake word; the first click on the page arms the mic if a gesture is required.
- A British `en-GB` browser voice is picked when available (header picker). The original
  Windows build also supported a Piper voice pack; that native-TTS path is not ported here.

## The brain

- Questions go to real Claude (`claude-opus-5-6`, override with `JARVIS_MODEL`) when a valid
  `sk-ant-…` key is present (`ANTHROPIC_API_KEY` or `jarvis/anthropic_key.txt`), else offline rules.
- **Commands stay deterministic. The LLM never executes a farm action**, so a spoken prompt
  cannot trip a kill switch — the chat/voice path refuses control intents and points at the CLI.
- An `org_…` string is an organization id, not a key; it is rejected.

## Improvement loop

Every turn is appended to `run/conversations.jsonl`; "from now on / you should / remember"
asks also go to `run/requests.jsonl`. A reviewed Claude Code session reads those and makes
the code change. Jarvis never rewrites itself live.

## Phone agent (built, fenced, inert)

Two-way AI calls through Bland.ai (`BLAND_API_KEY`, `JARVIS_PHONE_ALLOWLIST`). Guards:
allowlist only, dry-run unless `--confirm`, the agent says it is automated, CLI only.
`jarvis call <e164> ["purpose"] [--confirm]`. No key is set, so it is inert. (History: Bland's
Cloudflare blocked the urllib POST; routing via curl was declined by the safety classifier, so
real dialing is paused.)

## Safety boundaries

1. No live trading from Jarvis — start commands are paper/dry-run; bot live flags are never passed.
2. No autonomous self-rewriting — Jarvis logs requests; a reviewed session changes the code.
3. The LLM answers; rules act.
4. Phone agent fenced: allowlist, dry-run default, disclosure, CLI only, no impersonation, no mass calling.
5. Everything binds `127.0.0.1` with a Host-header guard.
