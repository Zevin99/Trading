# strategy/ — the Dec-2026 crypto strategy search

Reconstructed from `docs/memory/crypto-strategy-search-dec2026.md`. The original
scripts used `ccxt` to pull ~5y of daily / ~300d of hourly Coinbase data. These
rebuilds use `farmlib` (stdlib only; pass `--network` for real Coinbase daily closes,
otherwise a deterministic synthetic basket so they always run offline).

| Script | Verdict from the research |
|---|---|
| `cross_sectional.py` | The one REAL factor: long top-30% / short bottom-30% of an 8-coin basket by 14-day return, weekly rebalance. Positive in both halves historically **but decaying** — 2022 +8%, 2023 +48%, 2024 +32%, 2025 +6%, **2026 −20%**. |
| pairs (BTC/ETH ratio reversion) | **DEAD** — 0% of the grid positive out-of-sample; the ratio trended in 2025. |
| single-coin trend / mean-reversion | **DEAD** — loses in chop / fails both-coin/both-half. |

The productionized, decay-gated version of the surviving factor is
[`../mfp_xsmom.py`](../mfp_xsmom.py) (`decaycheck` / `plan` / `run`). Its gate refuses to
arm live while the trailing window is negative — which, per the notes, it currently is.

**Binding constraint (why none of it helped the Vest account):** the $10 max-loss on a
$500 account is ~one candle; survivable gross exposure is tiny (~$29 → ~$4/yr). The
max-loss rule, not the strategy, is the ceiling. The factor could only live on a
looser-drawdown, multi-coin account (e.g. MFP's 5% static floor).

> ⚠️ `--network` uses Coinbase's public candles endpoint, which returns limited history,
> so the year-by-year decay table here will **not** match the original 5y ccxt result.
> The real finding lives in the memory note; this script shows the method.
