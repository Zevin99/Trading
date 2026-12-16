---
title: "session-jarvis-2026-12-08"
tags:
  - trading
  - handoff
source: handoff/session-jarvis-2026-12-08.txt
date: 2026-12-16
---

```text
Prop Farm — Session Handoff

Snapshot 2026-12-08 · portable context for another local Claude Code

Copy all as text
New Claude Code: read this first. If you are opened in d:\prop-farm\prop-farm\topstep-bot-live, the user's project memory in C:\Users\Adrian\.claude\projects\d--prop-farm-prop-farm-topstep-bot-live\memory\ also loads and has more detail. On another machine or path it will not, so this page is your map. Standing preference: when asked for "profit", show payout numbers per account (what they can withdraw), not raw trading P&L.
1. What this is

A paper-trading prop farm: several bots and live dashboards on Windows (Python 3.12, PowerShell 5.1), all bound to 127.0.0.1. The operator calls it a "farm" with a crypto "marina" and a Kalshi "sports park". Nothing trades real money unless a bot is deliberately put in a live mode with its own flags.

2. Components, ports, how to run
Piece	Port	Where	Start	Notes
Farm executor + 3D farm + Foreman	8790	d:\prop-farm\prop-farm	python lucid_executor.py watch	/ 3D farm, /foreman original voice page. Feed /api/farm from farm_feed.json.
Crypto marina dashboard	8050	topstep-bot-live\crypto-perps-bot	python dashboard.py	Read-only. /api/dock, /api/state, /harvest.
Solana trend bot (paper)	—	same	python solana_bot.py paper	Live needs live --i-understand.
Perps EMA bot (paper)	—	same	python perps_bot.py paper	Same live rule.
MFP perps bot (plan)	—	same	python mfp_bot.py plan	Needs FP_ACCOUNT_ID.
Kalshi sports feed	8060	topstep-bot-live\kalshi-sports-bot	.venv\Scripts\python.exe cli.py farm --port 8060	Kill switch runtime\TRADING_HALTED via cli.py kill / resume.
Kalshi paper runner	—	same	.venv\Scripts\python.exe cli.py run --mode paper --loop --interval 120	Live is always manual.
Jarvis	8788	d:\jarvis	python jarvis.py serve [--open]	Farm-wide control and voice. See section 3.
Command-center desk (MNQ/ICT)	8799	d:\prop-farm\prop-farm\desk	see memory command-center-desk.md	Real-data-only desk, coexists with the farm.

Other folders under the farm root: data, ninjatrader, signals, signals_fast, signals_slow, handoff.

3. Jarvis (d:\jarvis)

Standalone app, pure Python standard library, nothing to install. It controls the farm remotely through settings.farm_root = d:/prop-farm/prop-farm in jarvis.config.json. Full docs in d:\jarvis\JARVIS.md.

cd d:\jarvis
python jarvis.py status            # whole farm: up/down and P&L
python jarvis.py up                # start the feeds (not the trading bots)
python jarvis.py serve --open      # website :8788 (landing /, console /console) + API
python jarvis.py start|stop|restart <name>   # executor, crypto_dock, crypto, kalshi, all, feeds
python jarvis.py halt              # trip kill switches, stop trading bots (feeds stay up)
python jarvis.py resume            # clear kill switches (does not start bots)
python jarvis.py ask "how's the farm?"
python jarvis.py history | requests
python jarvis.py brain [--test]    # is the Claude brain on?
python jarvis.py watch [--once]
python jarvis.py selftest          # 13 checks, touches nothing
Code layout (d:\jarvis\core\)
config.py registry loader · proc.py detached start/stop with pidfiles in run\ and CREATE_NO_WINDOW
status.py polls feeds, falls back to state files · control.py start/stop/restart/halt/resume
brain.py router, rules, logging · agent.py real Claude · phone.py phone agent · server.py HTTP with Host-header guard
Entry jarvis.py is pythonw-safe (sends output to run\serve.log when there is no console). Registry: jarvis.config.json.
Website and voice
Landing http://127.0.0.1:8788/, console /console. The browser does ears and mouth (Web Speech); the server does brain and hands.
"Hey Jarvis" wake word is on by default. If the browser needs a gesture, the first click on the page arms the mic.
British Jarvis voice through Piper when d:\jarvis\voices\ is installed (get_voice.ps1), otherwise a British browser voice with a picker in the header.
Autostart: shell:startup\Jarvis.lnk runs pythonw jarvis.py serve at login. Desktop Open Jarvis.url opens the site.
The brain (agent.py)
Questions go to real Claude (claude-opus-5-5, override with JARVIS_MODEL) when a key exists, otherwise offline rules.
Commands stay deterministic. The LLM never executes a farm action, so a spoken prompt cannot trip a kill switch.
To enable: a real Anthropic key (sk-ant-…) in d:\jarvis\anthropic_key.txt or env ANTHROPIC_API_KEY, then jarvis brain --test. No key is set now. An org_… string is an organization id, not a key.
Conversation log and improvement loop

Every turn is appended to run\conversations.jsonl; "from now on / you should / remember" asks also go to run\requests.jsonl. A Claude Code session reads those and makes the reviewed code change. Jarvis never rewrites itself live.

Phone agent (phone.py): built, fenced, inert

Two-way AI calls through Bland.ai (BLAND_API_KEY, JARVIS_PHONE_ALLOWLIST). Guards: allowlist only, dry run unless --confirm, the agent says it is automated, CLI only. jarvis call <e164> ["purpose"] [--confirm]. The Bland key authenticated, but the call request is blocked by Bland's Cloudflare from Python's urllib. Routing it through curl was declined by the auto-mode safety classifier, so this is paused. No Bland key file exists now.

4. Other pieces (details in memory)
Command-center desk — MNQ/ICT live command center on :8799, real data only. command-center-desk.md
Vest perps — the $500 account blew in Dec 2026 (naked reversal buys from ledger drift). Three fixes are required before re-arming; its scheduled tasks are disabled. vest-blow-postmortem.md, vest-harvest-feed.md
Crypto strategy search (Dec 2026) — pairs trading is dead; cross-sectional momentum is real but decaying (negative in 2026); nothing fits the $10 max-loss. crypto-strategy-search-dec2026.md
Crypto perps dock / MFP — crypto-perps-dock.md · Kalshi bot — kalshi-sports-bot.md · Strategy research Nov 2026 — strategy-research-2026-11.md
5. State on 2026-12-08
Up: Jarvis (:8788) and the command-center desk (:8799).
Down: executor (:8790), crypto dashboard (:8050), Kalshi feed (:8060), all bots.
jarvis status shows 0/7 up and HALTED, so a kill switch is set (likely Kalshi's runtime\TRADING_HALTED). Run jarvis resume only when you mean to re-enable.
Brain is rules (no sk-ant key). Phone is inert. jarvis up starts the read-only feeds only.
6. Open threads
Real Claude brain: needs an sk-ant- key (the user said "nvm" for now).
Phone calls: need a real Bland key, number verification, and a sanctioned route past the Cloudflare block.
Pending teach-me requests: "remember to check the box" is vague, ask which box. "Keep answers short" is already applied.
Vest: apply the three post-mortem fixes before any re-arm.
Optional: offline wake word (Porcupine or openWakeWord); a link to Jarvis from the 3D farm page.
7. Safety boundaries (keep these)
No live trading from Jarvis. Start commands are paper or dry-run, and bots need their own --i-understand / LIVE_TRADING_ENABLED / --mode live, which Jarvis never passes.
No autonomous self-rewriting. Jarvis logs requests; a reviewed Claude Code session changes the code.
The LLM answers, rules act.
Phone agent fenced: allowlist, dry-run default, disclosure, CLI only, own or authorized numbers, no impersonation, no mass calling.
Everything binds 127.0.0.1 with a Host-header guard.
8. Pointers
Jarvis docs d:\jarvis\JARVIS.md; registry d:\jarvis\jarvis.config.json.
Memory index: …\.claude\projects\d--prop-farm-prop-farm-topstep-bot-live\memory\MEMORY.md.
Raw session transcripts (.jsonl) are in C:\Users\Adrian\.claude\projects\d--prop-farm-prop-farm-topstep-bot-live\; claude --resume reopens one in that same path. The same text is on disk at d:\prop-farm\prop-farm\SESSION-HANDOFF.md.
```
