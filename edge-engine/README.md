# Edge Engine
Searches FVG (fair value gap) + order-flow strategies on NQ, judged against MFFU Builder 25K rules (EOD trailing $1,000 max loss, $1,500 target, payouts capped $1,000).

**Install (Windows):** double-click `Install.bat` once. It installs Python if needed, sets everything up, and puts an "Edge Engine" icon on your Desktop. Mac: `Install.command`. Opens http://127.0.0.1:8765.
Data: `data/NQ_1m.parquet` (or `.csv`; columns ts/open/high/low/close/volume, UTC). Optional `data/orderflow_nyopen_5m_NQ_signed.csv`.

**Buttons:** *Calibrate* proves the engine finds a planted edge and nothing in shuffled data. *Search* evolves strategies (a ledger remembers every trial, so each run builds on the last and the luck bar rises honestly), validates the best on unseen data, tests survivors on a sealed 20% holdout, then simulates eval -> funded -> payouts.

**Honest limits:** it finds an edge only if one exists. Results on your 9 years of NQ so far: NO EDGE SURVIVED. Eval fee ($109) and contract limit are assumptions. A simulator-bias control is subtracted from every result. Not financial advice. No live trading in this app.
