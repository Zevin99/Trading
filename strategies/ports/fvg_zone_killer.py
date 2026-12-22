"""The app's FVG Zone Killer, seeded settings."""
import json, os, sys
import numpy as np, pandas as pd
_a = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "trade-desk"); sys.path.insert(0, _a)
from engine import sim, data as D
from engine.search import to_params
TRIALS = 2138


def trades(df):
    m = df.index.hour * 60 + df.index.minute; d = df[(m >= 570) & (m < 960)]; day = d.index.normalize(); days, r = np.unique(day.asi8, return_inverse=True); s = (d.index.hour * 60 + d.index.minute - 570).values
    A = {k: np.full((len(days), 390), np.nan) for k in "OHLC"}
    for k, c in zip("OHLC", ("open", "high", "low", "close")): A[k][r, s] = d[c].values
    ok = np.isfinite(A["C"]).sum(axis=1) >= 312; A = {k: v[ok] for k, v in A.items()}; days = pd.DatetimeIndex(day.unique()[ok])
    g = json.load(open(os.path.join(_a, "seed_strategies.json")))["FVG Zone Killer"]["g"]
    p, di, risk, mae, side, conf, x = sim.run(D.finish(A["O"], A["H"], A["L"], A["C"], np.full(A["O"].shape, np.nan), days.strftime("%Y-%m-%d").values), to_params(g, 400.0), full="detail")
    return [dict(t_in=days[i] + pd.Timedelta(minutes=570 + int(q[0])), t_out=days[i] + pd.Timedelta(minutes=960), side=int(z), pts=float(v), risk=float(k)) for i, q, z, v, k in zip(di, x, side, p, risk)]
