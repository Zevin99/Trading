"""NQ 30-minute opening-range breakout: the locked rules in trade-desk/engine/orb30.py (its own 1.5-pt slippage per fill)."""
import os, importlib.util
_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "trade-desk", "engine", "orb30.py")
_s = importlib.util.spec_from_file_location("orb30", _p); R = importlib.util.module_from_spec(_s); _s.loader.exec_module(R)
TRIALS = 115


def trades(df):
    m = df.index.hour * 60 + df.index.minute; r = df[(m >= 570) & (m < 960)]
    f = r.resample("5min").agg(dict(open="first", high="max", low="min", close="last", volume="sum")).dropna()
    return [dict(t_in=t["ts"], t_out=t["out"], side=t["side"], pts=t["pts"], risk=t["risk"]) for t in R.trades(f, 0.9, 0.5)[0]]
