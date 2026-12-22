"""OTE Range + iFVG Entry (Pine v6), script defaults."""
import os, sys
import pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "research"))
import ote_ifvg as M
TRIALS = 108


def trades(df):
    t = M.run(df[["open", "high", "low", "close"]].tz_convert("UTC"))
    z = lambda x: pd.Timestamp(x, tz="UTC").tz_convert("America/New_York")
    return [dict(t_in=z(r.t_in), t_out=z(r.t_out), side=int(r.d), pts=r.pts, risk=r.risk) for r in t.itertuples()]
