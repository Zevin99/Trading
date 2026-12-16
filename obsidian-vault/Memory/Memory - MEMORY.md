---
title: "Memory - MEMORY"
tags:
  - trading
  - memory
source: docs/memory/MEMORY.md
date: 2026-12-16
---

- [Strategy research Nov 2026](strategy-research-2026-11.md) - 120k-strategy search results, data location, what failed and why
- [[crypto-perps-dock|Crypto perps dock]] - My Funded Perpetuals accounts as boats on a marina in the prop farm; where it lives, MFP rules, strategy status
- [[kalshi-sports-bot|Kalshi sports bot]] - De-vig sports betting bot (NFL/NBA/NHL/soccer); location, stack, strategy choice, and the verified Kalshi v2 API corrections
- [[jarvis-command-center|Jarvis command center]] - Standalone farm-wide control plane + voice operator at d:\jarvis (own website :8788, "Hey Jarvis" wake word); design, how to run, and the full farm topology it controls
- [[report-profit-as-payouts|Report profit as payouts]] - When the user asks for "profit", always show payout numbers per account (what they withdraw), not raw trading P&L
- [[vest-harvest-feed|Vest harvest feed]] - Live Harvest card + agent for the Vest perps account; endpoints (:8050/harvest), the \VestBot\Harvest task, how live profit flows from vest_live.json
- [[vest-blow-postmortem|Vest blow post-mortem]] - How the $500 Vest account blew (Dec 2026): naked reversal buys from ledger drift; the 3 fixes required before re-arming; tasks disabled
- [Crypto strategy search Dec 2026](crypto-strategy-search-dec2026.md) - Validated search: pairs dead, cross-sectional momentum is a real but decaying (2026-negative) factor; nothing fits the $10 max-loss; scripts + where the factor could live
- [[command-center-desk|Command center desk]] - The MNQ/ICT live command-center website at d:\prop-farm\prop-farm\desk (:8799); real-data-only, rebuilt from the user's mockup; coexists with the farm; the ICT/morning-desk prompt workflows
- [[mffu-25k-official-rules|MFFU 25K official rules]] - The real Rapid / Rapid EOD / Builder 25K rules from help.myfundedfutures.com (read Dec 2026) and what candidate A earns under them; handoff-note numbers were wrong
