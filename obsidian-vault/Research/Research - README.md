---
title: "Research - README"
tags:
  - trading
  - research
source: research/README.md
date: 2026-12-16
---

# research/ — backtest + audit scripts (ported)

These three scripts came over verbatim from the other PC's session file
([[session-claude-2026-12-08]], section C). Only the hard-coded
Windows paths were changed to portable env-var defaults; the logic is untouched.

| Script | What it does | Needs |
|---|---|---|
| `ict_model.py` | Idealized NY-AM ICT MSS→FVG model on 1-min NQ/ES, 2016-2026. Writes `ict_trades.parquet`. | `numpy`, `pandas`, `pyarrow` + the data files below. |
| `report_ict.py` | Scorecard / IS-OOS / Monte-Carlo report over `ict_trades.parquet`. | Same, plus `ict_model.py` importable (run from this folder). |
| `mnq_audit.py` | Rigorous audit of the **deployed** PropFarmCombo+ICT strategy. | `numpy` **and** the two engine modules below (NOT in this repo). |

## Missing pieces (by design)

- **Market data** — `NQ_1m.parquet` and `ES_1m.parquet` (Databento 1-minute pulls,
  2016→2026). Not committed. Set `PROPFARM_DATA` to the folder holding them, e.g.:

  ```bash
  export PROPFARM_DATA=/path/to/data
  python ict_model.py && python report_ict.py
  ```

- **`nt_replica.py` + `ict_ote.py`** — the bar-by-bar replica of the live
  NinjaScript strategy and the ICT-OTE engine. These are part of the **NinjaTrader
  live/replica layer, which was intentionally excluded** from this integration.
  `mnq_audit.py` imports them, so it will not run here until you drop those modules
  in and point `PROPFARM_ENGINE_DIR` at them.

## Env vars

| Var | Default | Meaning |
|---|---|---|
| `PROPFARM_DATA` | `../data` | Folder with `*_1m.parquet` market data. |
| `PROPFARM_RESEARCH_OUT` | this folder | Where `ict_trades.parquet` is written/read. |
| `PROPFARM_ENGINE_DIR` | this folder | Folder with `nt_replica.py` / `ict_ote.py` (for `mnq_audit.py`). |

## Honesty note (from the session memory)

Judge any strategy by **out-of-sample + recent-year** results and a zero-edge eval
baseline, never by in-sample pass rates. The idealized ICT model here **failed**
(PF 0.83); the audit script measures the deployed Combo+ICT, which was the one that
backtested positive (PF ~1.27). See `docs/memory/strategy-research-2026-11.md`.
