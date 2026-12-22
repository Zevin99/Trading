"""5m, 3x time-of-day volume, 30-bar breakout, 3R (the version in the app)."""
import os, sys, importlib.util
import pandas as pd
_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "trade-desk", "engine", "volspike.py")
_s = importlib.util.spec_from_file_location("volspike", _p); V = importlib.util.module_from_spec(_s); _s.loader.exec_module(V)
TRIALS = 0      # its 6,480 versions are the harness's starting count


def trades(df):
    m = df.index.hour * 60 + df.index.minute; r = df[(m >= 570) & (m < 955)]
    f = r.resample("5min").agg(dict(open="first", high="max", low="min", close="last", volume="sum")).dropna()
    return [dict(t_in=t["ts"], t_out=t["out"], side=t["side"], pts=t["pts"], risk=t["risk"]) for t in V.trades(f, 0.9, 0.5)[0]]
