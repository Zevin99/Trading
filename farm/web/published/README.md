# Published (shareable) pages

Standalone single-file versions of the farm UIs, published as Claude artifacts.
They show an editable snapshot (a hosted page can't reach a localhost farm) and never place trades.

| File | Live URL |
|---|---|
| `prop-farm.html` — 3D farm, one crop bed per eval account, Harvest HUD | https://claude.ai/artifact/7t5kMbzGWhdeZjBhEifWzZ |
| `jarvis.html` — Jarvis dashboard + voice console | https://claude.ai/artifact/6BEDTaMKzm9ZPYan7LcvjR |
| `agent-office.html` — Christmas-Eve 3D Agent Office wired to the farm | https://claude.ai/artifact/9YqXXTgzXWJwLqFK398oJC |
| `agent-town.html` — Christmas Agent Town: floating low-poly winter island, six agents, Holiday Workflow pipeline (self-contained, Three.js bundled) | https://claude.ai/artifact/QjtVe5Xvm9FHSShudyrQ9M |

The office/farm 3D pages load Three.js r128 from cdnjs; `agent-town.html` bundles Three.js r187 itself (source + build in `farm/web/town/`). The localhost versions live one folder up.
